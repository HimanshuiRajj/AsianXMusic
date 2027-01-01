# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.

"""Virtual coins ke niyam. Sirf in-game paisa, asli paise ka koi len-den nahi.

Ek hi bot process hai, isliye har badlav ek LOCK ke andar (double spend nahi).
Rakam ya limit badalni ho to RULES badlo.
"""

import asyncio
import random
import time
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
DAY = 86400
# (normal, premium) ya ek hi number. Owner /ui -> Game settings se badal sakta hai.
DEFAULTS = {
    "daily": (2000, 5000), "daily_xp": (50, 200),
    "kill": ((100, 200), (200, 400)), "kill_xp": ((0, 10), (10, 20)),
    "rob_cap": (10_000, 30_000), "rob_xp": ((0, 50), (0, 100)),
    "kills_day": (200, 400), "robs_day": (150, 300),
    "tax": (10, 5), "protect_days": (1, 2),
    "protect_cost": 500,  # per din
    "revive_cost": 500,
    "dead_hours": 6,  # itni der baad khud zinda
    "wallet_share": 30,  # premium: kul paise ka itna % wallet mein
    "claim_reward": 10_000, "claim_members": 20,
}
# key: /ui mein dikhne wala naam
TUNABLE = {
    "daily": "Daily reward", "daily_xp": "Daily XP", "kill": "Kill reward", "kill_xp": "Kill XP",
    "rob_cap": "Max rob", "rob_xp": "Rob XP", "kills_day": "Kills per day", "robs_day": "Robs per day",
    "tax": "Tax %", "protect_cost": "Protection price", "revive_cost": "Revive price",
    "dead_hours": "Dead hours", "wallet_share": "Wallet %", "claim_reward": "Claim reward",
    "claim_members": "Claim members",
}
RULES = dict(DEFAULTS)


def _flat(value) -> list[int]:
    return [n for v in value for n in _flat(v)] if isinstance(value, (tuple, list)) else [value]


def _shape(like, numbers):
    """like jaisa dhaancha, numbers se bhara."""
    return tuple(_shape(v, numbers) for v in like) if isinstance(like, tuple) else next(numbers)


def rule_text(key: str) -> str:
    return " ".join(map(str, _flat(RULES[key])))


def parse_rule(key: str, text: str) -> list[int]:
    parts = text.replace(",", "").split()
    need = len(_flat(DEFAULTS[key]))
    top = 100 if key in ("tax", "wallet_share") else 168 if key == "dead_hours" else 10**9
    if len(parts) != need or not all(p.isascii() and p.isdecimal() and int(p) <= top for p in parts):
        raise GameError(f"{need} numbers required (0 to {top:,}), separated by spaces. Current: {rule_text(key)}")
    numbers = [int(p) for p in parts]
    if key in ("kill", "kill_xp", "rob_xp") and any(numbers[i] > numbers[i + 1] for i in (0, 2)):
        raise GameError("Order: normal-min normal-max premium-min premium-max (min must not exceed max).")
    return numbers


def apply_rules(saved: dict) -> None:
    RULES.clear()
    RULES.update(DEFAULTS)
    for key, numbers in saved.items():
        if key in DEFAULTS:
            RULES[key] = _shape(DEFAULTS[key], iter(numbers))


class GameError(Exception):
    """User ko dikhane wala message."""


def new_user(uid: int) -> dict:
    return {
        "_id": uid, "name": "User", "coins": 0, "wallet": 0, "xp": 0, "kills": 0, "robs": 0,
        "day": "", "dkills": 0, "drobs": 0, "daily": "", "protect_until": 0,
        "dead_until": 0, "premium_until": 0, "emoji": "",
    }


class Economy:
    def __init__(self, store, now=time.time):
        """store: async get(uid) -> dict | None, async put(doc)."""
        self.store, self.now = store, now
        self.lock = asyncio.Lock()

    def today(self) -> str:
        return datetime.fromtimestamp(self.now(), IST).strftime("%Y-%m-%d")

    def premium(self, u: dict) -> int:
        """RULES ka index: 1 premium, 0 normal."""
        return int(u["premium_until"] > self.now())

    def rule(self, key: str, u: dict):
        return RULES[key][self.premium(u)]

    def tax(self, u: dict, amount: int) -> int:
        return amount * self.rule("tax", u) // 100

    async def user(self, uid: int, name: str = None) -> dict:
        u = {**new_user(uid), **(await self.store.get(uid) or {})}
        if name:
            u["name"] = name[:40]
        if u["day"] != self.today():
            u.update(day=self.today(), dkills=0, drobs=0)
        return u

    def _alive(self, u: dict, msg="You are dead right now. Use /revive.") -> None:
        if u["dead_until"] > self.now():
            raise GameError(msg)

    async def daily(self, uid, name) -> tuple[int, int]:
        async with self.lock:
            u = await self.user(uid, name)
            if u["daily"] == self.today():
                raise GameError("You already claimed today's reward. Come back after midnight IST.")
            coins, xp = self.rule("daily", u), self.rule("daily_xp", u)
            u.update(daily=self.today(), coins=u["coins"] + coins, xp=u["xp"] + xp)
            await self.store.put(u)
            return coins, xp

    async def add(self, uid, amount: int, name: str = None) -> None:
        async with self.lock:
            u = await self.user(uid, name)
            u["coins"] += amount
            await self.store.put(u)

    async def take(self, uid, amount: int, name: str = None) -> None:
        async with self.lock:
            u = await self.user(uid, name)
            if amount <= 0 or u["coins"] < amount:
                raise GameError(f"Not enough coins. Balance: ${u['coins']:,}")
            u["coins"] -= amount
            await self.store.put(u)

    async def kill(self, uid, name, tid, tname) -> tuple[int, int]:
        if uid == tid:
            raise GameError("You cannot kill yourself.")
        async with self.lock:
            u, t = await self.user(uid, name), await self.user(tid, tname)
            self._alive(u)
            self._alive(t, "That user is already dead.")
            if t["protect_until"] > self.now():
                raise GameError("That user is protected 🛡")
            if u["dkills"] >= self.rule("kills_day", u):
                raise GameError("You have reached today's kill limit.")
            coins = random.randint(*self.rule("kill", u))
            xp = random.randint(*self.rule("kill_xp", u))
            u.update(coins=u["coins"] + coins, xp=u["xp"] + xp, kills=u["kills"] + 1, dkills=u["dkills"] + 1)
            t["dead_until"] = self.now() + RULES["dead_hours"] * 3600
            await self.store.put(u)
            await self.store.put(t)
            return coins, xp

    async def rob(self, uid, name, tid, tname, amount: int) -> tuple[int, int]:
        if uid == tid:
            raise GameError("You cannot rob yourself.")
        async with self.lock:
            u, t = await self.user(uid, name), await self.user(tid, tname)
            self._alive(u)
            if t["protect_until"] > self.now():
                raise GameError("That user is protected 🛡")
            if u["drobs"] >= self.rule("robs_day", u):
                raise GameError("You have reached today's rob limit.")
            got = min(amount, self.rule("rob_cap", u), t["coins"])
            if got <= 0:
                raise GameError("That user has no coins to rob.")
            xp = random.randint(*self.rule("rob_xp", u))
            u.update(coins=u["coins"] + got, xp=u["xp"] + xp, robs=u["robs"] + 1, drobs=u["drobs"] + 1)
            t["coins"] -= got
            await self.store.put(u)
            await self.store.put(t)
            return got, xp

    async def give(self, uid, name, tid, tname, amount: int) -> tuple[int, int]:
        if uid == tid or amount <= 0:
            raise GameError("Enter a valid amount and give it to someone else.")
        async with self.lock:
            u, t = await self.user(uid, name), await self.user(tid, tname)
            if u["coins"] < amount:
                raise GameError(f"Not enough coins. Balance: ${u['coins']:,}")
            tax = self.tax(u, amount)
            u["coins"] -= amount
            t["coins"] += amount - tax
            await self.store.put(u)
            await self.store.put(t)
            return amount - tax, tax

    async def protect(self, uid, name, days: int) -> int:
        async with self.lock:
            u = await self.user(uid, name)
            if not 1 <= days <= self.rule("protect_days", u):
                raise GameError("Normal: /protect 1d · Premium: /protect 1d or 2d")
            if u["protect_until"] > self.now():
                raise GameError("Protection is already active.")
            cost = RULES["protect_cost"] * days
            if u["coins"] < cost:
                raise GameError(f"Protection ${cost:,} for protection. You don't have enough coins.")
            u.update(coins=u["coins"] - cost, protect_until=self.now() + days * DAY)
            await self.store.put(u)
            return cost

    async def revive(self, uid, name, tid, tname) -> int:
        async with self.lock:
            u = await self.user(uid, name)
            t = u if uid == tid else await self.user(tid, tname)
            if t["dead_until"] <= self.now():
                raise GameError("That user is already alive.")
            cost = RULES["revive_cost"]
            if u["coins"] < cost:
                raise GameError(f"Revive costs ${cost:,}. You don't have enough coins.")
            u["coins"] -= cost
            t["dead_until"] = 0
            await self.store.put(u)
            await self.store.put(t)
            return cost

    async def wallet(self, uid, name, action: str, amount: int) -> dict:
        async with self.lock:
            u = await self.user(uid, name)
            if amount <= 0:
                raise GameError("Enter a valid amount.")
            if action == "deposit":
                if not self.premium(u):
                    raise GameError("Only Premium users can deposit into the wallet.")
                room = (u["coins"] + u["wallet"]) * RULES["wallet_share"] // 100 - u["wallet"]
                if amount > min(room, u["coins"]):
                    raise GameError(f"You can deposit at most ${max(min(room, u['coins']), 0):,} right now.")
                u["coins"] -= amount
                u["wallet"] += amount
            else:
                if amount > u["wallet"]:
                    raise GameError(f"Your wallet only has ${u['wallet']:,}.")
                u["wallet"] -= amount
                u["coins"] += amount
            await self.store.put(u)
            return u

    async def set_premium(self, uid, days: int) -> float:
        async with self.lock:
            u = await self.user(uid)
            u["premium_until"] = max(u["premium_until"], self.now()) + days * DAY if days > 0 else 0
            await self.store.put(u)
            return u["premium_until"]

    async def set_emoji(self, uid, emoji: str) -> None:
        async with self.lock:
            u = await self.user(uid)
            u["emoji"] = emoji
            await self.store.put(u)


# ---------- game ke hisaab ----------

def hack_score(secret: str, guess: str) -> tuple[int, int]:
    """(hacks = sahi jagah, glitches = hai par galat jagah)."""
    hacks = sum(a == b for a, b in zip(secret, guess))
    common = sum(min(secret.count(d), guess.count(d)) for d in set(guess))
    return hacks, common - hacks


def deal_cards(players: int, rng=random) -> list[list[int]]:
    """Har player ko 4 card (1-10), sabka total barabar."""
    total = rng.randint(16, 28)
    hands = []
    while len(hands) < players:
        hand = [rng.randint(1, 10) for _ in range(3)]
        last = total - sum(hand)
        if 1 <= last <= 10:
            hands.append([*hand, last])
    return hands
