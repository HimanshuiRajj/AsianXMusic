# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.


import re

from pyrogram import enums, types

from asian import app, config, lang
from asian import lang as lang_store
from asian.core.lang import lang_codes


# button par emoji ki jagah symbol: locale ka emoji hata kar ye lagta hai
SYMBOLS = {
    "add_me": "✚", "help": "❖", "support": "✦", "channel": "✧", "backup": "⎘", "source": "⌘",
    "language": "⊕", "back": "‹", "close": "✕", "cancel": "✕", "play_now": "▷",
    "more_settings": "≡", "play_mode": "◈", "cmd_delete": "⌫", "paused": "‖", "playing": "▷",
    "replayed": "↻", "skipped": "»", "stopped": "▢",
    "btn_card": "🃏", "btn_hack": "💻", "btn_roulette": "🎯", "btn_economy": "💰",
    "add_playlist": "✚", "edit_queue": "✎", "chat_manager": "❖",
}
# (callback, title key, symbol) - har section ka apna alag menu
HELP_PARTS = {
    "tab_music": [
        ("play", "help_5", "▷"), ("queue", "help_6", "≣"), ("new", "help_12", "❉"),
        ("extra", "help_9", "✦"), ("channel", "help_11", "◎"), ("utility", "help_14", "⌘"),
        ("lang", "help_3", "⊕"), ("ping", "help_4", "◉"), ("games", "help_24", "♠"),
    ],
    "tab_manage": [
        ("admins", "help_0", "♛"), ("auth", "help_1", "✔"), ("manager", "help_13", "❖"),
        ("blist", "help_2", "⊘"), ("stats", "help_7", "▤"),
    ],
    "tab_group": [
        ("greet", "help_15", "✦"), ("gadmin", "help_16", "♛"), ("mod", "help_17", "⊘"),
        ("locks", "help_18", "▣"), ("filters", "help_19", "⌕"), ("protect", "help_20", "◈"),
        ("afk", "help_21", "☾"), ("fun", "help_22", "♡"),
    ],
    "tab_owner": [("sudo", "help_8", "✪"), ("owner", "help_10", "♚"), ("uitext", "help_23", "✎")],
}


def label(strings: dict, key: str, symbol: str = None) -> str:
    if key in lang.custom:  # owner ne likha hai to waise hi dikhao
        return strings[key]
    text = re.sub(r"^[^\w(]+", "", strings[key])
    return f"{symbol or SYMBOLS.get(key, '•')} {text}"


def plain_label(strings: dict, key: str) -> str:
    """Bina symbol wala naam. Owner ka text jaisa hai waisa."""
    return strings[key] if key in lang.custom else re.sub(r"^[^\w(]+", "", strings[key])


def prefixed(symbol: str, key: str, text: str) -> str:
    """label() jaisa, par text pehle se mila hua hai. Owner ka text jaisa hai waisa."""
    return text if key in lang.custom else f"{symbol} {text.split(' ', 1)[-1]}"


HELP_PER_PAGE = 15


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self.ikb = types.InlineKeyboardButton

    def btn(self, text: str, color: str = None, **kwargs) -> types.InlineKeyboardButton:
        """color: PRIMARY (neela), SUCCESS (hara), DANGER (laal). Purane app mein normal dikhta hai."""
        # hara = main action, laal = band/close, baaki neela
        if config.BUTTON_COLORS:
            name = {"SUCCESS": config.COLOR_MAIN, "DANGER": "DANGER"}.get(color, config.COLOR_OTHER)
            kwargs["style"] = enums.ButtonStyle[name]
        return self.ikb(text=text, **kwargs)

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.btn(text=prefixed("✕", "cancel", text), callback_data="cancel_dl")]])

    def controls(
        self,
        chat_id: int,
        status: str = None,
        timer: str = None,
        remove: bool = False,
    ) -> types.InlineKeyboardMarkup:
        keyboard = []
        if status:
            keyboard.append(
                [self.btn(text=status, callback_data=f"controls status {chat_id}")]
            )
        elif timer:
            keyboard.append(
                [self.btn(text=timer, callback_data=f"controls status {chat_id}")]
            )

        if not remove:
            keyboard.append(
                [
                    self.btn("▷", "SUCCESS", callback_data=f"controls resume {chat_id}"),
                    self.btn("II", "PRIMARY", callback_data=f"controls pause {chat_id}"),
                    self.btn("↻", None, callback_data=f"controls replay {chat_id}"),
                    self.btn("‣I", "PRIMARY", callback_data=f"controls skip {chat_id}"),
                    self.btn("▢", "DANGER", callback_data=f"controls stop {chat_id}"),
                ]
            )
            keyboard.append([self.btn(label(lang_store.languages["en"], "add_playlist"), callback_data=f"pl add {chat_id}")])
        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict, back: str = None, sudo: bool = False, page: int = 0, owner: bool = False,
        private: bool = False,
    ) -> types.InlineKeyboardMarkup:
<<<<<<< HEAD
        """15 category per page. back=topic: help text ke neeche, usi page par wapas."""
        if back:
            return self.ikm([[
                self.btn(label(_lang, "back"), "DANGER", callback_data=f"help page {page}"),
                self.btn(label(_lang, "close"), "DANGER", callback_data="help close"),
            ]])

        # sudo button sirf sudo ko, owner button sirf owner ko
        hidden = {name for name, ok in (("sudo", sudo), ("owner", owner), ("uitext", owner)) if not ok}
        items = [item for part in HELP_PARTS.values() for item in part if item[0] not in hidden]
        pages = (len(items) + HELP_PER_PAGE - 1) // HELP_PER_PAGE
        page %= pages
        # category buttons bina symbol aur bina colour ke
        buttons = [
            self.ikb(text=plain_label(_lang, key), callback_data=f"help {cb} {page}")
            for cb, key, _ in items[page * HELP_PER_PAGE : (page + 1) * HELP_PER_PAGE]
        ]
        rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
        first = (
            self.btn(plain_label(_lang, "back"), "DANGER", callback_data="help home")
            if private
            else self.btn(plain_label(_lang, "close"), "DANGER", callback_data="help close")
        )
        rows.append([first, self.btn("▷", "DANGER", callback_data=f"help page {(page + 1) % pages}")])
        return self.ikm(rows)
=======
        """Saari categories ek saath. back=topic: help text ke neeche."""
        # sudo button sirf sudo ko, owner button sirf owner ko
        hidden = {name for name, ok in (("sudo", sudo), ("owner", owner), ("uitext", owner)) if not ok}
        parts = list(HELP_PARTS.values())
        close = self.btn(label(_lang, "close"), "DANGER", callback_data="help close")
        if back:
            return self.ikm([[
                self.btn(label(_lang, "back"), "PRIMARY", callback_data="help back"), close,
            ]])

        # har category ka apna alag button, seedha help menu mein
        buttons = [
            self.btn(label(_lang, key, symbol), "SUCCESS" if cb == "new" else None, callback_data=f"help {cb}")
            for items in parts
            for cb, key, symbol in items
            if cb not in hidden
        ]
        rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
        last = [close]
        if private:
            last.insert(0, self.btn(label(_lang, "back"), "PRIMARY", callback_data="help home"))
        return self.ikm(rows + [last])
>>>>>>> c66cab2727bcef133053106b99abeff1a1d373b5

    def lang_markup(self, _lang: str) -> types.InlineKeyboardMarkup:
        langs = lang.get_languages()

        buttons = [
            self.btn(
                text=f"{'● ' if code == _lang else ''}{name} ({code})",
                callback_data=f"lang_change {code}",
            )
            for code, name in langs.items()
        ]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        return self.ikm(rows)

    def ping_markup(self, text: str) -> types.InlineKeyboardMarkup | None:
        if not config.SUPPORT_CHAT:
            return None
        return self.ikm([[self.btn(text=prefixed("✦", "support", text), url=config.SUPPORT_CHAT)]])

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.btn(
                        text=prefixed("▷", "play_now", _text), callback_data=f"controls force {chat_id} {item_id}"
                    )
                ]
            ]
        )

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool, page: int = 0, pages: int = 1
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        symbol = "▷" if playing else "‖"
        rows = [[self.btn(prefixed(symbol, "playing" if playing else "paused", _text), "PRIMARY", callback_data=f"controls {_action} {chat_id} q")]]
        if pages > 1:
            rows.append([
                self.btn(text="«", callback_data=f"q {(page - 1) % pages} {chat_id}"),
                self.btn(text=f"{page + 1} / {pages}", callback_data=f"q {page} {chat_id}"),
                self.btn(text="»", callback_data=f"q {(page + 1) % pages} {chat_id}"),
            ])
        rows.append([self.btn(label(lang_store.languages["en"], "edit_queue"), callback_data=f"qe open {chat_id} {page}")])
        return self.ikm(rows)

    def settings_markup(
        self, lang: dict, admin_only: bool, cmd_delete: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        def state(on):
            return "● On" if on else "○ Off"

        rows = [
            [self.btn(text=label(lang, key), callback_data="settings"), self.btn(text=value, callback_data=data)]
            for key, value, data in (
                ("play_mode", state(admin_only), "settings play"),
                ("cmd_delete", state(cmd_delete), "settings delete"),
                ("language", lang_codes.get(language, language), "language"),
            )
        ]
        rows.append([self.btn(text=label(lang, "more_settings"), callback_data="more")])
        rows.append([self.btn(text=label(lang, "chat_manager"), callback_data="mg open")])
        return self.ikm(rows)

    def start_key(
        self, lang: dict, private: bool = False
    ) -> types.InlineKeyboardMarkup:
        def framed(key: str) -> str:
            # owner ne /ui se text rakha ho to waise hi
            if key in lang_store.custom:
                return lang[key]
            return f"˹ {re.sub(r'^[^\w(]+', '', lang[key])} ˼"

        add_me = lang["add_me"] if "add_me" in lang_store.custom else f"✙ {re.sub(r'^[^\w(]+', '', lang['add_me'])} ✙"
        rows = [
            [self.btn(add_me, url=f"https://t.me/{app.username}?startgroup=true")],
            [self.btn(framed("help"), callback_data="help")],
        ]
        links = [self.btn(framed("support"), url=config.SUPPORT_CHAT)] if config.SUPPORT_CHAT else []
        if config.OWNER_USERNAME:
            links.append(self.btn(framed("developer"), url=f"https://t.me/{config.OWNER_USERNAME}"))
        if links:
            rows.append(links)
        if not private:
            rows.append([self.btn(label(lang, "language"), callback_data="language")])
        return self.ikm(rows)

    def mood_markup(self, moods: dict, user_id: int) -> types.InlineKeyboardMarkup:
        items = [self.btn(label, callback_data=f"mood {user_id} {key}") for key, (label, _) in moods.items()]
        return self.ikm([items[i : i + 2] for i in range(0, len(items), 2)])

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.btn(text="❐", copy_text=link),
                    self.btn(text="Youtube", url=link),
                ],
            ]
        )
