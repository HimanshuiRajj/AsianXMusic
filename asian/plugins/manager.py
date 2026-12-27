"""GC admin manager: welcome, join/leave info, video chat alerts."""

import asyncio
import html
import time

from pyrogram import enums, errors, filters, raw, types

from asian import app, db, lang, logger, tasks, userbot
from asian.helpers import admin_check
from asian.helpers._play import ensure_assistant

from asian.helpers import buttons

B = buttons.btn
OPTIONS = {
    "welcome": "Welcome message",
    "join_info": "Join info",
    "leave_info": "Leave info",
    "vc_start": "VC started",
    "vc_end": "VC ended",
    "vc_join": "VC join info",
    "vc_leave": "VC leave info",
}
WELCOME = "✦ <b>Welcome {mention}</b>\n<blockquote><i>Glad to have you in {chat}. Enjoy the music ♪</i></blockquote>"
GOODBYE = "❖ <b>{mention} left</b>\n<blockquote><i>Goodbye from {chat}.</i></blockquote>"


async def _markup(chat_id: int) -> types.InlineKeyboardMarkup:
    rows = []
    for key, title in OPTIONS.items():
        on = await db.get_setting(chat_id, key, False)
        rows.append([B(f"{'●' if on else '○'} {title}", callback_data=f"mg {key}")])
    rows.append([B("✕ Close", callback_data="mg close")])
    return types.InlineKeyboardMarkup(rows)


def _title(chat) -> str:
    return (
        f"❖ <b>Chat manager</b> · {html.escape(chat.title or '')}\n"
        "<blockquote>● on · ○ off. Only admins can change these.</blockquote>"
    )


@app.on_message(filters.command(["manage"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _manage(_, m: types.Message):
    await m.reply_text(_title(m.chat), reply_markup=await _markup(m.chat.id))


@app.on_callback_query(filters.regex(r"^mg ") & ~app.bl_users)
@lang.language()
@admin_check
async def _manage_cb(_, query: types.CallbackQuery):
    key = query.data.split()[1]
    chat = query.message.chat
    if key == "close":
        await query.answer()
        return await query.message.delete()
    if key == "open":
        await query.answer()
        return await query.edit_message_text(_title(chat), reply_markup=await _markup(chat.id))
    if key not in OPTIONS:
        return await query.answer()
    on = not await db.get_setting(chat.id, key, False)
    await db.set_setting(chat.id, key, on)
    await query.answer(f"{OPTIONS[key]}: {'on' if on else 'off'}")
    await query.edit_message_reply_markup(reply_markup=await _markup(chat.id))
    if on and key in ("vc_join", "vc_leave"):
        # participant list sirf assistant account padh sakta hai
        _snapshots.pop(chat.id, None)
        query.message.lang = query.lang
        await ensure_assistant(query.message, chat.id)


# ---------- video chat start / end ----------

@app.on_message(filters.video_chat_started, group=21)
async def _vc_started(_, m: types.Message):
    _snapshots.pop(m.chat.id, None)
    if await db.get_setting(m.chat.id, "vc_start", False):
        by = f"\n<blockquote>By {m.from_user.mention}</blockquote>" if m.from_user else ""
        await app.send_message(m.chat.id, f"▷ <b>Video chat started</b>{by}")


@app.on_message(filters.video_chat_ended, group=22)
async def _vc_ended(_, m: types.Message):
    _snapshots.pop(m.chat.id, None)
    if await db.get_setting(m.chat.id, "vc_end", False):
        secs = getattr(m.video_chat_ended, "duration", 0) or 0
        h, rem = divmod(secs, 3600)
        length = f"{h}h " if h else ""
        await app.send_message(
            m.chat.id, f"▢ <b>Video chat ended</b>\n<blockquote>Lasted {length}{rem // 60}m {rem % 60}s</blockquote>"
        )


# ---------- video chat join / leave: assistant se participant list poll ----------

_snapshots: dict[int, dict[int, str]] = {}  # chat -> {user_id: name}


async def _participants(client, chat_id: int) -> dict[int, str] | None:
    try:
        peer = await client.resolve_peer(chat_id)
    except errors.PeerIdInvalid:
        async for _ in client.get_dialogs(limit=200):
            pass
        peer = await client.resolve_peer(chat_id)
    full = await client.invoke(raw.functions.channels.GetFullChannel(channel=peer))
    call = full.full_chat.call
    if not call:
        return None
    found, offset = {}, ""
    for _ in range(4):  # max 2000 log
        page = await client.invoke(raw.functions.phone.GetGroupParticipants(
            call=call, ids=[], sources=[], offset=offset, limit=500))
        names = {u.id: u.first_name or "User" for u in page.users}
        for p in page.participants:
            if isinstance(p.peer, raw.types.PeerUser) and not p.left:
                found[p.peer.user_id] = names.get(p.peer.user_id, "User")
        offset = page.next_offset
        if not offset or not page.participants:
            break
    return found


def _lines(users: list[tuple[int, str]]) -> str:
    text = "\n".join(
        f'<a href="tg://user?id={uid}">{html.escape(name[:30])}</a> · <code>{uid}</code>'
        for uid, name in users[:10]
    )
    if len(users) > 10:
        text += f"\n… +{len(users) - 10}"
    return text


async def _delete_later(message, delay: int = 45):
    await asyncio.sleep(delay)
    try:
        await message.delete()
    except Exception:
        pass


_cleanup: set[asyncio.Task] = set()


async def check_call(chat_id: int) -> None:
    now = await _participants(await db.get_client(chat_id), chat_id)
    if now is None:
        _snapshots.pop(chat_id, None)
        return
    old = _snapshots.get(chat_id)
    _snapshots[chat_id] = now
    if old is None:
        return  # pehli baar: sirf yaad rakho
    ours = {c.id for c in userbot.clients}
    for key, people, title in (
        ("vc_join", [(u, n) for u, n in now.items() if u not in old and u not in ours], "✚ <b>Joined video chat</b>"),
        ("vc_leave", [(u, n) for u, n in old.items() if u not in now and u not in ours], "‒ <b>Left video chat</b>"),
    ):
        if people and await db.get_setting(chat_id, key, False):
            sent = await app.send_message(chat_id, f"{title}\n<blockquote>{_lines(people)}</blockquote>")
            task = asyncio.create_task(_delete_later(sent))
            _cleanup.add(task)
            task.add_done_callback(_cleanup.discard)


_backoff: dict[int, float] = {}


async def _watch():
    while True:
        await asyncio.sleep(12)
        try:
            docs = [d async for d in db.settingsdb.find({"$or": [{"vc_join": True}, {"vc_leave": True}]})]
        except Exception as ex:
            logger.warning("VC watcher: %s", type(ex).__name__)
            continue
        for doc in docs:
            chat_id = doc["_id"]
            if _backoff.get(chat_id, 0) > time.time():
                continue
            try:
                await check_call(chat_id)
            except errors.FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
            except Exception as ex:
                # assistant group mein nahi, banned, waghera: 5 min baad dobara
                _backoff[chat_id] = time.time() + 300
                logger.info("VC watcher skipped %s: %s", chat_id, type(ex).__name__)
            await asyncio.sleep(1)


tasks.append(asyncio.create_task(_watch()))
