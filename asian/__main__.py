# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import asyncio
import signal
import importlib

from pyrogram import types

from asian import (vc, app, config, db, logger,
                   stop, tasks, thumb, userbot, yt)
from asian.core import health, logbook, persist, ui
from asian.plugins import all_modules


async def idle():
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop_event.set)
    except NotImplementedError:
        def handler(sig, frame):
            loop.call_soon_threadsafe(stop_event.set)

        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)

    await stop_event.wait()

MEMBER = {
    "play": "🎵 Play audio", "vplay": "🎬 Play video", "mood": "🎭 Songs by mood", "now": "🎧 Current track",
    "queue": "📜 Upcoming tracks", "id": "◉ User and chat ID", "info": "✦ User info", "song": "📥 Download a song", "lyrics": "📝 Find lyrics", "history": "🕘 Recently played",
    "playlist": "💾 Your saved songs", "doctor": "🩺 Fix playback problems", "help": "📖 All commands",
}
ADMIN = {
    "pause": "⏸ Pause", "resume": "▶️ Resume", "skip": "⏭ Next track", "stop": "⏹ End stream",
    "volume": "🔊 Volume 1-200", "sleep": "😴 Sleep timer", "autoplay": "♾ Autoplay on/off",
    "settings": "⚙️ Chat settings",
    "manage": "❖ Welcome and video chat alerts", "radio": "♾ Endless mix from a song", "speed": "⏩ Speed 0.5-2x", "eq": "🎚 EQ preset",
}
PRIVATE = {
    "start": "🚀 Start the bot", "help": "📖 All commands", "song": "📥 Download a song",
    "lyrics": "📝 Find lyrics", "playlist": "💾 Your saved songs", "ping": "🏓 Bot status",
}
SUDO = {
    "stats": "📊 Stats", "activevc": "📞 Active calls", "broadcast": "📣 Broadcast", "broadcasts": "📣 Edit sent broadcasts",
    "maintenance": "🛠 Maintenance on/off", "ui": "❖ UI manager", "logs": "📄 Log file", "restart": "🔄 Restart",
}
OWNER = {
    "logmanager": "≣ Log manager", "groups": "◉ Group status",
    "setcookies": "🍪 Set YouTube cookies", "backup": "💾 Database backup",
}


async def set_commands():
    """Telegram ka Menu button: har jagah sirf kaam ki commands."""
    scopes = [
        (PRIVATE, types.BotCommandScopeAllPrivateChats()),
        (MEMBER, types.BotCommandScopeAllGroupChats()),
        ({**MEMBER, **ADMIN}, types.BotCommandScopeAllChatAdministrators()),
        *(
            ({**PRIVATE, **SUDO, **(OWNER if user in config.OWNER_ID else {})}, types.BotCommandScopeChat(user))
            for user in app.sudoers
        ),
    ]
    for commands, scope in scopes:
        try:
            await app.set_bot_commands([types.BotCommand(k, v) for k, v in commands.items()], scope=scope)
        except Exception as ex:
            # owner ne bot start nahi kiya to uska menu fail hota hai
            logger.warning("Could not set a command menu: %s", type(ex).__name__)
    try:
        await app.set_chat_menu_button(menu_button=types.MenuButtonCommands())
    except Exception as ex:
        logger.warning("Could not set the menu button: %s", type(ex).__name__)


async def main():
    await db.connect()
    await app.boot()
    await userbot.boot()
    await vc.boot()
    await thumb.start()

    for module in all_modules:
        importlib.import_module(f"asian.plugins.{module}")
    logger.info(f"Loaded {len(all_modules)} modules.")

    if config.COOKIES_URL:
        await yt.save_cookies(config.COOKIES_URL)

    sudoers = await db.get_sudoers()
    app.sudoers.update(sudoers)
    app.bl_users.update(await db.get_blacklisted())
    app.bl_users.update(await db.get_list("gbans"))
    logger.info(f"Loaded {len(app.sudoers)} sudo users.")

    await ui.load()
    logbook.start()
    await logbook.log("boot", f"<b>❖ Boot report</b>\n<blockquote>Modules: {len(all_modules)}\nGroups: {len(db.chats)} · Users: {len(db.users)}\nSudo: {len(app.sudoers)}</blockquote>")
    await set_commands()
    await health.start()
    tasks.append(asyncio.create_task(persist.run()))
    await idle()
    await stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as ex:
        raise SystemExit(ex)
