"""Admin panel. Egasi — .env dagi ADMIN_IDS; vaqtinchalik adminlar muddatli va cheklangan."""
import asyncio
import logging
import time

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import catalog
import config
import db
from game import GAMES, esc
from shop import kb

log = logging.getLogger(__name__)
router = Router()
PRIVATE = F.chat.type == ChatType.PRIVATE
NOT_COMMAND = ~F.text.startswith("/")
MAX_HOURS = 720
MAX_COINS = 1_000_000
_tasks: set = set()


class Admin(StatesGroup):
    user = State()
    coins = State()
    temp = State()
    cast = State()
    cast_confirm = State()


OWNER_ONLY = {"temp", "pays", "ref", "refyes", "cast", "castyes"}
BACK = [("⬅ Panel", "ad:home")]


def is_owner(uid) -> bool:
    return uid in config.ADMIN_IDS


def is_admin(uid) -> bool:
    return is_owner(uid) or db.temp_admin_until(uid) > 0


def when(ts) -> str:
    # server qaysi vaqt zonasida bo'lishidan qat'i nazar Toshkent vaqti (UTC+5)
    return time.strftime("%d.%m %H:%M", time.gmtime(ts + 5 * 3600))


def panel(uid):
    rows = [[("📊 Statistika", "ad:stats"), ("👤 Foydalanuvchi", "ad:user")],
            [("💰 Tanga berish", "ad:coins")]]
    if is_owner(uid):
        rows.append([("⏱ Vaqtinchalik admin", "ad:temp")])
        rows.append([("💳 To'lovlar", "ad:pays"), ("📢 Xabar yuborish", "ad:cast")])
        title = "👑 <b>Admin panel</b>"
    else:
        left = config.TEMP_ADMIN_DAILY_LIMIT - db.given_today(uid)
        title = (f"⏱ <b>Vaqtinchalik admin panel</b>\n\nMuddat: {when(db.temp_admin_until(uid))} gacha\n"
                 f"Bugun yana bera olasiz: {max(0, left)} 💰")
    return title, kb(*rows)


@router.message(Command("admin"), PRIVATE)
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Sizda admin huquqi yo'q.")
        return
    await state.clear()
    text, markup = panel(message.from_user.id)
    await message.answer(text, reply_markup=markup)


@router.message(Command("cancel"), PRIVATE)
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.")


@router.callback_query(F.data.startswith("ad:"))
async def cb_admin(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    _, action, *rest = call.data.split(":")
    message = call.message
    if (not isinstance(message, Message) or message.chat.type != ChatType.PRIVATE
            or not is_admin(uid) or (action in OWNER_ONLY and not is_owner(uid))):
        await call.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return

    if action == "castyes":
        data = await state.get_data()
        ready = await state.get_state() == Admin.cast_confirm.state
        await state.clear()
        await call.answer()
        if ready:
            await message.edit_text("📢 Yuborilmoqda…")
            task = asyncio.create_task(broadcast(message, data["msg_id"], uid))
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)
        return

    await state.clear()
    text, markup = None, kb(BACK)
    if action == "home":
        text, markup = panel(uid)
    elif action == "stats":
        s = db.summary()
        text = (f"📊 <b>Statistika</b>\n\nFoydalanuvchilar: {s['users']}\nO'ynaganlar: {s['players']}\n"
                f"Faol o'yinlar: {len(GAMES)}\nAylanmadagi tanga: {s['coins']} 💰")
        if is_owner(uid):
            text += f"\nTo'lovlar: {s['payments']} ta · {s['stars']} ⭐\nQaytarilgan: {s['refunded']} ta"
    elif action == "user":
        await state.set_state(Admin.user)
        text = "Foydalanuvchi ID sini yuboring."
    elif action == "coins":
        await state.set_state(Admin.coins)
        text = "ID va miqdorni yuboring.\nMisol: <code>123456789 100</code>"
        if is_owner(uid):
            text += "\nOlib qo'yish uchun: <code>123456789 -50</code>"
    elif action == "temp":
        await state.set_state(Admin.temp)
        rows = [f"• {esc(r['name'] or '?')} <code>{r['user_id']}</code> — {when(r['until'])} gacha"
                for r in db.temp_admins()]
        text = ("⏱ <b>Vaqtinchalik adminlar</b>\n\n" + ("\n".join(rows) or "Hozircha yo'q.") +
                f"\n\nTayinlash: <code>ID soat</code> (1–{MAX_HOURS})\n"
                "Bekor qilish: <code>ID 0</code>")
    elif action == "cast":
        await state.set_state(Admin.cast)
        text = "Hammaga yuboriladigan xabarni yuboring (matn yoki rasm). Bekor qilish: /cancel"
    elif action == "pays":
        pays = db.recent_payments()
        lines = [f"#{p['id']} · {when(p['created'])} · <code>{p['user_id']}</code> · {p['stars']}⭐ "
                 f"{'✅' if p['status'] == 'paid' else '↩️'}" for p in pays]
        text = "💳 <b>Oxirgi to'lovlar</b>\n\n" + ("\n".join(lines) or "Hali yo'q.")
        markup = kb(*[[(f"↩ #{p['id']} ni qaytarish", f"ad:ref:{p['id']}")]
                      for p in pays if p["status"] == "paid"], BACK)
    elif action in ("ref", "refyes") and rest and rest[0].isdigit():
        pay = db.get_payment(int(rest[0]))
        if not pay or pay["status"] != "paid":
            text = "Bu to'lov topilmadi yoki allaqachon qaytarilgan."
        elif action == "ref":
            text = (f"#{pay['id']}: <code>{pay['user_id']}</code> ga {pay['stars']}⭐ qaytarilsinmi?\n"
                    f"Balansidan {pay['coins']} 💰 olinadi.")
            markup = kb([("✅ Ha, qaytarish", f"ad:refyes:{pay['id']}")], BACK)
        else:
            text = await refund(message, pay, uid)

    await call.answer()
    if text:
        try:
            await message.edit_text(text, reply_markup=markup)
        except TelegramAPIError:
            pass


async def refund(message: Message, pay, admin_id) -> str:
    if not db.start_refund(pay["id"]):
        return "Bu to'lov allaqachon qaytarilmoqda."
    try:
        await message.bot.refund_star_payment(user_id=pay["user_id"],
                                              telegram_payment_charge_id=pay["charge_id"])
    except TelegramAPIError as e:
        if "CHARGE_ALREADY_REFUNDED" not in str(e):
            db.cancel_refund(pay["id"])
            return f"❌ Qaytarib bo'lmadi: {esc(e)}"
    db.finish_refund(pay["id"])
    db.log_admin(admin_id, "refund", pay["user_id"], pay["stars"])
    return f"✅ #{pay['id']} qaytarildi ({pay['stars']}⭐)."


async def broadcast(message: Message, msg_id: int, admin_id: int):
    sent = failed = 0
    for target in db.all_user_ids():
        for _ in range(2):
            try:
                await message.bot.copy_message(target, message.chat.id, msg_id)
                sent += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after)
            except TelegramAPIError:
                failed += 1
                break
        else:
            failed += 1
        await asyncio.sleep(0.05)  # Telegram limitidan oshmaslik uchun
    db.log_admin(admin_id, "broadcast", amount=sent)
    await message.answer(f"📢 Tugadi. Yetib bordi: {sent}, yetmadi: {failed}.")


def numbers(message: Message, count: int):
    parts = (message.text or "").split()
    if len(parts) != count:
        return None
    try:
        return [int(x) for x in parts]
    except ValueError:
        return None


async def guard(message: Message, state: FSMContext, owner=False) -> bool:
    """Vaqtinchalik adminning muddati yozish paytida tugagan bo'lishi mumkin."""
    uid = message.from_user.id
    if is_owner(uid) or (not owner and is_admin(uid)):
        return True
    await state.clear()
    await message.answer("⛔ Admin huquqingiz tugagan.")
    return False


@router.message(StateFilter(Admin.user), PRIVATE, NOT_COMMAND)
async def got_user(message: Message, state: FSMContext):
    if not await guard(message, state):
        return
    args = numbers(message, 1)
    user = db.get_user(args[0]) if args and 0 < args[0] < 2**63 else None
    if not user:
        await message.answer("Topilmadi. ID ni tekshiring yoki /cancel.")
        return
    await state.clear()
    games, wins = db.get_stats(user["user_id"])
    items = "\n".join(f"• {catalog.title_of(i)} × {n}" for i, n in db.inventory(user["user_id"]).items())
    until = db.temp_admin_until(user["user_id"])
    await message.answer(
        f"👤 <b>{esc(user['name'])}</b> <code>{user['user_id']}</code>\n"
        f"Balans: {user['coins']} 💰\nO'yinlar: {games} · G'alabalar: {wins}\n"
        f"{items or 'Inventar bo‘sh.'}" + (f"\n⏱ Admin: {when(until)} gacha" if until else ""),
        reply_markup=kb(BACK))


@router.message(StateFilter(Admin.coins), PRIVATE, NOT_COMMAND)
async def got_coins(message: Message, state: FSMContext):
    if not await guard(message, state):
        return
    uid = message.from_user.id
    args = numbers(message, 2)
    if not args or not 0 < args[0] < 2**63 or not 0 < abs(args[1]) <= MAX_COINS:
        await message.answer("Format: <code>ID miqdor</code>. Yoki /cancel.")
        return
    target, amount = args
    if not is_owner(uid):
        left = config.TEMP_ADMIN_DAILY_LIMIT - db.given_today(uid)
        if amount < 0 or target == uid:
            await message.answer("⛔ Vaqtinchalik admin tanga ololmaydi va o'ziga bera olmaydi.")
            return
        if amount > left:
            await message.answer(f"⛔ Kunlik limit: yana {max(0, left)} 💰 bera olasiz.")
            return
    if not db.change_coins(target, amount):
        await message.answer("Bajarilmadi: foydalanuvchi botga /start bosmagan yoki balansi yetarli emas.")
        return
    db.log_admin(uid, "coins", target, amount)
    await state.clear()
    await message.answer(f"✅ <code>{target}</code>: {amount:+} 💰 · balans {db.get_user(target)['coins']}",
                         reply_markup=kb(BACK))
    try:
        await message.bot.send_message(target, f"💰 Admin balansingizni o'zgartirdi: <b>{amount:+}</b> tanga.")
    except TelegramAPIError:
        pass


@router.message(StateFilter(Admin.temp), PRIVATE, NOT_COMMAND)
async def got_temp(message: Message, state: FSMContext):
    if not await guard(message, state, owner=True):
        return
    args = numbers(message, 2)
    if not args or not 0 < args[0] < 2**63 or not 0 <= args[1] <= MAX_HOURS:
        await message.answer(f"Format: <code>ID soat</code> (0–{MAX_HOURS}). Yoki /cancel.")
        return
    target, hours = args
    owner = message.from_user.id
    if is_owner(target):
        await message.answer("Bu foydalanuvchi allaqachon egasi.")
        return
    if hours == 0:
        done = db.revoke_temp_admin(target)
        reply = "✅ Admin huquqi bekor qilindi." if done else "Bu ID vaqtinchalik admin emas."
        note = "⏱ Vaqtinchalik admin huquqingiz bekor qilindi." if done else None
    elif not db.get_user(target):
        await message.answer("Bu foydalanuvchi botga /start bosmagan.")
        return
    else:
        until = db.grant_temp_admin(target, hours, owner)
        reply = f"✅ <code>{target}</code> {when(until)} gacha admin."
        note = f"⏱ Siz {when(until)} gacha vaqtinchalik adminsiz. /admin"
    db.log_admin(owner, "temp_admin", target, hours)
    await state.clear()
    await message.answer(reply, reply_markup=kb(BACK))
    if note:
        try:
            await message.bot.send_message(target, note)
        except TelegramAPIError:
            pass


@router.message(StateFilter(Admin.cast), PRIVATE, NOT_COMMAND)
async def got_cast(message: Message, state: FSMContext):
    if not await guard(message, state, owner=True):
        return
    await state.set_state(Admin.cast_confirm)
    await state.update_data(msg_id=message.message_id)
    await message.reply(f"Shu xabar {len(db.all_user_ids())} kishiga yuborilsinmi?",
                        reply_markup=kb([("✅ Yuborish", "ad:castyes")], [("🚫 Bekor", "ad:home")]))
