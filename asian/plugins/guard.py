"""Maintenance aur private-bot mode: baaki plugins se pehle chalta hai."""

from pyrogram import enums, filters, types

from asian import app, config, db, lang


async def _blocked_reason(chat, user) -> str | None:
    if user and user.id in app.sudoers:
        return None
    if await db.get_setting(0, "maintenance", False):
        return "maintenance"
    if config.PRIVATE_BOT_MODE and chat.type != enums.ChatType.PRIVATE:
        if chat.id != app.logger and chat.id not in await db.get_list("private_chats"):
            return "private_only"
    return None


@app.on_message(filters.regex(r"^/\w+"), group=-2)
async def _guard(_, m: types.Message):
    reason = await _blocked_reason(m.chat, m.from_user)
    if not reason:
        return
    strings = lang.languages.get(await db.get_lang(m.chat.id), lang.languages["en"])
    await m.reply_text(strings[reason])
    if reason == "private_only":
        await m.chat.leave()
    m.stop_propagation()


@app.on_callback_query(group=-2)
async def _guard_cb(_, query: types.CallbackQuery):
    if not query.message:
        return
    reason = await _blocked_reason(query.message.chat, query.from_user)
    if reason:
        strings = lang.languages.get(await db.get_lang(query.message.chat.id), lang.languages["en"])
        await query.answer(strings[reason], show_alert=True)
        query.stop_propagation()


@app.on_message(filters.command(["authorize", "unauthorize", "authorized"]) & app.sudoers)
@lang.language()
async def _authorize(_, m: types.Message):
    if not config.PRIVATE_BOT_MODE:
        return await m.reply_text(m.lang["private_off"])
    if m.command[0] == "authorized":
        chats = await db.get_list("private_chats")
        return await m.reply_text("\n".join(f"<code>{c}</code>" for c in chats)[:4000] or m.lang["list_empty"])
    if len(m.command) != 2 or not m.command[1].lstrip("-").isdigit():
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} chat_id"))
    action = db.add_to_list if m.command[0] == "authorize" else db.del_from_list
    await action("private_chats", int(m.command[1]))
    await m.reply_text(m.lang["done"])
