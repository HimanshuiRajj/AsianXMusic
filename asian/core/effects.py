"""Speed aur EQ presets: ffmpeg audio filters. Sirf audio tracks par."""

from asian import db

SPEEDS = (0.5, 2.0)
PRESETS = {
    "off": "",
    "bass": "bass=g=10,alimiter=limit=0.95",
    "vocal": "highpass=f=120,equalizer=f=2500:t=q:w=1:g=5,alimiter=limit=0.95",
    "night": "acompressor=threshold=-20dB:ratio=4:attack=20:release=250,volume=0.8",
}


async def speed_of(chat_id: int, media) -> float:
    """Video aur live par speed nahi lagti."""
    if media.video or media.live:
        return 1.0
    return await db.get_setting(db.out(chat_id), "speed", 1.0)


async def params(chat_id: int, media, seek_time: int) -> str | None:
    parts = [f"-ss {seek_time}"] if seek_time > 1 and not media.live else []
    if not media.video:
        filters = [PRESETS.get(await db.get_setting(db.out(chat_id), "eq", "off"), "")]
        speed = await speed_of(chat_id, media)
        if speed != 1.0:
            filters.append(f"atempo={speed}")
        if chain := ",".join(f for f in filters if f):
            parts.append(f"---mid -af {chain}")
    return " ".join(parts) or None
