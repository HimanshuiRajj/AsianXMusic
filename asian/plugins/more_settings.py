from pyrogram import filters, types

from asian import app, db, lang
from asian.helpers import buttons
from asian.helpers import admin_check
from asian.plugins.autoplay import _clear_auto

AUDIO = ["HIGH", "MEDIUM", "LOW", "STUDIO"]
VIDEO = ["HD_720p", "SD_480p", "SD_360p", "FHD_1080p"]

# key: (label, choices, default)
OPTIONS = {
    "search_mode": ("Search mode", ["direct", "inline"], "direct"),
    "autoplay": ("Autoplay", [False, True], False),
    "everyone_control": ("Everyone controls", [False, True], False),
    "cleanmode": ("Clean mode", [False, True], False),
    "voteskip": ("Vote skip", [False, True], False),
    "cooldown": ("Play cooldown (sec)", [0, 10, 30, 60], 0),
    "audio_quality": ("Audio", AUDIO, "HIGH"),
    "video_quality": ("Video", VIDEO, "HD_720p"),
}


async def _markup(chat_id: int) -> types.InlineKeyboardMarkup:
    rows = []
    for key, (label, _, default) in OPTIONS.items():
        value = await db.get_setting(chat_id, key, default)
        shown = {True: "● On", False: "○ Off"}.get(value, value)
        rows.append([buttons.btn(f"{label}: {shown}", callback_data=f"opt {key}")])
    rows.append([buttons.btn("❖ Chat manager", callback_data="mg open")])
    return types.InlineKeyboardMarkup(rows)


@app.on_callback_query(filters.regex(r"^(more$|opt )") & ~app.bl_users)
@lang.language()
@admin_check
async def _options(_, query: types.CallbackQuery):
    chat_id = query.message.chat.id
    if query.data.startswith("opt "):
        key = query.data.split()[1]
        _, choices, default = OPTIONS[key]
        current = await db.get_setting(chat_id, key, default)
        value = choices[(choices.index(current) + 1) % len(choices)]
        await db.set_setting(chat_id, key, value)
        if key == "autoplay" and not value:
            _clear_auto(chat_id)
    await query.answer()
    await query.edit_message_reply_markup(reply_markup=await _markup(chat_id))
