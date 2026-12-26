# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import filters, types

from asian import vc, app, db, lang
from asian.helpers._chat import with_chat
from asian.helpers import buttons, can_manage_vc


@app.on_message(filters.command(["pause", "cpause"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _pause(_, m: types.Message):
    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])

    if not await db.playing(m.target):
        return await m.reply_text(m.lang["play_already_paused"])

    await vc.pause(m.target)
    await m.reply_text(
        text=m.lang["play_paused"].format(m.from_user.mention),
        reply_markup=buttons.controls(m.target),
    )
