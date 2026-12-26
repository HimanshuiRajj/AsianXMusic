"""/mood /sleep /doctor"""

import asyncio
import random
import shutil

from pyrogram import enums, filters, raw, types

from asian import app, config, db, lang, queue, vc, yt
from asian.helpers import buttons, can_manage_vc, utils
from asian.helpers._play import ensure_assistant
from asian.helpers._player import enqueue

MOODS = {
    "chill": ("❅ Chill", "chill hindi songs"),
    "love": ("♡ Love", "romantic hindi songs"),
    "sad": ("☂ Sad", "sad hindi songs"),
    "party": ("✺ Party", "party dance songs"),
    "gym": ("ϟ Gym", "gym workout songs"),
    "lofi": ("☾ Lofi", "hindi lofi song"),
    "devotional": ("ॐ Devotional", "bhakti songs"),
    "bhojpuri": ("✦ Bhojpuri", "bhojpuri hit songs"),
}


@app.on_message(filters.command(["mood"]) & filters.group & ~app.bl_users)
@lang.language()
async def _mood(_, m: types.Message):
    if m.chat.type != enums.ChatType.SUPERGROUP:
        return await m.reply_text(m.lang["play_chat_invalid"])
    await utils.send_photo(m, config.MOOD_IMG, m.lang["mood_pick"], buttons.mood_markup(MOODS, m.from_user.id))


@app.on_callback_query(filters.regex(r"^mood ") & ~app.bl_users)
@lang.language()
async def _mood_cb(_, query: types.CallbackQuery):
    _cmd, owner, key = query.data.split()
    user, chat = query.from_user, query.message.chat
    if int(owner) != user.id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    if await db.get_play_mode(chat.id):
        if (user.id not in app.sudoers and user.id not in await db.get_admins(chat.id)
                and not await db.is_auth(chat.id, user.id)):
            return await query.answer(query.lang["user_no_perms"], show_alert=True)
    await query.answer()
    sent = await query.edit_message_text(query.lang["play_searching"])
    message = query.message
    message.lang, message.from_user = query.lang, user
    db.out_chat.pop(chat.id, None)
    if not await ensure_assistant(message, chat.id):
        return

    limit = min(600, config.DURATION_LIMIT)
    found = [t for t in await yt.results(MOODS[key][1], 20) if 60 < t.duration_sec <= limit]
    await enqueue(message, sent, chat.id, random.sample(found, min(5, len(found))), user)


async def _sleeper(chat_id: int, minutes: int, text: str):
    await asyncio.sleep(minutes * 60)
    vc.sleepers.pop(chat_id, None)  # pehle hatao, warna stop() isi task ko cancel kar dega
    if await db.get_call(chat_id):
        await vc.stop(chat_id)
        await app.send_message(chat_id, text)


@app.on_message(filters.command(["sleep"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _sleep(_, m: types.Message):
    arg = m.command[1].lower() if len(m.command) == 2 else ""
    if arg != "off" and not (arg.isdecimal() and 1 <= int(arg) <= 720):
        return await m.reply_text(m.lang["usage"].format("/sleep 1-720 | off"))
    if arg != "off" and not await db.get_call(m.chat.id):
        return await m.reply_text(m.lang["not_playing"])
    if old := vc.sleepers.pop(m.chat.id, None):
        old.cancel()
    if arg == "off":
        return await m.reply_text(m.lang["sleep_off"])
    vc.sleepers[m.chat.id] = asyncio.create_task(_sleeper(m.chat.id, int(arg), m.lang["sleep_done"]))
    await m.reply_text(m.lang["sleep_set"].format(int(arg)))


async def _vc_on(chat_id: int) -> bool:
    peer = await app.resolve_peer(chat_id)
    full = await app.invoke(raw.functions.channels.GetFullChannel(channel=peer))
    return bool(full.full_chat.call)


@app.on_message(filters.command(["doctor", "fix"]) & filters.group & ~app.bl_users)
@lang.language()
async def _doctor(_, m: types.Message):
    """Music kyun nahi chal raha? Har cheez check karke ilaaj batao."""
    sent = await m.reply_text(m.lang["processing"])
    rows = []

    def check(ok: bool, key: str):
        rows.append(("✅ " if ok else "❌ ") + m.lang[f"doc_{key}" + ("" if ok else "_fix")])

    try:
        me = await app.get_chat_member(m.chat.id, app.id)
        rights = me.privileges
    except Exception:
        rights = None
    check(bool(rights), "admin")
    check(bool(rights and rights.can_invite_users), "invite")
    check(bool(rights and rights.can_delete_messages), "delete")

    try:
        check(await _vc_on(m.chat.id), "vc")
    except Exception:
        check(False, "vc")

    try:
        client = await db.get_client(m.chat.id)
        status = (await app.get_chat_member(m.chat.id, client.id)).status
        check(status not in (enums.ChatMemberStatus.BANNED, enums.ChatMemberStatus.RESTRICTED), "assistant")
    except Exception:
        # abhi group mein nahi hai: /play par khud aa jayega
        rows.append("ℹ️ " + m.lang["doc_assistant_join"])

    if m.from_user and m.from_user.id in app.sudoers:
        check(bool(shutil.which("ffmpeg")), "ffmpeg")
        check(bool(shutil.which("deno")), "deno")

    rows.append("📜 " + m.lang["doc_queue"].format(len(queue.get_queue(m.chat.id))))
    await sent.edit_text(m.lang["doc_title"] + "\n<blockquote>" + "\n".join(rows) + "</blockquote>")
