# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import re

from pyrogram import enums, errors, filters, types

from asian import vc, app, config, db, lang, queue, thumb, tg, yt
from asian.core import richtext
from asian.core.rich import card, keep_photo
from asian.helpers import admin_check, buttons, can_manage_vc, utils
from asian.helpers._inline import HELP_PARTS
from asian.plugins.ownerpanel import POPUPS, _is_button


@app.on_callback_query(filters.regex(r"^cancel_dl") & ~app.bl_users)
@lang.language()
async def cancel_dl(_, query: types.CallbackQuery):
    await query.answer()
    await tg.cancel(query)


@app.on_callback_query(filters.regex(r"^controls") & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _controls(_, query: types.CallbackQuery):
    args = query.data.split()
    action, chat_id = args[1], int(args[2])
    qaction = len(args) == 4
    user = query.from_user.mention

    # button data fake ho sakta hai: sirf isi group (ya uske linked channel) par control
    here = query.message.chat.id
    if chat_id != here and await db.get_setting(here, "channel") != chat_id:
        return await query.answer(query.lang["not_yours"], show_alert=True)

    if not await db.get_call(chat_id):
        try:
            return await query.answer(query.lang["not_playing"], show_alert=True)
        except errors.QueryIdInvalid:
            try:
                await query.message.delete()
            except Exception:
                pass
            return

    if action == "status":
        return await query.answer()

    # ek query ko sirf ek baar answer kar sakte hain, isliye pehle state check
    if action == "pause" and not await db.playing(chat_id):
        return await query.answer(query.lang["play_already_paused"], show_alert=True)
    if action == "resume" and await db.playing(chat_id):
        return await query.answer(query.lang["play_not_paused"], show_alert=True)

    try:
        await query.answer(query.lang["processing"])
    except errors.QueryIdInvalid:
        return

    status = None
    if action in ("pause", "resume"):
        paused = action == "pause"
        await (vc.pause if paused else vc.resume)(chat_id)
        if qaction:
            # maujooda page number purane keyboard ke "1 / N" button se
            page, pages = 0, 1
            for row in getattr(query.message.reply_markup, "inline_keyboard", []):
                if len(row) == 3 and str(row[1].callback_data).startswith("q "):
                    page = int(row[1].callback_data.split()[1])
                    pages = int(row[1].text.split("/")[-1])
            return await query.edit_message_reply_markup(
                reply_markup=buttons.queue_markup(
                    chat_id, query.lang["paused" if paused else "playing"], not paused, page, pages
                )
            )
        status = query.lang["paused"] if paused else None
        reply = query.lang["play_paused" if paused else "play_resumed"].format(user)

    elif action == "force":
        pos, media = queue.check_item(chat_id, args[3])
        if not media or pos == -1:
            return await query.edit_message_text(query.lang["play_expired"])

        m_id = queue.get_current(chat_id).message_id
        queue.force_add(chat_id, media, remove=pos)
        try:
            await app.delete_messages(
                chat_id=db.out(chat_id), message_ids=[m_id, media.message_id], revoke=True
            )
            media.message_id = None
        except Exception:
            pass

        msg = await app.send_message(chat_id=db.out(chat_id), text=query.lang["play_next"])
        if not media.file_path:
            media.file_path = await yt.fetch(media)
        media.message_id = msg.id
        return await vc.play_media(chat_id, msg, media)

    elif action in ("skip", "replay", "stop"):
        if action == "skip":
            await vc.skip(chat_id)
        elif action == "replay":
            if not (current := queue.get_current(chat_id)):
                return
            current.user = user
            await vc.replay(chat_id)
        else:
            await vc.stop(chat_id)
        key = {"skip": "play_skipped", "replay": "play_replayed", "stop": "play_stopped"}[action]
        try:
            await query.message.reply_text(query.lang[key].format(user), quote=False)
            await query.message.delete()
        except Exception:
            pass
        return

    else:
        return

    try:
        body = query.message.caption or query.message.text
        if body:
            mtext = re.sub(r"\n\n<blockquote>.*?</blockquote>", "", body.html, flags=re.DOTALL)
        elif media := queue.get_current(chat_id):
            mtext = query.lang["play_media"].format(media.url, utils.esc(media.title), media.duration, media.user)
        else:
            return
        if not body and config.THUMB_GEN:
            # thumbnail card ke andar hi rahe
            photo = await thumb.generate(media) if getattr(media, "thumbnail", None) else config.DEFAULT_THUMB
            return await query.edit_message_media(
                types.InputMediaPhoto(media=photo, caption=f"{mtext}\n\n<blockquote>{reply}</blockquote>"),
                reply_markup=buttons.controls(chat_id, status=status),
            )
        await query.edit_message_text(
            f"{mtext}\n\n<blockquote>{reply}</blockquote>",
            reply_markup=buttons.controls(chat_id, status=status),
        )
    except Exception:
        pass


async def _show(query: types.CallbackQuery, photo: str, text: str, markup) -> None:
    """Text badlo aur photo saath rakho. Photo na lage to sirf text."""
    try:
        await query.edit_message_media(
            types.InputMediaPhoto(media=photo, caption=keep_photo(text)), reply_markup=markup
        )
    except (errors.MessageNotModified, errors.FloodWait):
        raise
    except Exception:
        await query.edit_message_text(text, reply_markup=markup)


def _text_names() -> str:
    """/setuitext ke saare naam, group wise band (tap karke khulte hain)."""
    groups = {"Start and help": [], "Buttons": [], "Popups": [], "Messages": []}
    for key in sorted(lang.plain_en):
        if _is_button(key):
            group = "Buttons"
        elif key.startswith(("start_", "help_")):
            group = "Start and help"
        else:
            group = "Popups" if key in POPUPS else "Messages"
        groups[group].append(f"<code>{key}</code>")
    return "".join(
        f"<details><summary>{title} ({len(names)})</summary><p>{' · '.join(names)}</p></details>"
        for title, names in groups.items()
    )


@app.on_callback_query(filters.regex(r"^help") & ~app.bl_users)
@lang.language()
async def _help(_, query: types.CallbackQuery):
    data = query.data.split()
    private = query.message.chat.type == enums.ChatType.PRIVATE
    if len(data) == 1:
        # group mein PM par bhejo, PM mein usi message par menu kholo
        if not private:
            return await query.answer(url=f"https://t.me/{app.username}?start=help")
        data.append("back")

    sudo = query.from_user.id in app.sudoers
    owner = query.from_user.id in app.owner
    if data[1] == "home":
        await query.answer()
        name = f'<a href="tg://user?id={query.from_user.id}">{utils.esc(query.from_user.first_name or "")}</a>'
        text = query.lang["start_pm"].format(name, utils.esc(app.name), config.SUPPORT_CHAT or "#")
        markup = buttons.start_key(query.lang, True)
        path = config.START_IMG.split("?")[0].lower()
        if config.START_KIND in ("video", "animation") or config.START_ANIMATED or path.endswith(".mp4"):
            return await query.edit_message_text(text, reply_markup=markup)
        return await _show(query, config.START_IMG, text, markup)
    if data[1] in ("back", "page"):
        page, text = None, query.lang["help_menu"]
        if data[1] == "page" and len(data) > 2 and data[2].isdigit():
            page = int(data[2]) % len(HELP_PARTS)
            tab = list(HELP_PARTS)[page]
            heading = f"help_{tab}"
            text = query.lang[heading] if heading in lang.custom else f"<b>{query.lang[tab]}</b>"
        await query.answer()
        return await _show(
            query, config.HELP_IMG, text,
            buttons.help_markup(query.lang, sudo=sudo, owner=owner, page=page, private=private),
        )
    elif data[1] == "close":
        try:
            await query.message.delete()
            return await query.message.reply_to_message.delete()
        except Exception:
            return

    if (data[1] == "sudo" and not sudo) or (data[1] in ("owner", "uitext") and not owner):
        return await query.answer(query.lang["not_yours"], show_alert=True)

    text = query.lang[f"help_{data[1]}"]
    if data[1] == "uitext" and config.RICH_UI:
        # saare naam rich mode mein hi fit hote hain; warna /setuitext list
        text = richtext.MARK + (card(text) or text) + _text_names()
    # bold/italic font mein text photo caption ki 1024 limit se bada ho jata hai
    if not config.RICH_UI and f"help_{data[1]}" not in lang.custom and len(re.sub(r"<[^>]+>", "", text).encode("utf-16-le")) // 2 > 1024:
        code = await db.get_lang(query.message.chat.id)
        text = lang.plain.get(code, lang.plain_en)[f"help_{data[1]}"]
    await query.answer()
    await _show(query, config.HELP_IMG, text, buttons.help_markup(query.lang, back=data[1], sudo=sudo))


@app.on_callback_query(filters.regex(r"^settings") & ~app.bl_users)
@lang.language()
@admin_check
async def _settings_cb(_, query: types.CallbackQuery):
    cmd = query.data.split()
    if len(cmd) == 1:
        return await query.answer()
    await query.answer(query.lang["processing"])

    chat_id = query.message.chat.id
    _admin = await db.get_play_mode(chat_id)
    _delete = await db.get_cmd_delete(chat_id)
    _language = await db.get_lang(chat_id)

    if cmd[1] == "delete":
        _delete = not _delete
        await db.set_cmd_delete(chat_id, _delete)
    elif cmd[1] == "play":
        await db.set_play_mode(chat_id, _admin)
        _admin = not _admin
    await query.edit_message_reply_markup(
        reply_markup=buttons.settings_markup(
            query.lang,
            _admin,
            _delete,
            _language,
            chat_id,
        )
    )
