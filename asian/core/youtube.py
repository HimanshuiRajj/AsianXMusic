# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import os
import re
import yt_dlp
import random
import asyncio
import aiohttp
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

from py_yt import Playlist, VideosSearch

from asian import db, logger
from asian.helpers import Track, utils


class DummyLogger:
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass

class YouTube:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.cookies = []
        self.checked = False
        self.cookie_dir = "asian/cookies"
        self.warned = False
        self.cache: dict = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.lock_users: dict[str, int] = {}
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|live/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?",
            re.IGNORECASE,
        )
        self.iregex = re.compile(
            r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)"
            r"(?!/(watch\?v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11}|live/[A-Za-z0-9_-]{11}"
            r"|playlist\?list=PL[A-Za-z0-9_-]+|[A-Za-z0-9_-]{11}))\S*",
            re.IGNORECASE,
        )

    def get_cookies(self):
        if not self.checked:
            for file in os.listdir(self.cookie_dir):
                if file.endswith(".txt"):
                    self.cookies.append(f"{self.cookie_dir}/{file}")
            self.checked = True
        if not self.cookies:
            if not self.warned:
                self.warned = True
                logger.warning("Cookies are missing; downloads might fail.")
            return None
        return random.choice(self.cookies)

    async def save_cookies(self, urls: list[str]) -> None:
        logger.info("Saving cookies from urls...")
        async with aiohttp.ClientSession() as session:
            for url in urls:
                name = os.path.basename(url.split("?")[0])
                if not re.fullmatch(r"[\w.-]+", name):
                    logger.warning("Skipping cookie URL with unsafe file name.")
                    continue
                link = f"https://batbin.me/raw/{name}" if "batbin.me" in url else url
                async with session.get(link) as resp:
                    resp.raise_for_status()
                    with open(f"{self.cookie_dir}/{name}.txt", "wb") as fw:
                        fw.write(await resp.read())
        logger.info(f"Cookies saved in {self.cookie_dir}.")

    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def invalid(self, url: str) -> bool:
        return bool(re.match(self.iregex, url))

    def _track(self, data: dict, m_id: int, video: bool) -> Track:
        duration = data.get("duration")
        return Track(
            id=data.get("id"),
            channel_name=(data.get("channel") or {}).get("name") or "YouTube",
            duration=duration or "LIVE",
            duration_sec=utils.to_seconds(duration) if duration else 0,
            live=not duration,
            message_id=m_id,
            title=(data.get("title") or "")[:60],
            thumbnail=(data.get("thumbnails") or [{}])[-1].get("url", "").split("?")[0],
            url=data.get("link"),
            view_count=(data.get("viewCount") or {}).get("short") or "",
            video=video,
        )

    async def results(self, query: str, limit: int, video: bool = False, live: bool = False) -> list[Track]:
        try:
            data = await VideosSearch(query, limit=limit, with_live=live).next()
        except Exception as ex:
            logger.warning("Search failed: %s", ex)
            return []
        return [self._track(d, 0, video) for d in (data or {}).get("result", [])[:limit]]

    async def search(self, query: str, m_id: int, video: bool = False, live: bool = False) -> Track | None:
        key = (query.lower(), live)
        if key not in self.cache:
            found = await self.results(query, 1, live=live)
            if not found:
                return None
            if len(self.cache) >= 500:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = found[0]
        else:
            self.cache[key] = self.cache.pop(key)  # LRU: hit ko sabse naya banao
        return replace(self.cache[key], message_id=m_id, video=video)

    async def fetch(self, media) -> str | None:
        """Track ko chalane layak path/URL do."""
        video_stream = media.video and await db.get_setting(0, "video_mode", "download") == "m3u8"
        if media.live or video_stream:
            info = await self.stream_url(media.url, media.video)
            return info.get("url") if info else None
        return await self.download(media.id, video=media.video)

    async def playlist(self, limit: int, user: str, url: str, video: bool) -> list[Track | None]:
        tracks = []
        try:
            plist = await Playlist.get(url)
            for data in plist["videos"][:limit]:
                try:  # ek kharab video baaki playlist na roke
                    duration = data.get("duration") or "00:00"
                    thumbs = data.get("thumbnails") or [{}]
                    link = data.get("link") or self.base + data["id"]
                    track = Track(
                        id=data.get("id"),
                        channel_name=(data.get("channel") or {}).get("name") or "",
                        duration=duration,
                        duration_sec=utils.to_seconds(duration),
                        title=(data.get("title") or "")[:60],
                        thumbnail=(thumbs[-1].get("url") or "").split("?")[0],
                        url=link.split("&list=")[0],
                        user=user,
                        view_count="",
                        video=video,
                    )
                except Exception as ex:
                    logger.warning("Playlist item skipped: %s", type(ex).__name__)
                    continue
                tracks.append(track)
        except Exception:
            pass
        return tracks

    async def stream_url(self, url: str, video: bool = False) -> dict | None:
        """Live / direct stream ka URL nikalna (download ke bina)."""
        opts = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "cookiefile": self.get_cookies(), "logger": DummyLogger(),
            "format": "best[height<=?720]" if video else "bestaudio/best",
        }

        def _extract():
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    return ydl.extract_info(url, download=False)
            except Exception as ex:
                logger.warning("Stream lookup failed: %s", ex)

        return await asyncio.to_thread(_extract)

    def _local(self, video_id: str, video: bool) -> str | None:
        names = [f"{video_id}.v.mp4"] if video else [f"{video_id}.{e}" for e in ("webm", "m4a", "opus", "mp3")]
        return next((f"downloads/{n}" for n in names if Path(f"downloads/{n}").exists()), None)

    @asynccontextmanager
    async def _lock(self, key: str):
        """Aakhri user ke jaate hi lock hata do, warna dict badhta rehta hai."""
        lock = self.locks.setdefault(key, asyncio.Lock())
        self.lock_users[key] = self.lock_users.get(key, 0) + 1
        try:
            async with lock:
                yield
        finally:
            self.lock_users[key] -= 1
            if not self.lock_users[key]:
                del self.lock_users[key], self.locks[key]

    async def download(self, video_id: str, video: bool = False) -> str | None:
        # ek hi gaana do chats mein saath maanga ho to ek hi baar download ho
        async with self._lock(f"{video_id}:{video}"):
            if found := self._local(video_id, video):
                return found

            opts = {
                "outtmpl": "downloads/%(id)s.v.%(ext)s" if video else "downloads/%(id)s.%(ext)s",
                "quiet": True,
                "noplaylist": True,
                "geo_bypass": True,
                "no_warnings": True,
                "overwrites": False,
                "logger": DummyLogger(),
                "cookiefile": self.get_cookies(),
                "remote_components": ["ejs:github"],
            }
            if video:
                opts["format"] = "bestvideo[height<=?720][width<=?1280][ext=mp4]+bestaudio/best[height<=?720]"
                opts["merge_output_format"] = "mp4"
            else:
                opts["format"] = "bestaudio[ext=webm][acodec=opus]/bestaudio"

            def _download():
                try:
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        ydl.download([self.base + video_id])
                except Exception as ex:
                    logger.warning("Download failed: %s", ex)
                    return None
                return self._local(video_id, video)

            return await asyncio.to_thread(_download)
