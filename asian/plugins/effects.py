"""/speed, /eq, /history"""

import html

from pyrogram import filters, types

from asian import app, db, lang, queue, vc, yt
from asian.core.effects import PRESETS, SPEEDS
from asian.helpers import can_manage_vc
from asian.helpers._chat import with_chat


async def _restart_here(m: types.Message) -> None:
    """Naye filter ke saath maujooda jagah se dobara chalao."""
    media = queue.get_current(m.target)
    if not media or media.video or media.live or not await db.get_call(m.target):
        return
    position = max(int(media.time), 1)
    sent = await m.reply_text("Lag raha hai...")
    paused = not await db.playing(m.target)
    if await vc.play_media(m.target, sent, media, position):
        media.time = position
        if paused:
            await vc.pause(m.target)
        await sent.delete()


@app.on_message(filters.command(["speed", "cspeed"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _speed(_, m: types.Message):
    try:
        value = round(float(m.command[1].lower().rstrip("x")), 2)
    except (IndexError, ValueError):
        value = None
    if value is None or not SPEEDS[0] <= value <= SPEEDS[1]:
        now = await db.get_setting(db.out(m.target), "speed", 1.0)
        return await m.reply_text(f"Speed abhi <b>{now}x</b>\n<code>/speed 0.5</code> se <code>2</code> tak (sirf audio).")
    await db.set_setting(db.out(m.target), "speed", value)
    await m.reply_text(f"Speed: <b>{value}x</b>")
    await _restart_here(m)


@app.on_message(filters.command(["eq", "ceq"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
@with_chat
async def _eq(_, m: types.Message):
    name = m.command[1].lower() if len(m.command) > 1 else ""
    if name not in PRESETS:
        now = await db.get_setting(db.out(m.target), "eq", "off")
        return await m.reply_text(f"EQ abhi <b>{now}</b>\n<code>/eq {' | '.join(PRESETS)}</code> (sirf audio)")
    await db.set_setting(db.out(m.target), "eq", name)
    await m.reply_text(f"EQ: <b>{name}</b>")
    await _restart_here(m)


@app.on_message(filters.command(["history", "recent"]) & ~app.bl_users)
@lang.language()
async def _history(_, m: types.Message):
    if not m.from_user:
        return
    tracks = await db.get_history(m.from_user.id)
    if not tracks:
        return await m.reply_text(m.lang["list_empty"])
    lines = "\n".join(
        f'<b>{i}.</b> <a href="{yt.base}{t["id"]}">{html.escape(t["title"] or "Track")}</a>'
        for i, t in enumerate(reversed(tracks), 1)
    )
    await m.reply_text(f"<b>Recently played</b>\n<blockquote expandable>{lines}</blockquote>")
