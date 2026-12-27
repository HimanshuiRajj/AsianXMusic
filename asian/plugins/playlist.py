"""Server playlist: save, dekho, chalao, delete."""

import html
import os

import aiohttp
from pyrogram import enums, filters, types

from asian import app, config, db, lang, logger, queue, yt
from asian.helpers import Track, utils
from asian.helpers._play import ensure_assistant
from asian.helpers._player import enqueue

from asian.helpers import buttons

B = buttons.btn


async def _carbon(text: str, user_id: int) -> str | None:
    """Optional: CARBON_API set ho to playlist ki image."""
    if not config.CARBON_API:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post(config.CARBON_API, json={"code": text}) as resp:
                resp.raise_for_status()
                path = f"cache/carbon{user_id}.jpg"
                with open(path, "wb") as f:
                    f.write(await resp.read())
                return path
    except Exception as ex:
        logger.warning("Carbon failed: %s", ex)


def _menu(owner: int) -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup([
        [B("▷ Audio", callback_data=f"pl play {owner} 0"), B("▷ Video", callback_data=f"pl play {owner} 1")],
    ])


@app.on_message(filters.command(["playlist"]) & ~app.bl_users)
@lang.language()
async def _playlist(_, m: types.Message):
    tracks = await db.get_playlist(m.from_user.id)
    if not tracks:
        return await m.reply_text(m.lang["playlist_empty"])
    lines = [f"{i}. {t['title']} ({t['duration']})" for i, t in enumerate(tracks.values(), 1)]
    text = html.escape("\n".join(lines)[:3500], quote=False)
    image = await _carbon("\n".join(lines[:17]), m.from_user.id)
    if image:
        await m.reply_photo(image, reply_markup=_menu(m.from_user.id))
        os.remove(image)
        return
    body = f"<blockquote expandable>{text}</blockquote>"
    # photo caption ki limit 1024 hai; lambi list sirf text mein
    if len("\n".join(lines).encode("utf-16-le")) // 2 <= 1024:
        return await utils.send_photo(m, config.PLAYLIST_IMG, body, _menu(m.from_user.id))
    await m.reply_text(body, reply_markup=_menu(m.from_user.id))


async def _delete_markup(user_id: int) -> types.InlineKeyboardMarkup:
    tracks = await db.get_playlist(user_id)
    rows = [[B(f"✕ {t['title']}", callback_data=f"pl del {tid}")] for tid, t in list(tracks.items())[:50]]
    rows.append([B("✕ Delete all", callback_data="pl clear")])
    return types.InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["delplaylist", "deleteplaylist"]) & ~app.bl_users)
@lang.language()
async def _delplaylist(_, m: types.Message):
    if m.chat.type != enums.ChatType.PRIVATE:
        return await m.reply_text(
            m.lang["pm_only"],
            reply_markup=types.InlineKeyboardMarkup([[B("PM", url=f"https://t.me/{app.username}")]]),
        )
    if not await db.get_playlist(m.from_user.id):
        return await m.reply_text(m.lang["playlist_empty"])
    await m.reply_text(m.lang["playlist_delete"], reply_markup=await _delete_markup(m.from_user.id))


@app.on_callback_query(filters.regex(r"^pl ") & ~app.bl_users)
@lang.language()
async def _playlist_cb(_, query: types.CallbackQuery):
    args = query.data.split()
    action, user = args[1], query.from_user
    chat = query.message.chat

    if action == "add":
        media = queue.get_current(int(args[2]))
        if not media or not getattr(media, "channel_name", None):
            return await query.answer(query.lang["playlist_only_yt"], show_alert=True)
        saved = await db.get_playlist(user.id)
        if media.id in saved:
            return await query.answer(query.lang["playlist_exists"], show_alert=True)
        if len(saved) >= config.SERVER_PLAYLIST_LIMIT:
            return await query.answer(query.lang["playlist_full"], show_alert=True)
        await db.save_track(user.id, media.id, media.title, media.duration)
        return await query.answer(query.lang["playlist_added"], show_alert=True)

    if action in ("del", "clear"):
        # delete sirf PM mein, apni hi playlist se
        if chat.type != enums.ChatType.PRIVATE:
            return await query.answer()
        if action == "del":
            await db.del_track(user.id, args[2])
        else:
            await db.clear_playlist(user.id)
        await query.answer(query.lang["done"])
        return await query.edit_message_reply_markup(reply_markup=await _delete_markup(user.id))

    # play
    if int(args[2]) != user.id:
        return await query.answer(query.lang["not_yours"], show_alert=True)
    if chat.type != enums.ChatType.SUPERGROUP:
        return await query.answer(query.lang["group_only"], show_alert=True)
    if await db.get_play_mode(chat.id) and user.id not in app.sudoers:
        if user.id not in await db.get_admins(chat.id) and not await db.is_auth(chat.id, user.id):
            return await query.answer(query.lang["user_no_perms"], show_alert=True)
    tracks = await db.get_playlist(user.id)
    if not tracks:
        return await query.answer(query.lang["playlist_empty"], show_alert=True)
    await query.answer()
    video = args[3] == "1" and config.VIDEO_PLAY
    items = [
        Track(
            id=tid, title=t["title"], duration=t["duration"], channel_name="YouTube",
            duration_sec=sum(int(x) * 60**i for i, x in enumerate(reversed(t["duration"].split(":")))),
            url=yt.base + tid, video=video, view_count="",
        )
        for tid, t in list(tracks.items())[: config.PLAYLIST_LIMIT]
    ]
    sent = await app.send_message(chat.id, query.lang["playlist_fetch"])
    message = query.message
    message.lang, message.from_user = query.lang, user
    if not await ensure_assistant(message, chat.id):
        return await sent.delete()
    await enqueue(message, sent, chat.id, items, user)
