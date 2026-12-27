"""/autoplay panel."""

from pyrogram import filters, types

from asian import app, config, db, lang, queue, vc
from asian.core import radio
from asian.helpers import utils

from asian.helpers import buttons

B = buttons.btn
PER_PAGE = 10


async def _is_admin(chat_id: int, user_id: int) -> bool:
    return user_id in app.sudoers or user_id in await db.get_admins(chat_id)


async def _panel(chat_id: int, page: int = 0) -> tuple[str, types.InlineKeyboardMarkup]:
    on = await db.get_setting(chat_id, "autoplay", False)
    upcoming = queue.get_queue(chat_id)[1:]
    auto = [i for i in upcoming if i.auto]
    pages = max((len(auto) + PER_PAGE - 1) // PER_PAGE, 1)
    page %= pages
    text = (
        f"♾ <b>Autoplay</b> · {'● On' if on else '○ Off'}\n"
        f"<blockquote>Your songs: <b>{len(upcoming) - len(auto)}</b>\n"
        f"Autoplay list: <b>{len(auto)}</b>\n"
        f"<i>Fills to {config.AUTOPLAY_POOL}, refills below {config.AUTOPLAY_MIN}</i></blockquote>"
    )
    if auto:
        start = page * PER_PAGE
        lines = "\n".join(
            f"<b>{n}.</b> {utils.esc(t.title[:34])} · <code>{t.duration}</code>"
            for n, t in enumerate(auto[start:start + PER_PAGE], start + 1)
        )
        text += f"\n<blockquote>{lines}</blockquote>"
    else:
        text += "\n<i>Play a song with autoplay on, or use /radio song name.</i>"
    rows = [[B("○ Turn off" if on else "● Turn on", callback_data="ap toggle 0")]]
    rows.append([B("↻ Refill", callback_data="ap fill 0"), B("✕ Clear list", callback_data="ap clear 0")])
    if pages > 1:
        rows.append([
            B("«", callback_data=f"ap page {(page - 1) % pages}"),
            B(f"{page + 1} / {pages}", callback_data=f"ap page {page}"),
            B("»", callback_data=f"ap page {(page + 1) % pages}"),
        ])
    return text, types.InlineKeyboardMarkup(rows)


def _clear_auto(chat_id: int) -> None:
    q = queue.queues[chat_id]
    queue.epoch[chat_id] += 1
    for i in range(len(q) - 1, 0, -1):
        if q[i].auto:
            vc.cleanup(q[i])
            del q[i]


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
async def _autoplay(_, m: types.Message):
    state = m.command[1].lower() if len(m.command) == 2 else ""
    if state in ("on", "off"):
        if not await _is_admin(m.chat.id, m.from_user.id):
            return await m.reply_text(m.lang["user_no_perms"])
        await db.set_setting(m.chat.id, "autoplay", state == "on")
        await m.reply_text(m.lang[f"autoplay_{state}"])
        if state == "off":
            return _clear_auto(m.chat.id)
        current = queue.get_current(m.chat.id)
        if current:
            await radio.refill(m.chat.id, seed=current)
        return
    text, markup = await _panel(m.chat.id)
    await m.reply_text(text, reply_markup=markup)


@app.on_callback_query(filters.regex(r"^ap (toggle|fill|clear|page) \d+$") & ~app.bl_users)
@lang.language()
async def _autoplay_cb(_, query: types.CallbackQuery):
    _cmd, action, page = query.data.split()
    chat_id = query.message.chat.id
    if action != "page" and not await _is_admin(chat_id, query.from_user.id):
        return await query.answer(query.lang["user_no_perms"], show_alert=True)
    await query.answer(query.lang["processing"])
    if action == "toggle":
        on = not await db.get_setting(chat_id, "autoplay", False)
        await db.set_setting(chat_id, "autoplay", on)
        if not on:
            _clear_auto(chat_id)
    elif action == "clear":
        _clear_auto(chat_id)
    if action == "fill" or (action == "toggle" and on):
        if current := queue.get_current(chat_id):
            await radio.refill(chat_id, seed=current, force=True)
    text, markup = await _panel(chat_id, int(page))
    await query.edit_message_text(text, reply_markup=markup)
