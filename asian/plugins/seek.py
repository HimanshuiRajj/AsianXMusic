# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import filters, types

from asian import vc, app, db, lang, queue
from asian.helpers import utils
from asian.helpers._chat import with_chat
from asian.helpers import can_manage_vc


@app.on_message(filters.command(["seek", "seekback", "cseek", "cseekback"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _seek(_, m: types.Message):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["play_seek_usage"].format(m.command[0]))

    absolute = ":" in m.command[1]  # /seek 1:23 = seedha us jagah
    try:
        to_seek = utils.to_seconds(m.command[1]) if absolute else int(m.command[1])
    except ValueError:
        return await m.reply_text(m.lang["play_seek_usage"].format(m.command[0]))
    if to_seek < 10 and not absolute:
        return await m.reply_text(m.lang["play_seek_min"])

    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])

    if not await db.playing(m.target):
        return await m.reply_text(m.lang["play_already_paused"])

    media = queue.get_current(m.target)
    if not media.duration_sec:
        return await m.reply_text(m.lang["play_seek_no_dur"])

    sent = await m.reply_text(m.lang["play_seeking"])
    if absolute:
        stype = m.lang["forward" if to_seek >= media.time else "backward"]
        start_from = max(1, min(to_seek, media.duration_sec - 5))
    elif m.command[0].endswith("seekback"):
        stype = m.lang["backward"]
        start_from = int(media.time) - to_seek
        if start_from < 1:
            start_from = 1
    else:
        stype = m.lang["forward"]
        start_from = int(media.time) + to_seek
        if start_from + 10 > media.duration_sec:
            start_from = max(1, media.duration_sec - 5)

    if not await vc.play_media(m.target, sent, media, start_from):
        return
    media.time = start_from
    await sent.edit_text(
        m.lang["play_seeked"].format(stype, start_from, m.from_user.mention)
    )
