"""/song, /video: YouTube se file download karke bhejna."""

import asyncio
import uuid
from pathlib import Path

import yt_dlp
from pyrogram import filters, types

from asian import app, config, lang, logger, yt
from asian.helpers import buttons
from asian.helpers import utils

QUALITY = {
    "a": {"High": "bestaudio[ext=m4a]/bestaudio", "Low": "worstaudio[ext=m4a]/worstaudio"},
    "v": {q: f"bestvideo[height<=?{q[:-1]}][ext=mp4]+bestaudio[ext=m4a]/best[height<=?{q[:-1]}]"
          for q in ("720p", "480p", "360p")},
}
busy = asyncio.Semaphore(3)


@app.on_message(filters.command(["song", "video", "vsong"]) & ~app.bl_users)
@lang.language()
async def _song(_, m: types.Message):
    url = utils.get_url(m)
    query = url or " ".join(m.command[1:])
    if not query or (url and not yt.valid(url)):
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} song name or YouTube link"))
    sent = await m.reply_text(m.lang["play_searching"])
    track = await yt.search(query, sent.id)
    if not track:
        return await sent.edit_text(m.lang["song_not_found"])
    if track.live or track.duration_sec > config.SONG_DURATION_LIMIT:
        return await sent.edit_text(m.lang["play_duration_limit"].format(config.SONG_DURATION_LIMIT // 60))

    kind = "a" if m.command[0] == "song" else "v"
    rows = [[
        buttons.btn(name, callback_data=f"song {kind} {name} {track.id} {m.from_user.id}")
        for name in QUALITY[kind]
    ]]
    await sent.edit_text(
        f"<b>{utils.esc(track.title)}</b> ({track.duration})", reply_markup=types.InlineKeyboardMarkup(rows)
    )


def _download(video_id: str, kind: str, quality: str) -> tuple[str, dict]:
    stem = f"downloads/song_{uuid.uuid4().hex[:10]}"
    opts = {
        "outtmpl": stem + ".%(ext)s", "quiet": True, "no_warnings": True, "noplaylist": True,
        "format": QUALITY[kind][quality], "cookiefile": yt.get_cookies(),
        "remote_components": ["ejs:github"],
    }
    if kind == "v":
        opts["merge_output_format"] = "mp4"
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(yt.base + video_id)
    path = next(p for p in Path("downloads").glob(Path(stem).name + ".*"))
    return str(path), info


@app.on_callback_query(filters.regex(r"^song ") & ~app.bl_users)
@lang.language()
async def _song_cb(_, query: types.CallbackQuery):
    _cmd, kind, quality, video_id, user_id = query.data.split()
    if int(user_id) != query.from_user.id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    await query.answer()
    await query.edit_message_text(query.lang["play_downloading"])
    chat_id = query.message.chat.id
    path = None
    try:
        async with busy:
            path, info = await asyncio.to_thread(_download, video_id, kind, quality)
        if kind == "a":
            await app.send_audio(
                chat_id, path, title=info.get("title"), performer=info.get("uploader"),
                duration=int(info.get("duration") or 0),
            )
        else:
            await app.send_video(
                chat_id, path, caption=info.get("title"),
                duration=int(info.get("duration") or 0), supports_streaming=True,
            )
        try:
            await query.message.delete()
        except Exception:
            pass  # file ja chuki hai, ise failure mat dikhao
    except Exception as ex:
        logger.warning("Song download failed: %s", ex)
        await query.edit_message_text(query.lang["play_error"].format(type(ex).__name__))
    finally:
        if path:
            Path(path).unlink(missing_ok=True)
