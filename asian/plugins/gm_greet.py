"""Welcome / goodbye, rules, join request, anti-ban, fun."""

import asyncio
import html
import random
import time
from datetime import date

from pyrogram import enums, filters, types

from asian import app, db, logger
from asian.helpers import buttons
from asian.helpers._group import (
    args, cmd, command_html, has_right, log, need, pack, send, target,
)

DEFAULT = {
    "welcome": "✦ <b>Welcome {mention}</b>\n<blockquote><i>Glad to have you in {chatname}. Enjoy the music ♪</i></blockquote>",
    "goodbye": "❖ <b>{mention} left</b>\n<blockquote><i>Goodbye from {chatname}.</i></blockquote>",
}
# pehle se saved keys wahi rahen
ON = {"welcome": "welcome", "goodbye": "leave_info"}
TEXT = {"welcome": "welcome_text", "goodbye": "leave_text"}
_last: dict = {}
_pending: set = set()


def _delete_later(chat_id: int, msg_id: int, seconds: int) -> None:
    async def run():
        await asyncio.sleep(seconds)
        try:
            await app.delete_messages(chat_id, msg_id)
        except Exception:
            pass
    task = asyncio.create_task(run())
    _pending.add(task)
    task.add_done_callback(_pending.discard)


def _fill(template, user, chat, count):
    first, last = html.escape(user.first_name or ""), html.escape(user.last_name or "")
    full = f"{first} {last}".strip()
    values = {
        "{mention}": user.mention, "{first}": first, "{name}": first, "{last}": last, "{fullname}": full,
        "{username}": f"@{user.username}" if user.username else full, "{id}": str(user.id),
        "{chatname}": html.escape(chat.title or ""), "{chat}": html.escape(chat.title or ""),
        "{count}": str(count or "?"), "{chatid}": str(chat.id), "{botuser}": f"@{app.username}",
    }
    for key, value in values.items():
        template = template.replace(key, value)
    return template


async def _greet(chat, user, kind):
    saved = await db.get_setting(chat.id, TEXT[kind])
    data = saved if isinstance(saved, dict) else {"text": saved or DEFAULT[kind]}
    try:
        count = await app.get_chat_members_count(chat.id)
    except Exception:
        count = None
    return await send(chat.id, data, lambda text: _fill(text, user, chat, count))


async def member_changed(chat, user, joined: bool) -> None:
    """events.py se call hota hai."""
    await log(chat, f"{user.mention} {'joined' if joined else 'left'}")
    kind = "welcome" if joined else "goodbye"
    try:
        if await db.get_setting(chat.id, ON[kind], False):
            sent = await _greet(chat, user, kind)
            if seconds := await db.get_setting(chat.id, "welcome_ttl", 0):
                _delete_later(chat.id, sent.id, seconds)
            if await db.get_setting(chat.id, f"clean{kind}", True):
                if old := _last.get((chat.id, kind)):
                    await app.delete_messages(chat.id, old)
                _last[(chat.id, kind)] = sent.id
        if joined and await db.get_setting(chat.id, "join_info", False):
            await app.send_message(chat.id, f"◉ <b>Join info</b>\n<blockquote>{user.mention}\n<code>{user.id}</code></blockquote>")
    except Exception as ex:
        logger.warning("Could not send a member message: %s", type(ex).__name__)


@app.on_message(cmd("welcome", "goodbye", "cleanwelcome", "cleangoodbye"))
async def _toggle(_, m):
    if not await need(m, "can_change_info"):
        return
    name, value = m.command[0].lower(), args(m).lower()
    kind = name.removeprefix("clean")
    key = name if name.startswith("clean") else ON[kind]
    if value in ("on", "off"):
        await db.set_setting(m.chat.id, key, value == "on")
        return await m.reply_text("Done ✅")
    on = await db.get_setting(m.chat.id, key, name.startswith("clean"))
    await m.reply_text(f"{name}: <b>{'on' if on else 'off'}</b>")
    if not name.startswith("clean"):
        await _greet(m.chat, m.from_user, kind)


@app.on_message(cmd("welcomedelete"))
async def _welcome_ttl(_, m):
    if not await need(m, "can_change_info"):
        return
    value = args(m).lower()
    if value == "off":
        await db.set_setting(m.chat.id, "welcome_ttl", 0)
        return await m.reply_text("Done ✅")
    if value.isdecimal() and 10 <= int(value) <= 3600:
        await db.set_setting(m.chat.id, "welcome_ttl", int(value))
        return await m.reply_text(f"Welcome/goodbye message {value}s baad delete honge ✅")
    now = await db.get_setting(m.chat.id, "welcome_ttl", 0)
    await m.reply_text(f"Abhi: <b>{f'{now}s' if now else 'off'}</b>\n<code>/welcomedelete 60</code> (10-3600) ya <code>off</code>")


@app.on_message(cmd("setwelcome", "setgoodbye", "setleave", "resetwelcome", "resetgoodbye", "setrules"))
async def _save(_, m):
    if not await need(m, "can_change_info"):
        return
    name = m.command[0].lower()
    kind = "welcome" if "welcome" in name else "goodbye"
    if name.startswith("reset"):
        await db.set_setting(m.chat.id, TEXT[kind], None)
        return await m.reply_text("Done ✅")
    data = pack(m, command_html(m))
    if not data or len(data.get("text", "")) > 3000:
        return await m.reply_text("Text likho ya message par reply karo (max 3000).")
    if name == "setrules":
        await db.set_setting(m.chat.id, "rules", data)
    else:
        await db.set_setting(m.chat.id, TEXT[kind], data)
        await db.set_setting(m.chat.id, ON[kind], True)
    await m.reply_text("Done ✅")


@app.on_message(cmd("rules"))
async def _rules(_, m):
    data = await db.get_setting(m.chat.id, "rules")
    if not data:
        return await m.reply_text("Rules set nahi hain.")
    await send(m.chat.id, data, reply_to=m.id)


@app.on_message(cmd("botperms"))
async def _perms(_, m):
    rights = (await app.get_chat_member(m.chat.id, app.id)).privileges
    names = ("can_delete_messages", "can_restrict_members", "can_invite_users",
             "can_pin_messages", "can_promote_members", "can_change_info")
    await m.reply_text("<b>Meri permissions</b>\n" + "\n".join(
        f"{'✅' if getattr(rights, n, False) else '❌'} {n[4:].replace('_', ' ')}" for n in names))


# ---------- join request ----------

@app.on_message(cmd("request"))
async def _request(_, m):
    if not await need(m, "can_invite_users"):
        return
    value = args(m).lower()
    if value in ("on", "enable", "off", "disable"):
        await db.set_setting(m.chat.id, "joinreq", value in ("on", "enable"))
    await m.reply_text(f"Join request notice: <b>{'on' if await db.get_setting(m.chat.id, 'joinreq') else 'off'}</b>")


@app.on_chat_join_request()
async def _joinreq(_, req):
    if not await db.get_setting(req.chat.id, "joinreq"):
        return
    await app.send_message(req.chat.id, f"✦ {req.from_user.mention} join karna chahte hain.",
                           reply_markup=types.InlineKeyboardMarkup([[
                               buttons.btn("✔ Accept", "SUCCESS", callback_data=f"jr a {req.from_user.id}"),
                               buttons.btn("✕ Decline", callback_data=f"jr d {req.from_user.id}"),
                           ]]))


@app.on_callback_query(filters.regex("^jr ") & ~app.bl_users)
async def _joinreq_cb(_, query):
    chat = query.message.chat
    if not await has_right(chat.id, query.from_user.id, "can_invite_users"):
        return await query.answer("Permission nahi hai.", show_alert=True)
    _c, action, user_id = query.data.split()
    act = app.approve_chat_join_request if action == "a" else app.decline_chat_join_request
    try:
        await act(chat.id, int(user_id))
    except Exception:
        return await query.answer("Request ab nahi hai.", show_alert=True)
    text = f"<code>{user_id}</code> {'approved' if action == 'a' else 'declined'} by {query.from_user.mention}."
    await query.edit_message_text(text)
    await log(chat, text)


# ---------- anti-ban ----------

_bans: dict = {}


@app.on_chat_member_updated(group=11)
async def _antiban(_, update):
    new, admin = update.new_chat_member, update.from_user
    if not new or new.status != enums.ChatMemberStatus.BANNED or not admin or admin.is_bot:
        return
    chat, now = update.chat, time.monotonic()
    times = _bans.setdefault((chat.id, admin.id), [])
    times[:] = [t for t in times if now - t < 60] + [now]
    if len(times) < 10:
        return
    try:
        await app.promote_chat_member(chat.id, admin.id,
                                      privileges=types.ChatAdministratorRights(can_manage_chat=False))
        result, done = "demote kar diya", True
        db.admin_list.pop(chat.id, None)
    except Exception:
        result, done = "demote NAHI ho paya, turant action lo", False
    if done:
        times.clear()
    tags = [x.user.mention async for x in app.get_chat_members(
        chat.id, filter=enums.ChatMembersFilter.ADMINISTRATORS) if not x.user.is_bot and x.user.id != admin.id]
    await app.send_message(chat.id, f"⚠️ <b>Anti-ban</b>: {admin.mention} bulk ban kar raha hai, {result}.\n{' '.join(tags)}")


@app.on_message(cmd("antiban"))
async def _antiban_status(_, m):
    ok = await has_right(m.chat.id, app.id, "can_restrict_members")
    await m.reply_text(f"Anti-ban: <b>{'active' if ok else 'mujhe admin banao'}</b> (10 ban / 60s)")


# ---------- fun ----------

ACTIONS = {
    "hug": "hugged", "kiss": "kissed", "cuddle": "cuddled", "pat": "patted", "handhold": "held hands with",
    "highfive": "high-fived", "poke": "poked", "slap": "slapped", "kill": "defeated", "bite": "bit",
    "bonk": "bonked",
}
ASK = ("hug", "kiss", "cuddle")
MOODS = ("smile", "blush", "cry", "happy", "wink", "dance", "wave", "smug", "cringe")


@app.on_message(cmd(*ACTIONS))
async def _action(_, m):
    user, _rest = await target(m)
    name = m.command[0].lower()
    if not user or not m.from_user:
        return await m.reply_text("Kisi par reply karo ya @username do.")
    if name in ASK and user.id != m.from_user.id:
        return await m.reply_text(
            f"{user.mention}, {m.from_user.mention} {name} karna chahta hai.",
            reply_markup=types.InlineKeyboardMarkup([[buttons.btn(
                "✔ Accept", "SUCCESS", callback_data=f"fun {name} {m.from_user.id} {user.id}")]]))
    await m.reply_text(f"{m.from_user.mention} {ACTIONS[name]} {user.mention} ✨")


@app.on_callback_query(filters.regex("^fun ") & ~app.bl_users)
async def _action_cb(_, query):
    _c, name, sender, receiver = query.data.split()
    if query.from_user.id != int(receiver):
        return await query.answer("Ye button aapke liye nahi.", show_alert=True)
    await query.edit_message_text(
        f'<a href="tg://user?id={sender}">Friend</a> {ACTIONS[name]} {query.from_user.mention} ♡')


@app.on_message(cmd(*MOODS))
async def _react(_, m):
    if m.from_user:
        await m.reply_text(f"{m.from_user.mention} is feeling: <b>{m.command[0].lower()}</b> ✨")


@app.on_message(cmd("waifu", "couple"))
async def _pick(_, m):
    """Din bhar same result."""
    seen = sorted(await db.get_setting(m.chat.id, "seen") or [])
    name = m.command[0].lower()
    if not m.from_user or len(seen) < 2:
        return await m.reply_text("Abhi kaafi members ne chat nahi ki.")
    key = f"{m.chat.id}:{date.today()}:{name}:{m.from_user.id if name == 'waifu' else ''}"
    pool = [u for u in seen if name == "couple" or u != m.from_user.id]
    picked = random.Random(key).sample(pool, 2 if name == "couple" else 1)
    links = [f'<a href="tg://user?id={u.id}">{html.escape(u.first_name or "User")}</a>'
             for u in [await app.get_users(i) for i in picked]]
    text = f"♡ Aaj ka couple: {' + '.join(links)}" if name == "couple" else f"♡ Aapka waifu: {links[0]}"
    await m.reply_text(text)


