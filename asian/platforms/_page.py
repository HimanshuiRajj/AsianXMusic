import html
import re

import aiohttp


async def fetch(url: str) -> str:
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}) as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            return await resp.text()


def meta(page: str, prop: str) -> list[str]:
    pattern = rf'<meta[^>]+property="{re.escape(prop)}"[^>]+content="([^"]*)"'
    return [html.unescape(x) for x in re.findall(pattern, page)]
