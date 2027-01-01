"""Owner tools: /setcookies, /backup"""

import gzip
import io
import os
import time

from bson import json_util
from pyrogram import filters, types

from asian import app, db, logger, yt


@app.on_message(filters.command(["setcookies"]) & filters.private & filters.user(app.owner))
async def _set_cookies(_, m: types.Message):
    doc = m.reply_to_message.document if m.reply_to_message else m.document
    if not doc or not (doc.file_name or "").endswith(".txt") or doc.file_size > 1024 * 1024:
        return await m.reply_text("Reply to a Netscape format <code>cookies.txt</code> (up to 1 MB) with /setcookies.")
    data = await (m.reply_to_message or m).download(in_memory=True)
    raw = bytes(data.getbuffer())
    if not raw.startswith((b"# Netscape", b"# HTTP Cookie")) or b"youtube.com" not in raw:
        return await m.reply_text("This is not a YouTube Netscape cookie file.")
    os.makedirs(yt.cookie_dir, exist_ok=True)
    with open(f"{yt.cookie_dir}/manual.txt", "wb") as file:
        file.write(raw)
    yt.cookies.clear()
    yt.checked = yt.warned = False
    try:  # cookie file account ka access hai, chat mein mat chhodo
        await (m.reply_to_message or m).delete()
    except Exception:
        pass
    await m.reply_text("Cookies saved ✅ (message deleted)")


@app.on_message(filters.command(["backup"]) & filters.private & filters.user(app.owner))
async def _backup(_, m: types.Message):
    sent = await m.reply_text("Creating backup...")
    try:
        dump = {}
        for name in await db.db.list_collection_names():
            dump[name] = [doc async for doc in db.db[name].find()]
        file = io.BytesIO(gzip.compress(json_util.dumps(dump).encode()))
        file.name = f"backup-{time.strftime('%Y%m%d-%H%M')}.json.gz"
        await m.reply_document(file, caption="Keep this file private: it contains the whole database.")
        await sent.delete()
    except Exception as ex:
        logger.warning("Backup failed: %s", type(ex).__name__)
        await sent.edit_text(f"Backup failed: <code>{type(ex).__name__}</code>")
