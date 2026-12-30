"""Anime Mafia — o'yin mantig'i."""
import asyncio
import html
import logging
import random
import time
from dataclasses import dataclass

from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
import db
from roles import MAFIA, ROLES, TEAM_TITLES, TOWN

log = logging.getLogger(__name__)

GAMES: dict = {}       # chat_id -> Game
USER_GAME: dict = {}   # user_id -> chat_id

LOBBY, NIGHT, DAY, VOTING, RESOLVE, ENDED = "lobby", "night", "day", "voting", "resolve", "ended"

PROMPTS = {
    "kill": "📓 Kimni o'ldirasiz?",
    "silence": "💋 Kimni jim qilasiz?",
    "flip": "🦋 Kimning tekshiruv natijasini buzasiz?",
    "heal": "🩺 Kimni davolaysiz?",
    "protect": "🛡 Kimni himoya qilasiz?",
    "check": "🔍 Kimni tekshirasiz?",
    "track": "👁 Kimni kuzatasiz?",
    "vigil": "⚔ Kimni o'ldirasiz? (butun o'yinda faqat 1 marta)",
    "johan_kill": "👤 Kimni yo'q qilasiz?",
    "shoot": "🔫 Kimni otasiz?",
}
EXTRA = {"misa": "silence", "aizen": "flip", "chopper": "heal", "kakashi": "protect",
         "l": "check", "hinata": "track", "johan": "johan_kill"}


def esc(s) -> str:
    return html.escape(str(s))


def build_roles(n: int) -> list:
    mafia_n = 1 if n < 7 else 2 if n < 11 else 3 if n < 15 else 4
    roles = ["kira"] + random.sample(["misa", "aizen", "madara"], mafia_n - 1)
    specials = [(5, "l"), (6, "chopper"), (7, "kakashi"), (7, "hisoka"), (8, "gojo"),
                (9, "levi"), (10, "hinata"), (10, "johan"), (11, "armin")]
    for need, r in specials:
        if n >= need and len(roles) < n:
            roles.append(r)
    while len(roles) < n:
        roles.append("usopp")
    random.shuffle(roles)
    return roles


SUPPORT_MAFIA = ("misa", "aizen", "madara")


def assign_roles(ids: list, wishes: dict):
    """Rollarni tarqatadi. wishes: {uid: chiptadagi rol}.

    (rollar {uid: rol}, chiptasi ishlaganlar to'plami) qaytaradi.
    Bir rolni bir necha kishi xohlasa, tasodifiy bittasi oladi.
    """
    pool = build_roles(len(ids))
    order = random.sample(ids, len(ids))
    result: dict = {}
    for uid in order:
        want = wishes.get(uid)
        if not want or want in result.values():
            continue
        if want in SUPPORT_MAFIA and want not in pool:
            # qo'shimcha mafiya roli tasodifiy tanlanadi: o'rniga xohlanganini qo'yamiz
            other = next((r for r in pool if r in SUPPORT_MAFIA), None)
            if other:
                pool[pool.index(other)] = want
        if want in pool:
            pool.remove(want)
            result[uid] = want
    used = set(result)
    for uid in order:
        if uid not in result:
            result[uid] = pool.pop()
    return result, used


@dataclass
class Player:
    uid: int
    name: str
    role: str = "usopp"
    alive: bool = True
    heal_self_used: bool = False
    vigil_used: bool = False
    gojo_used: bool = False
    shield: bool = False  # do'kondan olingan qalqon
    bullets: int = 0      # L ning to'pponchasidagi o'qlar


class Game:
    def __init__(self, bot, chat_id, creator_id, username, title="guruh"):
        self.bot = bot
        self.chat_id = chat_id
        self.creator_id = creator_id
        self.username = username
        self.title = title
        self.players: dict = {}
        self.state = LOBBY
        self.deadline = time.monotonic() + config.REG_TIME
        self.force_start = False
        self.warned: set = set()
        self.lobby_msg_id = None
        self.task = None
        self.round = 0
        self.night_actions: dict = {}
        self.pending: set = set()
        self.night_event = asyncio.Event()
        self.killer_id = None
        self.votes: dict = {}
        self.vote_event = asyncio.Event()
        self.silenced: set = set()
        self.idle = 0
        self.round_deaths = 0
        self.hisoka_won = False
        self.used_tickets: list = []  # [(uid, rol)]
        self.shield_spent: list = []

    # ---------- yordamchilar ----------
    def alive(self):
        return [p for p in self.players.values() if p.alive]

    def team(self, p):
        return ROLES[p.role].team

    def nm(self, uid):
        return esc(self.players[uid].name)

    def role_label(self, p):
        r = ROLES[p.role]
        return f"{r.emoji} {r.name}"

    async def _send(self, chat_id, text, markup=None):
        # Telegram limitiga (flood) tushsa, kutib qayta yuboradi
        for _ in range(3):
            try:
                return await self.bot.send_message(chat_id, text, reply_markup=markup)
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
            except TelegramAPIError as e:
                log.warning("xabar yuborilmadi (%s): %s", chat_id, e)
                return None
        return None

    async def say(self, text, markup=None):
        return await self._send(self.chat_id, text, markup)

    async def dm(self, uid, text, markup=None):
        return await self._send(uid, text, markup)

    # ---------- ro'yxatdan o'tish ----------
    def lobby_text(self):
        left = max(0, int(self.deadline - time.monotonic()))
        plist = "\n".join(f"{i}. {esc(p.name)}" for i, p in enumerate(self.players.values(), 1)) or "—"
        return (
            "🎌 <b>Anime Mafia</b>\n\nRo'yxatdan o'tish ochiq! Tugmani bosing — bot sizni "
            "shaxsiy chatda ro'yxatga oladi.\n\n"
            f"👥 O'yinchilar ({len(self.players)}/{config.MAX_PLAYERS}):\n{plist}\n\n"
            f"⏳ Qoldi: {left} soniya · kamida {config.MIN_PLAYERS} kishi kerak"
        )

    def lobby_markup(self):
        url = f"https://t.me/{self.username}?start=join{abs(self.chat_id)}"
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="➕ Qo'shilish", url=url)]])

    async def refresh_lobby(self):
        if not self.lobby_msg_id or self.state != LOBBY:
            return
        try:
            await self.bot.edit_message_text(
                self.lobby_text(), chat_id=self.chat_id, message_id=self.lobby_msg_id,
                reply_markup=self.lobby_markup())
        except TelegramAPIError:
            pass

    def add_player(self, uid, name):
        if self.state != LOBBY:
            return False, "O'yin allaqachon boshlangan."
        if uid in self.players:
            return False, "Siz allaqachon ro'yxatdasiz."
        other = USER_GAME.get(uid)
        if other and other != self.chat_id:
            return False, "Siz boshqa guruhdagi o'yindasiz."
        if len(self.players) >= config.MAX_PLAYERS:
            return False, "O'yin to'lgan."
        self.players[uid] = Player(uid, name)
        USER_GAME[uid] = self.chat_id
        return True, "ok"

    def remove_player(self, uid):
        if self.state != LOBBY or uid not in self.players:
            return False
        del self.players[uid]
        if USER_GAME.get(uid) == self.chat_id:
            USER_GAME.pop(uid, None)
        return True

    def extend(self, seconds=30):
        self.deadline += seconds
        self.warned.clear()

    async def lobby_loop(self):
        tick = 0
        while not self.force_start:
            left = self.deadline - time.monotonic()
            if left <= 0:
                break
            for mark in (30, 10):
                if left <= mark and mark not in self.warned:
                    self.warned.add(mark)
                    await self.say(f"⏳ Ro'yxatga olish tugashiga ~{mark} soniya qoldi!")
            tick += 1
            if tick % 10 == 0:
                await self.refresh_lobby()
            await asyncio.sleep(1)

    # ---------- asosiy sikl ----------
    async def run(self):
        try:
            await self.lobby_loop()
            if len(self.players) < config.MIN_PLAYERS:
                await self.say(f"❌ O'yinchilar yetarli emas (kamida {config.MIN_PLAYERS}). O'yin bekor qilindi.")
                return
            await self.start_game()
            while True:
                await self.night_phase()
                if await self.finish_if_won():
                    return
                await self.day_phase()
                if await self.finish_if_won():
                    return
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("O'yinda xatolik")
            self.refund_tickets()
            await self.say("⚠ Kutilmagan xatolik yuz berdi, o'yin to'xtatildi.")
        finally:
            self.cleanup()

    def cleanup(self):
        self.state = ENDED
        for uid in list(self.players):
            if USER_GAME.get(uid) == self.chat_id:
                USER_GAME.pop(uid, None)
        if GAMES.get(self.chat_id) is self:
            GAMES.pop(self.chat_id, None)

    def refund_tickets(self):
        for uid, role in self.used_tickets:
            try:
                db.give_item(uid, f"role:{role}")
            except Exception:
                log.exception("Chiptani qaytarib bo'lmadi: %s %s", uid, role)
        self.used_tickets = []

    async def start_game(self):
        self.state = RESOLVE  # ro'yxat yopildi: endi hech kim qo'shila yoki chiqa olmaydi
        wishes = {uid: db.next_role(uid) for uid in self.players}
        assigned, used = assign_roles(list(self.players), wishes)
        for uid, p in self.players.items():
            p.role = assigned[uid]
            p.shield = db.qty(uid, "shield") > 0
            p.bullets = config.L_BULLETS if p.role == "l" else 0
            if uid in used and db.consume(uid, f"role:{p.role}"):
                self.used_tickets.append((uid, p.role))
                if not db.qty(uid, f"role:{p.role}"):
                    db.set_next_role(uid, None)
        mafia = [p for p in self.players.values() if self.team(p) == MAFIA]
        for p in self.players.values():
            r = ROLES[p.role]
            text = (f"{r.emoji} <b>Sizning rolingiz: {r.name}</b>\n"
                    f"<i>{r.anime}</i> · {TEAM_TITLES[r.team]}\n\n{r.desc}")
            if r.team == MAFIA:
                mates = [m for m in mafia if m.uid != p.uid]
                if mates:
                    text += "\n\n🤝 Jamoadoshlaringiz:\n" + "\n".join(
                        f"• {esc(m.name)} — {self.role_label(m)}" for m in mates)
                text += "\n\n💬 Tunda menga yozgan xabaringiz mafiya jamoasiga yetkaziladi."
            if (p.uid, p.role) in self.used_tickets:
                text += "\n\n🎟 Rol chiptangiz ishlatildi."
            elif wishes.get(p.uid):
                text += "\n\n🎟 Bu o'yinda chiptangiz ishlamadi — u saqlanib qoldi."
            if p.role == "l":
                text += f"\n\n🔫 To'pponchangizda {p.bullets} ta o'q bor."
            if p.shield:
                text += "\n\n🛡 Qalqoningiz tayyor."
            await self.dm(p.uid, text)
        counts = {}
        for p in self.players.values():
            counts[self.team(p)] = counts.get(self.team(p), 0) + 1
        comp = " · ".join(f"{TEAM_TITLES[t]}: {c}" for t, c in counts.items())
        await self.say(f"🎬 <b>O'yin boshlandi!</b> {len(self.players)} ta o'yinchi.\n{comp}\n\n"
                       "Rollaringiz shaxsiy xabarda yuborildi. /roles — rollar ro'yxati.")

    # ---------- TUN ----------
    def killer(self):
        for p in self.alive():
            if p.role == "kira":
                return p.uid
        for p in self.alive():
            if self.team(p) == MAFIA:
                return p.uid
        return None

    def kinds_for(self, p):
        kinds = []
        if p.uid == self.killer_id:
            kinds.append("kill")
        if p.role in EXTRA:
            kinds.append(EXTRA[p.role])
        if p.role == "levi" and not p.vigil_used:
            kinds.append("vigil")
        return kinds

    def targets_for(self, p, kind):
        res = []
        for q in self.alive():
            if q.uid == p.uid:
                ok = (kind == "heal" and not p.heal_self_used) or kind == "flip"
                if not ok:
                    continue
            if kind == "kill" and self.team(q) == MAFIA:
                continue
            res.append(q)
        return res

    def night_menu(self, p, kind):
        """(matn, tugmalar). L uchun 'check' menyusi ostida 🔫 tugmasi bor."""
        c = self.chat_id
        rows = [[InlineKeyboardButton(text=q.name[:30], callback_data=f"na:{c}:{kind}:{q.uid}")]
                for q in self.targets_for(p, kind)]
        text = f"🌙 <b>{self.round}-tun</b>\n{PROMPTS[kind]}"
        if kind == "shoot":
            text += f"\n🔫 Qolgan o'q: {p.bullets}"
            rows.append([InlineKeyboardButton(text="⬅ Tekshirishga qaytish", callback_data=f"na:{c}:back:0")])
        else:
            if kind == "check" and p.role == "l" and p.bullets > 0:
                rows.append([InlineKeyboardButton(text=f"🔫 Otish ({p.bullets} ta o'q)",
                                                  callback_data=f"na:{c}:gun:0")])
            rows.append([InlineKeyboardButton(text="⏭ O'tkazib yuborish", callback_data=f"na:{c}:{kind}:0")])
        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    def l_menu(self, uid, shoot):
        """L ning tekshirish va otish menyulari orasida almashish."""
        p = self.players.get(uid)
        if self.state != NIGHT or not p or not p.alive or p.role != "l" or (uid, "check") not in self.pending:
            return False, "Bu tanlov endi mumkin emas.", None
        if shoot and p.bullets <= 0:
            return False, "O'qingiz qolmagan.", None
        text, markup = self.night_menu(p, "shoot" if shoot else "check")
        return True, text, markup

    async def send_prompt(self, p, kind):
        text, markup = self.night_menu(p, kind)
        msg = await self.dm(p.uid, text, markup)
        if msg is None:
            self.pending.discard((p.uid, kind))
            self.night_actions[(p.uid, kind)] = None

    async def handle_night(self, uid, kind, target):
        # L o'qni "check" bilan bir tanlov qiladi: tekshirish yoki otish
        slot = (uid, "check") if kind == "shoot" else (uid, kind)
        if self.state != NIGHT or slot not in self.pending:
            return False, "Bu tanlov endi mumkin emas."
        p = self.players.get(uid)
        if not p or not p.alive:
            return False, "Siz o'yinda emassiz."
        if kind == "shoot" and (p.role != "l" or p.bullets <= 0 or not target):
            return False, "Otib bo'lmaydi."
        if target:
            if target not in [q.uid for q in self.targets_for(p, kind)]:
                return False, "Noto'g'ri tanlov."
        self.night_actions[(uid, kind)] = target or None
        self.pending.discard(slot)
        if kind == "kill" and target:
            for m in self.alive():
                if self.team(m) == MAFIA and m.uid != uid:
                    await self.dm(m.uid, f"📓 {self.nm(uid)} nishonni tanladi: <b>{self.nm(target)}</b>")
        if not self.pending:
            self.night_event.set()
        label = self.players[target].name if target else "o'tkazib yuborildi"
        return True, f"{'🔫 O' + chr(39) + 'q uzildi' if kind == 'shoot' else '✅ Tanlov'}: {label}"

    async def mafia_chat(self, uid, text):
        p = self.players.get(uid)
        if self.state != NIGHT or not p or not p.alive or self.team(p) != MAFIA:
            return
        for m in self.alive():
            if self.team(m) == MAFIA and m.uid != uid:
                await self.dm(m.uid, f"💬 <b>{esc(p.name)}</b>: {esc(text)}")

    async def night_phase(self):
        self.state = NIGHT
        self.round += 1
        self.round_deaths = 0
        self.night_actions = {}
        self.pending = set()
        self.night_event = asyncio.Event()
        self.killer_id = self.killer()
        for p in self.alive():
            for kind in self.kinds_for(p):
                self.pending.add((p.uid, kind))
        url = f"https://t.me/{self.username}"
        await self.say(
            f"🌙 <b>{self.round}-tun</b> boshlandi. Shahar uxlaydi, faol rollar harakat qilmoqda…\n"
            f"⏳ {config.NIGHT_TIME} soniya.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🤖 Botga o'tish", url=url)]]))
        for uid, kind in sorted(self.pending):
            await self.send_prompt(self.players[uid], kind)
        if not self.pending:
            self.night_event.set()
        try:
            await asyncio.wait_for(self.night_event.wait(), config.NIGHT_TIME)
        except asyncio.TimeoutError:
            pass
        self.state = RESOLVE
        deaths, notes = self.resolve_night()
        for uid in self.shield_spent:
            db.consume(uid, "shield")
        self.shield_spent = []
        self.round_deaths += len(deaths)
        if deaths:
            lines = [f"💀 <b>{esc(self.players[u].name)}</b> — {self.role_label(self.players[u])}" for u in deaths]
            await self.say("☀ Tong otdi. Tunda quyidagilar halok bo'ldi:\n" + "\n".join(lines))
        else:
            await self.say("☀ Tong otdi. Bu tun hech kim o'lmadi.")
        for uid, msgs in notes.items():
            # Kakashi halok bo'lsa ham nima uchunligini bilishi kerak
            if self.players[uid].alive or self.players[uid].role == "kakashi":
                await self.dm(uid, "\n".join(msgs))

    def resolve_night(self):
        A = self.night_actions
        notes: dict = {}

        def note(uid, text):
            notes.setdefault(uid, []).append(text)

        def acts(kind):
            return [(a, t) for (a, k), t in A.items() if k == kind and t]

        self.silenced = set()
        for a, t in acts("silence"):
            self.silenced.add(t)
            note(t, "💋 Misa sizni jim qildi: bugun ovoz bera olmaysiz va gapira olmaysiz.")
        flipped = {t for _, t in acts("flip")}
        protect = {t: a for a, t in acts("protect")}
        heal = {t: a for a, t in acts("heal")}
        for a, t in acts("vigil"):
            self.players[a].vigil_used = True
        for a, t in acts("shoot"):
            self.players[a].bullets -= 1
            note(a, f"🔫 Siz {self.nm(t)} ga o'q uzdingiz. Qolgan o'q: {self.players[a].bullets}")
        for a, t in acts("heal"):
            if a == t:
                self.players[a].heal_self_used = True

        targets = []
        for kind in ("kill", "shoot", "vigil", "johan_kill"):
            for _, t in acts(kind):
                if t not in targets:
                    targets.append(t)

        dead = []
        for t in targets:
            p = self.players[t]
            if not p.alive:
                continue
            if p.role == "gojo" and not p.gojo_used:
                p.gojo_used = True
                note(t, "♾ Cheksizlik: sizga hujum bo'ldi, lekin u sizga yetib bormadi! (Endi himoyangiz yo'q)")
                continue
            k = protect.get(t)
            if k and k != t and self.players[k].alive:
                if k not in dead:
                    dead.append(k)
                    note(k, "🛡 Siz himoya qilgan o'yinchi o'rniga jon berdingiz.")
                note(t, "🛡 Sizga hujum bo'ldi, lekin kimdir sizni himoya qildi!")
                continue
            if t in heal:
                note(heal[t], "🩺 Siz davolagan o'yinchiga hujum bo'ldi — uni qutqardingiz!")
                note(t, "🩺 Sizga hujum bo'ldi, lekin doktor sizni qutqardi!")
                continue
            if p.shield:
                p.shield = False
                self.shield_spent.append(t)
                note(t, "🛡 Qalqoningiz sizni qutqardi! (1 ta qalqon sarflandi)")
                continue
            if t not in dead:
                dead.append(t)

        for a, t in acts("check"):
            is_m = self.team(self.players[t]) == MAFIA
            if t in flipped:
                is_m = not is_m
            note(a, f"🔍 Tekshiruv: <b>{self.nm(t)}</b> — " + ("🔴 MAFIYA" if is_m else "🟢 mafiya emas"))
        for a, t in acts("track"):
            seen = [self.nm(x) for (u, _), x in A.items() if u == t and x]
            note(a, f"👁 Byakugan: <b>{self.nm(t)}</b> tunda " +
                 (f"{', '.join(seen)} ni ziyorat qildi." if seen else "hech kimni ziyorat qilmadi."))

        for uid in dead:
            self.players[uid].alive = False
        return dead, notes

    # ---------- KUN ----------
    async def day_phase(self):
        self.state = DAY
        alive = "\n".join(f"• {esc(p.name)}" for p in self.alive())
        sil = ""
        if self.silenced:
            sil = "\n\n💋 Jim qilingan: " + ", ".join(self.nm(u) for u in self.silenced if self.players[u].alive)
        await self.say(f"🗣 <b>{self.round}-kun</b> — muhokama ({config.DAY_TIME} soniya)\n\n"
                       f"Tirik o'yinchilar ({len(self.alive())}):\n{alive}{sil}")
        await asyncio.sleep(config.DAY_TIME)
        await self.voting()
        self.idle = 0 if self.round_deaths else self.idle + 1
        self.silenced = set()

    async def voting(self):
        self.state = VOTING
        self.votes = {}
        self.vote_event = asyncio.Event()
        rows = [[InlineKeyboardButton(text=p.name[:30], callback_data=f"vt:{self.chat_id}:{p.uid}")]
                for p in self.alive()]
        rows.append([InlineKeyboardButton(text="🚫 Hech kimga", callback_data=f"vt:{self.chat_id}:0")])
        await self.say(f"🗳 <b>Ovoz berish!</b> Kimni osamiz? ({config.VOTE_TIME} soniya)",
                       InlineKeyboardMarkup(inline_keyboard=rows))
        try:
            await asyncio.wait_for(self.vote_event.wait(), config.VOTE_TIME)
        except asyncio.TimeoutError:
            pass
        self.state = RESOLVE
        await self.tally()

    def eligible_voters(self):
        return [p for p in self.alive() if p.uid not in self.silenced]

    async def handle_vote(self, uid, target):
        if self.state != VOTING:
            return False, "Hozir ovoz berish vaqti emas."
        p = self.players.get(uid)
        if not p or not p.alive:
            return False, "Siz o'yinda emassiz yoki halok bo'lgansiz."
        if uid in self.silenced:
            return False, "💋 Siz jim qilingansiz — ovoz bera olmaysiz."
        if target:
            q = self.players.get(target)
            if not q or not q.alive:
                return False, "Bu o'yinchi tirik emas."
            if target == uid:
                return False, "O'zingizga ovoz bera olmaysiz."
        self.votes[uid] = target
        who = self.nm(target) if target else "hech kimga"
        await self.say(f"🗳 {esc(p.name)} → <b>{who}</b>")
        if all(v.uid in self.votes for v in self.eligible_voters()):
            self.vote_event.set()
        return True, "✅ Ovozingiz qabul qilindi."

    async def tally(self):
        counts: dict = {}
        for voter, t in self.votes.items():
            w = 2 if self.players[voter].role == "armin" else 1
            counts[t] = counts.get(t, 0) + w
        skip = counts.pop(0, 0)
        leaders, top = [], 0
        if counts:
            top = max(counts.values())
            leaders = [t for t, c in counts.items() if c == top]
        if not self.votes:
            await self.say("⚖ Hech kim ovoz bermadi. Bugun hech kim osilmaydi.")
            return
        summary = "\n".join(f"• {self.nm(t)}: {c}" for t, c in sorted(counts.items(), key=lambda x: -x[1]))
        summary += f"\n• Hech kimga: {skip}" if skip else ""
        if len(leaders) != 1 or top <= skip:
            await self.say(f"⚖ <b>Ovozlar:</b>\n{summary}\n\nKelishuv bo'lmadi — hech kim osilmaydi.")
            return
        victim = self.players[leaders[0]]
        victim.alive = False
        self.round_deaths += 1
        await self.say(f"⚖ <b>Ovozlar:</b>\n{summary}\n\n🪢 <b>{esc(victim.name)}</b> osib qo'yildi. "
                       f"U — {self.role_label(victim)}!")
        if victim.role == "madara":
            voters = [v for v, t in self.votes.items() if t == victim.uid and self.players[v].alive]
            if voters:
                comp = self.players[random.choice(voters)]
                comp.alive = False
                self.round_deaths += 1
                await self.say(f"🔥 Madara oxirgi nafasida Izanagi qildi va <b>{esc(comp.name)}</b> "
                               f"({self.role_label(comp)}) ni o'zi bilan olib ketdi!")
        if victim.role == "hisoka":
            self.hisoka_won = True

    # ---------- G'alaba ----------
    def check_win(self):
        if self.hisoka_won:
            return "hisoka"
        alive = self.alive()
        if not alive:
            return "draw"
        mafia = [p for p in alive if self.team(p) == MAFIA]
        johan = any(p.role == "johan" for p in alive)
        if johan and len(alive) <= 2:
            return "johan"
        if not mafia and not johan:
            return TOWN
        if not johan and len(mafia) >= len(alive) - len(mafia):
            return MAFIA
        if self.idle >= config.MAX_IDLE:
            return "draw"
        return None

    def winners(self, result):
        if result in (TOWN, MAFIA):
            return [p for p in self.players.values() if self.team(p) == result]
        if result in ("johan", "hisoka"):
            return [p for p in self.players.values() if p.role == result]
        return []

    async def finish_if_won(self):
        result = self.check_win()
        if not result:
            return False
        self.state = ENDED
        titles = {
            TOWN: "🟢 <b>Shahar g'alaba qozondi!</b>",
            MAFIA: "🔴 <b>Mafiya g'alaba qozondi!</b>",
            "johan": "👤 <b>Johan g'alaba qozondi!</b> Shaharda undan boshqa deyarli hech kim qolmadi.",
            "hisoka": "🃏 <b>Hisoka g'alaba qozondi!</b> U aynan osilishni xohlagan edi.",
            "draw": "🤝 <b>Durang!</b>",
        }
        win_ids = {p.uid for p in self.winners(result)}
        lines = [
            f"{'🏆' if p.uid in win_ids else '▫'} {esc(p.name)} — {self.role_label(p)}"
            f"{'' if p.alive else ' 💀'}"
            for p in self.players.values()
        ]
        reward = ""
        try:
            db.save_game([
                (p.uid, p.name, p.uid in win_ids,
                 config.REWARD_PLAY + (config.REWARD_WIN if p.uid in win_ids else 0))
                for p in self.players.values()])
            reward = (f"\n\n💰 Har bir o'yinchiga +{config.REWARD_PLAY} tanga, "
                      f"g'oliblarga yana +{config.REWARD_WIN}. /shop")
        except Exception:
            log.exception("Natijani saqlashda xatolik")
        await self.say(f"{titles[result]}\n\n" + "\n".join(lines) + reward + "\n\nYangi o'yin: /game")
        return True
