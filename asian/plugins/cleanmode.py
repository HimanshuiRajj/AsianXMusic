"""Clean mode: bot ke messages kuch der baad delete."""

import asyncio
import time

from pyrogram import raw

from asian import app, config, db, tasks

pending: dict[tuple[int, int], float] = {}


@app.on_raw_update(group=15)
async def _collect(_, update, users, chats):
    if not isinstance(update, raw.types.UpdateReadChannelOutbox):
        return
    chat_id = int(f"-100{update.channel_id}")
    if await db.get_setting(chat_id, "cleanmode", False):
        pending[(chat_id, update.max_id)] = time.time() + config.CLEANMODE_MINS * 60


async def _sweep():
    while True:
        await asyncio.sleep(30)
        now = time.time()
        for key, due in list(pending.items()):
            if due > now:
                continue
            pending.pop(key, None)
            try:
                await app.delete_messages(*key)
            except Exception:
                pass
            await asyncio.sleep(0.3)


tasks.append(asyncio.create_task(_sweep()))
