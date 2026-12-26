"""Har try ki gayi command ka log (guard se pehle chalta hai, taaki blocked bhi dikhe)."""

import html

from pyrogram import filters, types

from asian import app
from asian.core import logbook

# inke arguments mein secret ho sakta hai
SECRET = {"eval", "exec", "sh", "shell", "bash", "setvar", "getvar", "delvar", "vars"}
OWNER_ONLY = {"ui", "logmanager", "lm", "groups", "eval", "exec", "sh", "shell", "bash", "vars",
              "getvar", "setvar", "delvar", "update", "usage", "addsudo", "delsudo", "rmsudo"}


@app.on_message(filters.text & filters.regex(r"^/[A-Za-z0-9_]+"), group=-3)
async def _log_command(_, m: types.Message):
    if m.chat.id == app.logger and m.from_user and m.from_user.id in app.sudoers:
        return
    head, _sep, args = m.text.partition(" ")
    name, _at, target = head[1:].partition("@")
    name = name.lower()
    if target and target.lower() != (app.username or "").lower():
        return  # kisi aur bot ki command
    user = m.from_user
    who = f"{user.mention} · <code>{user.id}</code>" if user else "Anonymous admin"
    where = html.escape(m.chat.title or "PM")
    shown = f"/{name}"
    if args:
        shown += " [hidden]" if name in SECRET else f" {args[:200]}"
    denied = ""
    if name in OWNER_ONLY and (not user or user.id not in app.owner):
        denied = "\n✕ <b>Not the owner</b>"
    await logbook.log("cmd", (
        f"<b>⌘ Command</b>\n<blockquote>{who}\n{where} · <code>{m.chat.id}</code>\n"
        f"<code>{html.escape(shown)}</code>{denied}</blockquote>"
    ))
