# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import os

from ntgcalls import (ConnectionNotFound, TelegramServerError,
                      RTMPStreamingUnsupported, ConnectionError,
                      TransportParseException)
from pyrogram.errors import (ChatSendMediaForbidden, ChatSendPhotosForbidden,
                             MessageIdInvalid)
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from asian import (app, config, db, lang, logger,
                   queue, thumb, userbot, yt)
from asian.helpers import Media, Track, buttons, utils


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self.switching = set()
        self.sleepers: dict = {}  # /sleep timers

    async def pause(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=True)
        try:
            return await client.pause(chat_id)
        except (ConnectionNotFound, exceptions.NotInCallError):
            await self.stop(chat_id)

    async def resume(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=False)
        try:
            return await client.resume(chat_id)
        except (ConnectionNotFound, exceptions.NotInCallError):
            await self.stop(chat_id)

    async def stop(self, chat_id: int) -> None:
        client = await db.get_assistant(chat_id)
        items = queue.get_queue(chat_id)
        queue.clear(chat_id)
        for item in items:
            self.cleanup(item)
        self.switching.discard(chat_id)
        if timer := self.sleepers.pop(chat_id, None):
            timer.cancel()
        await db.remove_call(chat_id)
        await db.set_loop(chat_id, 0)

        try:
            await client.leave_call(chat_id, close=False)
        except Exception:
            pass


    def cleanup(self, media) -> None:
        path = getattr(media, "file_path", None)
        if (
            config.AUTO_DOWNLOADS_CLEAR
            and path and path.startswith("downloads/")
            and not queue.in_use(path)
        ):
            try:
                os.remove(path)
            except OSError:
                pass

    async def play_media(
        self,
        chat_id: int,
        message: Message,
        media: Media | Track,
        seek_time: int = 0,
    ) -> bool | None:
        client = await db.get_assistant(chat_id)
        _lang = await lang.get_lang(chat_id)
        _thumb = (
            await thumb.generate(media)
            if isinstance(media, Track) and media.thumbnail
            else config.DEFAULT_THUMB
        ) if config.THUMB_GEN else None

        if not media.file_path:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT or "#"))
            media.message_id = 0
            return await self.play_next(chat_id, force=True)

        audio_q = await db.get_setting(db.out(chat_id), "audio_quality", "HIGH")
        video_q = await db.get_setting(db.out(chat_id), "video_quality", "HD_720p")
        stream = types.MediaStream(
            media_path=media.file_path,
            audio_parameters=types.AudioQuality[audio_q],
            video_parameters=types.VideoQuality[video_q],
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=(
                types.MediaStream.Flags.AUTO_DETECT
                if media.video
                else types.MediaStream.Flags.IGNORE
            ),
            ffmpeg_parameters=f"-ss {seek_time}" if seek_time > 1 and not media.live else None,
        )
        try:
            await client.play(
                chat_id=chat_id,
                stream=stream,
                config=types.GroupCallConfig(auto_start=False),
            )
            self.switching.discard(chat_id)
            if not seek_time:
                media.time = 1
                await db.add_call(chat_id)
                if media.video:
                    db.video_calls.add(chat_id)
                else:
                    db.video_calls.discard(chat_id)
                if getattr(media, "channel_name", None):
                    await db.add_top(chat_id, media.user_id, media.id, media.title)
                text = _lang["play_media"].format(
                    media.url,
                    utils.esc(media.title),
                    media.duration,
                    media.user,
                )
                keyboard = buttons.controls(chat_id)
                try:
                    if _thumb:
                        await message.edit_media(
                            media=InputMediaPhoto(
                                media=_thumb,
                                caption=text,
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        await message.edit_text(text, reply_markup=keyboard)
                except (ChatSendMediaForbidden, ChatSendPhotosForbidden, MessageIdInvalid):
                    if _thumb:
                        sent = await app.send_photo(
                            chat_id=db.out(chat_id),
                            photo=_thumb,
                            caption=text,
                            reply_markup=keyboard,
                        )
                    else:
                        sent = await app.send_message(
                            chat_id=db.out(chat_id),
                            text=text,
                            reply_markup=keyboard,
                        )
                    media.message_id = sent.id
                volume = await db.get_setting(db.out(chat_id), "volume", 100)
                if volume != 100:
                    try:
                        await client.change_volume_call(chat_id, volume)
                    except Exception:
                        pass
            return True
        except FileNotFoundError:
            await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT or "#"))
            media.message_id = 0
            await self.play_next(chat_id, force=True)
        except exceptions.NoActiveGroupCall:
            await self.stop(chat_id)
            await message.edit_text(_lang["error_no_call"])
        except exceptions.NoAudioSourceFound:
            await message.edit_text(_lang["error_no_audio"])
            media.message_id = 0
            await self.play_next(chat_id, force=True)
        except (ConnectionError, ConnectionNotFound, TelegramServerError,
                TransportParseException, TimeoutError):
            await self.stop(chat_id)
            await message.edit_text(_lang["error_tg_server"])
        except RTMPStreamingUnsupported:
            await self.stop(chat_id)
            await message.edit_text(_lang["error_rtmp"])


    async def skip(self, chat_id: int) -> None:
        """User ka skip: loop band karke agla gaana (warna wahi repeat hota)."""
        await db.set_loop(chat_id, 0)
        await self.play_next(chat_id)

    async def autoplay(self, chat_id: int, last) -> Track | None:
        """Queue khatam hone par milta-julta gaana, sirf jab koi sun raha ho."""
        if not isinstance(last, Track) or not last.channel_name or last.live:
            return None
        if not await db.get_setting(db.out(chat_id), "autoplay", False):
            return None
        try:
            client = await db.get_assistant(chat_id)
            if len(await client.get_participants(chat_id)) < 2:
                return None
        except Exception:
            return None
        history = queue.history[chat_id]
        history.append(last.id)
        for query in (f"{last.title} {last.channel_name}", f"{last.channel_name} songs"):
            for track in await yt.results(query, 10, last.video):
                if track.id in history or not 0 < track.duration_sec <= config.DURATION_LIMIT:
                    continue
                history.append(track.id)
                track.user, track.user_id = app.mention, app.id
                return track
        return None

    async def replay(self, chat_id: int) -> None:
        if not await db.get_call(chat_id):
            return

        media = queue.get_current(chat_id)
        _lang = await lang.get_lang(chat_id)
        msg = await app.send_message(chat_id=db.out(chat_id), text=_lang["play_again"])
        media.message_id = msg.id
        await self.play_media(chat_id, msg, media)


    async def play_next(self, chat_id: int, force: bool = False) -> None:
        if not force:
            if chat_id in self.switching:
                return
            self.switching.add(chat_id)

        try:
            if force:
                # kharab track ko loop mein baar baar mat chalao
                await db.set_loop(chat_id, 0)
            if loop := await db.get_loop(chat_id):
                await db.set_loop(chat_id, loop - 1)
                return await self.replay(chat_id)

            current = queue.get_current(chat_id)
            media = queue.get_next(chat_id)
            try:
                items = [i for i in (current, media) if i and i.message_id]
                if items:
                    await app.delete_messages(
                        chat_id=db.out(chat_id),
                        message_ids=[i.message_id for i in items],
                        revoke=True,
                    )
                    for i in items:
                        i.message_id = 0
            except Exception:
                pass

            if current and current is not media:
                self.cleanup(current)
            if not media and (media := await self.autoplay(chat_id, current)):
                queue.add(chat_id, media)
            if not media:
                return await self.stop(chat_id)

            _lang = await lang.get_lang(chat_id)
            msg = await app.send_message(chat_id=db.out(chat_id), text=_lang["play_next"])
            if not media.file_path:
                media.file_path = await yt.fetch(media)
                if not media.file_path:
                    await self.play_next(chat_id, force=True)
                    return await msg.edit_text(
                        _lang["error_no_file"].format(config.SUPPORT_CHAT or "#")
                    )

            media.message_id = msg.id
            await self.play_media(chat_id, msg, media)
        finally:
            if not force:
                self.switching.discard(chat_id)


    async def ping(self) -> float:
        pings = [client.ping for client in self.clients]
        return round(sum(pings) / len(pings), 2)


    async def decorators(self, client: PyTgCalls) -> None:
        @client.on_update()
        async def update_handler(_, update: types.Update) -> None:
            if isinstance(update, types.StreamEnded):
                if update.stream_type == types.StreamEnded.Type.AUDIO:
                    await self.play_next(update.chat_id)
            elif isinstance(update, types.ChatUpdate):
                if update.status in [
                    types.ChatUpdate.Status.KICKED,
                    types.ChatUpdate.Status.LEFT_GROUP,
                    types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
                ]:
                    await self.stop(update.chat_id)


    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("PyTgCalls client(s) started.")
