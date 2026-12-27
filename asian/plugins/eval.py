# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import io
import os
import re
import sys
import uuid
import traceback
from html import escape
from typing import Any, Optional, Tuple

from pyrogram import filters, types

from asian import vc, app, config, db, lang, userbot
from asian.helpers import format_exception, meval


MAX_FILE = 512 * 1024


async def _source(message: types.Message) -> Optional[str]:
    """Code: command ke saath likha hua, ya reply wali .py / .txt file ya message (lamba code)."""
    code = None
    if len(message.command) > 1:
        code = message.text.split(None, 1)[1]
    elif reply := message.reply_to_message:
        doc = reply.document
        if doc:
            if not (doc.file_name or "").lower().endswith((".py", ".txt")) or doc.file_size > MAX_FILE:
                return None
            data = await reply.download(in_memory=True)
            code = bytes(data.getbuffer()).decode("utf-8-sig", errors="replace")
        else:
            code = reply.text
    if not code:
        return None
    # ``` ke andar paste kiya ho to hata do
    code = re.sub(r"\A\s*```(?:python|py)?[ \t]*\n|\n?```\s*\Z", "", str(code))
    return code if code.strip() else None


@app.on_message(filters.command(["eval", "exec"]) & filters.user(app.owner))
@app.on_edited_message(filters.command(["eval", "exec"]) & filters.user(app.owner))
@lang.language()
async def eval_handler(_, message: types.Message):
    code = await _source(message)
    if code is None:
        return await message.reply_text(message.lang["eval_inp"])
    out_buf = io.StringIO()

    async def _eval_code() -> Tuple[str, Optional[str]]:
        async def send(*args: Any, **kwargs: Any) -> types.Message:
            return await message.reply_text(*args, **kwargs)

        def _print(*args: Any, **kwargs: Any) -> None:
            kwargs.setdefault("file", out_buf)
            print(*args, **kwargs)

        eval_vars = {
            "m": message,
            "r": message.reply_to_message,
            "chat": message.chat,
            "user": message.from_user,
            "app": app,
            "vc": vc,
            "db": db,
            "client": app,
            "ub": userbot,
            "ikb": types.InlineKeyboardButton,
            "ikm": types.InlineKeyboardMarkup,
            "send": send,
            "config": config,
            "print": _print,
            "os": os,
            "re": re,
            "sys": sys,
            "tb": traceback,
        }

        try:
            result = await meval(code, globals(), **eval_vars)
            return "", result
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)
            snippet_tb = next(
                (i for i, f in enumerate(tb) if f.filename == "<string>"), -1
            )
            formatted_tb = format_exception(
                e, tb[snippet_tb:] if snippet_tb != -1 else tb
            )
            return message.lang["eval_error"], formatted_tb

    _, result = await _eval_code()

    if result is not None or not out_buf.getvalue():
        print(result, file=out_buf)

    output = out_buf.getvalue().strip()
    response = message.lang["eval_out"].format(escape(output))

    if len(response) > 4096:
        with io.BytesIO(output.encode()) as out_file:
            out_file.name = f"{uuid.uuid4().hex[:8].lower()}.txt"
            return await message.reply_document(
                document=out_file, disable_notification=True
            )

    await message.reply_text(response)
