# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import filters, types

from asian import vc, app, db, lang, queue
from asian.helpers._chat import with_chat
from asian.helpers import buttons, can_manage_vc


@app.on_message(filters.command(["skip", "next", "cskip"]) & filters.group & ~app.bl_users)
@lang.language()
async def _skip(_, m: types.Message):
    if m.from_user and await db.get_setting(m.chat.id, "voteskip", False) and not await _manager(m.chat.id, m.from_user.id):
        return await _start_vote(_, m)
    return await _direct_skip(_, m)


async def _manager(chat_id: int, user_id: int) -> bool:
    return (
        user_id in app.sudoers
        or await db.get_setting(chat_id, "everyone_control", False)
        or await db.is_auth(chat_id, user_id)
        or user_id in await db.get_admins(chat_id)
    )


@can_manage_vc
@with_chat
async def _direct_skip(_, m: types.Message):
    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])

    if len(m.command) > 1 and m.command[1].isdigit() and int(m.command[1]) > 1:
        if not queue.drop(m.target, int(m.command[1]) - 1):
            return await m.reply_text(m.lang["skip_invalid"])
    await vc.skip(m.target)
    await m.reply_text(m.lang["play_skipped"].format(m.from_user.mention))


_votes: dict = {}  # call chat -> (track, {user_ids})


async def _listeners(chat_id: int) -> set[int]:
    client = await db.get_assistant(chat_id)
    me = await db.get_client(chat_id)
    return {p.user_id for p in await client.get_participants(chat_id)} - {me.id}


def _vote_button(chat_id: int, have: int, need: int):
    return types.InlineKeyboardMarkup([[buttons.btn(f"⏭ Skip vote {have}/{need}", callback_data=f"vs {chat_id}")]])


async def _count(chat_id: int, user_id: int) -> tuple[str, int, int]:
    """('not_listening' | 'voted' | 'counted' | 'skipped', votes, chahiye)"""
    track = queue.get_current(chat_id)
    listeners = await _listeners(chat_id)
    need = len(listeners) // 2 + 1
    state = _votes.get(chat_id)
    if not state or state[0] is not track:
        state = _votes[chat_id] = (track, set())
    voters = state[1]
    if user_id not in listeners:
        return "not_listening", len(voters & listeners), need
    if user_id in voters:
        return "voted", len(voters & listeners), need
    voters.add(user_id)
    have = len(voters & listeners)  # jo chale gaye unka vote nahi ginte
    if have >= need:
        _votes.pop(chat_id, None)
        await vc.skip(chat_id)
        return "skipped", have, need
    return "counted", have, need


@with_chat
async def _start_vote(_, m: types.Message):
    if not await db.get_call(m.target) or not queue.get_current(m.target):
        return await m.reply_text(m.lang["not_playing"])
    try:
        result, have, need = await _count(m.target, m.from_user.id)
    except Exception:
        return await m.reply_text("Video chat ke members nahi padh paya, admin se /skip karwao.")
    if result == "not_listening":
        return await m.reply_text("Vote dene ke liye video chat join karo.")
    if result == "skipped":
        return await m.reply_text(m.lang["play_skipped"].format(m.from_user.mention))
    await m.reply_text("Skip karein? Video chat wale vote karo.", reply_markup=_vote_button(m.target, have, need))


@app.on_callback_query(filters.regex(r"^vs -?\d+$") & ~app.bl_users)
@lang.language()
async def _vote_cb(_, query: types.CallbackQuery):
    chat_id = int(query.data.split()[1])
    here = query.message.chat.id
    if chat_id != here and await db.get_setting(here, "channel") != chat_id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    state = _votes.get(chat_id)
    if not state or state[0] is not queue.get_current(chat_id) or not await db.get_call(chat_id):
        return await query.answer("Ye vote khatam ho gaya.", show_alert=True)
    try:
        result, have, need = await _count(chat_id, query.from_user.id)
    except Exception:
        return await query.answer("Members nahi padh paya.", show_alert=True)
    if result == "not_listening":
        return await query.answer("Pehle video chat join karo.", show_alert=True)
    if result == "voted":
        return await query.answer("Aap vote de chuke ho.")
    await query.answer("Vote gin liya.")
    if result == "skipped":
        return await query.edit_message_text(f"⏭ Vote se skip hua ({have}/{need}).")
    await query.edit_message_reply_markup(reply_markup=_vote_button(chat_id, have, need))
