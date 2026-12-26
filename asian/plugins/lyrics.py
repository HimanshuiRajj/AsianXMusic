import html

import aiohttp
from pyrogram import filters, types

from asian import app, config, lang


@app.on_message(filters.command(["lyrics", "lyric"]) & ~app.bl_users)
@lang.language()
async def _lyrics(_, m: types.Message):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["usage"].format("/lyrics gaane ka naam"))
    query = " ".join(m.command[1:])
    sent = await m.reply_text(m.lang["play_searching"])
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(config.LYRICS_API, params={"q": query}) as resp:
                resp.raise_for_status()
                results = await resp.json()
    except Exception:
        return await sent.edit_text(m.lang["lyrics_not_found"])

    song = next((r for r in results if r.get("plainLyrics")), None)
    if not song:
        return await sent.edit_text(m.lang["lyrics_not_found"])

    title = html.escape(f"{song.get('trackName')} - {song.get('artistName')}")
    body = html.escape(song["plainLyrics"][:3500])
    await sent.edit_text(f"<b>{title}</b>\n<blockquote expandable>{body}</blockquote>")
