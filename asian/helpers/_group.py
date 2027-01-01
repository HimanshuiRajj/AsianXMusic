"""Group management ke common helpers."""

import html
import re
from datetime import timedelta

from pyrogram import enums, filters, types

from asian import app, db

PREFIX = ["/", "."]
ADMIN = (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER)


def cmd(*names):
    return filters.command(list(names), prefixes=PREFIX) & filters.group & ~app.bl_users


def args(m) -> str:
    parts = (m.text or m.caption or "").split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


async def member(chat_id, user_id):
    try:
        return await app.get_chat_member(chat_id, user_id)
    except Exception:
        return None


async def is_admin(chat_id, user_id) -> bool:
    return user_id in await db.get_admins(chat_id)


async def is_owner(chat_id, user_id) -> bool:
    found = await member(chat_id, user_id)
    return bool(found and found.status == enums.ChatMemberStatus.OWNER)


async def has_right(chat_id, user_id, right) -> bool:
    found = await member(chat_id, user_id)
    if not found:
        return False
    if found.status == enums.ChatMemberStatus.OWNER:
        return True
    return bool(found.privileges and getattr(found.privileges, right, False))


async def need(m, right) -> bool:
    """User aur bot dono ke paas right hona chahiye."""
    if not m.from_user:
        await m.reply_text("Turn off anonymous admin mode and try again.")
        return False
    name = right.replace("can_", "").replace("_", " ")
    if not await has_right(m.chat.id, m.from_user.id, right):
        await m.reply_text(f"You need the <b>{name}</b> permission.")
        return False
    if not await has_right(m.chat.id, app.id, right):
        await m.reply_text(f"I need the <b>{name}</b> permission.")
        return False
    return True


async def target(m):
    """(user, baaki text). Reply, @username ya ID."""
    text = args(m)
    reply = m.reply_to_message
    if reply and reply.from_user:
        return reply.from_user, text
    if not text:
        return None, ""
    who, _, rest = text.partition(" ")
    if not (who.startswith("@") or who.isdecimal()):
        return None, text
    try:
        return await app.get_users(int(who) if who.isdecimal() else who), rest.strip()
    except Exception:
        return None, rest.strip()


def duration(text: str) -> timedelta | None:
    """30s, 30m, 1h30m, 3d, 2w (30 sec se 366 din)."""
    if not re.fullmatch(r"(\d{1,6}[smhdw])+", text.lower()):
        return None
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    secs = sum(int(n) * units[u] for n, u in re.findall(r"(\d+)([smhdw])", text.lower()))
    return timedelta(seconds=secs) if 30 <= secs <= 366 * 86400 else None


async def delete(*messages):
    for m in messages:
        try:
            await m.delete()
        except Exception:
            pass


async def log(chat, text: str):
    channel = await db.get_setting(chat.id, "log_channel")
    if channel:
        try:
            await app.send_message(channel, f"<b>{html.escape(chat.title or '')}</b>\n{text}")
        except Exception:
            pass


# ---------- saved messages (filters, welcome, rules) + buttons ----------

BUTTON = re.compile(
    r"\[([^\[\]]+?)(?:\]\(buttonurl:(?://)?|\s*~\s*)(?:<a href=\"[^\"]*\">)?([^\s\)\]<]+?)(?:</a>)?"
    r"((?::(?:same|primary|success|danger|\d{5,}))*)[\)\]]"
)


def build(text: str):
    """Button syntax hata kar (text, keyboard)."""
    rows = []

    def add(match):
        label, url, flags = match.group(1), match.group(2), match.group(3).split(":")[1:]
        extra = {}
        for flag in flags:
            if flag in ("primary", "success", "danger"):
                extra["style"] = enums.ButtonStyle[flag.upper()]
            elif flag.isdecimal():
                extra["icon_custom_emoji_id"] = flag
        if url == "disabled":
            button = types.InlineKeyboardButton(label, callback_data="noop", **extra)
        else:
            url = url if "://" in url else f"https://{url}"
            button = types.InlineKeyboardButton(label, url=url, **extra)
        if "same" in flags and rows:
            rows[-1].append(button)
        else:
            rows.append([button])
        return ""

    text = BUTTON.sub(add, text or "").strip()
    return text, types.InlineKeyboardMarkup(rows) if rows else None


def pack(m, inline_text: str = "") -> dict | None:
    """Reply wala message (ya command ka text) save karne layak dict."""
    reply = m.reply_to_message
    if reply:
        for kind in ("photo", "video", "animation", "sticker", "document", "audio", "voice", "video_note"):
            if media := getattr(reply, kind, None):
                return {"file": media.file_id, "text": reply.caption.html if reply.caption else ""}
        return {"text": reply.text.html} if reply.text else None
    return {"text": inline_text} if inline_text else None


async def send(chat_id, data: dict, fill=None, reply_to=None):
    text, keyboard = build(data.get("text", ""))
    if fill:
        text = fill(text)
    extra = {"reply_markup": keyboard}
    if reply_to:
        extra["reply_parameters"] = types.ReplyParameters(message_id=reply_to)
    if data.get("file"):
        return await app.send_cached_media(chat_id, data["file"], caption=text, **extra)
    return await app.send_message(chat_id, text or "‎.", **extra)


def command_html(m) -> str:
    parts = m.text.html.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


@app.on_callback_query(filters.regex("^noop$"))
async def _noop(_, query):
    await query.answer()


