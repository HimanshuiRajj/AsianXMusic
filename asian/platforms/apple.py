import re

from . import _page


class Apple:
    regex = re.compile(r"^https://music\.apple\.com/")

    def valid(self, url: str) -> bool:
        return bool(self.regex.match(url))

    async def queries(self, url: str, limit: int) -> list[str]:
        page = await _page.fetch(url)
        if "/playlist/" in url:
            songs = _page.meta(page, "music:song")
            names = [s.split("/song/")[-1].split("/")[0].replace("-", " ") for s in songs]
            if names:
                return names[:limit]
        return _page.meta(page, "og:title")[:1]
