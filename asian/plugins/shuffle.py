from pyrogram import filters, types

from asian import app, db, lang, queue
from asian.helpers import can_manage_vc
from asian.helpers._chat import with_chat


@app.on_message(filters.command(["shuffle", "cshuffle"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _shuffle(_, m: types.Message):
    if not await db.get_call(m.target):
        return await m.reply_text(m.lang["not_playing"])
    if not queue.shuffle(m.target):
        return await m.reply_text(m.lang["shuffle_few"])
    await m.reply_text(m.lang["shuffled"].format(m.from_user.mention))
