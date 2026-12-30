"""Queue mein daalne aur chalane ka ek hi raasta (play, playlist, platforms sab yahi use karte hain)."""

from pyrogram import types

from asian import app, config, db, queue, vc, yt
from asian.helpers import buttons, utils


async def enqueue(
    m: types.Message,
    sent: types.Message,
    chat_id: int,
    items: list,
    user: types.User,
    force: bool = False,
) -> None:
    """m = group ka message (lang + chat), chat_id = video chat."""
    if chat_id != m.chat.id:
        db.out_chat[chat_id] = m.chat.id

    items = [i for i in items if i]
    if not items:
        return await sent.edit_text(m.lang["play_not_found"].format(config.SUPPORT_CHAT or "#"))

    allowed = [i for i in items if i.duration_sec <= config.DURATION_LIMIT]
    if not allowed:
        return await sent.edit_text(m.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60))

    if allowed[0].video and chat_id not in db.video_calls:
        limit = await db.get_setting(0, "video_limit", config.VIDEO_STREAM_LIMIT)
        if len(db.video_calls) >= limit:
            return await sent.edit_text(m.lang["video_limit"])

    # plain str: user.mention ek Link object hai jo asdict() (queue save) mein fail hota hai
    mention = f'<a href="tg://user?id={user.id}">{utils.esc(user.first_name or "User")}</a>'
    for item in allowed:
        item.user = mention
        item.user_id = user.id

    free = config.QUEUE_LIMIT - queue.user_count(chat_id)
    if free <= 0 and not force:
        return await sent.edit_text(m.lang["play_queue_full"].format(config.QUEUE_LIMIT))

    first, rest = allowed[0], allowed[1:]
    first.message_id = sent.id
    await utils.play_log(m, sent.link, first.title, first.duration)

    busy = await db.get_call(chat_id) or bool(queue.get_queue(chat_id))
    if force:
        queue.force_add(chat_id, first)
        position = 0
    else:
        position = queue.add(chat_id, first)

    rest = rest[: max(config.QUEUE_LIMIT - queue.user_count(chat_id), 0)]
    listing = ""
    for item in rest:
        item.message_id = 0
        listing += f"<b>{queue.add(chat_id, item)}.</b> {utils.esc(item.title)}\n"

    if not force and (position != 0 or busy):
        await sent.edit_text(
            m.lang["play_queued"].format(position, first.url, utils.esc(first.title), first.duration, mention),
            reply_markup=buttons.play_queued(chat_id, first.id, m.lang["play_now"]),
        )
    else:
        if not first.file_path:
            await sent.edit_text(m.lang["play_downloading"])
            first.file_path = await yt.fetch(first)
        await vc.play_media(chat_id=chat_id, message=sent, media=first)

    if listing:
        await app.send_message(
            chat_id=m.chat.id,
            text=m.lang["playlist_queued"].format(len(rest))
            + f"<blockquote expandable>{listing[:1900]}</blockquote>",
        )
