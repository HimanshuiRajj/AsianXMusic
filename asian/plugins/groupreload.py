# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.

"""/groupreload (owner): bot ke groups dobara jaanch kar list theek karta hai.

Telegram bot ko apne saare groups ki list nahi deta, isliye do jagah se dhoondhte
hain: database aur assistant accounts ke groups. Har ek mein bot ki membership check hoti hai.
"""

import asyncio

from pyrogram import enums, errors, filters, types

from asian import app, db, logger, userbot
from asian.plugins.ownerpanel import _is_owner

GROUPS = (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP)
GONE = (enums.ChatMemberStatus.LEFT, enums.ChatMemberStatus.BANNED)
lock = asyncio.Lock()


async def _inside(chat_id: int):
    """True = bot andar hai, False = pakka bahar, None = pata nahi."""
    for _ in range(2):
        try:
            member = await app.get_chat_member(chat_id, "me")
            if member.status == enums.ChatMemberStatus.RESTRICTED:
                return member.is_member is not False
            return member.status not in GONE
        except errors.FloodWait as ex:
            await asyncio.sleep(ex.value + 1)
        except (errors.UserNotParticipant, errors.ChannelPrivate):
            return False
        except Exception as ex:
            logger.warning("Group check %s failed: %s", chat_id, type(ex).__name__)
            return None
    return None


async def reload_groups() -> dict:
    known = set(await db.get_chats())
    found, failed = set(), 0
    for client in userbot.clients:
        try:
            async for dialog in client.get_dialogs():
                if dialog.chat.type in GROUPS:
                    found.add(dialog.chat.id)
        except Exception as ex:
            failed += 1
            logger.warning("Assistant dialogs failed: %s", type(ex).__name__)

    count = {"total": 0, "added": 0, "removed": 0, "unknown": 0, "assistant_failed": failed}
    for chat_id in known | found:
        state = await _inside(chat_id)
        if state and chat_id not in known:
            await db.add_chat(chat_id)
            count["added"] += 1
        elif state is False and chat_id in known:
            await db.rm_chat(chat_id)
            count["removed"] += 1
        elif state is None and chat_id in known:
            count["unknown"] += 1
        await asyncio.sleep(0.2)  # flood se bachne ke liye
    db.admin_list.clear()  # admin list agli baar taaza aayegi
    count["total"] = len(await db.get_chats())
    return count


@app.on_message(filters.command(["groupreload", "reloadgroups"]) & ~app.bl_users)
async def _groupreload(_, m: types.Message):
    if not m.from_user or not _is_owner(m.from_user):
        return await m.reply_text("Only the owner can use this.")
    if lock.locked():
        return await m.reply_text("A reload is already running.")
    async with lock:
        status = await m.reply_text("🔄 <b>Checking groups...</b>\nThis can take a few minutes.")
        c = await reload_groups()
        note = f"\n⚠️ Assistants that could not be read: {c['assistant_failed']}" if c["assistant_failed"] else ""
        await status.edit_text(
            "✅ <b>Groups reloaded</b>\n<blockquote>"
            f"💬 Total groups: <b>{c['total']}</b>\n➕ Newly added: {c['added']}\n"
            f"➖ Removed (bot left): {c['removed']}\n❔ Could not check: {c['unknown']}</blockquote>"
            f"{note}\nUse /groups to see the list."
        )
