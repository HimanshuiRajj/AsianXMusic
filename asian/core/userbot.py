from pyrogram import Client

from asian import config, logger


class Userbot:
    def __init__(self):
        self.clients: list[Client] = []
        self._pending = [
            Client(
                name=f"AsianUB{i}",
                api_id=config.API_ID,
                api_hash=config.API_HASH,
                session_string=session,
            )
            for i, session in enumerate(config.SESSIONS, start=1)
        ]

    async def boot(self):
        for num, client in enumerate(self._pending, start=1):
            await client.start()
            try:
                async for _ in client.get_dialogs(limit=200):
                    pass
                async for _ in client.get_dialogs(limit=200):
                    pass
                await client.send_message(config.LOGGER_ID, f"🎧 <b>Assistant {num} is online</b>\n<blockquote>Ready to play music in voice chats.</blockquote>")
            except Exception as ex:
                raise SystemExit(f"Assistant {num} failed to send message in log group: {type(ex).__name__}: {ex}")
            client.id = client.me.id
            client.name = client.me.first_name
            client.username = client.me.username
            client.mention = client.me.mention
            self.clients.append(client)
            for chat in config.ASSISTANT_JOIN:
                try:
                    await client.join_chat(chat)
                except Exception as ex:
                    logger.warning("Assistant %s could not join %s: %s", num, chat, type(ex).__name__)
            logger.info(f"Assistant {num} started as @{client.username}")

    async def exit(self):
        for client in self.clients:
            await client.stop()
        logger.info("Assistants stopped.")
