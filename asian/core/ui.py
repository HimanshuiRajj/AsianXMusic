"""Owner ki UI settings (DB mein). Env values default hain, /ui se badal sakte hain."""

import html

from asian import app, config, db, lang, logger
from asian.core import economy

# db key: config attribute
FIELDS = {
    "ui_font": "FONT_STYLE",
    "ui_colors": "BUTTON_COLORS",
    "ui_anim": "START_ANIMATION",
    "ui_thumb": "THUMB_GEN",
    "ui_name": "BOT_NAME",
    "ui_media": "START_IMG",
    "ui_animated": "START_ANIMATED",
    "ui_kind": "START_KIND",
    "ui_color_main": "COLOR_MAIN",
    "ui_color_other": "COLOR_OTHER",
    "ui_loading": "LOADING",
    "ui_theme": "THEME_COLOR",
    "ui_support": "SUPPORT_CHAT",
    "ui_channel": "SUPPORT_CHANNEL",
    "ui_backup": "BACKUP_CHAT",
    "ui_developer": "OWNER_USERNAME",
    "ui_card": "CARD_UI",
    **{f"ui_{name.lower()}": name for name in (
        "START_GROUP_IMG", "HELP_IMG", "PING_IMG", "STATS_IMG", "MOOD_IMG", "PLAYLIST_IMG", "DEFAULT_THUMB",
        "GAMES_IMG", "ECONOMY_IMG", "HACK_IMG", "CARD_IMG", "ROULETTE_IMG")},
}
_defaults: dict = {}


def apply_name(name: str) -> None:
    app.name = name or app.me.first_name
    app.mention = f'<a href="tg://user?id={app.id}">{html.escape(app.name)}</a>'


async def load() -> None:
    for key, attr in FIELDS.items():
        _defaults.setdefault(attr, getattr(config, attr))
        value = await db.get_setting(0, key)
        setattr(config, attr, _defaults[attr] if value is None else value)
    lang.custom = await db.get_setting(0, "ui_texts") or {}
    lang.apply_font()
    apply_name(config.BOT_NAME)
    economy.apply_rules(await db.get_setting(0, "game_rules") or {})


async def set_value(key: str, value) -> None:
    """value=None se env wali default wapas."""
    await db.set_setting(0, key, value)
    await load()
    logger.info("UI setting changed: %s", key)
