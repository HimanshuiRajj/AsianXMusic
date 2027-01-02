# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.


from pyrogram import filters, types

from asian import vc, app, db, lang
from asian.core import persist
from asian.helpers._chat import with_chat
from asian.helpers import buttons, can_manage_vc


@app.on_message(filters.command(["resume", "cresume"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _resume(_, m: types.Message):
    if m.target in persist.pending and not await db.get_call(m.target):
        if not await persist.can_resume(m.chat.id, m.from_user.id):
            return await m.reply_text(m.lang["resume_owner_only"])
        if not await persist.resume(m.target):
            await m.reply_text(m.lang["resume_failed"])
        return

    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])

    if await db.playing(m.target):
        return await m.reply_text(m.lang["play_not_paused"])

    await vc.resume(m.target)
    await m.reply_text(
        text=m.lang["play_resumed"].format(m.from_user.mention),
        reply_markup=buttons.controls(m.target),
    )


@app.on_callback_query(filters.regex(r"^rs (go|no) -?\d+$") & ~app.bl_users)
@lang.language()
async def _restore_choice(_, query: types.CallbackQuery):
    _cmd, action, chat_id = query.data.split()
    chat_id = int(chat_id)
    doc = persist.pending.get(chat_id)
    if not doc:
        return await query.answer(query.lang["play_expired"], show_alert=True)
    here = query.message.chat.id
    if here != doc["out"]:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    if not await persist.can_resume(here, query.from_user.id):
        return await query.answer(query.lang["resume_owner_only"], show_alert=True)
    if action == "no":
        await persist.discard(chat_id)
        await query.answer()
        return await query.edit_message_text(query.lang["resume_cleared"])
    await query.answer(query.lang["processing"])
    if await persist.resume(chat_id):
        await query.message.delete()
    else:
        await query.message.reply_text(query.lang["resume_failed"], quote=False)
