"""Queue ko Mongo mein rakho taaki restart par gaane na udein."""

import asyncio
import os
from dataclasses import asdict

from asian import app, db, logger, queue, vc, yt
from asian.helpers import Media, Track

_saved: set = set()  # jin chats ka snapshot DB mein hai


async def save() -> None:
    active = {c for c in db.active_calls if queue.get_queue(c)}
    for chat_id in active:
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


async def restore() -> None:
    for doc in await db.get_queues():
        chat_id, out = doc["_id"], doc["out"]
        try:
            items = [i for i in map(_load, doc["items"]) if i]
            if not items or await db.get_call(chat_id):
                continue
            if out != chat_id:
                db.out_chat[chat_id] = out
            for item in items:
                queue.queues[chat_id].append(item)
            first = items[0]
            position = int(first.time)
            sent = await app.send_message(out, "♻️ Restart ke baad queue wapas chala raha hoon...")
            first.message_id = sent.id
            if not first.file_path:
                first.file_path = await yt.fetch(first)
            if await vc.play_media(chat_id, sent, first) and position > 5 and not first.live:
                if await vc.play_media(chat_id, sent, first, position):
                    first.time = position
        except Exception as ex:
            logger.warning("Could not restore queue for %s: %s", chat_id, type(ex).__name__)
            queue.clear(chat_id)
        finally:  # poora hone tak snapshot mat mitao
            _saved.add(chat_id)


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
