"""/now /volume /mute /unmute /replay /remove /move /clearqueue /autoplay"""

from pyrogram import filters, types

from asian import app, db, lang, queue, vc
from asian.helpers import admin_check, buttons, can_manage_vc, utils
from asian.helpers._chat import with_chat


def _cmd(*names: str):
    return filters.command([*names, *(f"c{n}" for n in names)]) & filters.group & ~app.bl_users


async def _active(m: types.Message) -> bool:
    if await db.get_call(m.target) and queue.get_current(m.target):
        return True
    await m.reply_text(m.lang["not_playing"])
    return False


@app.on_message(_cmd("now", "np"))
@lang.language()
@with_chat
async def _now(_, m: types.Message):
    if not await _active(m):
        return
    media = queue.get_current(m.target)
    total = utils.format_duration(media.duration_sec) if media.duration_sec else "LIVE"
    await m.reply_text(
        m.lang["now_card"].format(
            media.url, utils.esc(media.title), utils.format_duration(media.time),
            utils.bar(media.time, media.duration_sec), total, media.user,
        ),
        reply_markup=buttons.controls(m.target),
    )


@app.on_message(_cmd("volume", "vol"))
@lang.language()
@can_manage_vc
@with_chat
async def _volume(_, m: types.Message):
    if len(m.command) != 2 or not m.command[1].isdigit() or not 1 <= int(m.command[1]) <= 200:
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} 1-200"))
    if not await _active(m):
        return
    value = int(m.command[1])
    client = await db.get_assistant(m.target)
    try:
        await client.change_volume_call(m.target, value)
    except Exception as ex:
        return await m.reply_text(m.lang["play_error"].format(type(ex).__name__))
    await db.set_setting(db.out(m.target), "volume", value)
    await m.reply_text(m.lang["volume_set"].format(value))


@app.on_message(_cmd("mute", "unmute"))
@lang.language()
@can_manage_vc
@with_chat
async def _mute(_, m: types.Message):
    if not await _active(m):
        return
    mute = not m.command[0].lower().endswith("unmute")
    client = await db.get_assistant(m.target)
    try:
        await (client.mute if mute else client.unmute)(m.target)
    except Exception as ex:
        return await m.reply_text(m.lang["play_error"].format(type(ex).__name__))
    await m.reply_text(m.lang["muted" if mute else "unmuted"].format(m.from_user.mention))


@app.on_message(_cmd("replay"))
@lang.language()
@can_manage_vc
@with_chat
async def _replay(_, m: types.Message):
    if not await _active(m):
        return
    queue.get_current(m.target).user = m.from_user.mention
    await vc.replay(m.target)


@app.on_message(_cmd("remove"))
@lang.language()
@can_manage_vc
@with_chat
async def _remove(_, m: types.Message):
    if len(m.command) != 2 or not m.command[1].isdigit():
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} position"))
    item = queue.remove_at(m.target, int(m.command[1]))
    if not item:
        return await m.reply_text(m.lang["skip_invalid"])
    vc.cleanup(item)
    await m.reply_text(m.lang["removed"].format(utils.esc(item.title)))


@app.on_message(_cmd("move"))
@lang.language()
@can_manage_vc
@with_chat
async def _move(_, m: types.Message):
    args = m.command[1:]
    if len(args) != 2 or not all(a.isdigit() for a in args):
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} from to"))
    item = queue.move(m.target, int(args[0]), int(args[1]))
    if not item:
        return await m.reply_text(m.lang["skip_invalid"])
    await m.reply_text(m.lang["moved"].format(utils.esc(item.title), int(args[1])))


@app.on_message(_cmd("clearqueue"))
@lang.language()
@can_manage_vc
@with_chat
async def _clear(_, m: types.Message):
    items = queue.clear_upcoming(m.target)
    for item in items:
        vc.cleanup(item)
    await m.reply_text(m.lang["queue_cleared"].format(len(items)))


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
@admin_check
async def _autoplay(_, m: types.Message):
    state = m.command[1].lower() if len(m.command) == 2 else ""
    if state not in ("on", "off"):
        return await m.reply_text(m.lang["usage"].format("/autoplay on|off"))
    await db.set_setting(m.chat.id, "autoplay", state == "on")
    await m.reply_text(m.lang[f"autoplay_{state}"])
