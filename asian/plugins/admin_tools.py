"""Sudo switches: maintenance, video limit/mode, autoend, per-chat reboot."""

from pyrogram import filters, types

from asian import app, db, lang, queue, vc
from asian.helpers import admin_check


async def _toggle(m: types.Message, key: str, choices: dict):
    state = m.command[1].lower() if len(m.command) == 2 else ""
    if state not in choices:
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} {'|'.join(choices)}"))
    await db.set_setting(0, key, choices[state])
    await m.reply_text(m.lang["done"])


ON_OFF = {"enable": True, "disable": False, "on": True, "off": False}


@app.on_message(filters.command(["maintenance"]) & app.sudoers)
@lang.language()
async def _maintenance(_, m: types.Message):
    await _toggle(m, "maintenance", ON_OFF)


@app.on_message(filters.command(["autoend"]) & app.sudoers)
@lang.language()
async def _autoend(_, m: types.Message):
    await _toggle(m, "autoend", ON_OFF)


@app.on_message(filters.command(["videomode"]) & app.sudoers)
@lang.language()
async def _videomode(_, m: types.Message):
    await _toggle(m, "video_mode", {"download": "download", "m3u8": "m3u8"})


@app.on_message(filters.command(["set_video_limit"]) & app.sudoers)
@lang.language()
async def _video_limit(_, m: types.Message):
    value = m.command[1].lower() if len(m.command) == 2 else ""
    if value != "disable" and not value.isdigit():
        return await m.reply_text(m.lang["usage"].format("/set_video_limit number|disable"))
    await db.set_setting(0, "video_limit", 0 if value == "disable" else int(value))
    await m.reply_text(m.lang["done"])


@app.on_message(filters.command(["reboot"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _reboot(_, m: types.Message):
    await vc.stop(m.chat.id)
    channel = await db.get_setting(m.chat.id, "channel")
    if channel:
        await vc.stop(channel)
    queue.clear(m.chat.id)
    await db.get_admins(m.chat.id, reload=True)
    await m.reply_text(m.lang["rebooted"])
