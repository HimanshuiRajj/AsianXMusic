# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.

"""Economy commands: /daily /bal /kill /rob /protect ... aur /games menu."""

import html
import re
import time
from datetime import datetime
from functools import wraps

from pyrogram import enums, filters, types

from asian import app, config, db, lang, logger
from asian.core.economy import IST, RULES, Economy, GameError
from asian.helpers import buttons, utils
from asian.helpers._group import PREFIX, args, is_admin, target
from asian.helpers._inline import label

class MongoStore:
    @property
    def col(self):
        return db.db.eco

    async def get(self, uid):
        return await self.col.find_one({"_id": uid})

    async def put(self, doc):
        await self.col.replace_one({"_id": doc["_id"]}, doc, upsert=True)


eco = Economy(MongoStore())


def command(*names, group_only=False):
    f = filters.command(list(names), prefixes=PREFIX) & ~app.bl_users
    return f & filters.group if group_only else f


def mention(uid: int, name: str, emoji: str = "") -> str:
    return f'{emoji} <a href="tg://user?id={uid}">{html.escape(name or "User")}</a>'.strip()


def amount_of(text: str) -> int:
    text = text.lower().replace(",", "").lstrip("$")
    scale = 1000 if text.endswith("k") else 1
    text = text.removesuffix("k")
    if not text.isdecimal() or len(text) > 12:
        raise GameError("Amount number mein likho, jaise 500 ya 5k.")
    return int(text) * scale


def game_command(func):
    """User check, /close wale group, aur GameError ka jawab."""
    @wraps(func)
    async def wrapper(_, m: types.Message):
        if not m.from_user:
            return await m.reply_text("Anonymous mode band karke try karo.")
        if m.chat.type != enums.ChatType.PRIVATE and await db.get_setting(m.chat.id, "games_off"):
            return await m.reply_text("Is group mein games band hain. Admin /open kare.")
        try:
            await func(_, m)
        except GameError as ex:
            await m.reply_text(str(ex))
    return wrapper


async def other(m) -> tuple[types.User, str]:
    user, rest = await target(m)
    if not user:
        raise GameError("Kisi par reply karo ya @username / ID do.")
    if user.is_bot:
        raise GameError("Bot ke saath nahi khel sakte.")
    return user, rest


async def tag(user: types.User) -> str:
    u = await eco.user(user.id)
    return mention(user.id, user.first_name, u["emoji"] if eco.premium(u) else "")


@app.on_message(command("daily"))
@game_command
async def _daily(_, m):
    coins, xp = await eco.daily(m.from_user.id, m.from_user.first_name)
    await m.reply_text(f"🎁 <b>Daily reward</b>\n<blockquote>+${coins:,}\n+{xp} XP</blockquote>")


@app.on_message(command("bal", "balance", "pfp"))
@game_command
async def _bal(_, m):
    user = (await other(m))[0] if m.reply_to_message or args(m) else m.from_user
    u = await eco.user(user.id, user.first_name)
    premium = eco.premium(u)
    lines = [
        f"💰 Coins: <b>${u['coins']:,}</b>", f"👛 Wallet: ${u['wallet']:,}", f"✨ XP: {u['xp']:,}",
        f"🔪 Kills: {u['kills']:,}", f"💀 Haalat: {'mara hua' if u['dead_until'] > time.time() else 'zinda'}",
    ]
    if m.command[0].lower() == "pfp":
        lines += [f"Aaj ke kills: {u['dkills']}/{eco.rule('kills_day', u)}",
                  f"Aaj ke robs: {u['drobs']}/{eco.rule('robs_day', u)}"]
    badge = " 👑" if premium else ""
    await m.reply_text(f"{await tag(user)}{badge}\n<blockquote>" + "\n".join(lines) + "</blockquote>")


@app.on_message(command("kill", group_only=True))
@game_command
async def _kill(_, m):
    user, _rest = await other(m)
    coins, xp = await eco.kill(m.from_user.id, m.from_user.first_name, user.id, user.first_name)
    await m.reply_text(
        f"🔪 {await tag(m.from_user)} ne {await tag(user)} ko maar diya!\n"
        f"<blockquote>+${coins:,} · +{xp} XP</blockquote>")


@app.on_message(command("rob", group_only=True))
@game_command
async def _rob(_, m):
    user, rest = await other(m)
    if not rest:
        raise GameError("Aise: reply karke /rob 5000")
    got, xp = await eco.rob(
        m.from_user.id, m.from_user.first_name, user.id, user.first_name, amount_of(rest.split()[0]))
    await m.reply_text(
        f"🥷 {await tag(m.from_user)} ne {await tag(user)} ko loot liya!\n"
        f"<blockquote>+${got:,} · +{xp} XP</blockquote>")


@app.on_message(command("give"))
@game_command
async def _give(_, m):
    user, rest = await other(m)
    if not rest:
        raise GameError("Aise: reply karke /give 500")
    got, tax = await eco.give(
        m.from_user.id, m.from_user.first_name, user.id, user.first_name, amount_of(rest.split()[0]))
    await m.reply_text(f"💸 {await tag(user)} ko ${got:,} mile (tax ${tax:,}).")


@app.on_message(command("protect", "protcat"))
@game_command
async def _protect(_, m):
    days = args(m).lower().removesuffix("d") or "1"
    if not days.isdecimal():
        raise GameError("Aise: /protect 1d")
    cost = await eco.protect(m.from_user.id, m.from_user.first_name, int(days))
    await m.reply_text(f"🛡 {days} din ki protection chalu (${cost:,}). Koi kill / rob nahi kar payega.")


@app.on_message(command("revive"))
@game_command
async def _revive(_, m):
    user = (await other(m))[0] if m.reply_to_message or args(m) else m.from_user
    cost = await eco.revive(m.from_user.id, m.from_user.first_name, user.id, user.first_name)
    await m.reply_text(f"❤️ {await tag(user)} phir se zinda (${cost:,}).")


@app.on_message(command("wallet"))
@game_command
async def _wallet(_, m):
    parts = args(m).lower().split()
    if len(parts) == 2 and parts[0] in ("deposit", "withdraw"):
        u = await eco.wallet(m.from_user.id, m.from_user.first_name, parts[0], amount_of(parts[1]))
    elif parts:
        raise GameError("Aise: /wallet deposit 500 ya /wallet withdraw 500")
    else:
        u = await eco.user(m.from_user.id)
    await m.reply_text(f"👛 Wallet: <b>${u['wallet']:,}</b> · Coins: ${u['coins']:,}\n"
                       "<i>Wallet ka paisa rob nahi hota.</i>")


@app.on_message(command("check"))
@game_command
async def _check(_, m):
    if not eco.premium(await eco.user(m.from_user.id)):
        raise GameError("/check sirf Premium ke liye hai.")
    user, _rest = await other(m)
    left = (await eco.user(user.id))["protect_until"] - time.time()
    text = f"🛡 {int(left // 3600)}h {int(left % 3600 // 60)}m baaki" if left > 0 else "Protection nahi hai."
    await m.reply_text(f"{await tag(user)}: {text}")


@app.on_message(command("setemoji"))
@game_command
async def _setemoji(_, m):
    if not eco.premium(await eco.user(m.from_user.id)):
        raise GameError("/setemoji sirf Premium ke liye hai.")
    parts = m.text.html.split(maxsplit=1)
    emoji = parts[1].strip() if len(parts) > 1 else ""
    visible = html.unescape(re.sub(r"<[^>]+>", "", emoji))
    if not visible or len(visible) > 8 or any(c.isascii() for c in visible):
        raise GameError("Sirf ek emoji do, jaise /setemoji 🔥 (dost ke liye uske message par reply karo).")
    user = m.reply_to_message.from_user if m.reply_to_message else None
    await eco.set_emoji((user or m.from_user).id, emoji)
    await m.reply_text(f"{emoji} set ho gaya ✅")


@app.on_message(command("toprich", "topkill", "leaders"))
@game_command
async def _top(_, m):
    field, title = ("kills", "Top killers") if m.command[0].lower() == "topkill" else ("coins", "Top richest")
    rows = []
    async for u in db.db.eco.find().sort(field, -1).limit(10):
        value = f"{u[field]:,} kills" if field == "kills" else f"${u[field]:,}"
        badge = " 👑" if u.get("premium_until", 0) > time.time() else ""
        rows.append(f"{len(rows) + 1}. {mention(u['_id'], u.get('name'))}{badge} · {value}")
    await m.reply_text(f"🏆 <b>{title}</b>\n<blockquote>" + ("\n".join(rows) or "Abhi koi nahi.") + "</blockquote>")


@app.on_message(command("rank"))
@game_command
async def _rank(_, m):
    u = await eco.user(m.from_user.id)
    rank = await db.db.eco.count_documents({"coins": {"$gt": u["coins"]}}) + 1
    await m.reply_text(f"📊 Tumhari rank: <b>#{rank}</b> (${u['coins']:,})")


@app.on_message(command("claim", group_only=True))
@game_command
async def _claim(_, m):
    if await db.get_setting(m.chat.id, "claimed"):
        raise GameError("Is group ka reward pehle hi claim ho chuka hai.")
    if await app.get_chat_members_count(m.chat.id) < RULES["claim_members"]:
        raise GameError(f"Claim ke liye group mein kam se kam {RULES['claim_members']} members chahiye.")
    async with eco.lock:  # do log ek saath claim na kar paye
        if await db.get_setting(m.chat.id, "claimed"):
            raise GameError("Is group ka reward pehle hi claim ho chuka hai.")
        await db.set_setting(m.chat.id, "claimed", m.from_user.id)
    reward = RULES["claim_reward"]
    await eco.add(m.from_user.id, reward, m.from_user.first_name)
    await m.reply_text(f"🎉 ${reward:,} claim ho gaye!")


@app.on_message(command("open", "close", group_only=True))
async def _toggle(_, m):
    if not m.from_user or not await is_admin(m.chat.id, m.from_user.id):
        return await m.reply_text("Ye sirf admin kar sakta hai.")
    off = m.command[0].lower() == "close"
    await db.set_setting(m.chat.id, "games_off", off)
    await m.reply_text(f"🎮 Games {'band' if off else 'chalu'} ho gaye.")


@app.on_message(filters.command(["addpremium", "rmpremium"]) & app.sudoers)
async def _premium(_, m):
    user, rest = await target(m)
    remove = m.command[0].lower() == "rmpremium"
    if not user or not (remove or rest.isdecimal() and 0 < int(rest) <= 3650):
        return await m.reply_text("Aise: /addpremium @user 30 (din) · /rmpremium @user")
    until = await eco.set_premium(user.id, 0 if remove else int(rest))
    when = "hata diya" if remove else f"{datetime.fromtimestamp(until, IST):%d %b %Y} tak"
    logger.info("Premium %s: %s", user.id, when)
    await m.reply_text(f"👑 {mention(user.id, user.first_name)}: Premium {when}.")


# ---------- menu ----------
# text aur button naam locale mein hain, taaki owner /ui -> Texts se badal sake

PAGES = {
    "home": ("GAMES_IMG", "game_home"), "card": ("CARD_IMG", "game_card"), "hack": ("HACK_IMG", "game_hack"),
    "roulette": ("ROULETTE_IMG", "game_roulette"), "economy": ("ECONOMY_IMG", "game_economy"),
}


async def _page(chat_id: int, page: str) -> tuple[str, str, types.InlineKeyboardMarkup]:
    """(photo, text, buttons)."""
    strings = await lang.get_lang(chat_id)
    image, key = PAGES[page]
    text = strings[key]
    if page == "economy":
        text = text.format(*(f"{n:,}" for n in (*RULES["daily"], *RULES["rob_cap"])))
    if page == "home":
        items = [buttons.btn(label(strings, f"btn_{p}"), callback_data=f"gm {p}") for p in list(PAGES)[1:]]
        rows = [items[:2], items[2:]]
    else:
        rows = [[buttons.btn(label(strings, "back"), "PRIMARY", callback_data="gm home")]]
    return getattr(config, image), text, types.InlineKeyboardMarkup(rows)


@app.on_message(command("games", "economy"))
async def _games(_, m):
    page = "economy" if m.command[0].lower() == "economy" else "home"
    await utils.send_photo(m, *await _page(m.chat.id, page))


@app.on_callback_query(filters.regex(r"^gm ") & ~app.bl_users)
async def _games_cb(_, query):
    page = query.data.split()[1]
    if page not in PAGES:
        return await query.answer()
    image, text, markup = await _page(query.message.chat.id, page)
    await query.answer()
    try:
        await query.edit_message_media(types.InputMediaPhoto(media=image, caption=text), reply_markup=markup)
    except Exception as ex:
        logger.warning("Games menu: %s", type(ex).__name__)
        await query.edit_message_text(text, reply_markup=markup)
