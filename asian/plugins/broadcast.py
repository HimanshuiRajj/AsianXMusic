# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.

"""
/broadcast [-nochat|-nobot] [-user] [-assistant] [-forward] [-pin|-pinloud] [text]
Pehle preview + panel, phir bhejo. Bheje hue messages bot se hi edit/delete hote hain.
/broadcasts : purane broadcast dobara kholo.
"""

import asyncio
import html
import io
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from pyrogram import Client, enums, errors, filters, types

from asian import app, db, lang, logger, tasks, userbot
from asian.helpers import buttons

B = buttons.btn
broadcasting = asyncio.Lock()
FLAGS = {"-nochat", "-nobot", "-user", "-assistant", "-copy", "-forward", "-pin", "-pinloud"}
CAPTIONED = ("photo", "video", "animation", "document", "audio", "voice")
_waiting: dict = {}  # (chat_id, user_id) -> (prompt id, broadcast id, "text" | "buttons" | "when")
IST = timezone(timedelta(hours=5, minutes=30))


def parse_when(value: str, now: datetime = None) -> int | None:
    """'30m', '2h', '1d' ya 'HH:MM' (IST). Unix time lautata hai."""
    now = now or datetime.now(IST)
    value = value.strip().lower()
    if found := re.fullmatch(r"(\d{1,4})\s*([mhd])", value):
        seconds = int(found[1]) * {"m": 60, "h": 3600, "d": 86400}[found[2]]
        return int(now.timestamp()) + seconds if 0 < seconds <= 30 * 86400 else None
    if found := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", value):
        at = now.replace(hour=int(found[1]), minute=int(found[2]), second=0, microsecond=0)
        return int((at if at > now else at + timedelta(days=1)).timestamp())
    return None


def _markup(rows: list):
    """[[[label, url], ...], ...] se keyboard."""
    if not rows:
        return None
    return types.InlineKeyboardMarkup([[types.InlineKeyboardButton(t, url=u) for t, u in row] for row in rows])


def parse_buttons(text: str) -> list | None:
    """Har line ek row; ek row mein kai button ' | ' se. Galat ho to None."""
    rows = []
    for line in text.strip().splitlines():
        row = []
        for part in line.split("|"):
            found = re.fullmatch(r"\s*(.+?)\s+-\s+((?:https?|tg)://\S+)\s*", part)
            if not found or len(found[1]) > 64:
                return None
            row.append([found[1], found[2]])
        if len(row) > 8:
            return None
        rows.append(row)
    return rows if 0 < len(rows) <= 10 else None


def _too_long(doc: dict, value: str) -> int | None:
    limit = 1024 if doc["kind"] == "caption" else 4096
    visible = html.unescape(re.sub(r"<[^>]+>", "", value))
    return limit if len(visible.encode("utf-16-le")) // 2 > limit else None


def _panel(doc: dict) -> tuple[str, types.InlineKeyboardMarkup]:
    bid, draft = doc["_id"], doc["status"] == "draft"
    rows = []
    if doc["kind"] in ("text", "caption"):
        rows.append([B("✎ Edit text", callback_data=f"bc text {bid}")])
    if doc["kind"] != "forward":
        row = [B("✚ Set buttons", callback_data=f"bc buttons {bid}")]
        if doc["buttons"]:
            row.append(B("⌫ Remove buttons", callback_data=f"bc nobuttons {bid}"))
        rows.append(row)
    if draft or doc["status"] == "scheduled":
        rows.append([B("✔ Send now", "SUCCESS", callback_data=f"bc send {bid}"),
                     B("✕ Cancel", "DANGER", callback_data=f"bc cancel {bid}")])
        rows.append([B("⏰ Schedule", callback_data=f"bc when {bid}")])
        total = len(doc["groups"]) + len(doc["users"])
        head = f"<b>Draft</b> · {len(doc['groups'])} groups, {len(doc['users'])} users ({total} total)"
        if not draft:
            when = datetime.fromtimestamp(doc["run_at"], IST).strftime("%d %b %H:%M IST")
            head = f"⏰ <b>Scheduled: {when}</b>\n{head}"
        if doc["assistant"]:
            head += "\nAssistant accounts se bhi jayega (sirf text, button nahi)."
    else:
        rows.append([B("🗑 Delete everywhere", "DANGER", callback_data=f"bc askdel {bid}")])
        rows.append([B("✕ Close", callback_data="bc close")])
        head = f"<b>Broadcast</b> <code>{bid}</code> · {len(doc['targets'])} messages"
    if doc["kind"] == "forward":
        head += "\nForward kiya hua message edit nahi hota, sirf delete."
    return head, types.InlineKeyboardMarkup(rows)


async def _send_one(doc: dict, chat_id: int):
    if doc["kind"] == "text":
        return await Client.send_message(app, chat_id, doc["text"], reply_markup=_markup(doc["buttons"]))
    if doc["kind"] == "forward":
        return await app.forward_messages(chat_id, doc["source"][0], doc["source"][1])
    # text None = original caption waisa hi rahe
    extra = {} if doc["text"] is None else {"caption": doc["text"]}
    return await app.copy_message(
        chat_id, doc["source"][0], doc["source"][1], reply_markup=_markup(doc["buttons"]), **extra
    )


async def _attempt(chat_id: int, action, failed: list):
    """(ok, result). FloodWait par ruk kar dobara."""
    for _ in range(3):
        try:
            return True, await action()
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
        except errors.MessageNotModified:
            return True, None
        except Exception as ex:
            failed.append(f"{chat_id} - {type(ex).__name__}")
            return False, None
    failed.append(f"{chat_id} - FloodWait")
    return False, None


async def _report(message: types.Message, failed: list) -> None:
    if failed:
        report = io.BytesIO("\n".join(failed).encode())
        report.name = "errors.txt"
        await message.reply_document(report)


async def _deliver(doc: dict, panel: types.Message, strings: dict) -> None:
    """Draft ko sab jagah bhejo aur har message ki ID yaad rakho."""
    failed, counts = [], {"groups": 0, "users": 0, "assistant": 0}
    doc["status"] = "sent"
    await db.save_broadcast(doc)

    for kind in ("groups", "users"):
        for chat_id in doc[kind]:
            ok, out = await _attempt(chat_id, lambda: _send_one(doc, chat_id), failed)
            if ok and out:
                counts[kind] += 1
                doc["targets"].append([chat_id, out.id, 0])
                if kind == "groups" and doc["pin"]:
                    try:
                        await out.pin(disable_notification=doc["pin"] != "-pinloud")
                    except Exception:
                        pass
                if len(doc["targets"]) % 25 == 0:
                    await db.save_broadcast(doc)  # beech mein restart ho to bhi record rahe
            await asyncio.sleep(0.2)

    if doc["assistant"] and doc["body"]:
        for client in userbot.clients:
            try:
                async for dialog in client.get_dialogs():
                    if dialog.chat.type not in (enums.ChatType.GROUP, enums.ChatType.SUPERGROUP):
                        continue
                    ok, out = await _attempt(
                        dialog.chat.id, lambda: client.send_message(dialog.chat.id, doc["body"]), failed
                    )
                    if ok and out:
                        counts["assistant"] += 1
                        doc["targets"].append([dialog.chat.id, out.id, client.id])
                    await asyncio.sleep(3)
            except Exception as ex:  # ek assistant atke to baaki aur report na ruke
                failed.append(f"assistant {client.id} - {type(ex).__name__}")

    await db.save_broadcast(doc)
    result = strings["gcast_end"].format(counts["groups"], counts["users"])
    if counts["assistant"]:
        result += f"\nAssistant: {counts['assistant']}"
    text, markup = _panel(doc)
    await panel.edit_text(f"{result}\n\n{text}", reply_markup=markup)
    await _report(panel, failed)


async def _apply_all(doc: dict, what: str) -> tuple[int, list]:
    """what: 'text' | 'buttons' | 'delete' sab bheje hue messages par."""
    done, failed = 0, []
    clients = {c.id: c for c in userbot.clients}
    for chat_id, msg_id, owner in list(doc["targets"]):
        client = clients.get(owner) if owner else app
        if client is None:
            failed.append(f"{chat_id} - assistant offline")
            continue
        if what == "delete":
            action = lambda: client.delete_messages(chat_id, msg_id)
        elif owner:  # assistant button nahi laga sakta
            if what != "text":
                continue
            doc_text = doc["text"] if doc["text"] is not None else doc["body"]
            action = lambda: client.edit_message_text(chat_id, msg_id, doc_text)
        else:
            markup = _markup(doc["buttons"])
            if what == "text" and doc["kind"] == "text":
                action = lambda: Client.edit_message_text(app, chat_id, msg_id, doc["text"], reply_markup=markup)
            elif what == "text":
                action = lambda: app.edit_message_caption(chat_id, msg_id, doc["text"], reply_markup=markup)
            else:
                action = lambda: app.edit_message_reply_markup(chat_id, msg_id, reply_markup=markup)
        ok, _ = await _attempt(chat_id, action, failed)
        if ok:
            done += 1
            if what == "delete":
                doc["targets"].remove([chat_id, msg_id, owner])
        await asyncio.sleep(0.2)
    return done, failed


async def _update_preview(doc: dict) -> None:
    chat_id, msg_id = doc["preview"]
    markup = _markup(doc["buttons"])
    try:
        if doc["kind"] == "text":
            await Client.edit_message_text(app, chat_id, msg_id, doc["text"], reply_markup=markup)
        elif doc["kind"] == "caption" and doc["text"] is not None:
            await app.edit_message_caption(chat_id, msg_id, doc["text"], reply_markup=markup)
        else:
            await app.edit_message_reply_markup(chat_id, msg_id, reply_markup=markup)
    except (errors.MessageNotModified, errors.MessageIdInvalid):
        pass  # preview delete ho chuka ho to bhi edit chale


@app.on_message(filters.command(["broadcast", "gcast"]) & app.sudoers)
@lang.language()
async def _broadcast(_, message: types.Message):
    flags = {w for w in message.command[1:] if w in FLAGS}
    content = message.text or message.caption
    raw = content.html if content else ""
    raw = re.sub(r"/(?:broadcast|gcast)(?:@\w+)?", "", raw, count=1, flags=re.I)
    # flag ke baad nayi line ho to bhi hatao
    for flag in FLAGS:
        raw = re.sub(rf"(?<!\S){flag}(?!\S)[ \t]*", "", raw)
    text = raw.strip()
    msg = message.reply_to_message
    # photo / video ke caption mein /broadcast likha ho to wahi message bhejo
    own_media = not msg and any(getattr(message, k, None) for k in CAPTIONED)
    if own_media:
        msg = message
    if not msg and not text:
        return await message.reply_text(message.lang["gcast_usage"])

    groups, users = [], []
    if not flags & {"-nochat", "-nobot"}:
        groups = list(await db.get_chats())
    if "-user" in flags:
        users = list(await db.get_users())

    doc = {
        "_id": uuid.uuid4().hex[:10], "by": message.from_user.id, "at": int(time.time()), "status": "draft",
        "kind": "text", "text": text, "source": None, "buttons": [], "groups": groups, "users": users,
        "assistant": "-assistant" in flags, "targets": [], "preview": None,
        "pin": "-pinloud" if "-pinloud" in flags else "-pin" if "-pin" in flags else None,
    }
    if msg:
        doc["source"] = [msg.chat.id, msg.id]
        if "-forward" in flags:
            doc["kind"], doc["text"] = "forward", None
        elif own_media:
            doc["kind"] = "caption"  # text = caption bina command ke
        elif msg.text:
            doc["text"] = msg.text.html
        else:
            doc["kind"] = "caption" if any(getattr(msg, k, None) for k in CAPTIONED) else "other"
            doc["text"] = None
        # original ke link buttons saath le jao
        keyboard = getattr(msg.reply_markup, "inline_keyboard", None) or []
        doc["buttons"] = [row for row in ([[b.text, b.url] for b in r if b.url] for r in keyboard) if row]
    # assistant sirf text bhejta hai
    if msg and not own_media:
        doc["body"] = (msg.text or msg.caption).html if (msg.text or msg.caption) else ""
    else:
        doc["body"] = text

    try:
        preview = await _send_one(doc, message.chat.id)
    except Exception as ex:
        return await message.reply_text(f"Preview nahi bana: <code>{type(ex).__name__}</code>")
    doc["preview"] = [message.chat.id, preview.id]
    await db.save_broadcast(doc)
    head, markup = _panel(doc)
    await message.reply_text(head, reply_markup=markup)


@app.on_message(filters.command(["broadcasts"]) & app.sudoers)
async def _list(_, message: types.Message):
    docs = await db.recent_broadcasts(8)
    if not docs:
        return await message.reply_text("Abhi tak koi broadcast nahi.")
    rows = []
    for doc in docs:
        title = re.sub(r"<[^>]+>", "", doc.get("body") or "") or "media"
        when = time.strftime("%d %b %H:%M", time.localtime(doc["at"]))
        rows.append([B(f"{when} · {html.unescape(title)[:30]}", callback_data=f"bc open {doc['_id']}")])
    await message.reply_text("<b>Recent broadcasts</b>", reply_markup=types.InlineKeyboardMarkup(rows))


@app.on_callback_query(filters.regex(r"^bc ") & app.sudoers)
@lang.language()
async def _panel_cb(_, query: types.CallbackQuery):
    data = query.data.split()
    action = data[1]
    if action == "close":
        await query.answer()
        return await query.message.delete()

    doc = await db.get_broadcast(data[2])
    if not doc or doc["status"] == "cancelled":
        return await query.answer("Ye broadcast ab nahi hai.", show_alert=True)
    if action in ("send", "cancel", "when") and doc["status"] == "sent":
        return await query.answer("Ye pehle hi bhej diya gaya hai.", show_alert=True)

    if action == "open":
        await query.answer()
        head, markup = _panel(doc)
        return await query.edit_message_text(head, reply_markup=markup)

    if broadcasting.locked():
        return await query.answer(query.lang["gcast_active"], show_alert=True)

    if action in ("text", "buttons", "when"):
        await query.answer()
        note = ("Kab bhejna hai? <code>30m</code>, <code>2h</code>, <code>1d</code> ya <code>21:30</code> (IST)."
                if action == "when" else
                "Naya text bhejo (formatting waisi hi rahegi)." if action == "text" else
                "Buttons bhejo, har line ek row:\n<code>Channel - https://t.me/xyz</code>\n"
                "<code>Site - https://a.com | Help - https://b.com</code>")
        prompt = await app.send_message(
            query.message.chat.id, f"{note}\n\n<i>Is message par reply karo. /cancel se band.</i>",
            reply_markup=types.ForceReply(selective=True),
        )
        _waiting[(query.message.chat.id, query.from_user.id)] = (prompt.id, doc["_id"], action)
        return

    if action == "askdel":
        await query.answer()
        return await query.edit_message_reply_markup(reply_markup=types.InlineKeyboardMarkup([[
            B("Haan, sab jagah se delete", "DANGER", callback_data=f"bc delete {doc['_id']}"),
            B("‹ Back", callback_data=f"bc open {doc['_id']}"),
        ]]))

    async with broadcasting:
        # lock ke andar taaza copy: double tap se do baar na jaye
        doc = await db.get_broadcast(doc["_id"])
        if action == "cancel":
            doc["status"] = "cancelled"
            await db.save_broadcast(doc)
            await query.answer("Cancel ho gaya.")
            return await query.message.delete()
        if action == "send":
            if doc["status"] not in ("draft", "scheduled"):
                return await query.answer()
            await query.answer()
            await query.edit_message_text(query.lang["gcast_start"])
            return await _deliver(doc, query.message, query.lang)

        if action not in ("delete", "nobuttons"):
            return await query.answer()
        await query.answer("Ho raha hai...")
        if action == "nobuttons":
            doc["buttons"] = []
        done, failed = 0, []
        if doc["status"] != "sent":
            await _update_preview(doc)
        else:
            done, failed = await _apply_all(doc, "delete" if action == "delete" else "buttons")
        await db.save_broadcast(doc)
        head, markup = _panel(doc)
        note = f"Done: {done}, failed: {len(failed)}\n\n" if doc["status"] == "sent" else ""
        await query.edit_message_text(note + head, reply_markup=markup)
        await _report(query.message, failed)


async def _is_input(_, __, m: types.Message) -> bool:
    if not m.from_user or not m.reply_to_message:
        return False
    state = _waiting.get((m.chat.id, m.from_user.id))
    return bool(state) and m.reply_to_message.id == state[0]


@app.on_message(filters.create(_is_input) & app.sudoers, group=-4)
async def _input(_, m: types.Message):
    key = (m.chat.id, m.from_user.id)
    _prompt, bid, what = _waiting[key]
    if (m.text or "").strip().lower() == "/cancel":
        _waiting.pop(key)
        await m.reply_text("Cancel ho gaya.")
        return m.stop_propagation()

    error = None
    doc = await db.get_broadcast(bid)
    if not doc or doc["status"] == "cancelled":
        error = "Ye broadcast ab nahi hai."
    elif broadcasting.locked():
        error = "Abhi doosra broadcast chal raha hai, thodi der mein dobara reply karo."
    elif not m.text:
        error = "Text bhejo."
    elif what == "text":
        if limit := _too_long(doc, m.text.html):
            error = f"Bahut lamba hai (max {limit})."
    elif what == "when":
        if doc["status"] == "sent":
            error = "Ye pehle hi bhej diya gaya hai."
        elif not parse_when(m.text):
            error = "Aise bhejo: <code>30m</code>, <code>2h</code>, <code>1d</code> ya <code>21:30</code>"
    elif not parse_buttons(m.text):
        error = "Format galat hai. Aise: <code>Naam - https://link</code>"
    if error:
        await m.reply_text(error)
        return m.stop_propagation()

    _waiting.pop(key)
    async with broadcasting:
        doc = await db.get_broadcast(bid)
        if what == "when":
            if doc["status"] in ("draft", "scheduled"):
                doc["status"], doc["run_at"] = "scheduled", parse_when(m.text)
                await db.save_broadcast(doc)
            head, markup = _panel(doc)
            await m.reply_text(head, reply_markup=markup)
            return m.stop_propagation()
        if what == "text":
            doc["text"] = doc["body"] = m.text.html
        else:
            doc["buttons"] = parse_buttons(m.text)
        try:
            await _update_preview(doc)
        except Exception as ex:
            # Telegram ne reject kiya (jaise kharab link): sab jagah mat lagao
            await m.reply_text(f"Telegram ne mana kiya: <code>{type(ex).__name__}</code>")
            return m.stop_propagation()
        done, failed = 0, []
        if doc["status"] == "sent":
            status = await m.reply_text("Sab jagah update ho raha hai...")
            done, failed = await _apply_all(doc, what)
            await status.edit_text(f"Updated: {done}, failed: {len(failed)}")
        await db.save_broadcast(doc)
        head, markup = _panel(doc)
        await m.reply_text(head, reply_markup=markup)
        await _report(m, failed)
    m.stop_propagation()


async def run_due() -> None:
    """Jinka time aa gaya unhe bhejo. Bot band raha ho to start hote hi chale jate hain."""
    for item in await db.due_broadcasts(int(time.time())):
        async with broadcasting:
            doc = await db.get_broadcast(item["_id"])
            if not doc or doc["status"] != "scheduled":
                continue
            try:
                panel = await app.send_message(doc["preview"][0], "⏰ Scheduled broadcast shuru...")
            except Exception:
                panel = await app.send_message(doc["by"], "⏰ Scheduled broadcast shuru...")
            await _deliver(doc, panel, lang.languages["en"])


async def _scheduler() -> None:
    while True:
        await asyncio.sleep(30)
        try:
            await run_due()
        except Exception as ex:
            logger.warning("Scheduled broadcast failed: %s", type(ex).__name__)


tasks.append(asyncio.create_task(_scheduler()))
