"""Locks, filters, blocklist, antiflood, guardian, night mode, clean command, AFK."""

import asyncio
import html
import re
import time
from datetime import datetime, timedelta, timezone

from pyrogram import enums, filters, types

from asian import app, db, logger
from asian.helpers import buttons
from asian.helpers._group import (
    args, cmd, command_html, delete, duration, has_right, is_admin, is_owner,
    need, pack, send, target,
)
from asian.plugins.gm_mod import add_warn, punish

E = enums.MessageEntityType


def _entities(m):
    return (m.entities or []) + (m.caption_entities or [])


def _has(*kinds):
    return lambda m: any(e.type in kinds for e in _entities(m))


def _text(m):
    return m.text or m.caption or ""


def _forward(kind):
    return lambda m: type(m.forward_origin).__name__ == kind


LOCKS = {
    "all": lambda m: True,
    "album": lambda m: m.media_group_id,
    "anonchannel": lambda m: m.sender_chat and m.sender_chat.id != m.chat.id and not m.automatic_forward,
    "audio": lambda m: m.audio,
    "bot": lambda m: any(u.is_bot for u in m.new_chat_members or []),
    "botlink": lambda m: re.search(r"(t\.me/|@)\w+bot\b", _text(m), re.I),
    "button": lambda m: isinstance(m.reply_markup, types.InlineKeyboardMarkup),
    "command": lambda m: _text(m).startswith("/"),
    "contact": lambda m: m.contact,
    "document": lambda m: m.document and not m.animation,
    "email": _has(E.EMAIL),
    "emoji": lambda m: re.search("[\U0001F000-\U0001FAFF\u2600-\u27BF]", _text(m)),
    "emojicustom": _has(E.CUSTOM_EMOJI),
    "forward": lambda m: m.forward_origin,
    "forwardbot": lambda m: getattr(getattr(m.forward_origin, "sender_user", None), "is_bot", False),
    "forwardchannel": _forward("MessageOriginChannel"),
    "forwarduser": _forward("MessageOriginUser"),
    "game": lambda m: m.game,
    "gif": lambda m: m.animation,
    "inline": lambda m: m.via_bot,
    "invitelink": lambda m: re.search(r"t\.me/(\+|joinchat/)", _text(m), re.I),
    "url": _has(E.URL, E.TEXT_LINK),
    "location": lambda m: m.location or m.venue,
    "phone": _has(E.PHONE_NUMBER),
    "photo": lambda m: m.photo,
    "poll": lambda m: m.poll,
    "rich": lambda m: getattr(m, "rich_message", None),
    "rtl": lambda m: re.search("[\u0590-\u08FF]", _text(m)),
    "spoiler": lambda m: m.has_media_spoiler or _has(E.SPOILER)(m),
    "sticker": lambda m: m.sticker,
    "text": lambda m: m.text,
    "video": lambda m: m.video,
    "videonote": lambda m: m.video_note,
    "voice": lambda m: m.voice,
}
IST = timezone(timedelta(hours=5, minutes=30))
MEDIA = ("photo", "video", "voice", "audio", "document", "video_note")
_floods: dict = {}
_expiry: dict = {}  # (chat, user) -> floodtimer bucket kab tak rakhna hai
_swept = 0.0
_tasks: set = set()


def _later(message, seconds):
    async def run():
        await asyncio.sleep(seconds)
        await delete(message)
    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _act(m, action: str, until=None):
    try:
        if action == "warn":
            done = await add_warn(m.chat, m.from_user, "Blocklist")
        else:
            done = await punish(m.chat, m.from_user, action, until)
        await app.send_message(m.chat.id, f"{m.from_user.mention} {done}.")
    except Exception as ex:
        logger.info("Auto action failed: %s", type(ex).__name__)


def _blocked(text: str, words: list) -> bool:
    for word in words:
        pattern = re.escape(word).replace(r"\*", r"\w*")
        if re.search(rf"(?<!\w){pattern}(?!\w)", text, re.I):
            return True
    return False


async def _guard_delay(m, edited=False):
    chat = m.chat.id
    if not await db.get_setting(chat, "guard", True):
        return
    if m.from_user and m.from_user.id in (await db.get_setting(chat, "permits") or []):
        return
    if edited:
        delay = await db.get_setting(chat, "editdelay", 0)
    elif any(getattr(m, k) for k in MEDIA):
        delay = await db.get_setting(chat, "mediadelay", 0)
    else:
        return
    if delay:
        _later(m, delay)


async def _flood(m):
    chat, user = m.chat.id, m.from_user.id
    limit = await db.get_setting(chat, "flood", 0)
    timed = await db.get_setting(chat, "floodtimer")
    if not limit and not timed:
        return False
    now = time.monotonic()
    global _swept
    if now - _swept > 60:
        _swept = now
        for key in [k for k, until in _expiry.items() if until < now]:
            _expiry.pop(key)
            _floods.pop(key, None)
    state = _floods.get(chat)
    if not state or state["user"] != user:
        state = _floods[chat] = {"user": user, "streak": []}
    if limit:
        state["streak"].append(m.id)
    else:
        state["streak"].clear()
    recent = []
    ids = []
    if timed:
        recent = _floods.setdefault((chat, user), [])
        _expiry[(chat, user)] = now + timed[1]
        recent.append((now, m.id))
        recent[:] = [r for r in recent if now - r[0] <= timed[1]]
        if len(recent) >= timed[0]:
            ids = [i for _, i in recent]
    else:
        _floods.pop((chat, user), None)
    if limit and len(state["streak"]) >= limit:
        ids = state["streak"][:]
    if not ids:
        return False
    state["streak"].clear()
    recent.clear()
    mode = await db.get_setting(chat, "floodmode") or ["delete", 0]
    if mode[0] == "delete" or await db.get_setting(chat, "clearflood", False):
        try:
            await app.delete_messages(chat, ids)
        except Exception:
            pass
    if mode[0] != "delete":
        action = mode[0].removeprefix("t")
        until = datetime.now(timezone.utc) + timedelta(seconds=mode[1]) if mode[1] else None
        await _act(m, action, until)
    return True


async def _afk(m):
    user = m.from_user
    text = _text(m)
    first = text.split(maxsplit=1)[0].lower() if text else ""
    if first.lstrip("/.").split("@")[0] in ("afk", "off"):
        if first.lstrip(".") == "off" or first[:1] in "/.":
            reason = args(m)[:200]
            await db.set_setting(user.id, "afk", [reason, int(time.time())])
            return await m.reply_text(f"☾ {user.mention} is now AFK. {html.escape(reason)}")
    if await db.get_setting(user.id, "afk"):
        await db.set_setting(user.id, "afk", None)
        await m.reply_text(f"✨ Welcome back {user.mention}!")

    others = []
    if m.reply_to_message and m.reply_to_message.from_user:
        others.append(m.reply_to_message.from_user)
    for e in m.entities or []:
        if e.type == E.TEXT_MENTION:
            others.append(e.user)
        elif e.type == E.MENTION:
            try:
                others.append(await app.get_users(m.text[e.offset:e.offset + e.length]))
            except Exception:
                pass
    for other in {o.id: o for o in others}.values():
        afk = await db.get_setting(other.id, "afk")
        if afk and other.id != user.id:
            mins = int(time.time() - afk[1]) // 60
            await m.reply_text(f"☾ {other.mention} {mins // 60}h {mins % 60}m se AFK hai. {html.escape(afk[0])}")


async def _clean_command(m):
    mode = await db.get_setting(m.chat.id, "cleancommand")
    if not mode or not _text(m).startswith(("/", ".")) or len(_text(m)) < 2 or not _text(m)[1].isalpha():
        return
    by_admin = await is_admin(m.chat.id, m.from_user.id)
    if mode == "all" or (mode == "admin") == by_admin:
        _later(m, 3)


@app.on_message(filters.group & ~filters.service, group=10)
async def _watch(_, m: types.Message):
    chat = m.chat.id
    user = m.from_user
    if user and user.is_self:
        return
    admin = bool(user and (user.id in app.sudoers or await is_admin(chat, user.id)))
    anonymous = bool(m.sender_chat and m.sender_chat.id == chat)

    words = await db.get_setting(chat, "blocklist") or []
    if words and _blocked(_text(m), words) and not (_text(m).startswith(("/", ".")) and admin):
        await delete(m)
        mode = await db.get_setting(chat, "blocklistmode", "nothing")
        if user and not admin and mode != "nothing":
            await _act(m, mode)
        return

    if not admin and not anonymous and not m.automatic_forward:
        locked = await db.get_setting(chat, "locks") or []
        if any(LOCKS[name](m) for name in locked if name in LOCKS):
            return await delete(m)
        if m.sticker or m.animation:
            if await db.get_setting(chat, "nightmode", False) and datetime.now(IST).hour < 7:
                return await delete(m)
        if user and await _flood(m):
            return
        await _guard_delay(m)
    elif chat in _floods:
        _floods.pop(chat)

    if not user or user.is_bot:
        return
    seen = await db.get_setting(chat, "seen") or []
    if user.id not in seen:
        await db.set_setting(chat, "seen", (seen + [user.id])[-200:])
    await _afk(m)
    if not _text(m).startswith(("/", ".")):
        for word, data in await db.get_setting(chat, "filters") or []:
            if _blocked(_text(m), [word]):
                await send(chat, data, reply_to=m.id)
                break
    await _clean_command(m)


@app.on_edited_message(filters.group, group=10)
async def _edited(_, m):
    user = m.from_user
    if user and (user.id in app.sudoers or await is_admin(m.chat.id, user.id)):
        return
    if m.edit_date:
        await _guard_delay(m, edited=True)


# ---------- locks ----------

@app.on_message(cmd("lock", "unlock"))
async def _lock(_, m):
    if not await need(m, "can_delete_messages"):
        return
    items = args(m).lower().split()
    if not items or any(i not in LOCKS for i in items):
        return await m.reply_text("Item do. List: /locktypes")
    locked = set(await db.get_setting(m.chat.id, "locks") or [])
    locked = locked | set(items) if m.command[0].lower() == "lock" else locked - set(items)
    await db.set_setting(m.chat.id, "locks", sorted(locked))
    await m.reply_text(f"Done ✅ Locked: <code>{', '.join(sorted(locked)) or 'none'}</code>")


@app.on_message(cmd("locks"))
async def _locks(_, m):
    locked = await db.get_setting(m.chat.id, "locks") or []
    await m.reply_text(f"▣ Locked: <code>{', '.join(locked) or 'none'}</code>")


@app.on_message(cmd("locktypes"))
async def _locktypes(_, m):
    items = [buttons.btn(name, callback_data="noop") for name in LOCKS]
    await m.reply_text("<blockquote><b>The available locktypes are:</b></blockquote>",
                       reply_markup=types.InlineKeyboardMarkup([items[i:i + 3] for i in range(0, len(items), 3)]))


# ---------- filters ----------

@app.on_message(cmd("filter", "unfilter", "unfilterall", "filters"))
async def _filters(_, m):
    name = m.command[0].lower()
    saved = await db.get_setting(m.chat.id, "filters") or []
    if name == "filters":
        return await m.reply_text("⌕ <b>Filters</b>\n" + ("\n".join(f"• <code>{html.escape(k)}</code>" for k, _v in saved) or "none"))
    if not await need(m, "can_change_info"):
        return
    word = args(m).lower()
    if name == "unfilterall":
        return await m.reply_text("Sab filters delete karein?", reply_markup=types.InlineKeyboardMarkup([[
            buttons.btn("✔ Yes", "SUCCESS", callback_data="fclear")]]))
    if not word:
        return await m.reply_text("Use: <code>/filter keyword</code> (message par reply)")
    rest = [f for f in saved if f[0] != word]
    if name == "filter":
        first, _, tail = command_html(m).partition(" ")
        if not m.reply_to_message:
            word = first.lower()
            rest = [f for f in saved if f[0] != word]
        data = pack(m, tail)
        if not data:
            return await m.reply_text("Kis message ko save karun? Reply karo.")
        rest.append([word, data])
    await db.set_setting(m.chat.id, "filters", rest)
    await m.reply_text("Done ✅")


@app.on_callback_query(filters.regex("^fclear$") & ~app.bl_users)
async def _fclear(_, query):
    if not await has_right(query.message.chat.id, query.from_user.id, "can_change_info"):
        return await query.answer("Permission nahi hai.", show_alert=True)
    await db.set_setting(query.message.chat.id, "filters", [])
    await query.edit_message_text("Sab filters delete ho gaye ✅")


# ---------- blocklist (/blacklist pehle se sudo chat-blacklist hai) ----------

@app.on_message(cmd("addblocklist", "rmblocklist", "blocklist", "unblocklistall", "blocklistmode"))
async def _blocklist(_, m):
    name = m.command[0].lower()
    if not await need(m, "can_delete_messages"):
        return
    words = await db.get_setting(m.chat.id, "blocklist") or []
    if name == "blocklist":
        return await m.reply_text("⊘ <b>Blocklist</b>\n" + ("\n".join(f"<code>{html.escape(w)}</code>" for w in words) or "none"))
    if name == "blocklistmode":
        mode = args(m).lower()
        if mode not in ("nothing", "warn", "mute", "ban", "kick"):
            return await m.reply_text("Use: <code>/blocklistmode nothing|warn|mute|ban|kick</code>")
        if not await need(m, "can_restrict_members"):
            return
        await db.set_setting(m.chat.id, "blocklistmode", mode)
        return await m.reply_text("Done ✅")
    if name == "unblocklistall":
        if not await is_owner(m.chat.id, m.from_user.id):
            return await m.reply_text("Sirf group creator.")
        words = []
    else:
        text = args(m)
        if text:
            new = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', text.lower())]
        else:
            reply = m.reply_to_message
            new = [x.strip().lower() for x in (reply.text or "").splitlines() if x.strip()] if reply else []
        new = [w for w in new if w.strip("*")]
        if not new:
            return await m.reply_text("Words do ya list par reply karo.")
        words = sorted(set(words) | set(new)) if name == "addblocklist" else [w for w in words if w not in new]
    await db.set_setting(m.chat.id, "blocklist", words)
    await m.reply_text("Done ✅")


# ---------- settings ----------

def _span(text):
    """1m se 6h; off = 0; galat = None."""
    if text == "off":
        return 0
    span = duration(text)
    return int(span.total_seconds()) if span and 60 <= span.total_seconds() <= 21600 else None


@app.on_message(cmd("setdelay", "editdelay", "mediadelay", "guard", "nightmode", "clearflood",
                    "cleancommand", "keepcommand", "setflood", "setfloodtimer", "floodmode", "flood"))
async def _set(_, m):
    name, chat = m.command[0].lower(), m.chat.id
    if not await need(m, "can_delete_messages"):
        return
    values = args(m).lower().split()
    value = values[0] if values else ""
    switch = {"on": True, "yes": True, "off": False, "no": False}
    usage = f"Galat value. /help mein <code>/{name}</code> dekho."

    if name == "flood":
        return await m.reply_text(
            f"Flood: <code>{await db.get_setting(chat, 'flood', 0) or 'off'}</code>\n"
            f"Timer: <code>{await db.get_setting(chat, 'floodtimer') or 'off'}</code>\n"
            f"Mode: <code>{await db.get_setting(chat, 'floodmode') or 'delete'}</code>")
    if name in ("guard", "nightmode", "clearflood"):
        if not value:
            return await m.reply_text(f"{name}: <b>{'on' if await db.get_setting(chat, name, name == 'guard') else 'off'}</b>")
        if value not in switch:
            return await m.reply_text(usage)
        await db.set_setting(chat, name, switch[value])
    elif name in ("setdelay", "editdelay", "mediadelay"):
        seconds = _span(value)
        if seconds is None:
            return await m.reply_text("Range: <code>1m</code> se <code>6h</code>, ya <code>off</code>")
        for key in (["editdelay", "mediadelay"] if name == "setdelay" else [name]):
            await db.set_setting(chat, key, seconds)
    elif name in ("cleancommand", "keepcommand"):
        if name == "cleancommand" and value not in ("all", "admin", "users"):
            return await m.reply_text(usage)
        await db.set_setting(chat, "cleancommand", value if name == "cleancommand" else None)
    else:
        if not await need(m, "can_restrict_members"):
            return
        if name == "setflood":
            if value not in ("off", "no") and not (value.isdecimal() and (int(value) == 0 or 3 <= int(value) <= 100)):
                return await m.reply_text("3-100 ya off")
            await db.set_setting(chat, "flood", int(value) if value.isdecimal() else 0)
        elif name == "setfloodtimer":
            span = duration(values[1]) if len(values) == 2 else None
            if value in ("off", "no"):
                await db.set_setting(chat, "floodtimer", None)
            elif value.isdecimal() and 3 <= int(value) <= 100 and span:
                await db.set_setting(chat, "floodtimer", [int(value), int(span.total_seconds())])
            else:
                return await m.reply_text("Use: <code>/setfloodtimer 10 30s</code>")
        else:
            span = duration(values[1]) if len(values) == 2 else None
            if value in ("delete", "ban", "mute", "kick"):
                await db.set_setting(chat, "floodmode", [value, 0])
            elif value in ("tban", "tmute") and span:
                await db.set_setting(chat, "floodmode", [value, int(span.total_seconds())])
            else:
                return await m.reply_text("Use: <code>delete|ban|mute|kick|tban 3d|tmute 1h</code>")
    await m.reply_text("Done ✅")


@app.on_message(cmd("permit", "unpermit", "permitlist"))
async def _permit(_, m):
    if not m.from_user or not await is_owner(m.chat.id, m.from_user.id):
        return await m.reply_text("Sirf group owner.")
    users = await db.get_setting(m.chat.id, "permits") or []
    if m.command[0].lower() == "permitlist":
        return await m.reply_text("\n".join(f"<code>{u}</code>" for u in users) or "List khali hai.")
    user, _rest = await target(m)
    if not user:
        return await m.reply_text("User par reply karo.")
    users = [u for u in users if u != user.id]
    if m.command[0].lower() == "permit":
        users.append(user.id)
    await db.set_setting(m.chat.id, "permits", users)
    await m.reply_text("Done ✅")
