# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import time
import asyncio
import logging
from logging.handlers import RotatingFileHandler

logging.basicConfig(
    format="[%(asctime)s - %(levelname)s] - %(name)s: %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[
        RotatingFileHandler("log.txt", maxBytes=10485760, backupCount=5),
        logging.StreamHandler(),
    ],
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("ntgcalls").setLevel(logging.CRITICAL)
logging.getLogger("pymongo").setLevel(logging.ERROR)
logging.getLogger("pyrogram").setLevel(logging.ERROR)
logging.getLogger("pytgcalls").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)


__version__ = "4.1.0"

from config import Config

config = Config()
config.check()
tasks = []
boot = time.time()

from asian.core.bot import Bot
app = Bot()

from asian.core.dir import ensure_dirs
ensure_dirs()

from asian.core.userbot import Userbot
userbot = Userbot()

from asian.core.mongo import MongoDB
db = MongoDB()

from asian.core.lang import Language
lang = Language()

from asian.core.telegram import Telegram
from asian.core.youtube import YouTube
tg = Telegram()
yt = YouTube()

from asian.helpers import Queue, Thumbnail
queue = Queue()
thumb = Thumbnail()

from asian.core.calls import TgCall
vc = TgCall()


async def stop() -> None:
    logger.info("Stopping...")
    try:  # band hone se pehle aakhri queue snapshot
        from asian.core import persist
        await persist.save()
    except Exception as ex:
        logger.warning("Queue save failed: %s", type(ex).__name__)
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.exceptions.CancelledError:
            pass
        except Exception as ex:  # mara hua task restart na roke
            logger.warning("Background task failed: %s", type(ex).__name__)

    await app.exit()
    await userbot.exit()
    await db.close()
    await thumb.close()

    logger.info("Stopped.\n")
