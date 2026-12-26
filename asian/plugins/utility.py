"""Basic utility: /id /info /ginfo /admins"""

import html

from pyrogram import enums, filters, types

from asian import app, db, lang
from asian.helpers import utils


@app.on_message(filters.command(["id"]) & ~app.bl_users)
@lang.language()
async def _id(_, m: types.Message):
    lines = [f"Chat: <code>{m.chat.id}</code>", f"You: <code>{m.from_user.id}</code>"]
    reply = m.reply_to_message
    if reply and reply.from_user:
        lines.append(f"Replied user: <code>{reply.from_user.id}</code>")
    await m.reply_text("◉ <b>ID</b>\n<blockquote>" + "\n".join(lines) + "</blockquote>")


@app.on_message(filters.command(["info"]) & ~app.bl_users)
@lang.language()
async def _info(_, m: types.Message):
    user = await utils.extract_user(m) if (m.reply_to_message or len(m.command) > 1) else m.from_user
    if not user:
        return await m.reply_text(m.lang["user_not_found"])
    role = None
    if m.chat.type != enums.ChatType.PRIVATE:
        try:
            role = (await app.get_chat_member(m.chat.id, user.id)).status.name.lower()
        except Exception:
            role = "not in chat"
    text = (
        f"✦ <b>User info</b>\n<blockquote>Name: {user.mention}\nID: <code>{user.id}</code>\n"
        f"Username: {'@' + user.username if user.username else 'none'}\n"
        f"Premium: {'yes' if user.is_premium else 'no'}"
    )
    if role:
        text += f"\nRole: {role}"
    await m.reply_text(text + "</blockquote>")


@app.on_message(filters.command(["ginfo", "chatinfo"]) & filters.group & ~app.bl_users)
@lang.language()
async def _ginfo(_, m: types.Message):
    chat = await app.get_chat(m.chat.id)
    await m.reply_text(
        f"❖ <b>Group info</b>\n<blockquote>{html.escape(chat.title or '')}\n"
        f"ID: <code>{chat.id}</code>\nUsername: {'@' + chat.username if chat.username else 'private'}\n"
        f"Members: <b>{chat.members_count or '?'}</b>\nAdmins: <b>{len(await db.get_admins(chat.id))}</b></blockquote>"
    )


@app.on_message(filters.command(["admins"]) & filters.group & ~app.bl_users)
@lang.language()
async def _admins(_, m: types.Message):
    lines = []
    async for member in app.get_chat_members(m.chat.id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
        user = member.user
        if user.is_bot or getattr(member.privileges, "is_anonymous", False):
            continue
        crown = "♛" if member.status == enums.ChatMemberStatus.OWNER else "•"
        lines.append(f"{crown} {html.escape(user.first_name or 'User')}")
    await m.reply_text("♛ <b>Admins</b>\n<blockquote expandable>" + "\n".join(lines[:60]) + "</blockquote>")
