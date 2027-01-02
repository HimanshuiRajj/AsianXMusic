# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.
# This file is part of AsianXMusic. See LICENSE.

"""Group coupon: ek group mein ek coupon.

Owner bina balance ke bana sakta hai. Baaki log (group admin + Premium) apne
coins se, aur delete karne par bacha hua paisa wapas milta hai.
"""

import asyncio
import html

from pyrogram import types

from asian import app, db
from asian.core.economy import GameError
from asian.helpers._group import args, is_admin
from asian.plugins.game_economy import amount_of, command, eco, game_command
from asian.plugins.ownerpanel import _is_owner

MAX_USES, MAX_AMOUNT = 1000, 1_000_000
lock = asyncio.Lock()


def col():
    return db.db.coupons


async def _current(chat_id: int) -> dict:
    coupon = await col().find_one({"_id": chat_id})
    if not coupon:
        raise GameError("This group has no coupon right now.")
    return coupon


@app.on_message(command("create_coupon", group_only=True))
@game_command
async def _create(_, m: types.Message):
    owner = _is_owner(m.from_user)
    if not owner:
        if not await is_admin(m.chat.id, m.from_user.id):
            raise GameError("Only a group admin can create coupons.")
        if not eco.premium(await eco.user(m.from_user.id)):
            raise GameError("Only Premium users can create coupons.")
    parts = args(m).split()
    if len(parts) != 3 or not (parts[0].isalnum() and parts[0].isascii() and 3 <= len(parts[0]) <= 20):
        raise GameError("Usage: /create_coupon CODE amount users\nExample: /create_coupon DIWALI 500 10")
    code, amount, uses = parts[0].upper(), amount_of(parts[1]), amount_of(parts[2])
    if not (0 < amount <= MAX_AMOUNT and 0 < uses <= MAX_USES):
        raise GameError(f"Amount: 1 to {MAX_AMOUNT:,}. Users: 1 to {MAX_USES:,}.")
    async with lock:
        if await col().find_one({"_id": m.chat.id}):
            raise GameError("This group already has a coupon. Use /del_coupon first.")
        if not owner:
            await eco.take(m.from_user.id, amount * uses, m.from_user.first_name)
        await col().replace_one(
            {"_id": m.chat.id},
            {"_id": m.chat.id, "code": code, "amount": amount, "uses": uses, "claimed": [],
             "creator": m.from_user.id, "paid": not owner},
            upsert=True,
        )
    await m.reply_text(
        f"🎟 <b>Coupon created</b>\n<blockquote>Code: <code>{code}</code>\n"
        f"Reward: ${amount:,}\nFor: {uses:,} users</blockquote>\nClaim with <code>/coupon {code}</code>")


@app.on_message(command("coupon", group_only=True))
@game_command
async def _claim(_, m: types.Message):
    code = args(m).strip().upper()
    if not code:
        raise GameError("Usage: /coupon CODE")
    uid = m.from_user.id
    async with lock:
        coupon = await _current(m.chat.id)
        if code != coupon["code"]:
            raise GameError("Wrong coupon code.")
        if uid in coupon["claimed"]:
            raise GameError("You already claimed this coupon.")
        if len(coupon["claimed"]) >= coupon["uses"]:
            raise GameError("This coupon is used up.")
        coupon["claimed"].append(uid)
        await col().replace_one({"_id": m.chat.id}, coupon)
        await eco.add(uid, coupon["amount"], m.from_user.first_name)
    await m.reply_text(f"🎉 You received <b>${coupon['amount']:,}</b> from coupon <code>{html.escape(code)}</code>.")


@app.on_message(command("status", group_only=True))
@game_command
async def _status(_, m: types.Message):
    c = await _current(m.chat.id)
    await m.reply_text(
        f"🎟 <b>Coupon status</b>\n<blockquote>Code: <code>{c['code']}</code>\nReward: ${c['amount']:,}\n"
        f"Claimed: {len(c['claimed'])}/{c['uses']}</blockquote>")


@app.on_message(command("del_coupon", group_only=True))
@game_command
async def _delete(_, m: types.Message):
    if not _is_owner(m.from_user) and not await is_admin(m.chat.id, m.from_user.id):
        raise GameError("Only a group admin can delete the coupon.")
    async with lock:
        c = await _current(m.chat.id)
        await col().delete_one({"_id": m.chat.id})
        refund = c["amount"] * (c["uses"] - len(c["claimed"])) if c["paid"] else 0
        if refund:
            await eco.add(c["creator"], refund)
    note = f" ${refund:,} was returned to the creator." if refund else ""
    await m.reply_text(f"🗑 Coupon deleted.{note}")


@app.on_message(command("coupons"))
async def _help(_, m: types.Message):
    await m.reply_text(
        "🎟 <b>Coupons</b>\n<blockquote>/create_coupon <code>CODE amount users</code>\n"
        "/coupon <code>CODE</code> · claim\n/status · coupon status\n/del_coupon · delete</blockquote>\n"
        "One coupon per group. Admins with Premium pay from their own balance.")
