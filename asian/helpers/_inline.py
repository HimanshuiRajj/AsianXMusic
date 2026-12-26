# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


from pyrogram import enums, types

from asian import app, config, lang
from asian.core.lang import lang_codes


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self.ikb = types.InlineKeyboardButton

    def btn(self, text: str, color: str = None, **kwargs) -> types.InlineKeyboardButton:
        """color: PRIMARY (neela), SUCCESS (hara), DANGER (laal). Purane app mein normal dikhta hai."""
        if color and config.BUTTON_COLORS:
            kwargs["style"] = enums.ButtonStyle[color]
        return self.ikb(text=text, **kwargs)

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.ikb(text=text, callback_data=f"cancel_dl")]])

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
                [self.ikb(text=status, callback_data=f"controls status {chat_id}")]
            )
        elif timer:
            keyboard.append(
                [self.ikb(text=timer, callback_data=f"controls status {chat_id}")]
            )

        if not remove:
            keyboard.append(
                [
                    self.btn("▶", "SUCCESS", callback_data=f"controls resume {chat_id}"),
                    self.btn("⏸", "PRIMARY", callback_data=f"controls pause {chat_id}"),
                    self.btn("🔁", None, callback_data=f"controls replay {chat_id}"),
                    self.btn("⏭", "PRIMARY", callback_data=f"controls skip {chat_id}"),
                    self.btn("⏹", "DANGER", callback_data=f"controls stop {chat_id}"),
                ]
            )
            keyboard.append([self.ikb(text="➕ Playlist", callback_data=f"pl add {chat_id}")])
        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict, back: bool = False, sudo: bool = False
    ) -> types.InlineKeyboardMarkup:
        if back:
            rows = [
                [
                    self.btn(_lang["back"], "PRIMARY", callback_data="help back"),
                    self.btn(_lang["close"], "DANGER", callback_data="help close"),
                ]
            ]
        else:
            cbs = ["admins", "auth", "blist", "lang", "ping", "play", "queue", "stats", "sudo", "extra", "owner", "channel", "new"]
            buttons = [
                self.btn(_lang[f"help_{i}"], "SUCCESS" if cb == "new" else None, callback_data=f"help {cb}")
                for i, cb in enumerate(cbs)
                # sudo/owner wale page aam users ko mat dikhao
                if sudo or cb not in ("sudo", "owner")
            ]
            rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
            rows.append([self.btn(_lang["close"], "DANGER", callback_data="help close")])

        return self.ikm(rows)

    def lang_markup(self, _lang: str) -> types.InlineKeyboardMarkup:
        langs = lang.get_languages()

        buttons = [
            self.ikb(
                text=f"{name} ({code}) {'✔️' if code == _lang else ''}",
                callback_data=f"lang_change {code}",
            )
            for code, name in langs.items()
        ]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        return self.ikm(rows)

    def ping_markup(self, text: str) -> types.InlineKeyboardMarkup | None:
        if not config.SUPPORT_CHAT:
            return None
        return self.ikm([[self.ikb(text=text, url=config.SUPPORT_CHAT)]])

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=_text, callback_data=f"controls force {chat_id} {item_id}"
                    )
                ]
            ]
        )

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        return self.ikm(
            [[self.ikb(text=_text, callback_data=f"controls {_action} {chat_id} q")]]
        )

    def settings_markup(
        self, lang: dict, admin_only: bool, cmd_delete: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=lang["play_mode"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=admin_only, callback_data="settings play"),
                ],
                [
                    self.ikb(
                        text=lang["cmd_delete"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=cmd_delete, callback_data="settings delete"),
                ],
                [
                    self.ikb(
                        text=lang["language"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=lang_codes.get(language, language), callback_data="language"),
                ],
                [self.ikb(text=lang["more_settings"], callback_data="more")],
            ]
        )

    def start_key(
        self, lang: dict, private: bool = False
    ) -> types.InlineKeyboardMarkup:
        rows = [
            [
                self.btn(
                    lang["add_me"], "SUCCESS",
                    url=f"https://t.me/{app.username}?startgroup=true",
                )
            ],
            [self.btn(lang["help"], "PRIMARY", callback_data="help")],
        ]
        links = [
            self.ikb(text=lang[key], url=url)
            for key, url in (("support", config.SUPPORT_CHAT), ("channel", config.SUPPORT_CHANNEL))
            if url
        ]
        if links:
            rows.append(links)
        if private:
            if config.SOURCE_URL:
                rows.append([self.ikb(text=lang["source"], url=config.SOURCE_URL)])
        else:
            rows.append([self.ikb(text=lang["language"], callback_data="language")])
        return self.ikm(rows)

    def mood_markup(self, moods: dict, user_id: int) -> types.InlineKeyboardMarkup:
        items = [self.btn(label, callback_data=f"mood {user_id} {key}") for key, (label, _) in moods.items()]
        return self.ikm([items[i : i + 2] for i in range(0, len(items), 2)])

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text="❐", copy_text=link),
                    self.ikb(text="Youtube", url=link),
                ],
            ]
        )
