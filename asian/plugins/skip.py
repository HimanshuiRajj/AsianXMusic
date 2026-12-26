# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import filters, types

from asian import vc, app, db, lang, queue
from asian.helpers._chat import with_chat
from asian.helpers import can_manage_vc


@app.on_message(filters.command(["skip", "next", "cskip"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _skip(_, m: types.Message):
    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])

    if len(m.command) > 1 and m.command[1].isdigit() and int(m.command[1]) > 1:
        if not queue.drop(m.target, int(m.command[1]) - 1):
            return await m.reply_text(m.lang["skip_invalid"])
    await vc.play_next(m.target)
    await m.reply_text(m.lang["play_skipped"].format(m.from_user.mention))
