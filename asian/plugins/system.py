"""Owner tools: config vars, dyno usage, git update, shell."""

import asyncio
import html
import io
import os
import sys

import aiohttp
from dotenv import dotenv_values, set_key, unset_key
from pyrogram import enums, filters, types

from asian import app, config, lang, stop

OWNER = app.owners
ENV = ".env"


async def _heroku(method: str, path: str, **kwargs) -> dict:
    headers = {
        "Accept": "application/vnd.heroku+json; version=3",
        "Authorization": f"Bearer {config.HEROKU_API_KEY}",
    }
    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.request(method, "https://api.heroku.com" + path, **kwargs) as resp:
            resp.raise_for_status()
            return await resp.json()


def _on_heroku() -> bool:
    return bool(config.HEROKU_API_KEY and config.HEROKU_APP_NAME)


async def _vars() -> dict:
    if _on_heroku():
        return await _heroku("GET", f"/apps/{config.HEROKU_APP_NAME}/config-vars")
    return dict(dotenv_values(ENV))


@app.on_message(filters.command(["vars", "config", "getvar", "get_var", "showvar"]) & OWNER)
@lang.language()
async def _getvar(_, m: types.Message):
    # secrets sirf private chat mein
    if m.chat.type != enums.ChatType.PRIVATE:
        return await m.reply_text(m.lang["pm_only"])
    data = await _vars()
    if m.command[0] in ("vars", "config"):
        return await m.reply_text("\n".join(f"<code>{k}</code>" for k in data) or m.lang["list_empty"])
    if len(m.command) != 2 or m.command[1] not in data:
        return await m.reply_text(m.lang["var_missing"])
    await m.reply_text(f"<b>{m.command[1]}</b> = <code>{html.escape(str(data[m.command[1]]))}</code>")


@app.on_message(filters.command(["setvar", "set_var", "addvar", "delvar", "del_var"]) & OWNER)
@lang.language()
async def _setvar(_, m: types.Message):
    if m.chat.type != enums.ChatType.PRIVATE:
        return await m.reply_text(m.lang["pm_only"])
    delete = m.command[0].startswith("del")
    parts = m.text.split(maxsplit=2)
    if len(parts) != (2 if delete else 3):
        return await m.reply_text(m.lang["usage"].format(f"/{m.command[0]} NAME" + ("" if delete else " value")))
    key, value = parts[1], None if delete else parts[2]
    if _on_heroku():
        await _heroku("PATCH", f"/apps/{config.HEROKU_APP_NAME}/config-vars", json={key: value})
    elif delete:
        unset_key(ENV, key)
        os.environ.pop(key, None)
    else:
        set_key(ENV, key, value)
        # /restart isi process ka environment aage le jata hai, .env use override nahi karta
        os.environ[key] = value
    await m.reply_text(m.lang["var_saved"])


@app.on_message(filters.command(["usage"]) & OWNER)
@lang.language()
async def _usage(_, m: types.Message):
    if not _on_heroku():
        return await m.reply_text(m.lang["heroku_missing"])
    try:
        dynos = await _heroku("GET", f"/apps/{config.HEROKU_APP_NAME}/dynos")
    except Exception as ex:
        return await m.reply_text(m.lang["play_error"].format(type(ex).__name__))
    await m.reply_text("\n".join(f"{d['name']}: {d['state']} ({d['size']})" for d in dynos) or m.lang["list_empty"])


async def _run(*args: str) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    out, _ = await process.communicate()
    return process.returncode, out.decode(errors="replace").strip()


async def _restart_process():
    await stop()
    os.execl(sys.executable, sys.executable, "-m", "asian")


@app.on_message(filters.command(["update", "gitpull"]) & OWNER)
@lang.language()
async def _update(_, m: types.Message):
    if not config.UPSTREAM_REPO.startswith("https://") or not os.path.isdir(".git"):
        return await m.reply_text(m.lang["update_missing"])
    sent = await m.reply_text(m.lang["processing"])
    code, out = await _run("git", "fetch", config.UPSTREAM_REPO, config.UPSTREAM_BRANCH)
    if code:
        return await sent.edit_text(m.lang["update_failed"])
    _, log = await _run("git", "log", "--oneline", "HEAD..FETCH_HEAD")
    if not log:
        return await sent.edit_text(m.lang["update_none"])
    # sirf fast-forward: tumhare local changes overwrite nahi honge
    code, out = await _run("git", "merge", "--ff-only", "FETCH_HEAD")
    if code:
        return await sent.edit_text(f"<code>{html.escape(out[-3000:])}</code>")
    await _run(sys.executable, "-m", "pip", "install", "-r", "requirements.txt")
    await sent.edit_text(f"<code>{html.escape(log[:3000])}</code>")
    asyncio.create_task(_restart_process())


@app.on_message(filters.command(["sh"]) & OWNER & ~filters.forwarded & ~filters.via_bot)
@lang.language()
async def _shell(_, m: types.Message):
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        return await m.reply_text(m.lang["usage"].format("/sh command"))
    _, out = await _run("bash", "-c", parts[1])
    if len(out) > 3500:
        report = io.BytesIO(out.encode())
        report.name = "output.txt"
        return await m.reply_document(report)
    await m.reply_text(f"<code>{html.escape(out or 'done')}</code>")
