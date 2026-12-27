# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import time
import asyncio

from pyrogram import enums, errors, filters, types

from asian import vc, app, config, db, lang, queue, tasks, userbot, yt
from asian.core import effects
from asian.helpers import buttons


@app.on_message(filters.video_chat_started, group=19)
@app.on_message(filters.video_chat_ended, group=20)
async def _watcher_vc(_, m: types.Message):
    await vc.stop(m.chat.id)


async def auto_leave():
    while True:
        await asyncio.sleep(config.ASSISTANT_LEAVE_TIME)
        for ub in userbot.clients:
            try:
                chats = [dialog.chat.id async for dialog in ub.get_dialogs()
                            if dialog.chat.type in [
                                enums.ChatType.GROUP, enums.ChatType.SUPERGROUP,
                            ]][-20:]
                for chat in chats:
                    if chat in [app.logger, *config.KEEP_CHATS]:
                        continue
                    if chat in db.active_calls:
                        continue
                    await ub.leave_chat(chat)
                    await asyncio.sleep(12)
            except asyncio.CancelledError:
                raise
            except Exception:
                continue


async def track_time():
    try:
        while True:
            await asyncio.sleep(1)
            for chat_id in list(db.active_calls):
                if not await db.playing(chat_id):
                    continue

                media = queue.get_current(chat_id)
                if not media:
                    continue
                media.time += await effects.speed_of(chat_id, media)  # speed ke saath position
    except asyncio.CancelledError:
        raise


async def update_timer(length=10, sleep=12):
    while True:
        await asyncio.sleep(sleep)
        for chat_id in list(db.active_calls):
            if not await db.playing(chat_id):
                continue
            try:
                media = queue.get_current(chat_id)
                if not media:
                    continue
                duration, message_id = media.duration_sec, media.message_id
                if not duration or not message_id or not media.time:
                    continue
                played = int(media.time)
                remaining = max(duration - played, 0)
                pos = min(int((played / duration) * length), length - 1)
                timer = "━" * pos + "●" + "─" * (length - pos - 1)

                if remaining <= 30:
                    nxt = queue.get_next(chat_id, check=True)
                    if nxt and not nxt.file_path:
                        nxt.file_path = await yt.fetch(nxt)

                if remaining < 10:
                    remove = True
                else:
                    if config.THUMB_GEN:
                        timer = f"{time.strftime('%M:%S', time.gmtime(played))} {timer} {time.strftime('%M:%S', time.gmtime(remaining))}"
                    else:
                        timer = None
                    remove = False

                if not timer and not remove:
                    continue

                await app.edit_message_reply_markup(
                    chat_id=db.out(chat_id),
                    message_id=message_id,
                    reply_markup=buttons.controls(
                        chat_id=chat_id, timer=timer, remove=remove
                    ),
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                pass


async def vc_watcher(sleep=15):
    while True:
        await asyncio.sleep(sleep)
        if not await db.get_setting(0, "autoend", config.AUTO_END):
            continue
        for chat_id in list(db.active_calls):
            client = await db.get_assistant(chat_id)
            media = queue.get_current(chat_id)
            if not media:
                continue
            try:
                participants = await client.get_participants(chat_id)
            except Exception:
                continue
            if len(participants) < 2 and media.time > 30:
                _lang = await lang.get_lang(chat_id)
                try:
                    sent = await app.edit_message_reply_markup(
                        chat_id=db.out(chat_id),
                        message_id=media.message_id,
                        reply_markup=buttons.controls(
                            chat_id=chat_id, status=_lang["stopped"], remove=True
                        ),
                    )
                    await vc.stop(chat_id)
                    await sent.reply_text(_lang["auto_left"])
                except Exception:
                    # ek chat ki error se watcher band na ho
                    await vc.stop(chat_id)


tasks.append(asyncio.create_task(vc_watcher()))
if config.AUTO_LEAVE:
    tasks.append(asyncio.create_task(auto_leave()))
tasks.append(asyncio.create_task(track_time()))
tasks.append(asyncio.create_task(update_timer()))
