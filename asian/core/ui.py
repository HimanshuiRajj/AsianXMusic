"""Owner ki UI settings (DB mein). Env values default hain, /ui se badal sakte hain."""

import html

from asian import app, config, db, lang, logger

# db key: config attribute
FIELDS = {
    "ui_font": "FONT_STYLE",
    "ui_colors": "BUTTON_COLORS",
    "ui_anim": "START_ANIMATION",
    "ui_thumb": "THUMB_GEN",
    "ui_name": "BOT_NAME",
    "ui_media": "START_IMG",
    "ui_animated": "START_ANIMATED",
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
    lang.apply_font()
    apply_name(config.BOT_NAME)


async def set_value(key: str, value) -> None:
    """value=None se env wali default wapas."""
    await db.set_setting(0, key, value)
    await load()
    logger.info("UI setting changed: %s", key)
