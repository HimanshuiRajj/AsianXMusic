import re

from . import _page


class Resso:
    # Note: Resso service band ho chuki hai; purane links shayad na chalein.
    regex = re.compile(r"^https://(m\.|www\.)?resso\.com/")

    def valid(self, url: str) -> bool:
        return bool(self.regex.match(url))

    async def queries(self, url: str, limit: int) -> list[str]:
        return _page.meta(await _page.fetch(url), "og:title")[:1]
