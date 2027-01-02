"""Queue ko Mongo mein rakho. Restart ke baad khud nahi bajata: group owner ya bot owner ke bolne par hi."""

import asyncio
import os
from dataclasses import asdict

from pyrogram import enums

from asian import app, db, lang, logger, queue, vc, yt
from asian.helpers import Media, Track, buttons, utils

_saved: set = set()  # jin chats ka snapshot DB mein hai
pending: dict = {}  # chat -> snapshot, owner ki marzi ka intezaar


async def save() -> None:
    active = {c for c in db.active_calls if queue.get_queue(c)}
    for chat_id in active:
        pending.pop(chat_id, None)  # naya /play purani queue ki jagah leta hai
        await db.save_queue(chat_id, {
            "out": db.out(chat_id),
            "items": [{"type": type(i).__name__, **asdict(i)} for i in queue.get_queue(chat_id)],
        })
    for chat_id in _saved - active:
        await db.del_queue(chat_id)
    _saved.clear()
    _saved.update(active)


def _load(data: dict):
    """Snapshot se item. None = dobara chalaya nahi ja sakta."""
    kind = Track if data.pop("type", "") == "Track" else Media
    item = kind(**{k: v for k, v in data.items() if k in kind.__dataclass_fields__})
    item.message_id = 0
    path = item.file_path
    if item.live and kind is Media:
        return item  # m3u8 / direct stream: URL hi path hai
    if path and path.startswith("downloads/") and os.path.exists(path):
        return item
    if kind is Track:
        item.file_path = None  # purani file/stream URL gayab, dobara nikalenge
        return item
    return None  # Telegram file / SoundCloud: dobara nahi mil sakti


def _items(doc: dict) -> list:
    return [i for i in (_load(dict(d)) for d in doc["items"]) if i]


def _prompt_markup(chat_id: int, strings: dict):
    return buttons.ikm([[
        buttons.btn(strings["resume_btn"], "SUCCESS", callback_data=f"rs go {chat_id}"),
        buttons.btn(strings["resume_clear"], "DANGER", callback_data=f"rs no {chat_id}"),
    ]])


async def restore() -> None:
    """Sirf yaad rakho aur poochho. Yahan kuch play nahi hota."""
    for doc in await db.get_queues():
        chat_id = doc["_id"]
        try:
            items = _items(doc)
            if not items:
                await db.del_queue(chat_id)
                continue
            pending[chat_id] = doc
            strings = await lang.get_lang(doc["out"])
            await app.send_message(
                doc["out"],
                strings["resume_prompt"].format(len(items), utils.esc((items[0].title or "-")[:40])),
                reply_markup=_prompt_markup(chat_id, strings),
            )
        except Exception as ex:
            logger.warning("Could not offer queue for %s: %s", chat_id, type(ex).__name__)


async def can_resume(group_id: int, user_id: int) -> bool:
    """Sirf bot owner ya group ka owner (admin / sudo nahi)."""
    if user_id in app.owner:
        return True
    try:
        member = await app.get_chat_member(group_id, user_id)
    except Exception:
        return False
    return member.status == enums.ChatMemberStatus.OWNER


async def resume(chat_id: int) -> bool:
    """Saved queue chalao. False = nahi chali (snapshot bacha rehta hai)."""
    if await db.get_call(chat_id) or queue.get_queue(chat_id):
        return False
    doc = pending.pop(chat_id, None)  # pehle pop: do baar click se do baar na chale
    if not doc:
        return False
    out = doc["out"]
    try:
        items = _items(doc)
        if not items:
            return False
        if out != chat_id:
            db.out_chat[chat_id] = out
        queue.queues[chat_id].extend(items)
        first = items[0]
        position = int(first.time)
        strings = await lang.get_lang(out)
        sent = await app.send_message(out, strings["play_downloading"])
        first.message_id = sent.id
        if not first.file_path:
            first.file_path = await yt.fetch(first)
        if await vc.play_media(chat_id, sent, first) and position > 5 and not first.live:
            if await vc.play_media(chat_id, sent, first, position):
                first.time = position
    except Exception as ex:
        logger.warning("Could not resume queue for %s: %s", chat_id, type(ex).__name__)
    if await db.get_call(chat_id):
        _saved.add(chat_id)
        return True
    queue.clear(chat_id)
    pending[chat_id] = doc
    return False


async def discard(chat_id: int) -> None:
    if pending.pop(chat_id, None):
        await db.del_queue(chat_id)


async def run(every: int = 15) -> None:
    try:
        await restore()
    except Exception as ex:
        logger.warning("Queue restore failed: %s", type(ex).__name__)
    while True:
        await asyncio.sleep(every)
        try:
            await save()
        except Exception as ex:
            logger.warning("Queue save failed: %s", type(ex).__name__)
