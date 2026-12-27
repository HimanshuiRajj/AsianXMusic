# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import json
from functools import wraps
from pathlib import Path

from pyrogram import errors

from asian import config, db, logger
from asian.core.style import UNSTYLED, style

lang_codes = {
    "ar": "العربية",
    "de": "Deutsch",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "hi": "हिन्दी",
    "ja": "日本語",
    "my": "မြန်မာဘာသာ",
    "pa": "ਪੰਜਾਬੀ",
    "pt": "Português",
    "ru": "Русский",
    "tr": "Türkçe",
    "zh": "中文"
}


class Language:
    """
    Language class for managing multilingual support using JSON language files.
    """

    def __init__(self):
        self.lang_codes = lang_codes
        self.lang_dir = Path(__file__).resolve().parent.parent / "locales"
        self.languages = self.load_files()

    def load_files(self):
        languages = {}
        lang_files = {file.stem: file for file in self.lang_dir.glob("*.json")}
        for lang_code, lang_file in lang_files.items():
            with open(lang_file, "r", encoding="utf-8") as file:
                languages[lang_code] = json.load(file)
        for code, strings in languages.items():
            languages[code] = {**languages["en"], **strings}
        self.plain = dict(languages)
        self.plain_en = self.plain["en"]
        languages = {code: self._styled(strings) for code, strings in self.plain.items()}
        self.base = dict(languages)
        self.custom: dict = {}
        logger.info(f"Loaded languages: {', '.join(languages.keys())}")
        return languages

    def _styled(self, strings: dict) -> dict:
        return {k: v if k in UNSTYLED else style(v, config.FONT_STYLE) for k, v in strings.items()}

    def apply_font(self) -> None:
        """UI manager se font badalne par bina restart ke lagao."""
        # /ui se badla text har language par lagta hai
        for code, strings in self.plain.items():
            self.base[code] = self._styled(strings)
            self.languages[code] = {**self.base[code], **self.custom}

    async def get_lang(self, chat_id: int) -> dict:
        lang_code = await db.get_lang(chat_id)
        return self.languages.get(lang_code, self.languages["en"])

    def get_languages(self) -> dict:
        files = {f.stem for f in self.lang_dir.glob("*.json")}
        return {code: self.lang_codes[code] for code in sorted(files) if code in self.lang_codes}

    def language(self):
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                fallen = next(
                    (
                        arg
                        for arg in args
                        if hasattr(arg, "chat") or hasattr(arg, "message")
                    ),
                    None,
                )
                if fallen is None:
                    return await func(*args, **kwargs)

                if not fallen.from_user:
                    # anonymous admin: chup rehne ke bajaye batao kyun nahi chala
                    if getattr(fallen, "command", None):
                        code = await db.get_lang(fallen.chat.id)
                        await fallen.reply_text(self.languages.get(code, self.languages["en"]).get("play_user_invalid", self.plain_en["play_user_invalid"]))
                    return

                if hasattr(fallen, "chat"):
                    chat = fallen.chat
                elif hasattr(fallen, "message"):
                    chat = fallen.message.chat

                if not chat: return

                if chat.id in db.blacklisted:
                    logger.info(f"Chat {chat.id} is blacklisted, leaving...")
                    return await chat.leave()

                lang_code = await db.get_lang(chat.id)
                lang_dict = self.languages.get(lang_code, self.languages["en"])

                setattr(fallen, "lang", lang_dict)
                try:
                    return await func(*args, **kwargs)
                except (errors.FloodWait, errors.SlowmodeWait):
                    return
                except (
                    errors.ChannelInvalid, errors.ChannelPrivate,
                    errors.MessageIdInvalid, errors.MessageNotModified,
                ):
                    return
                except (
                    errors.Forbidden, errors.exceptions.Forbidden,
                    errors.ChatWriteForbidden, errors.exceptions.ChatWriteForbidden,
                ):
                    return

            return wrapper

        return decorator
