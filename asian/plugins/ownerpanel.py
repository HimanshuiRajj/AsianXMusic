"""Owner only: /ui (UI manager), /logmanager, /groups (sab groups ka status)."""

import html

from pyrogram import filters, types

from asian import app, config, db, lang
from asian.core import logbook, ui
from asian.core.style import FONTS

from asian.helpers import buttons

B = buttons.btn
FONT_CHOICES = [*FONTS, "normal"]
SWITCHES = {"ui_colors": "Button colours", "ui_anim": "Start animation", "ui_thumb": "Thumbnails"}
PER_PAGE = 8


def _is_owner(user) -> bool:
    return bool(user) and user.id in app.owner


def _ui_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    text = (
        f"❖ <b>UI manager</b>\n<blockquote>Name: <b>{html.escape(app.name)}</b>\n"
        f"Font: <b>{config.FONT_STYLE}</b></blockquote>\n"
        "<blockquote><code>/ui name New Name</code>\n"
        "<code>/ui start</code> (reply to a photo or GIF)\n"
        "<code>/ui reset</code> (back to env values)</blockquote>"
    )
    rows = [[B(f"✦ Font: {config.FONT_STYLE}", callback_data="ui ui_font")]]
    for key, title in SWITCHES.items():
        on = getattr(config, ui.FIELDS[key])
        rows.append([B(f"{'●' if on else '○'} {title}", callback_data=f"ui {key}")])
    rows.append([B("✕ Close", callback_data="ui close")])
    return text, types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["ui"]) & filters.user(app.owner))
@lang.language()
async def _ui(_, m: types.Message):
    action = m.command[1].lower() if len(m.command) > 1 else ""
    if action == "name":
        name = m.text.split(maxsplit=2)[2].strip()[:64] if len(m.command) > 2 else ""
        if not name:
            return await m.reply_text(m.lang["usage"].format("/ui name New Name"))
        await ui.set_value("ui_name", name)
        try:
            await app.set_bot_name(name)
        except Exception as ex:
            await m.reply_text(f"Name is used in messages. Telegram profile not renamed: {type(ex).__name__}")
    elif action == "start":
        reply = m.reply_to_message
        media = reply and (reply.animation or reply.video or reply.photo)
        if not media:
            return await m.reply_text(m.lang["usage"].format("/ui start (reply to a photo or GIF)"))
        if reply.video:
            return await m.reply_text("Send it as a GIF or photo, not as a video.")
        await ui.set_value("ui_media", media.file_id)
        await ui.set_value("ui_animated", bool(reply.animation))
    elif action == "reset":
        for key in ui.FIELDS:
            await ui.set_value(key, None)
    text, markup = _ui_panel()
    await m.reply_text(text, reply_markup=markup)


@app.on_callback_query(filters.regex(r"^ui "))
async def _ui_cb(_, query: types.CallbackQuery):
    if not _is_owner(query.from_user):
        return await query.answer("Owner only.", show_alert=True)
    key = query.data.split()[1]
    await query.answer()
    if key == "close":
        return await query.message.delete()
    if key == "ui_font":
        current = config.FONT_STYLE if config.FONT_STYLE in FONT_CHOICES else "normal"
        await ui.set_value(key, FONT_CHOICES[(FONT_CHOICES.index(current) + 1) % len(FONT_CHOICES)])
    elif key in SWITCHES:
        await ui.set_value(key, not getattr(config, ui.FIELDS[key]))
    text, markup = _ui_panel()
    await query.edit_message_text(text, reply_markup=markup)


async def _log_panel() -> types.InlineKeyboardMarkup:
    rows = []
    for key, (title, symbol) in logbook.CATEGORIES.items():
        dot = "●" if await logbook.enabled(key) else "○"
        rows.append([B(f"{dot} {symbol} {title}", callback_data=f"lg {key}")])
    rows.append([B("✕ Close", callback_data="lg close")])
    return types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["logmanager", "lm"]) & filters.user(app.owner))
async def _logmanager(_, m: types.Message):
    await m.reply_text(
        "≣ <b>Log manager</b>\n<blockquote>Choose what goes to the logger group.</blockquote>",
        reply_markup=await _log_panel(),
    )


@app.on_callback_query(filters.regex(r"^lg "))
async def _logmanager_cb(_, query: types.CallbackQuery):
    if not _is_owner(query.from_user):
        return await query.answer("Owner only.", show_alert=True)
    key = query.data.split()[1]
    await query.answer()
    if key == "close":
        return await query.message.delete()
    if key in logbook.CATEGORIES:
        await db.set_setting(0, f"log_{key}", not await logbook.enabled(key))
    await query.edit_message_reply_markup(reply_markup=await _log_panel())


async def _groups_page(page: int) -> tuple[str, types.InlineKeyboardMarkup]:
    chats = list(await db.get_chats())
    pages = max((len(chats) + PER_PAGE - 1) // PER_PAGE, 1)
    page %= pages
    lines = []
    for chat_id in chats[page * PER_PAGE:(page + 1) * PER_PAGE]:
        try:
            chat = await app.get_chat(chat_id)
            me = await app.get_chat_member(chat_id, app.id)
            state = f"{chat.members_count or '?'} members · {me.status.name.lower()}"
            title = html.escape((chat.title or "")[:30])
        except Exception as ex:
            state, title = f"unreachable ({type(ex).__name__})", "Unknown"
        playing = "▷ playing" if await db.get_call(chat_id) else "▢ idle"
        lines.append(f"<b>{title}</b>\n<code>{chat_id}</code> · {state} · {playing}")
    text = (
        f"◉ <b>Group status</b>\n<blockquote>Groups: {len(chats)} · Active calls: {len(db.active_calls)}</blockquote>\n"
        f"<blockquote>{chr(10).join(lines) or 'No groups yet.'}</blockquote>"
    )
    rows = [[
        B("«", callback_data=f"gp {(page - 1) % pages}"),
        B(f"{page + 1} / {pages}", callback_data=f"gp {page}"),
        B("»", callback_data=f"gp {(page + 1) % pages}"),
    ]]
    return text, types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["groups", "gstatus"]) & filters.user(app.owner))
async def _groups(_, m: types.Message):
    text, markup = await _groups_page(0)
    await m.reply_text(text, reply_markup=markup)


@app.on_callback_query(filters.regex(r"^gp \d+$"))
async def _groups_cb(_, query: types.CallbackQuery):
    if not _is_owner(query.from_user):
        return await query.answer("Owner only.", show_alert=True)
    await query.answer()
    text, markup = await _groups_page(int(query.data.split()[1]))
    await query.edit_message_text(text, reply_markup=markup)
