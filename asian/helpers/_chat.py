from functools import wraps

from pyrogram import types

from asian import db

# "c" wale commands linked channel ki video chat par chalte hain
CHANNEL_COMMANDS = {
    "cplay", "cvplay", "cplayforce", "cvplayforce", "cstream", "cpause", "cresume",
    "cstop", "cend", "cskip", "cshuffle", "cloop", "cseek", "cseekback",
    "cqueue", "cplayer", "cplaying",
    "cnow", "cnp", "cvolume", "cvol", "cmute", "cunmute", "creplay", "cremove", "cmove", "cclearqueue",
}


async def resolve_chat(m: types.Message) -> int | None:
    """Command jis video chat ke liye hai uski ID. None = channel play set nahi."""
    if m.command[0].lower() not in CHANNEL_COMMANDS:
        db.out_chat.pop(m.chat.id, None)
        return m.chat.id
    channel = await db.get_setting(m.chat.id, "channel")
    if channel:
        db.out_chat[channel] = m.chat.id
    return channel


def with_chat(func):
    @wraps(func)
    async def wrapper(_, m: types.Message, *args, **kwargs):
        target = await resolve_chat(m)
        if not target:
            return await m.reply_text(m.lang["channel_not_set"])
        m.target = target
        return await func(_, m, *args, **kwargs)

    return wrapper
