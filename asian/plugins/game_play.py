# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.

"""Hack, Card aur Roulette. Ek group mein ek waqt par ek game.

Jo coins daanv par lagte hain wo Mongo (escrow) mein likhe rehte hain, taaki
restart hone par sabko wapas mil jayein.
"""

import asyncio
import random
import uuid

from pyrogram import enums, filters

from asian import app, db, logger, tasks
from asian.core.economy import GameError, deal_cards, hack_score
from asian.helpers._group import args, is_admin
from asian.plugins.game_economy import amount_of, command, eco, game_command, mention

JOIN_TIME, TURN_TIME, HACK_TIME = 120, 60, 1800
MAX_PLAYERS = 20
BOOT = uuid.uuid4().hex
games: dict = {}  # chat_id -> Game


class Game:
    def __init__(self, kind, chat_id, stake, host, limit):
        self.id, self.kind, self.chat_id = uuid.uuid4().hex, kind, chat_id
        self.stake, self.host, self.limit = stake, host.id, limit
        self.players: dict = {}  # uid -> naam
        self.state = "joining"
        self.timer = None
        self.data: dict = {}

    def who(self, uid) -> str:
        return mention(uid, self.players[uid])

    def wait(self, seconds, func) -> None:
        """Pichhla timer hata kar naya. func(game) baad mein chalega."""
        self.cancel()
        self.timer = asyncio.create_task(self._later(seconds, func))

    async def _later(self, seconds, func):
        await asyncio.sleep(seconds)
        self.timer = None
        try:
            await func(self)
        except Exception as ex:
            logger.warning("Game timer failed: %s", type(ex).__name__)
            await refund(self, "⚠️ Game atak gaya, coins wapas.")

    def cancel(self) -> None:
        if self.timer and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = None


async def say(game, text):
    try:
        await app.send_message(game.chat_id, text)
    except Exception as ex:
        logger.warning("Game message failed: %s", type(ex).__name__)


async def join(game: Game, user, stake: int) -> None:
    if game.state != "joining" and game.kind != "hack":
        raise GameError("Join ka time khatam ho gaya.")
    _check_seat(game, user, stake)
    await eco.take(user.id, stake, user.first_name)
    await db.db.escrow.update_one(
        {"_id": game.id}, {"$set": {"boot": BOOT, f"stakes.{user.id}": stake}}, upsert=True)
    # upar ke await ke dauran game badal sakta hai: dobara jaancho, fail ho to paisa wapas
    try:
        _check_seat(game, user, stake)
    except GameError:
        if user.id not in game.players:
            await db.db.escrow.update_one({"_id": game.id}, {"$unset": {f"stakes.{user.id}": ""}})
        await eco.add(user.id, stake)
        raise
    game.players[user.id] = user.first_name or "User"


def _check_seat(game: Game, user, stake: int) -> None:
    allowed = ("joining", "playing") if game.kind == "hack" else ("joining",)
    if game.state not in allowed:
        raise GameError("Join ka time khatam ho gaya.")
    if user.id in game.players:
        raise GameError("Tum pehle se game mein ho.")
    if stake != game.stake:
        raise GameError(f"Amount ${game.stake:,} hi hona chahiye.")
    if len(game.players) >= game.limit:
        raise GameError("Game full hai.")


def close(game: Game) -> bool:
    """False = koi aur pehle hi band kar chuka (do baar payout nahi)."""
    if game.state == "over":
        return False
    game.state = "over"
    game.cancel()
    if games.get(game.chat_id) is game:
        games.pop(game.chat_id)
    return True


async def refund(game: Game, note: str) -> None:
    if not close(game):
        return
    for uid in game.players:
        await eco.add(uid, game.stake)
    await db.db.escrow.delete_one({"_id": game.id})
    await say(game, note)


async def payout(game: Game, winners: list) -> str:
    """Pot winners mein barabar; tax sirf munafe par."""
    share = game.stake * len(game.players) // len(winners)
    lines = []
    for uid in winners:
        u = await eco.user(uid)
        won = share - eco.tax(u, max(share - game.stake, 0))
        await eco.add(uid, won)
        lines.append(f"🏆 {game.who(uid)} · ${won:,}")
    await db.db.escrow.delete_one({"_id": game.id})
    return "\n".join(lines)


async def new_game(m, kind, stake, limit) -> Game:
    if m.chat.id in games:
        raise GameError("Is group mein ek game pehle se chal raha hai.")
    if stake <= 0:
        raise GameError("Amount 0 se zyada rakho.")
    game = games[m.chat.id] = Game(kind, m.chat.id, stake, m.from_user, limit)
    return game


def running(m, kind) -> Game:
    game = games.get(m.chat.id)
    if not game or game.kind != kind:
        raise GameError(f"Abhi koi {kind} game nahi chal raha.")
    return game


@app.on_message(command("endgame", group_only=True))
async def _endgame(_, m):
    game = games.get(m.chat.id)
    if not game or not m.from_user:
        return await m.reply_text("Koi game nahi chal raha.")
    if m.from_user.id != game.host and not await is_admin(m.chat.id, m.from_user.id):
        return await m.reply_text("Sirf host ya admin band kar sakta hai.")
    await refund(game, "Game band. Sabke coins wapas.")


# ---------- hack ----------

async def _hack_timeout(game):
    await refund(game, f"⌛ Hack game ka time khatam. Password tha <code>{game.data['secret']}</code>. Coins wapas.")


@app.on_message(command("hack", group_only=True))
@game_command
async def _hack(_, m):
    parts = args(m).split()
    if len(parts) != 2 or parts[1] not in ("3", "4", "5", "6"):
        raise GameError("Aise: /hack 5000 5 (length 3 se 6)")
    game = await new_game(m, "hack", amount_of(parts[0]), MAX_PLAYERS)
    game.data["secret"] = "".join(random.choices("0123456789", k=int(parts[1])))
    game.wait(HACK_TIME, _hack_timeout)
    await m.reply_text(
        f"🛸 <b>Hack shuru!</b>\n<blockquote>Password: {parts[1]} digits\nEntry: ${game.stake:,}\n"
        f"/register {game.stake} · phir /guess</blockquote>")


@app.on_message(command("register", group_only=True))
@game_command
async def _register(_, m):
    game = running(m, "hack")
    parts = args(m).split()
    await join(game, m.from_user, amount_of(parts[0]) if parts else 0)
    await m.reply_text(f"✅ Register ho gaye. Pot: ${game.stake * len(game.players):,}")


@app.on_message(command("guess", group_only=True))
@game_command
async def _guess(_, m):
    game, guess = running(m, "hack"), args(m)
    secret = game.data["secret"]
    if m.from_user.id not in game.players:
        raise GameError(f"Pehle /register {game.stake} karo.")
    if len(guess) != len(secret) or not (guess.isascii() and guess.isdecimal()):
        raise GameError(f"{len(secret)} digits likho.")
    hacks, glitches = hack_score(secret, guess)
    if hacks < len(secret):
        return await m.reply_text(f"<code>{guess}</code> → Hacks: <b>{hacks}</b> · Glitches: <b>{glitches}</b>")
    if close(game):
        await m.reply_text(f"🔓 Password mil gaya: <code>{secret}</code>\n{await payout(game, [m.from_user.id])}")


@app.on_message(command("end_hack", group_only=True))
@game_command
async def _end_hack(_, m):
    game = running(m, "hack")
    if m.from_user.id != game.host:
        raise GameError("Sirf host band kar sakta hai.")
    await refund(game, f"Hack band. Password tha <code>{game.data['secret']}</code>. Coins wapas.")


# ---------- card ----------

async def _card_start(game):
    if game.state != "joining":
        return
    if len(game.players) < 2:
        return await refund(game, "Card game: poore player nahi aaye. Coins wapas.")
    game.state = "playing"
    hands = deal_cards(len(game.players))
    game.data.update(
        hands={uid: dict(zip("abcd", hand)) for uid, hand in zip(game.players, hands)},
        points=dict.fromkeys(game.players, 0), round=0, picks={})
    await _card_round(game)


async def _card_round(game):
    if game.state == "over":
        return
    game.data["round"] += 1
    game.data.update(picks={}, open=True)
    await say(game, f"🃏 <b>Round {game.data['round']}/4</b>\n/flip a, b, c ya d (group ya bot DM). {TURN_TIME}s.")
    game.wait(TURN_TIME, _card_resolve)


async def _card_resolve(game):
    d = game.data
    if game.state == "over":
        return
    d["open"] = False
    played = {}
    for uid, hand in d["hands"].items():
        letter = d["picks"].get(uid) or random.choice(list(hand))  # auto play
        played[uid] = hand.pop(letter)
    best, total = max(played.values()), sum(played.values())
    lines = []
    for uid, card in played.items():
        if card == best:
            d["points"][uid] += total
        lines.append(f"{game.who(uid)} → {card}{' ⭐' if card == best else ''}")
    await say(game, f"Round {d['round']} · pot points {total}\n<blockquote>" + "\n".join(lines) + "</blockquote>")
    if d["round"] < 4:
        return await _card_round(game)
    top = max(d["points"].values())
    if close(game):
        board = "\n".join(f"{game.who(u)}: {p}" for u, p in sorted(d["points"].items(), key=lambda x: -x[1]))
        won = await payout(game, [u for u, p in d["points"].items() if p == top])
        await say(game, f"<b>Card game khatam</b>\n<blockquote>{board}</blockquote>\n{won}")


@app.on_message(command("card", group_only=True))
@game_command
async def _card(_, m):
    parts = args(m).split()
    if len(parts) != 2 or not parts[1].isdecimal() or not 2 <= int(parts[1]) <= 6:
        raise GameError("Aise: /card 500 4 (2 se 6 players)")
    game = await new_game(m, "card", amount_of(parts[0]), int(parts[1]))
    try:
        await join(game, m.from_user, game.stake)  # host khud join
    except Exception:
        close(game)
        raise
    game.wait(JOIN_TIME, _card_start)
    await m.reply_text(f"🃏 <b>Card game</b> · entry ${game.stake:,}\nJoin: <code>/bet {game.stake}</code> (2 min)")


@app.on_message(command("bet", group_only=True))
@game_command
async def _bet(_, m):
    game = running(m, "card")
    parts = args(m).split()
    await join(game, m.from_user, amount_of(parts[0]) if parts else 0)
    await m.reply_text(f"✅ Join ho gaye ({len(game.players)}/{game.limit})")
    if len(game.players) == game.limit:
        game.wait(0, _card_start)


@app.on_message(command("flip"))
@game_command
async def _flip(_, m):
    uid, letter = m.from_user.id, args(m).lower()
    private = m.chat.type == enums.ChatType.PRIVATE
    game = next((g for g in games.values() if g.kind == "card" and g.state == "playing"
                 and uid in g.players and (private or g.chat_id == m.chat.id)), None)
    if not game:
        raise GameError("Tum kisi chalte card game mein nahi ho.")
    if not game.data["open"] or uid in game.data["picks"]:
        raise GameError("Is round ki chaal chal chuke ho.")
    if letter not in game.data["hands"][uid]:
        raise GameError("Bache hue card: " + " ".join(game.data["hands"][uid]))
    game.data["picks"][uid] = letter
    await m.reply_text("✅ Chaal le li.")
    if len(game.data["picks"]) == len(game.players):
        game.data["open"] = False
        game.wait(0, _card_resolve)


# ---------- roulette ----------

async def _roulette_start(game):
    if game.state != "joining":
        return
    if len(game.players) < 2:
        return await refund(game, "Roulette: poore player nahi aaye. Coins wapas.")
    game.state = "playing"
    game.data.update(alive=list(game.players), bids={})
    await _roulette_round(game)


async def _roulette_round(game):
    if game.state == "over":
        return
    game.data.update(bids={}, open=True)
    alive = " ".join(game.who(u) for u in game.data["alive"])
    await say(game, f"🎯 <b>Bid karo!</b> Bot ke DM mein <code>/bid number</code> · {TURN_TIME}s\n{alive}")
    game.wait(TURN_TIME, _roulette_resolve)


async def _roulette_resolve(game):
    if game.state == "over":
        return
    game.data["open"] = False
    alive, bids = game.data["alive"], game.data["bids"]
    low = min(bids.get(u, 0) for u in alive)  # bid nahi ki = 0
    out = random.choice([u for u in alive if bids.get(u, 0) == low])
    alive.remove(out)
    board = "\n".join(f"{game.who(u)}: {bids.get(u, 'bid nahi')}" for u in [*alive, out])
    await say(game, f"<blockquote>{board}</blockquote>\n❌ {game.who(out)} bahar.")
    if len(alive) > 1:
        return await _roulette_round(game)
    if close(game):
        await say(game, f"<b>Roulette khatam</b>\n{await payout(game, alive)}")


@app.on_message(command("roulette", group_only=True))
@game_command
async def _roulette(_, m):
    parts = args(m).lower().split()
    if len(parts) != 2 or not (parts[1] == "all" or parts[1].isdecimal() and 2 <= int(parts[1]) <= MAX_PLAYERS):
        raise GameError(f"Aise: /roulette 1000 4 ya /roulette 1000 all (max {MAX_PLAYERS})")
    limit = MAX_PLAYERS if parts[1] == "all" else int(parts[1])
    game = await new_game(m, "roulette", amount_of(parts[0]), limit)
    game.wait(JOIN_TIME, _roulette_start)
    await m.reply_text(
        f"🎯 <b>Roulette</b> · entry ${game.stake:,}\nJoin: <code>/join {game.stake}</code> (2 min, host bhi)")


@app.on_message(command("join", group_only=True))
@game_command
async def _join(_, m):
    game = running(m, "roulette")
    parts = args(m).split()
    await join(game, m.from_user, amount_of(parts[0]) if parts else 0)
    await m.reply_text(f"✅ Join ho gaye ({len(game.players)}/{game.limit})")
    if len(game.players) == game.limit:
        game.wait(0, _roulette_start)


@app.on_message(command("bid") & filters.private)
@game_command
async def _bid(_, m):
    uid = m.from_user.id
    game = next((g for g in games.values() if g.kind == "roulette" and g.state == "playing"
                 and g.data["open"] and uid in g.data["alive"] and uid not in g.data["bids"]), None)
    if not game:
        raise GameError("Abhi tumhari koi bid baaki nahi.")
    game.data["bids"][uid] = amount_of(args(m))
    await m.reply_text("✅ Bid le li.")
    if all(u in game.data["bids"] for u in game.data["alive"]):
        game.data["open"] = False
        game.wait(0, _roulette_resolve)


async def refund_old() -> None:
    """Restart se pehle ke adhoore game: coins wapas."""
    try:
        async for doc in db.db.escrow.find({"boot": {"$ne": BOOT}}):
            # pehle mitao, taaki dobara restart par do baar na mile
            await db.db.escrow.delete_one({"_id": doc["_id"]})
            for uid, stake in doc.get("stakes", {}).items():
                await eco.add(int(uid), stake)
    except Exception as ex:
        logger.warning("Game refund failed: %s", type(ex).__name__)


tasks.append(asyncio.create_task(refund_old()))
