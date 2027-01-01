"""/ui (sudo + owner, texts sirf owner); /setuitext (owner); /logmanager, /groups (sab groups ka status)."""

import html
import io
import re

from pyrogram import filters, types

from asian import app, config, db, lang
from asian.core import economy, logbook, richtext, ui
from asian.core.style import FONTS

from asian.helpers import buttons
from asian.helpers._inline import SYMBOLS

B = buttons.btn
FONT_CHOICES = [*FONTS, "normal"]
SWITCHES = {"ui_colors": "Button colours", "ui_anim": "Start animation", "ui_thumb": "Thumbnails", "ui_card": "Table card design"}
PER_PAGE = 8


def _is_owner(user) -> bool:
    return bool(user) and user.id in app.owner


MEDIA = {
    "ui_media": "Start video / GIF / photo", "ui_start_group_img": "Group start photo", "ui_help_img": "Help photo",
    "ui_ping_img": "Ping photo", "ui_stats_img": "Stats photo", "ui_mood_img": "Mood photo",
    "ui_playlist_img": "Playlist photo", "ui_default_thumb": "Default thumbnail",
    "ui_games_img": "Games menu photo", "ui_economy_img": "Economy photo", "ui_hack_img": "Hack photo",
    "ui_card_img": "Card game photo", "ui_roulette_img": "Roulette photo",
}
VALUES = {
    "ui_name": "Bot name", "ui_loading": "Loading emojis (space separated)", "ui_theme": "Thumbnail colour (#ff4d9d)",
    "ui_support": "Support / HOGA link", "ui_channel": "Channel link", "ui_backup": "Backup link",
    "ui_developer": "Developer username",
}
COLORS = {"PRIMARY": "Blue", "SUCCESS": "Green", "DANGER": "Red"}
FIRST = ["start_pm", "start_gp", "help_menu", "add_me", "help", "support", "developer", "channel",
         "backup", "language", "back", "close", "tab_music", "tab_manage", "tab_group", "tab_owner"]
_waiting: dict = {}  # user_id -> (prompt message id, type, key)


def _keys() -> list[str]:
    return FIRST + sorted(k for k in lang.plain_en if k not in FIRST)


def _is_button(key: str) -> bool:
    return (key in SYMBOLS or key == "developer" or key.startswith("tab_")
            or key.removeprefix("help_").isdecimal())


def _rows(items, width=2):
    return [items[i:i + width] for i in range(0, len(items), width)]


def _ui_panel(page: str = "home", number: int = 0):
    back = [B("‹ Back", callback_data="ui home")]
    if page == "texts":
        keys, size = _keys(), 16
        pages = (len(keys) + size - 1) // size
        number %= pages
        rows = _rows([B(k, callback_data=f"ui t {k}") for k in keys[number * size:(number + 1) * size]])
        rows.append([B("«", callback_data=f"ui texts {number - 1}"),
                     B(f"{number + 1} / {pages}", callback_data=f"ui texts {number}"),
                     B("»", callback_data=f"ui texts {number + 1}")])
        text = "✎ <b>Texts and button names</b>\nTap the one you want to change."
    elif page in ("media", "values"):
        source, code = (MEDIA, "m") if page == "media" else (VALUES, "v")
        rows = _rows([B(title, callback_data=f"ui {code} {key}") for key, title in source.items()])
<<<<<<< HEAD
        text = "What do you want to change?"
    elif page == "rules":
        rows = _rows([B(f"{title}: {economy.rule_text(k)}", callback_data=f"ui r {k}")
                      for k, title in economy.TUNABLE.items()], 1)
        text = "🎮 <b>Game settings</b>\nTwo numbers: normal premium.\nFour numbers: normal-min max, premium-min max."
=======
        text = "Kya badalna hai?"
    elif page == "rules":
        rows = _rows([B(f"{title}: {economy.rule_text(k)}", callback_data=f"ui r {k}")
                      for k, title in economy.TUNABLE.items()], 1)
        text = "🎮 <b>Game settings</b>\nDo number ho to: normal premium.\nChaar ho to: normal-min max, premium-min max."
>>>>>>> c66cab2727bcef133053106b99abeff1a1d373b5
    else:
        rows = [
            [B("✎ Texts", callback_data="ui texts 0"), B("▣ Photos / video", callback_data="ui media")],
            [B("⚙ Name, links, emojis", callback_data="ui values"),
             B("🎮 Game settings", callback_data="ui rules")],
            [B(f"Main colour: {COLORS.get(config.COLOR_MAIN, '?')}", "SUCCESS", callback_data="ui ui_color_main"),
             B(f"Other colour: {COLORS.get(config.COLOR_OTHER, '?')}", callback_data="ui ui_color_other")],
            [B(f"✦ Font: {config.FONT_STYLE}", callback_data="ui ui_font")],
        ]
        rows += _rows([B(f"{'●' if getattr(config, ui.FIELDS[k]) else '○'} {v}", callback_data=f"ui {k}")
                       for k, v in SWITCHES.items()])
        rows.append([B("✕ Close", callback_data="ui close")])
        return (f"❖ <b>UI manager</b> · {html.escape(app.name)}\n<blockquote>Change everything from here.\n"
                "<code>/ui reset</code> resets everything to default</blockquote>"), types.InlineKeyboardMarkup(rows)
    rows.append(back)
    return text, types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["ui"]) & filters.private & app.sudoers)
async def _ui(_, m: types.Message):
    _waiting.pop(m.from_user.id, None)
    if len(m.command) > 1 and m.command[1].lower() == "reset":
        if not _is_owner(m.from_user):
            return await m.reply_text("Only the owner can reset.")
        for key in ui.FIELDS:
            await db.set_setting(0, key, None)
        await db.set_setting(0, "ui_texts", {})
        await db.set_setting(0, "game_rules", {})
        await ui.load()
    text, markup = _ui_panel()
    await m.reply_text(text, reply_markup=markup)


async def _ask(query, kind: str, key: str, note: str):
    sent = await app.send_message(
        query.message.chat.id, f"{note}\n\n<i>Reply to this message. /default restores, /cancel stops.</i>",
        reply_markup=types.ForceReply(selective=True))
    _waiting[query.from_user.id] = (sent.id, kind, key)


@app.on_callback_query(filters.regex(r"^ui ") & app.sudoers)
async def _ui_cb(_, query: types.CallbackQuery):
    data = query.data.split()
    action = data[1]
    if action in ("texts", "t", "rules", "r") and not _is_owner(query.from_user):
        return await query.answer("Owner only.", show_alert=True)
    await query.answer()
    if action == "close":
        return await query.message.delete()
    if action == "t":
        key = data[2]
        current = html.escape(lang.languages["en"].get(key, ""))[:3000]
        return await _ask(query, "text", key, f"<b>{key}</b> current:\n<code>{current}</code>\n\n"
                          "Send the new text. Keep placeholders like <code>{0}</code> as they are.")
    if action == "m":
        return await _ask(query, "media", data[2], f"<b>{MEDIA[data[2]]}</b>: send the new file.")
    if action == "v":
<<<<<<< HEAD
        return await _ask(query, "value", data[2], f"<b>{VALUES[data[2]]}</b>: send the new value.")
    if action == "r" and data[2] in economy.TUNABLE:
        key = data[2]
        return await _ask(query, "rule", key, f"<b>{economy.TUNABLE[key]}</b> current: <code>{economy.rule_text(key)}</code>\n"
                          "Send the new numbers.")
=======
        return await _ask(query, "value", data[2], f"<b>{VALUES[data[2]]}</b>: nayi value bhejo.")
    if action == "r" and data[2] in economy.TUNABLE:
        key = data[2]
        return await _ask(query, "rule", key, f"<b>{economy.TUNABLE[key]}</b> abhi: <code>{economy.rule_text(key)}</code>\n"
                          "Naye number bhejo.")
>>>>>>> c66cab2727bcef133053106b99abeff1a1d373b5
    if action in ("ui_color_main", "ui_color_other"):
        order = list(COLORS)
        now = getattr(config, ui.FIELDS[action])
        await ui.set_value(action, order[(order.index(now) + 1) % len(order) if now in order else 0])
    elif action == "ui_font":
        current = config.FONT_STYLE if config.FONT_STYLE in FONT_CHOICES else "normal"
        await ui.set_value(action, FONT_CHOICES[(FONT_CHOICES.index(current) + 1) % len(FONT_CHOICES)])
    elif action in SWITCHES:
        await ui.set_value(action, not getattr(config, ui.FIELDS[action]))
    page = action if action in ("texts", "media", "values", "rules") else "home"
    text, markup = _ui_panel(page, int(data[2]) if len(data) > 2 else 0)
    await query.edit_message_text(text, reply_markup=markup)


# popup wale keys: Telegram popup mein sirf saada text dikhta hai (max 200)
POPUPS = {
    "not_yours", "not_playing", "dl_not_found", "user_no_perms", "processing", "play_already_paused",
    "play_not_paused", "lang_same", "lang_change", "playlist_only_yt", "playlist_exists", "playlist_full",
    "playlist_added", "playlist_empty", "group_only", "gcast_active", "done",
}


_SONG = "{0} link · {1} name · {2} duration · {3} requested by"
PLACEHOLDERS = {
    "play_media": _SONG,
    "queue_curr": _SONG,
    "play_queued": "{0} number · {1} link · {2} name · {3} duration · {4} requested by",
    "now_card": "{0} link · {1} name · {2} {3} {4} progress · {5} requested by",
}


_LINK = "https://youtube.com"
SAMPLES = {
    "play_media": (_LINK, "Sample Song", "3:45", "User"),
    "queue_curr": (_LINK, "Sample Song", "3:45", "User"),
    "play_queued": ("1", _LINK, "Sample Song", "3:45", "User"),
    "now_card": (_LINK, "Sample Song", "1:10", "━●──", "3:45", "User"),
}


def _plain_only(key: str) -> bool:
    return _is_button(key) or key in POPUPS


def read_value(key: str, typed_html: str | None, typed_plain: str, source) -> tuple[str, list]:
    """(save hone wala text, chhoote hue blocks). source = rich / text / caption wala message."""
    skipped: list = []
    if typed_html is not None:
        # command ke saath haath se likha <table> ... bhi chalta hai
        value = richtext.MARK + typed_plain if richtext.BLOCK_HTML.search(typed_plain) else typed_html
    elif source is not None and getattr(source, "rich_message", None):
        value, skipped = richtext.from_message(source.rich_message)
    elif source is not None and (source.text or source.caption):
        content = source.text or source.caption
        plain = str(content)
        value = richtext.MARK + plain if richtext.BLOCK_HTML.search(plain) else content.html
    else:
        return "", skipped
    value = value.strip()
    if value == "/default":
        return value, skipped
    if _plain_only(key):
        value = html.unescape(re.sub(r"<[^>]+>", "", richtext.to_plain(value)))
    return value, skipped


def check_text(key: str, value: str) -> str | None:
    """Galat placeholder ya lamba text bot ko tod dega, isliye pehle check."""
    fields = lambda s: set(re.findall(r"\{[^{}]*\}", s))
    allowed = fields(lang.plain_en[key]) | ({"{0}", "{1}", "{2}"} if key == "start_pm" else set())
    if extra := fields(value) - allowed:
        return f"These placeholders don't work here: {' '.join(extra)}"
    try:
        value.format(*["x"] * 12)
    except Exception:
        return "The curly brackets { } are wrong."
    visible = html.unescape(re.sub(r"<[^>]+>", "", value))
    rich = richtext.is_rich(value)
    caption = key.startswith(("start_", "game_")) or key.startswith("help_") and not config.CARD_UI
    limit = 30000 if rich else 1024 if caption else 3500
    if _is_button(key):
        limit = 40
    elif key in POPUPS:
        limit = 200
    if not visible.strip():
        return "The text is empty."
    if len(visible.encode("utf-16-le")) // 2 > limit:
        return f"Too long (max {limit})."
    return None


async def _apply(m, kind: str, key: str) -> str | None:
    """Value save karo; dikkat ho to error text."""
    reset = (m.text or "").strip().lower() == "/default"
    if kind == "text":
        if not _is_owner(m.from_user):
            return "Only the owner can change texts."
        texts = dict(await db.get_setting(0, "ui_texts") or {})
        if reset:
            texts.pop(key, None)
        else:
            value, _ = read_value(key, None, "", m)
            if not value:
                return "Send text or a rich message."
            if error := check_text(key, value):
                return error
            texts[key] = value
        await db.set_setting(0, "ui_texts", texts)
        await ui.load()
    elif kind == "rule":
        if not _is_owner(m.from_user):
<<<<<<< HEAD
            return "Only the owner can change game settings."
=======
            return "Game settings sirf owner badal sakta hai."
>>>>>>> c66cab2727bcef133053106b99abeff1a1d373b5
        saved = dict(await db.get_setting(0, "game_rules") or {})
        if reset:
            saved.pop(key, None)
        else:
            try:
                saved[key] = economy.parse_rule(key, m.text or "")
            except economy.GameError as ex:
                return str(ex)
        await db.set_setting(0, "game_rules", saved)
        await ui.load()
    elif kind == "media":
        found = next((k for k in ("photo", "video", "animation") if getattr(m, k)), None)
        if not reset and (not found or (key != "ui_media" and found != "photo")):
            return "Send a photo." if key != "ui_media" else "Send a video, GIF or photo."
        await ui.set_value(key, None if reset else getattr(m, found).file_id)
        if key == "ui_media":
            await ui.set_value("ui_animated", None if reset else found != "photo")
            await ui.set_value("ui_kind", None if reset else found)
    else:
        value = (m.text or "").strip()
        if reset:
            value = None
        elif not value:
            return "Send some text."
        elif key in ("ui_support", "ui_channel", "ui_backup") and not re.fullmatch(r"https://[^\s\"<>]+", value):
            return "The link must start with https://."
        elif key == "ui_developer":
            value = value.lstrip("@")
            if not re.fullmatch(r"\w{4,32}", value):
                return "Send a valid username."
        elif key == "ui_theme" and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return "Send it like this: #ff4d9d"
        elif key == "ui_name":
            value = value[:64]
        await ui.set_value(key, value)
        if key == "ui_name" and value:
            try:
                await app.set_bot_name(value)
            except Exception:
                pass
    return None


@app.on_message(filters.private & app.sudoers, group=-1)
async def _ui_value(_, m: types.Message):
    state = _waiting.get(m.from_user.id)
    if not state or not m.reply_to_message or m.reply_to_message.id != state[0]:
        return
    if (m.text or "").strip().lower() == "/cancel":
        note = "Cancelled."
    elif error := await _apply(m, state[1], state[2]):
        await m.reply_text(f"{error}\nReply to the same message again.")
        m.stop_propagation()
    else:
        note = "Saved ✅  /ui"
    _waiting.pop(m.from_user.id, None)
    await m.reply_text(note)
    m.stop_propagation()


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


# /setuitext: /ui khole bina seedha text badlo (sirf owner)
ALIASES = {
    "start": "start_pm", "group": "start_gp", "help": "help_menu", "play": "play_media",
    "queued": "play_queued", "queue": "queue_curr", "now": "now_card", "ping": "ping_pong",
    "settings": "start_settings",
}
USAGE = (
    "<b>Use:</b> <code>/setuitext start new text</code>\n"
    "Or reply to any message (table, rich, bold, quote, premium emoji) with "
    "<code>/setuitext start</code>\n"
    "Restore the old one: <code>/setuitext start /default</code>\n\n"
    "Short names: <code>" + " ".join(ALIASES) + "</code>\n"
    "All names and their text: <code>/setuitext list</code>"
)


@app.on_message(filters.command(["setuitext"]) & filters.private & app.owners)
async def set_ui_text(_, m: types.Message):
    plain = str(m.text).split(None, 2)
    if len(plain) < 2:
        return await m.reply_text(USAGE)
    name = m.command[1].lower()
    if name == "list":
        current = lang.languages["en"]
        dump = "\n\n".join(f"### {k}\n{current[k]}" for k in sorted(lang.plain_en))
        with io.BytesIO(dump.encode()) as out:
            out.name = "ui_texts.txt"
            return await m.reply_document(out, caption=f"Total: {len(lang.plain_en)} text")
    key = ALIASES.get(name, name)
    if key not in lang.plain_en:
        return await m.reply_text("Text name not found. See <code>/setuitext list</code>.")

    typed = len(plain) > 2
    value, skipped = read_value(
        key, m.text.html.split(None, 2)[2] if typed else None, plain[2] if typed else "", m.reply_to_message)
    if not value:
        return await m.reply_text("Write the new text with the command, or reply to a message.")

    texts = dict(await db.get_setting(0, "ui_texts") or {})
    if value == "/default":
        texts.pop(key, None)
        await db.set_setting(0, "ui_texts", texts)
        await ui.load()
        return await m.reply_text(f"<b>{key}</b> restored to default ✅")

    if error := check_text(key, value):
        return await m.reply_text(error)
    if not _plain_only(key):
        # save se pehle preview: Telegram mana kare to purana text hi rahe
        sample = (m.from_user.mention, html.escape(app.name), config.SUPPORT_CHAT or "#")
        try:
            preview = value.format(*SAMPLES.get(key, (*sample, *["1"] * 9)))
            if richtext.is_rich(value) and config.RICH_UI:
                await app.send_rich_message(
                    m.chat.id, types.InputRichMessage(html=richtext.to_html(preview)))
            else:
                await m.reply_text(preview)
        except Exception as ex:
            return await m.reply_text(
                f"Not saved, preview failed: <code>{html.escape(str(ex)[:300])}</code>")

    texts[key] = value
    await db.set_setting(0, "ui_texts", texts)
    await ui.load()
    note = f"<b>{key}</b> saved ✅"
    if missing := sorted(set(re.findall(r"\{[^{}]*\}", lang.plain_en[key])) - set(re.findall(r"\{[^{}]*\}", value))):
        note += f"\nNote: <code>{html.escape(' '.join(missing))}</code> is missing, so that information will not be shown in the message."
        if key in PLACEHOLDERS:
            note += f"\n<code>{PLACEHOLDERS[key]}</code>"
    if skipped:
        note += "\nPhoto / video / map parts were not saved (use /ui for photos)."
    await m.reply_text(note)
