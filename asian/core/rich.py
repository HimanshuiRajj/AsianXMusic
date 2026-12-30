# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.

"""Card UI (CARD_UI=true): bot ke <blockquote> wale messages ko table wale Rich Message mein badalta hai.
Default band hai, messages quote mein jate hain. /setuitext ke rich text is se alag chalte hain.

Koi bhi dikkat ho (purana server, media fail) to wahi message purane tareeke se jata hai.
RICH_UI=false se poora band.
"""

import asyncio
import os
import re

from pyrogram import enums, errors, raw, types, utils
from pyrogram.file_id import FileType

from asian import config, logger
from asian.core.richtext import MARK, is_rich, to_html, to_plain

_QUOTE = re.compile(r"</?blockquote[^>]*>")
_TAG = re.compile(r"<(/?)([a-zA-Z][\w-]*)([^>]*)>")
MAX_ROWS = 40  # isse lamba message table mein nahi padha jata


def _rows(text: str) -> list[str]:
    """Har line ek row. Kai line tak khule tags (<i>, <b>) har row mein band aur dobara khulte hain."""
    rows, opened = [], []
    for line in _QUOTE.sub("\n", text).split("\n"):
        prefix = "".join(tag for _, tag in opened)
        for close, name, attrs in _TAG.findall(line):
            if not close:
                opened.append((name, f"<{name}{attrs}>"))
                continue
            for i in range(len(opened) - 1, -1, -1):
                if opened[i][0] == name:
                    del opened[i]
                    break
        if not _TAG.sub("", line).strip():
            continue
        suffix = "".join(f"</{name}>" for name, _ in reversed(opened))
        rows.append(prefix + line.strip() + suffix)
    return rows


def card(text: str) -> str | None:
    """Table wala HTML, ya None agar ye message card nahi banna chahiye."""
    if not config.CARD_UI or not text or "<blockquote" not in text or "<pre" in text:
        return None
    rows = _rows(text)
    if not 1 < len(rows) <= MAX_ROWS:
        return None
    # blockquote ke upar wali pehli line title hai: beech mein
    title = not text.lstrip().startswith("<blockquote")
    body = "".join(
        f'<tr><td align="center">{row}</td></tr>' if title and not i else f"<tr><td>{row}</td></tr>"
        for i, row in enumerate(rows)
    )
    return f"<table bordered striped>{body}</table>"


def keep_photo(text: str) -> str:
    """Photo wale menu ka text: rich mode mein hamesha card bane, taaki photo upar tiki rahe."""
    if not config.CARD_UI or is_rich(text):
        return text
    return MARK + (card(text) or text)


class _Message(types.InputRichMessage):
    def __init__(self, html: str, files: list = None):
        super().__init__(html=html)
        self.files = files

    def write(self):
        return raw.types.InputRichMessageHTML(html=self.html, files=self.files)


class RichUI:
    """Bot (pyrogram.Client) ka mixin. reply_text / edit_text / reply_photo sab isi se guzarte hain."""

    _photos: dict = {}  # path -> InputPhoto, baar baar upload na ho

    def _use_card(self, chat_id, kwargs: dict) -> bool:
        return (
            config.RICH_UI
            and chat_id != self.logger
            and not kwargs.get("entities")
            and not kwargs.get("caption_entities")
            and kwargs.get("parse_mode") in (None, enums.ParseMode.HTML)
            and not kwargs.get("business_connection_id")
            and not kwargs.get("schedule_date")
        )

    async def _upload(self, chat_id, path: str):
        if path not in self._photos and not os.path.isfile(path):
            # /ui se rakhi photo file_id hoti hai
            return utils.get_input_media_from_file_id(path, FileType.PHOTO).id
        if path not in self._photos:
            media = await self.invoke(raw.functions.messages.UploadMedia(
                peer=await self.resolve_peer(chat_id),
                media=raw.types.InputMediaUploadedPhoto(file=await self.save_file(path)),
            ))
            p = media.photo
            self._photos[path] = raw.types.InputPhoto(
                id=p.id, access_hash=p.access_hash, file_reference=p.file_reference
            )
        return self._photos[path]

    async def _build(self, chat_id, html: str, photo=None) -> _Message:
        if photo is None:
            return _Message(html)
        if photo.startswith(("http://", "https://")):
            return _Message(f'<img src="{photo}"/>{html}')
        file = raw.types.InputRichFilePhoto(id="top", photo=await self._upload(chat_id, photo))
        return _Message(f'<img src="tg://photo?id=top"/>{html}', [file])

    async def _send_card(self, chat_id, html: str, photo, kwargs: dict):
        allowed = (
            "disable_notification", "message_thread_id", "direct_messages_topic_id", "effect_id",
            "reply_parameters", "protect_content", "allow_paid_broadcast", "reply_markup",
        )
        extra = {k: kwargs[k] for k in allowed if kwargs.get(k) is not None}
        if kwargs.get("reply_to_message_id") and "reply_parameters" not in extra:
            extra["reply_parameters"] = types.ReplyParameters(message_id=kwargs["reply_to_message_id"])
        try:
            sent = await self.send_rich_message(chat_id, await self._build(chat_id, html, photo), **extra)
        except (errors.FloodWait, errors.SlowmodeWait, asyncio.CancelledError):
            raise
        except Exception as ex:
            self._photos.pop(photo, None)
            logger.warning("Card send failed: %s", ex)
            return None
        return sent

    async def _edit_card(self, chat_id, message_id, html: str, photo, reply_markup):
        try:
            return await self.edit_message_text(
                chat_id, message_id,
                rich_message=await self._build(chat_id, html, photo),
                reply_markup=reply_markup,
            )
        except (errors.FloodWait, errors.SlowmodeWait, errors.MessageNotModified, asyncio.CancelledError):
            raise
        except Exception as ex:
            self._photos.pop(photo, None)
            logger.warning("Card edit failed: %s", ex)
            return None

    async def send_message(self, chat_id, text, **kwargs):
        if is_rich(text):
            if self._use_card(chat_id, kwargs):
                if sent := await self._send_card(chat_id, to_html(text), None, kwargs):
                    return sent
            text = to_plain(text)
        elif self._use_card(chat_id, kwargs) and (html := card(text)):
            if sent := await self._send_card(chat_id, html, None, kwargs):
                return sent
        return await super().send_message(chat_id, text, **kwargs)

    async def _media_then_rich(self, send, chat_id, media, text, kwargs: dict):
        """Rich text caption mein nahi aata: pehle media, phir text (buttons text ke saath)."""
        first = {k: v for k, v in kwargs.items() if k not in ("reply_markup", "caption_entities", "parse_mode")}
        await send(chat_id, media, caption="", **first)
        rest = {k: v for k, v in kwargs.items() if k in (
            "reply_markup", "message_thread_id", "disable_notification", "protect_content")}
        return await self.send_message(chat_id, text, **rest)

    async def send_photo(self, chat_id, photo, caption="", **kwargs):
        # BytesIO jaisi cheezein purane raaste se
        usable = isinstance(photo, str)
        if is_rich(caption):
            if self._use_card(chat_id, kwargs):
                if usable:
                    if sent := await self._send_card(chat_id, to_html(caption), photo, kwargs):
                        return sent
                else:
                    return await self._media_then_rich(super().send_photo, chat_id, photo, caption, kwargs)
            caption = to_plain(caption)
        elif usable and self._use_card(chat_id, kwargs) and (html := card(caption)):
            if sent := await self._send_card(chat_id, html, photo, kwargs):
                return sent
        return await super().send_photo(chat_id, photo, caption=caption, **kwargs)

    async def send_video(self, chat_id, video, caption="", **kwargs):
        if is_rich(caption):
            if self._use_card(chat_id, kwargs):
                return await self._media_then_rich(super().send_video, chat_id, video, caption, kwargs)
            caption = to_plain(caption)
        return await super().send_video(chat_id, video, caption=caption, **kwargs)

    async def send_animation(self, chat_id, animation, caption="", **kwargs):
        if is_rich(caption):
            if self._use_card(chat_id, kwargs):
                return await self._media_then_rich(super().send_animation, chat_id, animation, caption, kwargs)
            caption = to_plain(caption)
        return await super().send_animation(chat_id, animation, caption=caption, **kwargs)

    async def edit_message_text(self, chat_id, message_id, text=None, **kwargs):
        if kwargs.get("rich_message") is None:
            rich = is_rich(text)
            if self._use_card(chat_id, kwargs) and (html := to_html(text) if rich else card(text)):
                if done := await self._edit_card(chat_id, message_id, html, None, kwargs.get("reply_markup")):
                    return done
            if rich:
                text = to_plain(text)
        return await super().edit_message_text(chat_id, message_id, text, **kwargs)

    async def edit_message_caption(self, chat_id, message_id, caption, **kwargs):
        if is_rich(caption):
            if self._use_card(chat_id, kwargs):
                markup = kwargs.get("reply_markup")
                if done := await self._edit_card(chat_id, message_id, to_html(caption), None, markup):
                    return done
            caption = to_plain(caption)
        return await super().edit_message_caption(chat_id, message_id, caption, **kwargs)

    async def edit_message_media(self, chat_id, message_id, media, **kwargs):
        path = getattr(media, "media", None)
        usable = isinstance(media, types.InputMediaPhoto) and isinstance(path, str)
        caption = getattr(media, "caption", None)
        rich = is_rich(caption)
        if usable and self._use_card(chat_id, {}) and (html := to_html(caption) if rich else card(caption)):
            if done := await self._edit_card(chat_id, message_id, html, path, kwargs.get("reply_markup")):
                return done
        if rich:
            media.caption = to_plain(caption)
        return await super().edit_message_media(chat_id, message_id, media, **kwargs)
