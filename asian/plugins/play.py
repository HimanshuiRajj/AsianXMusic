# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)

from pyrogram import StopPropagation, filters, types

from asian import app, config, db, lang, logger, platforms, queue, tg, yt
from asian.helpers import buttons
from asian.core import radio
from asian.helpers import Media, utils
from asian.helpers._play import checkUB
from asian.helpers._player import enqueue

PLAY = ["play", "playforce", "vplay", "vplayforce", "cplay", "cplayforce", "cvplay", "cvplayforce",
        "stream", "cstream", "streamforce", "radio"]


@app.on_message(filters.command(PLAY) & filters.group & ~app.bl_users)
@lang.language()
@checkUB
async def play_hndlr(_, m: types.Message, chat_id: int, force: bool, video: bool, url: str | None, query: str):
    if m.command[0].lower() == "radio":
        # radio poore chat ki setting badalta hai, isliye sirf admin
        uid = m.from_user.id
        if uid not in app.sudoers and uid not in await db.get_admins(m.chat.id):
            return await m.reply_text(m.lang["user_no_perms"])
        await db.set_setting(m.chat.id, "autoplay", True)
    sent = await m.reply_text(m.lang["play_searching"])
    replied = m.reply_to_message
    is_stream = "stream" in m.command[0]
    items: list = []

    try:
        if replied and tg.get_media(replied):
            setattr(sent, "lang", m.lang)
            items = [await tg.download(replied, sent)]

        elif url and not yt.valid(url) and (is_stream or not (platforms.find(url) or "soundcloud.com" in url)):
            item = await tg.process_m3u8(url, sent.id, video)
            item.live = True
            items = [item]

        elif url and "soundcloud.com" in url:
            info = await yt.stream_url(url)
            if info:
                secs = int(info.get("duration") or 0)
                items = [Media(
                    id=str(info["id"]), title=(info.get("title") or "SoundCloud")[:25], url=url,
                    duration=utils.format_duration(secs), duration_sec=secs, file_path=info["url"],
                )]

        elif url and (platform := platforms.find(url)):
            queries = await platform.queries(url, config.PLAYLIST_LIMIT)
            items = await platforms.search_all(yt, queries, sent.id, video)

        elif url and "list=" in url:
            await sent.edit_text(m.lang["playlist_fetch"])
            items = await yt.playlist(config.PLAYLIST_LIMIT, m.from_user.mention, url, video)
            if not items:
                return await sent.edit_text(m.lang["playlist_error"])

        elif url:
            items = [await yt.search(url, sent.id, video=video, live=True)]

        elif query:
            mode = await db.get_setting(m.chat.id, "search_mode", "direct")
            if mode == "inline" and not force:
                results = await yt.results(query, 5, video)
                if results:
                    return await sent.edit_text(
                        m.lang["pick_track"],
                        reply_markup=_pick_markup(results, m.from_user.id, chat_id, video),
                    )
            items = [await yt.search(query, sent.id, video=video)]

        else:
            return await sent.edit_text(m.lang["play_usage"])
    except StopPropagation:
        raise  # tg.download ne apna error bhej diya hai
    except Exception as ex:
        logger.warning("Play failed: %s: %s", type(ex).__name__, ex)
        return await sent.edit_text(m.lang["play_error"].format(type(ex).__name__))

    await enqueue(m, sent, chat_id, items, m.from_user, force)
    if m.command[0].lower() == "radio" and (current := queue.get_current(chat_id)):
        await radio.refill(chat_id, seed=current)


def _pick_markup(results, user_id: int, chat_id: int, video: bool):
    rows = [
        [buttons.btn(
            text=f"{t.title} ({t.duration})",
            callback_data=f"pick {user_id} {t.id} {chat_id} {int(video)}",
        )]
        for t in results
    ]
    return types.InlineKeyboardMarkup(rows)


@app.on_callback_query(filters.regex(r"^pick ") & ~app.bl_users)
@lang.language()
async def _pick(_, query: types.CallbackQuery):
    _cmd, user_id, track_id, chat_id, video = query.data.split()
    if int(user_id) not in (0, query.from_user.id):
        return await query.answer(query.lang["not_yours"], show_alert=True)
    here = query.message.chat.id
    if int(chat_id) != here and await db.get_setting(here, "channel") != int(chat_id):
        return await query.answer(query.lang["not_yours"], show_alert=True)
    if int(user_id) == 0 and await db.get_play_mode(query.message.chat.id):
        uid = query.from_user.id
        if (uid not in app.sudoers and uid not in await db.get_admins(query.message.chat.id)
                and not await db.is_auth(query.message.chat.id, uid)):
            return await query.answer(query.lang["user_no_perms"], show_alert=True)
    await query.answer()
    sent = await query.edit_message_text(query.lang["play_searching"])
    message = query.message
    message.lang, message.from_user = query.lang, query.from_user
    track = await yt.search(yt.base + track_id, sent.id, video=bool(int(video)), live=True)
    await enqueue(message, sent, int(chat_id), [track], query.from_user)
