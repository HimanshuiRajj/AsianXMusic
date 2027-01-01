"""Moderation, admin, pin, purge, log channel."""

import html
from datetime import datetime, timezone

from pyrogram import enums, filters, types

from asian import app, db
from asian.helpers import buttons
from asian.helpers._group import (
    ADMIN, PREFIX, args, cmd, delete, duration, is_owner, log, member, need, target,
)

WARN_LIMIT = 3
BASE = ("ban", "mute", "warn", "tban", "tmute", "kick")
ACTIONS = [p + a for a in BASE for p in ("", "d", "s")] + ["unban", "unmute", "unwarn"]


def has_target(_, __, m):
    """/mute bina target ke music mute hai; target ho to member mute."""
    reply = m.reply_to_message
    if reply and reply.from_user and not reply.from_user.is_bot:
        return True
    text = args(m)
    return bool(text and (text[0] == "@" or text.split()[0].isdecimal()))


MEMBER_TARGET = filters.create(has_target)
mod_filter = cmd(*[a for a in ACTIONS if a not in ("mute", "unmute")]) | (cmd("mute", "unmute") & MEMBER_TARGET)


async def punish(chat, user, action: str, until=None) -> str:
    """ban / kick / mute / warn. Message ke liye line lautata hai."""
    extra = {"until_date": until} if until else {}
    if action == "ban":
        await app.ban_chat_member(chat.id, user.id, **extra)
        return "banned"
    if action == "kick":
        await app.ban_chat_member(chat.id, user.id)
        await app.unban_chat_member(chat.id, user.id)
        return "kicked"
    await app.restrict_chat_member(chat.id, user.id, types.ChatPermissions(), **extra)
    return "muted"


async def add_warn(chat, user, reason: str) -> str:
    key = f"warns_{user.id}"
    warns = (await db.get_setting(chat.id, key) or []) + [reason or "No reason"]
    if len(warns) < WARN_LIMIT:
        await db.set_setting(chat.id, key, warns)
        return f"warned ({len(warns)}/{WARN_LIMIT})"
    await punish(chat, user, "mute")
    await db.set_setting(chat.id, key, [])
    return f"muted ({WARN_LIMIT} warns)"


@app.on_message(mod_filter)
async def _moderate(_, m: types.Message):
    name = m.command[0].lower()
    silent = delete_reply = False
    action = name
    if name[0] in "ds" and name[1:] in BASE:
        action, delete_reply, silent = name[1:], True, name[0] == "s"
    if not await need(m, "can_restrict_members"):
        return
    user, rest = await target(m)
    if not user:
        return await m.reply_text("Reply to a user, or give a @username / ID.")
    chat = m.chat
    found = await member(chat.id, user.id)
    if not action.startswith("un") and (user.id == app.id or user.id in app.sudoers or (found and found.status in ADMIN)):
        return await m.reply_text("This action cannot be used on an admin.")

    until = None
    if action in ("tban", "tmute"):
        first, _, rest = rest.partition(" ")
        span = duration(first)
        if not span:
            return await m.reply_text("Give a time: <code>30m, 6h, 3d, 2w, 1h30m</code>")
        until, action = datetime.now(timezone.utc) + span, action[1:]

    try:
        if action == "unban":
            await app.unban_chat_member(chat.id, user.id)
            done = "unbanned"
        elif action == "unmute":
            await app.restrict_chat_member(chat.id, user.id, types.ChatPermissions(
                can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True,
                can_send_polls=True, can_add_web_page_previews=True, can_invite_users=True))
            done = "unmuted"
        elif action == "unwarn":
            warns = await db.get_setting(chat.id, f"warns_{user.id}") or []
            await db.set_setting(chat.id, f"warns_{user.id}", warns[:-1])
            done = f"has one warning removed ({max(len(warns) - 1, 0)}/{WARN_LIMIT})"
        elif action == "warn":
            done = await add_warn(chat, user, rest[:200])
        else:
            done = await punish(chat, user, action, until)
    except Exception as ex:
        return await m.reply_text(f"Failed: <code>{type(ex).__name__}</code>")

    text = f"{user.mention} {done} by {m.from_user.mention}."
    if rest:
        text += f"\nReason: {html.escape(rest[:200])}"
    await log(chat, text)
    if delete_reply and m.reply_to_message:
        await delete(m.reply_to_message)
    if silent:
        return await delete(m)
    await app.send_message(chat.id, text)


@app.on_message(cmd("warns"))
async def _warns(_, m):
    user, _rest = await target(m)
    user = user or m.from_user
    warns = await db.get_setting(m.chat.id, f"warns_{user.id}") or []
    lines = "\n".join(f"{i}. {html.escape(w)}" for i, w in enumerate(warns, 1))
    await m.reply_text(f"{user.mention}: {len(warns)}/{WARN_LIMIT} warns\n{lines}")


# ---------- promote / demote / title ----------

RIGHTS = {
    "can_change_info": "Change info", "can_delete_messages": "Delete messages",
    "can_restrict_members": "Ban users", "can_invite_users": "Invite users",
    "can_pin_messages": "Pin messages", "can_manage_video_chats": "Video chats",
    "can_promote_members": "Add admins", "can_manage_topics": "Topics",
}
_panels: dict = {}  # (chat, panel message) -> {by, user, title, on, mine}


def _panel(state):
    items = [
        buttons.btn(f"{'✔' if key in state['on'] else '○' if key in state['mine'] else '🔒'} {title}",
                    callback_data=f"pm {key}")
        for key, title in RIGHTS.items()
    ]
    rows = [items[i:i + 2] for i in range(0, len(items), 2)]
    rows.append([buttons.btn("✨ Confirm", "SUCCESS", callback_data="pm ok"),
                 buttons.btn("✕ Cancel", callback_data="pm no")])
    return types.InlineKeyboardMarkup(rows)


@app.on_message(cmd("promote"))
async def _promote(_, m):
    if not await need(m, "can_promote_members"):
        return
    user, title = await target(m)
    if not user:
        return await m.reply_text("Reply to a user, or give a @username / ID.")
    bot = (await member(m.chat.id, app.id)).privileges
    by = await member(m.chat.id, m.from_user.id)
    mine = {k for k in RIGHTS if getattr(bot, k, False)
            and (by.status == enums.ChatMemberStatus.OWNER or getattr(by.privileges, k, False))}
    state = {"by": m.from_user.id, "user": user, "title": title[:16], "on": set(), "mine": mine}
    sent = await m.reply_text(f"{user.mention} : which powers should they get?", reply_markup=_panel(state))
    _panels[(m.chat.id, sent.id)] = state


@app.on_callback_query(filters.regex("^pm ") & ~app.bl_users)
async def _promote_cb(_, query):
    chat = query.message.chat
    state = _panels.get((chat.id, query.message.id))
    if not state:
        return await query.answer("This panel has expired.", show_alert=True)
    if query.from_user.id != state["by"]:
        return await query.answer("This button is not for you.", show_alert=True)
    key = query.data.split()[1]
    if key in RIGHTS:
        if key not in state["mine"]:
            return await query.answer("Neither of us has this power.", show_alert=True)
        state["on"] ^= {key}
        await query.answer()
        return await query.edit_message_reply_markup(reply_markup=_panel(state))
    _panels.pop((chat.id, query.message.id), None)
    if key == "no":
        return await query.message.delete()
    user = state["user"]
    try:
        await app.promote_chat_member(chat.id, user.id, privileges=types.ChatAdministratorRights(
            can_manage_chat=True, **{k: k in state["on"] for k in RIGHTS}))
        if state["title"]:
            await app.set_administrator_title(chat.id, user.id, state["title"])
    except Exception as ex:
        return await query.edit_message_text(f"Failed: <code>{type(ex).__name__}</code>")
    db.admin_list.pop(chat.id, None)
    text = f"✨ {user.mention} promoted by {query.from_user.mention}."
    await query.edit_message_text(text)
    await log(chat, text)


@app.on_message(cmd("demote"))
async def _demote(_, m):
    if not await need(m, "can_promote_members"):
        return
    user, _rest = await target(m)
    if not user:
        return await m.reply_text("Reply to a user, or give a @username / ID.")
    await m.reply_text(f"{user.mention} : demote this user?", reply_markup=types.InlineKeyboardMarkup([[
        buttons.btn("✔ Demote", "SUCCESS", callback_data=f"dm {user.id} {m.from_user.id}"),
        buttons.btn("✕ Cancel", callback_data=f"dm 0 {m.from_user.id}"),
    ]]))


@app.on_callback_query(filters.regex("^dm ") & ~app.bl_users)
async def _demote_cb(_, query):
    _c, user_id, by = query.data.split()
    if query.from_user.id != int(by):
        return await query.answer("This button is not for you.", show_alert=True)
    chat = query.message.chat
    if user_id == "0":
        return await query.message.delete()
    if not await has_right(chat.id, query.from_user.id, "can_promote_members"):
        return await query.answer("You need the promote members permission.", show_alert=True)
    try:
        await app.promote_chat_member(chat.id, int(user_id),
                                      privileges=types.ChatAdministratorRights(can_manage_chat=False))
    except Exception as ex:
        return await query.edit_message_text(f"Failed: <code>{type(ex).__name__}</code>")
    db.admin_list.pop(chat.id, None)
    text = f"<code>{user_id}</code> demoted by {query.from_user.mention}."
    await query.edit_message_text(text)
    await log(chat, text)


@app.on_message(cmd("settitle"))
async def _title(_, m):
    if not await need(m, "can_promote_members"):
        return
    user, title = await target(m)
    if not user or not title or len(title) > 16:
        return await m.reply_text("Use: reply + <code>/settitle title</code> (max 16)")
    found = await member(m.chat.id, user.id)
    try:
        if found and found.status in ADMIN:
            await app.set_administrator_title(m.chat.id, user.id, title)
        else:
            await app.set_chat_member_tag(m.chat.id, user.id, title)
    except Exception as ex:
        return await m.reply_text(f"Failed: <code>{type(ex).__name__}</code>")
    await m.reply_text("Done ✅")


# ---------- pin / purge / bots ----------

@app.on_message(cmd("pin", "unpin", "unpinall"))
async def _pin(_, m):
    if not await need(m, "can_pin_messages"):
        return
    name, reply = m.command[0].lower(), m.reply_to_message
    if name == "pin":
        if not reply:
            return await m.reply_text("Reply to a message.")
        await reply.pin(disable_notification=True)
    elif name == "unpinall":
        await app.unpin_all_chat_messages(m.chat.id)
    else:
        if not reply:
            return await m.reply_text("Reply to a message.")
        await app.unpin_chat_message(m.chat.id, reply.id)
    await log(m.chat, f"{name} by {m.from_user.mention}")
    await m.reply_text("Done ✅")


@app.on_message(cmd("purge", "spurge", "del"))
async def _purge(_, m):
    if not await need(m, "can_delete_messages"):
        return
    reply, name = m.reply_to_message, m.command[0].lower()
    if not reply:
        return await m.reply_text("Reply to a message.")
    if name == "del":
        return await delete(reply, m)
    ids = list(range(reply.id, m.id + 1))[-1000:]
    for i in range(0, len(ids), 100):
        try:
            await app.delete_messages(m.chat.id, ids[i:i + 100])
        except Exception:
            pass
    if name == "purge":
        await app.send_message(m.chat.id, "Purge complete ✅")


@app.on_message(cmd("bots"))
async def _bots(_, m):
    if m.from_user and m.from_user.id not in await db.get_admins(m.chat.id):
        return
    found = [f"• @{x.user.username}" async for x in app.get_chat_members(
        m.chat.id, filter=enums.ChatMembersFilter.BOTS)]
    await m.reply_text("<b>Bots</b>\n" + "\n".join(found))


# ---------- log channel ----------

@app.on_message(filters.command("setlog", prefixes=PREFIX) & filters.channel)
async def _setlog_channel(_, m):
    await m.reply_text(f"Now send this in your group:\n<code>/setlog {m.chat.id}</code>")


@app.on_message(cmd("setlog", "unsetlog", "logchannel"))
async def _setlog(_, m):
    if not m.from_user or not await is_owner(m.chat.id, m.from_user.id):
        return await m.reply_text("Group owner only.")
    name = m.command[0].lower()
    if name == "logchannel":
        return await m.reply_text(f"Log channel: <code>{await db.get_setting(m.chat.id, 'log_channel') or 'none'}</code>")
    channel = None
    if name == "setlog":
        try:
            channel = int(args(m))
            # channel bhi isi owner ka hona chahiye
            if (await member(channel, m.from_user.id)).status not in ADMIN:
                raise ValueError
        except Exception:
            return await m.reply_text("Make me an admin in the channel, send /setlog there, then send the command it gives you here.")
    await db.set_setting(m.chat.id, "log_channel", channel)
    await m.reply_text("Done ✅")
