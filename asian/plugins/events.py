"""Member updates: bot ka join/leave/status (logs) aur users ka join/leave (manager)."""

import html

from pyrogram import enums, types

from asian import app, db, vc
from asian.core import logbook
from asian.plugins.gm_greet import member_changed

S = enums.ChatMemberStatus


def _inside(member) -> bool:
    if not member or member.status in (S.LEFT, S.BANNED):
        return False
    if member.status == S.RESTRICTED:
        return bool(getattr(member, "is_member", True))
    return True


@app.on_chat_member_updated(group=8)
async def _member_update(_, update: types.ChatMemberUpdated):
    old, new = update.old_chat_member, update.new_chat_member
    member = new or old
    if not member or not member.user:
        return
    chat, user = update.chat, member.user
    was, now = _inside(old), _inside(new)
    old_status = old.status if old else None
    new_status = new.status if new else None

    admin_roles = (S.ADMINISTRATOR, S.OWNER)
    if old_status in admin_roles or new_status in admin_roles:
        db.admin_list.pop(chat.id, None)  # admin cache turant taaza

    if user.id != app.id:
        if was != now and chat.type != enums.ChatType.CHANNEL and not user.is_bot:
            await member_changed(chat, user, joined=now)
        return

    by = update.from_user.mention if update.from_user else "Unknown"
    kind = "Channel" if chat.type == enums.ChatType.CHANNEL else "Group"
    info = (
        f"<blockquote>{html.escape(chat.title or '')}\n<code>{chat.id}</code>\n"
        f"{'@' + chat.username if chat.username else 'private'}\nBy {by}</blockquote>"
    )
    if was != now:
        await logbook.log("group", f"<b>{'✚' if now else '‒'} {kind} {'joined' if now else 'left'}</b>\n{info}")
        if chat.type != enums.ChatType.CHANNEL:
            if now:
                await db.add_chat(chat.id)
            else:
                await db.rm_chat(chat.id)
        if not now and await db.get_call(chat.id):
            await vc.stop(chat.id)
    elif old_status != new_status:
        names = lambda s: s.name.lower() if s else "none"
        await logbook.log(
            "status", f"<b>◉ {kind} status: {names(old_status)} → {names(new_status)}</b>\n{info}"
        )
