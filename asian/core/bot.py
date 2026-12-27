# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import html

import pyrogram

from asian import config, logger
from asian.core.rich import RichUI


class Bot(RichUI, pyrogram.Client):
    def __init__(self):
        super().__init__(
            name="asian",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            parse_mode=pyrogram.enums.ParseMode.HTML,
            max_concurrent_transmissions=7,
            link_preview_options=pyrogram.types.LinkPreviewOptions(is_disabled=True),
        )
        self.owner = config.OWNER_ID
        self.logger = config.LOGGER_ID
        self.bl_users = pyrogram.filters.user()
        self.sudoers = pyrogram.filters.user(self.owner + config.SUDO_USERS)
        self.owners = pyrogram.filters.user(self.owner)

    async def boot(self):
        """
        Starts the bot and performs initial setup.

        Raises:
            SystemExit: If the bot fails to access the log group or is not an administrator in the logger group.
        """
        await super().start()
        self.id = self.me.id
        self.name = config.BOT_NAME or self.me.first_name
        self.username = self.me.username
        self.mention = f'<a href="tg://user?id={self.id}">{html.escape(self.name)}</a>'

        # Telegram profile ka naam bhi badlo (sirf jab alag ho: Telegram rate limit lagata hai)
        # /ui se naam rakha ho to env wala naam usko overwrite na kare
        from asian import db

        if config.BOT_NAME and config.BOT_NAME != self.me.first_name and not await db.get_setting(0, "ui_name"):
            try:
                await self.set_bot_name(config.BOT_NAME)
            except Exception as ex:
                logger.warning("Could not rename the bot profile: %s", ex)

        try:
            await self.send_message(self.logger, f"🚀 <b>{html.escape(self.name)} is online</b>\n<blockquote>🎵 Started successfully.</blockquote>")
            get = await self.get_chat_member(self.logger, self.id)
        except Exception as ex:
            raise SystemExit(f"Bot has failed to access the log group: {self.logger}\nReason: {ex}")

        if get.status != pyrogram.enums.ChatMemberStatus.ADMINISTRATOR:
            raise SystemExit("Please promote the bot as an admin in logger group.")
        logger.info(f"Bot started as @{self.username}")

    async def exit(self):
        """
        Asynchronously stops the bot.
        """
        await super().stop()
        logger.info("Bot stopped.")
