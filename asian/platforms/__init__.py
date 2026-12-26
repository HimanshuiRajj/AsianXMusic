"""Doosre platforms ke link ko YouTube search query mein badalna."""

import asyncio

from .apple import Apple
from .resso import Resso
from .spotify import Spotify

spotify, apple, resso = Spotify(), Apple(), Resso()


def find(url: str):
    return next((p for p in (spotify, apple, resso) if p.valid(url)), None)


async def search_all(yt, queries: list[str], msg_id: int, video: bool) -> list:
    """Queries ko ek saath (max 5 parallel) search karo, order wahi rahe."""
    gate = asyncio.Semaphore(5)

    async def one(query):
        async with gate:
            return await yt.search(query, msg_id, video=video)

    return [t for t in await asyncio.gather(*(one(q) for q in queries)) if t]
