"""Autoplay: queue mein hamesha similar gaano ki list bhari rakho."""

import asyncio
import re

import yt_dlp

from asian import app, config, db, logger, queue, yt
from asian.helpers import Track, utils

_locks: dict[int, asyncio.Lock] = {}
_seed: dict[int, Track] = {}  # user ka aakhri gaana: isi ke aas paas raho
_titles: dict[int, list[str]] = {}
_running: dict[int, asyncio.Task] = {}


def forget(chat_id: int) -> None:
    _seed.pop(chat_id, None)
    _titles.pop(chat_id, None)


def _key(title: str) -> str:
    """Same gaane ke alag uploads ko ek maano."""
    title = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", (title or "").lower().split("|")[0])
    title = re.sub(r"\b(official|music|video|lyrics?|lyrical|audio|full|song|hd|4k)\b", " ", title)
    return " ".join(re.findall(r"[^\W_]+", title)) or title


def _mix(video_id: str, limit: int) -> list[dict]:
    """YouTube ka apna Mix (RD<id>): sabse milte julte gaane."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
            "playlistend": limit, "cookiefile": yt.get_cookies()}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"{yt.base}{video_id}&list=RD{video_id}", download=False)
        return [e for e in (info or {}).get("entries") or [] if e]
    except Exception as ex:
        logger.warning("Mix lookup failed: %s", type(ex).__name__)
        return []


def _from_mix(entry: dict, video: bool) -> Track:
    secs = int(entry.get("duration") or 0)
    vid = entry.get("id")
    return Track(
        id=vid, title=(entry.get("title") or "")[:60],
        channel_name=entry.get("channel") or entry.get("uploader") or "YouTube",
        duration=utils.format_duration(secs), duration_sec=secs, url=yt.base + vid,
        thumbnail=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", view_count="", video=video,
    )


async def related(chat_id: int, seed: Track, need: int) -> list[Track]:
    history = queue.history[chat_id]
    titles = _titles.setdefault(chat_id, [])
    busy = queue.get_queue(chat_id)
    ids = {seed.id, *history, *(i.id for i in busy)}
    names = {_key(seed.title), *titles, *(_key(i.title) for i in busy)}
    longest = min(900, config.DURATION_LIMIT)
    picked: list[Track] = []

    def take(tracks) -> bool:
        for track in tracks:
            if len(picked) >= need:
                break
            name = _key(track.title)
            if track.id in ids or name in names or not 45 <= track.duration_sec <= longest:
                continue
            ids.add(track.id)
            names.add(name)
            picked.append(track)
        return len(picked) >= need

    entries = await asyncio.to_thread(_mix, seed.id, need + 20)
    if not take(_from_mix(e, seed.video) for e in entries if e.get("id")):
        channel = seed.channel_name
        for query in (f"{channel} songs", f"{seed.title} {channel}", f"songs like {seed.title}",
                      f"{channel} hits", "latest hindi songs", "trending songs"):
            if take(await yt.results(query, 20, seed.video)):
                break
    return picked


async def refill(chat_id: int, seed=None, force: bool = False) -> int:
    """Upcoming AUTOPLAY_MIN se kam ho to AUTOPLAY_POOL tak bharo. Kitne jode, wo return."""
    async with _locks.setdefault(chat_id, asyncio.Lock()):
        if not await db.get_setting(db.out(chat_id), "autoplay", False):
            return 0
        upcoming = max(len(queue.get_queue(chat_id)) - 1, 0)
        if upcoming >= config.AUTOPLAY_MIN and not force:
            return 0
        need = config.AUTOPLAY_POOL - upcoming
        seed = _seed.get(chat_id) or seed
        if need <= 0 or not isinstance(seed, Track) or not seed.channel_name or seed.live:
            return 0
        _seed.setdefault(chat_id, seed)
        try:
            client = await db.get_assistant(chat_id)
            if len(await client.get_participants(chat_id)) < 2:
                return 0  # koi sun nahi raha
        except Exception:
            return 0

        epoch = queue.epoch[chat_id]
        tracks = await related(chat_id, seed, need)
        # dhoondte waqt /stop ya autoplay off ho gaya ho to kuch mat jodo
        if queue.epoch[chat_id] != epoch or not await db.get_setting(db.out(chat_id), "autoplay", False):
            return 0
        for track in tracks:
            track.auto = True
            track.user, track.user_id = app.mention, app.id
            queue.add(chat_id, track)
            queue.history[chat_id].append(track.id)
            _titles.setdefault(chat_id, []).append(_key(track.title))
        del _titles.setdefault(chat_id, [])[:-200]
        return len(tracks)


async def _safe_refill(chat_id: int, media) -> None:
    try:
        await refill(chat_id, seed=media)
    except Exception as ex:
        logger.warning("Autoplay refill failed: %s", type(ex).__name__)


def start(chat_id: int, media) -> None:
    """Gaana shuru hote hi background mein list bharo."""
    if isinstance(media, Track) and not media.auto:
        _seed[chat_id] = media
        queue.history[chat_id].append(media.id)
    task = _running.get(chat_id)
    if not task or task.done():
        _running[chat_id] = asyncio.create_task(_safe_refill(chat_id, media))
