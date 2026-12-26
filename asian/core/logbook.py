"""Logger group: category wise on/off, aur FloodWait se bachne ke liye queue."""

import asyncio

from pyrogram import errors

from asian import app, db, logger, tasks

# key: (label, symbol)
CATEGORIES = {
    "boot": ("Boot report", "❖"),
    "start": ("Bot start", "▷"),
    "play": ("Play", "♪"),
    "group": ("Group/channel join, leave", "✚"),
    "status": ("Group status changes", "◉"),
    "cmd": ("Commands tried", "⌘"),
}

_queue: asyncio.Queue[str] = asyncio.Queue(maxsize=500)


async def enabled(category: str) -> bool:
    return await db.get_setting(0, f"log_{category}", True)


async def log(category: str, text: str) -> None:
    """Logging kabhi kisi command ko fail ya slow nahi karta."""
    try:
        if await enabled(category):
            _queue.put_nowait(text[:3800])
    except asyncio.QueueFull:
        logger.warning("Log queue full, dropping a %s entry", category)
    except Exception as ex:
        logger.warning("Could not queue a log: %s", type(ex).__name__)


async def _send(text: str) -> None:
    for _ in range(3):
        try:
            return await app.send_message(app.logger, text)
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
        except Exception as ex:
            return logger.warning("Could not send a log: %s", type(ex).__name__)


async def _worker() -> None:
    carry = None
    while True:
        text = carry or await _queue.get()
        carry = None
        # thoda ruk kar kai entries ek message mein jodo
        await asyncio.sleep(3)
        while not _queue.empty():
            item = _queue.get_nowait()
            if len(text) + len(item) > 3800:
                carry = item
                break
            text += "\n\n" + item
        await _send(text)


def start() -> None:
    tasks.append(asyncio.create_task(_worker()))
