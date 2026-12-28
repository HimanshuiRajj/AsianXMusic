# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)

import asyncio
from pyrogram import enums, filters, types

from asian import app, config, db, lang
from asian.core import logbook
from asian.core.rich import keep_photo
from asian.core.style import fancy
from asian.helpers import buttons, utils


@app.on_message(filters.command(["help"]) & filters.private & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    uid = m.from_user.id if m.from_user else 0
    await utils.send_photo(
        m, config.HELP_IMG, keep_photo(m.lang["help_menu"]),
        buttons.help_markup(m.lang, sudo=uid in app.sudoers, owner=uid in app.owner, private=True),
    )


# akela emoji Telegram mein bada dikhta hai
FRAMES = ["🎧", "🎶", "⚡", "🔥", "💫", "🥀"]
_file_ids: dict[str, str] = {}


async def _intro(message: types.Message) -> None:
    """Chhota loading animation. Fail ho jaye to /start phir bhi chale."""
    try:
        await app.send_reaction(message.chat.id, message.id, "🔥")
    except Exception:
        pass
    try:
        frames = config.LOADING.split() or FRAMES
        msg = await message.reply_text(frames[0], quote=False)
        for frame in frames[1:]:
            await asyncio.sleep(0.6)
            await msg.edit_text(frame)
        await asyncio.sleep(0.3)
        await msg.delete()
    except Exception:
        pass


async def _send_start(message: types.Message, text: str, key, private: bool) -> None:
    media = config.START_IMG if private else config.START_GROUP_IMG
    path = media.split("?")[0].lower()
    custom = config.START_KIND if private else ""
    if custom == "video" or path.endswith(".mp4"):
        send, kind = message.reply_video, "video"
    elif custom != "photo" and private and config.START_ANIMATED:
        send, kind = message.reply_animation, "animation"
    else:
        send, kind = message.reply_photo, None
    if kind and config.RICH_UI:
        try:
            await (message.reply_video if kind == "video" else message.reply_animation)(media, quote=not private)
        except Exception:
            pass
        return await message.reply_text(text, reply_markup=key, quote=not private)
    try:
        sent = await send(_file_ids.get(media, media), caption=text, reply_markup=key, quote=not private)
        if kind and (file := getattr(sent, kind, None)):
            _file_ids[media] = file.file_id
    except Exception:
        # group mein GIF/photo band ho to sirf text
        await message.reply_text(text, reply_markup=key, quote=not private)


@app.on_message(filters.command(["start", "mstart"]))
@lang.language()
async def start(_, message: types.Message):
    if message.from_user.id in app.bl_users and message.from_user.id not in db.notified:
        db.notified.append(message.from_user.id)
        return await message.reply_text(message.lang["bl_user_notify"].format(config.SUPPORT_CHAT or "#"))
    if message.from_user.id in app.bl_users:
        return

    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    private = message.chat.type == enums.ChatType.PRIVATE
    _text = (
        message.lang["start_pm"].format(
            f'<a href="tg://user?id={message.from_user.id}">{utils.esc(fancy(message.from_user.first_name or ""))}</a>',
            utils.esc(app.name),
            config.SUPPORT_CHAT or "#",
        )
        if private
        else message.lang["start_gp"].format(utils.esc(app.name))
    )

    key = buttons.start_key(message.lang, private)
    if private and config.START_ANIMATION:
        await _intro(message)
    await _send_start(message, _text, key, private)

    user = message.from_user
    await logbook.log("start", (
        f"<b>▷ Bot start</b>\n<blockquote>{user.mention} · <code>{user.id}</code>\n"
        f"Chat: {'PM' if private else utils.esc(message.chat.title)} · <code>{message.chat.id}</code></blockquote>"
    ))
    if private:
        await db.add_user(user.id)
    else:
        await db.add_chat(message.chat.id)


@app.on_message(filters.command(["playmode", "mode", "settings", "setting"]) & filters.group & ~app.bl_users)
@lang.language()
async def settings(_, message: types.Message):
    admin_only = await db.get_play_mode(message.chat.id)
    cmd_delete = await db.get_cmd_delete(message.chat.id)
    _language = await db.get_lang(message.chat.id)
    await message.reply_text(
        text=message.lang["start_settings"].format(utils.esc(message.chat.title)),
        reply_markup=buttons.settings_markup(
            message.lang, admin_only, cmd_delete, _language, message.chat.id
        ),
        quote=True,
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(_, message: types.Message):
    if message.chat.type != enums.ChatType.SUPERGROUP:
        return await message.chat.leave()

    await asyncio.sleep(3)
    for member in message.new_chat_members:
        if member.id == app.id:
            await db.add_chat(message.chat.id)
