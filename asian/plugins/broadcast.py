# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)

"""/broadcast [-nochat|-nobot] [-user] [-assistant] [-copy] [-pin|-pinloud] [text]"""

import asyncio
import io

from pyrogram import enums, errors, filters, types

from asian import app, db, lang, userbot

broadcasting = asyncio.Lock()
FLAGS = {"-nochat", "-nobot", "-user", "-assistant", "-copy", "-pin", "-pinloud"}


@app.on_message(filters.command(["broadcast", "gcast"]) & app.sudoers)
@lang.language()
async def _broadcast(_, message: types.Message):
    flags = {w for w in message.command[1:] if w in FLAGS}
    words = (message.text or "").split(maxsplit=1)
    text = " ".join(w for w in (words[1].split(" ") if len(words) > 1 else []) if w not in FLAGS).strip()
    msg = message.reply_to_message
    if not msg and not text:
        return await message.reply_text(message.lang["gcast_usage"])
    if broadcasting.locked():
        return await message.reply_text(message.lang["gcast_active"])

    groups, users = [], []
    if not flags & {"-nochat", "-nobot"}:
        groups = list(await db.get_chats())
    if "-user" in flags:
        users = list(await db.get_users())

    sent = await message.reply_text(message.lang["gcast_start"])
    failed, counts = [], {"groups": 0, "users": 0, "assistant": 0}

    async def send(chat_id: int):
        if not msg:
            return await app.send_message(chat_id, text)
        if "-copy" in flags:
            return await msg.copy(chat_id, reply_markup=msg.reply_markup)
        return await msg.forward(chat_id)

    async def attempt(kind: str, chat_id: int, action):
        for _ in range(2):
            try:
                out = await action()
                counts[kind] += 1
                return out
            except errors.FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
            except Exception as ex:
                failed.append(f"{chat_id} - {type(ex).__name__}")
                return None

    async with broadcasting:
        for kind, chats in (("groups", groups), ("users", users)):
            for chat_id in chats:
                out = await attempt(kind, chat_id, lambda: send(chat_id))
                if out and kind == "groups" and flags & {"-pin", "-pinloud"}:
                    try:
                        await out.pin(disable_notification="-pinloud" not in flags)
                    except Exception:
                        pass
                await asyncio.sleep(0.2)

        if "-assistant" in flags:
            body = text or msg.text or msg.caption
            for client in userbot.clients:
                async for dialog in client.get_dialogs():
                    if not body or dialog.chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
                        continue
                    await attempt("assistant", dialog.chat.id, lambda: client.send_message(dialog.chat.id, body))
                    await asyncio.sleep(3)

    result = message.lang["gcast_end"].format(counts["groups"], counts["users"])
    if counts["assistant"]:
        result += f"\nAssistant: {counts['assistant']}"
    if failed:
        report = io.BytesIO("\n".join(failed).encode())
        report.name = "errors.txt"
        await message.reply_document(report)
    await sent.edit_text(result)
