import html

from pyrogram import enums, filters, types

from asian import app, db, lang

from asian.helpers import buttons

B = buttons.btn


def _tabs() -> list:
    return [B("◉ Global", callback_data="top global"), B("❖ Group", callback_data="top chat"),
            B("✦ Mine", callback_data="top user")]


@app.on_message(filters.command(["toptracks", "top"]) & ~app.bl_users)
@lang.language()
async def _top(_, m: types.Message):
    await m.reply_text(m.lang["top_choose"], reply_markup=types.InlineKeyboardMarkup([_tabs()]))


@app.on_callback_query(filters.regex(r"^top ") & ~app.bl_users)
@lang.language()
async def _top_cb(_, query: types.CallbackQuery):
    scope = query.data.split()[1]
    chat = query.message.chat
    key = {"global": "global", "chat": f"chat:{chat.id}", "user": f"user:{query.from_user.id}"}[scope]
    top = await db.get_top(key)
    await query.answer()
    if not top:
        return await query.edit_message_text(
            query.lang["list_empty"], reply_markup=types.InlineKeyboardMarkup([_tabs()])
        )

    rows = []
    # group mein tap karke seedha play (assistant pehle se call mein ho to)
    if chat.type == enums.ChatType.SUPERGROUP and await db.get_call(chat.id):
        rows = [
            [B(f"▷ {t['title']}", callback_data=f"pick 0 {tid} {chat.id} 0")]
            for tid, t in top
            if not await db.get_play_mode(chat.id)
        ]
    text = "\n".join(f"<b>{i}.</b> {html.escape(t['title'])} - {t['count']}x" for i, (_, t) in enumerate(top, 1))
    await query.edit_message_text(text, reply_markup=types.InlineKeyboardMarkup([*rows, _tabs()]))
