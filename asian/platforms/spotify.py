import asyncio
import re

import spotipy
from spotipy.oauth2 import SpotifyClientCredentials

from asian import config


def _name(track: dict) -> str:
    artists = " ".join(a["name"] for a in track["artists"] if a["name"] != "Various Artists")
    return f"{track['name']} {artists}".strip()


class Spotify:
    regex = re.compile(r"^https://open\.spotify\.com/(intl-\w+/)?(track|playlist|album|artist)/")

    def __init__(self):
        self._client = None

    def valid(self, url: str) -> bool:
        return bool(self.regex.match(url))

    def _queries(self, url: str, limit: int) -> list[str]:
        if not self._client:
            if not (config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET):
                raise RuntimeError("Spotify keys not set")
            self._client = spotipy.Spotify(
                auth_manager=SpotifyClientCredentials(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET)
            )
        kind = self.regex.match(url).group(2)
        sp = self._client
        if kind == "track":
            return [_name(sp.track(url))]
        if kind == "playlist":
            items = sp.playlist_items(url, limit=min(limit, 100))["items"]
            # naye API mein field "item" hai, purane mein "track"
            tracks = (i.get("item") or i.get("track") for i in items)
            return [_name(x) for x in tracks if x and x.get("artists")]
        if kind == "album":
            return [_name(t) for t in sp.album_tracks(url, limit=min(limit, 50))["items"]]
        return [_name(t) for t in sp.artist_top_tracks(url)["tracks"][:limit]]

    async def queries(self, url: str, limit: int) -> list[str]:
        return await asyncio.to_thread(self._queries, url, limit)
