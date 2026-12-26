"""Block (bot use band) aur global ban (saare groups se ban)."""

import asyncio

from pyrogram import errors, filters, types

from asian import app, db, lang
from asian.helpers import utils


async def _everywhere(method, user_id: int) -> int:
    done = 0
    for chat_id in list(await db.get_chats()):
        for _ in range(2):
            try:
                await method(chat_id, user_id)
                done += 1
                break
            except errors.FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
            except Exception:
                break
        await asyncio.sleep(0.1)
    return done


async def _target(m: types.Message) -> types.User | None:
    user = await utils.extract_user(m)
    if not user:
        await m.reply_text(m.lang["user_not_found"])
    elif user.id in app.sudoers or user.id == app.id:
        await m.reply_text(m.lang["cannot_ban"])
    else:
        return user


@app.on_message(filters.command(["block", "unblock"]) & app.sudoers)
@lang.language()
async def _block(_, m: types.Message):
    if not (user := await _target(m)):
        return
    if m.command[0] == "block":
        app.bl_users.add(user.id)
        await db.add_blacklist(user.id)
    else:
        if user.id in await db.get_list("gbans"):
            return await m.reply_text(m.lang["use_ungban"])
        app.bl_users.discard(user.id)
        await db.del_blacklist(user.id)
    await m.reply_text(m.lang["done"])


@app.on_message(filters.command(["gban", "globalban", "ungban", "globalunban"]) & app.sudoers)
@lang.language()
async def _gban(_, m: types.Message):
    if not (user := await _target(m)):
        return
    sent = await m.reply_text(m.lang["processing"])
    if m.command[0] in ("gban", "globalban"):
        app.bl_users.add(user.id)
        await db.add_to_list("gbans", user.id)
        count = await _everywhere(app.ban_chat_member, user.id)
    else:
        await db.del_from_list("gbans", user.id)
        if user.id not in await db.get_blacklisted():
            app.bl_users.discard(user.id)
        count = await _everywhere(app.unban_chat_member, user.id)
    await sent.edit_text(m.lang["gban_done"].format(user.mention, count))


@app.on_message(filters.command(["blockedusers", "blocked", "blusers", "gbanlist", "gbanned", "gbannedusers"]) & app.sudoers)
@lang.language()
async def _lists(_, m: types.Message):
    gban = m.command[0].startswith("gban")
    users = await (db.get_list("gbans") if gban else db.get_blacklisted())
    text = "\n".join(f"<code>{u}</code>" for u in users)[:4000]
    await m.reply_text(text or m.lang["list_empty"])
