import html

from pyrogram import enums, filters, types

from asian import app, db, lang
from asian.helpers import admin_check


@app.on_message(filters.command(["channelplay"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _channelplay(_, m: types.Message):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["usage"].format("/channelplay linked|disable|channel_id"))

    arg = m.command[1].lower()
    if arg == "disable":
        await db.set_setting(m.chat.id, "channel", None)
        return await m.reply_text(m.lang["done"])

    try:
        if arg == "linked":
            linked = (await app.get_chat(m.chat.id)).linked_chat
            if not linked:
                return await m.reply_text(m.lang["channel_no_linked"])
            chat = linked
        else:
            chat = await app.get_chat(int(arg) if arg.lstrip("-").isdigit() else arg)
        if chat.type != enums.ChatType.CHANNEL:
            return await m.reply_text(m.lang["channel_invalid"])
        member = await app.get_chat_member(chat.id, m.from_user.id)
    except Exception:
        return await m.reply_text(m.lang["channel_invalid"])

    # sirf channel ka owner hi link kar sakta hai
    if member.status != enums.ChatMemberStatus.OWNER:
        return await m.reply_text(m.lang["channel_owner_only"])

    await db.set_setting(m.chat.id, "channel", chat.id)
    await m.reply_text(m.lang["channel_set"].format(html.escape(chat.title)))
