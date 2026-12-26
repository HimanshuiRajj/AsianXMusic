# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import filters, types

from asian import vc, app, db, lang
from asian.helpers._chat import with_chat
from asian.helpers import can_manage_vc


@app.on_message(filters.command(["end", "stop", "cend", "cstop"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _stop(_, m: types.Message):
    if len(m.command) > 1:
        return

    call = await db.get_call(m.target)
    await vc.stop(m.target)
    if not call:
        return await m.reply_text(m.lang["not_playing"])

    await m.reply_text(m.lang["play_stopped"].format(m.from_user.mention))
