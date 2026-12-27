# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import asyncio
import time

from pyrogram import enums, errors, types

from asian import app, config, db, logger, queue, yt
from asian.helpers import utils
from asian.helpers._chat import resolve_chat


async def ensure_assistant(m: types.Message, chat_id: int) -> bool:
    """Assistant ko video chat wale chat mein lao. False = error bhej diya gaya."""
    if chat_id not in db.active_calls:
        client = await db.get_client(chat_id)
        try:
            member = await app.get_chat_member(chat_id, client.id)
            if member.status in [
                enums.ChatMemberStatus.BANNED,
                enums.ChatMemberStatus.RESTRICTED,
            ]:
                try:
                    await app.unban_chat_member(
                        chat_id=chat_id, user_id=client.id
                    )
                except Exception:
                    return not await m.reply_text(
                        m.lang["play_banned"].format(
                            app.name,
                            client.id,
                            client.mention,
                            f"@{client.username}" if client.username else None,
                        )
                    )
        except errors.ChatAdminRequired:
            return not await m.reply_text(m.lang["admin_required"])
        except errors.UserNotParticipant:
            chat = m.chat if chat_id == m.chat.id else await app.get_chat(chat_id)
            if chat.username:
                invite_link = chat.username
            else:
                try:
                    invite_link = (await app.get_chat(chat_id)).invite_link
                    if not invite_link:
                        invite_link = await app.export_chat_invite_link(chat_id)
                except errors.ChatAdminRequired:
                    return not await m.reply_text(m.lang["admin_required"])
                except Exception as ex:
                    return not await m.reply_text(
                        m.lang["play_invite_error"].format(type(ex).__name__)
                    )

            umm = await m.reply_text(m.lang["play_invite"].format(app.name))
            await asyncio.sleep(2)
            try:
                await client.join_chat(invite_link)
            except errors.UserAlreadyParticipant:
                pass
            except errors.InviteRequestSent:
                await asyncio.sleep(2)
                try:
                    await app.approve_chat_join_request(chat_id, client.id)
                except errors.HideRequesterMissing:
                    pass
                except Exception as ex:
                    return not await umm.edit_text(
                        m.lang["play_invite_error"].format(type(ex).__name__)
                    )
            except Exception as ex:
                logger.error(f"Error joining chat - {chat_id}: {ex}")
                return not await umm.edit_text(
                    m.lang["play_invite_error"].format(type(ex).__name__)
                )

            await umm.delete()

    return True


_last_play: dict = {}  # (chat, user) -> aakhri /play ka time


def checkUB(play):
    async def wrapper(_, m: types.Message):
        if not m.from_user:
            return await m.reply_text(m.lang["play_user_invalid"])

        if m.chat.type != enums.ChatType.SUPERGROUP:
            await m.reply_text(m.lang["play_chat_invalid"])
            return await app.leave_chat(m.chat.id)

        chat_id = await resolve_chat(m)
        if not chat_id:
            return await m.reply_text(m.lang["channel_not_set"])

        command = m.command[0].lower()
        args = m.command[1:]
        flags = {a for a in args if a in ("-f", "-v")}
        query = " ".join(a for a in args if a not in flags)
        url = utils.get_url(m)
        if not query and not url and not m.reply_to_message:
            return await m.reply_text(m.lang["play_usage"])

        force = command.endswith("force") or "-f" in flags
        video = (command.removeprefix("c").startswith("v") or "-v" in flags) and config.VIDEO_PLAY
        if url and yt.invalid(url):
            return await m.reply_text(m.lang["play_not_found"].format(config.SUPPORT_CHAT or "#"))

        if await db.get_play_mode(m.chat.id) or force:
            if (
                m.from_user.id not in await db.get_admins(m.chat.id)
                and not await db.is_auth(m.chat.id, m.from_user.id)
                and m.from_user.id not in app.sudoers
            ):
                return await m.reply_text(m.lang["play_admin"])

        if wait := await db.get_setting(m.chat.id, "cooldown", 0):
            uid, now = m.from_user.id, time.monotonic()
            left = wait - (now - _last_play.get((m.chat.id, uid), -wait))
            if left > 0 and uid not in app.sudoers and uid not in await db.get_admins(m.chat.id) \
                    and not await db.is_auth(m.chat.id, uid):
                return await m.reply_text(f"⏳ {int(left) + 1}s baad dobara play karo.")
            _last_play[(m.chat.id, uid)] = now

        if not await ensure_assistant(m, chat_id):
            return

        if await db.get_cmd_delete(m.chat.id):
            try:
                await m.delete()
            except Exception:
                pass

        return await play(_, m, chat_id, force, video, url, query)

    return wrapper
