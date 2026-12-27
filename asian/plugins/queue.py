# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import errors, filters, types

from asian import app, config, db, lang, queue, thumb, vc
from asian.helpers._chat import with_chat
from asian.helpers import Track, buttons, can_manage_vc, utils


PER_PAGE = 8


def _page(strings: dict, items: list, page: int) -> tuple[str, int, int]:
    """Current track + upcoming ka ek page. Caption 1024 ke andar rehta hai."""
    current, upcoming = items[0], items[1:]
    pages = max((len(upcoming) + PER_PAGE - 1) // PER_PAGE, 1)
    page %= pages
    text = strings["queue_curr"].format(
        current.url, utils.esc(current.title[:40]), current.duration, current.user
    )
    if upcoming:
        text += f"<b>≣ {len(upcoming)}</b>\n<blockquote>"
        start = page * PER_PAGE
        for i, media in enumerate(upcoming[start:start + PER_PAGE], start=start + 1):
            mark = " ♾" if media.auto else ""
            text += f"<b>{i}.</b> {utils.esc(media.title[:32])} · <code>{media.duration}</code>{mark}\n"
        text += "</blockquote>"
    return text, page, pages


@app.on_message(filters.command(["queue", "playing", "player", "cqueue", "cplayer", "cplaying"]) & filters.group & ~app.bl_users)
@lang.language()
@with_chat
async def _queue_func(_, m: types.Message):
    if not await db.get_call(m.target) or not queue.get_current(m.target):
        return await m.reply_text(m.lang["not_playing"])

    _reply = await m.reply_text(m.lang["queue_fetching"])
    _media = queue.get_current(m.target)
    _thumb = (
        await thumb.generate(_media)
        if isinstance(_media, Track) and _media.thumbnail
        else config.DEFAULT_THUMB
    ) if config.THUMB_GEN else None
    items = queue.get_queue(m.target)
    if not items:
        return await _reply.edit_text(m.lang["not_playing"])
    _text, page, pages = _page(m.lang, items, 0)
    _playing = await db.playing(m.target)
    _buttons = buttons.queue_markup(
        m.target, m.lang["playing" if _playing else "paused"], _playing, page, pages
    )
    if _thumb:
        await _reply.edit_media(
            media=types.InputMediaPhoto(media=_thumb, caption=_text),
            reply_markup=_buttons,
        )
    else:
        await _reply.edit_text(text=_text, reply_markup=_buttons)


@app.on_callback_query(filters.regex(r"^q \d+ -?\d+$") & ~app.bl_users)
@lang.language()
async def _queue_page(_, query: types.CallbackQuery):
    _cmd, page, chat_id = query.data.split()
    chat_id = int(chat_id)
    # sirf isi group (ya uske linked channel) ki queue
    here = query.message.chat.id
    if chat_id != here and await db.get_setting(here, "channel") != chat_id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    items = queue.get_queue(chat_id)
    if not items:
        return await query.answer(query.lang["not_playing"], show_alert=True)
    await query.answer()
    text, page, pages = _page(query.lang, items, int(page))
    playing = await db.playing(chat_id)
    markup = buttons.queue_markup(chat_id, query.lang["playing" if playing else "paused"], playing, page, pages)
    if query.message.photo:
        await query.edit_message_caption(text, reply_markup=markup)
    else:
        await query.edit_message_text(text, reply_markup=markup)


def _edit_markup(chat_id: int, items: list, page: int) -> types.InlineKeyboardMarkup:
    upcoming = items[1:]
    pages = max((len(upcoming) + PER_PAGE - 1) // PER_PAGE, 1)
    page %= pages
    rows = []
    start = page * PER_PAGE
    for pos, media in enumerate(upcoming[start:start + PER_PAGE], start=start + 1):
        data = f"{chat_id} {page} {pos} {media.id}"
        rows.append([
            buttons.btn(f"{pos}. {media.title[:24]}", callback_data=f"qe open {chat_id} {page}"),
            buttons.btn("↑", callback_data=f"qe up {data}"),
            buttons.btn("✕", "DANGER", callback_data=f"qe rm {data}"),
        ])
    if pages > 1:
        rows.append([
            buttons.btn("«", callback_data=f"qe open {chat_id} {(page - 1) % pages}"),
            buttons.btn(f"{page + 1} / {pages}", callback_data=f"qe open {chat_id} {page}"),
            buttons.btn("»", callback_data=f"qe open {chat_id} {(page + 1) % pages}"),
        ])
    rows.append([buttons.btn("‹ Done", callback_data=f"q {page} {chat_id}")])
    return types.InlineKeyboardMarkup(rows)


@app.on_callback_query(filters.regex(r"^qe (open|up|rm) ") & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _queue_edit(_, query: types.CallbackQuery):
    data = query.data.split()
    action, chat_id, page = data[1], int(data[2]), int(data[3])
    here = query.message.chat.id
    if chat_id != here and await db.get_setting(here, "channel") != chat_id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    items = queue.get_queue(chat_id)
    if not items:
        return await query.answer(query.lang["not_playing"], show_alert=True)

    note = None
    if action != "open":
        pos, track_id = int(data[4]), data[5]
        # purana keyboard: us jagah ab koi aur gaana ho sakta hai
        if not 0 < pos < len(items) or items[pos].id != track_id:
            note = "Queue badal gayi, dobara dekho."
        elif action == "rm":
            vc.cleanup(queue.remove_at(chat_id, pos))
            note = "Hata diya."
        elif pos > 1:
            queue.move(chat_id, pos, pos - 1)
            note = "Upar kar diya."
        items = queue.get_queue(chat_id)
    await query.answer(note)
    try:
        await query.edit_message_reply_markup(reply_markup=_edit_markup(chat_id, items, page))
    except errors.MessageNotModified:
        pass
