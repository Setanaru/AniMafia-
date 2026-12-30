"""Do'kon, inventar va Telegram Stars orqali donat."""
import logging

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice,
                           Message, PreCheckoutQuery)

import catalog
import config
import db
from game import esc
from roles import ROLES

log = logging.getLogger(__name__)
router = Router()
PRIVATE = F.chat.type == ChatType.PRIVATE


def terms_text() -> str:
    return (
        "📜 <b>Xarid shartlari</b>\n\n"
        "1. Tanga faqat shu bot ichida ishlaydi, pulga almashtirilmaydi va boshqaga o'tkazilmaydi.\n"
        "2. Rol chiptasi o'yin tarkibida shu rol bo'lsa ishlaydi. Bo'lmasa yoki rolni boshqa chipta "
        "egasi olsa, chiptangiz saqlanib qoladi.\n"
        "3. O'yin boshlanganda ishlatilgan chipta, o'yin to'xtatilsa ham, qaytarilmaydi "
        "(bot xatosi bundan mustasno).\n"
        "4. Stars qaytarilsa, shu to'lov uchun berilgan tanga balansdan olinadi.\n"
        f"5. To'lov bo'yicha muammo bo'lsa: /paysupport ({esc(config.SUPPORT_CONTACT)})."
    )


def kb(*rows) -> InlineKeyboardMarkup:
    """kb([(matn, data), ...], ...)"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


def shop_view(uid):
    coins = db.get_user(uid)["coins"]
    rows = [[(f"{ROLES[r].emoji} {ROLES[r].name} · {price}💰", f"sh:item:role:{r}")]
            for r, (price, _) in catalog.ROLE_SHOP.items()]
    rows = [sum(rows[i:i + 2], []) for i in range(0, len(rows), 2)]
    rows.append([(f"🛡 Himoya qalqoni · {catalog.SHIELD_PRICE}💰", "sh:item:shield")])
    rows.append([("💎 Tanga olish", "sh:packs"), ("🎒 Inventar", "sh:inv")])
    return (f"🏪 <b>Do'kon</b>\n\nBalans: <b>{coins}</b> 💰\n\n"
            "Rol chiptasi keyingi o'yinda tanlagan rolingizni beradi."), kb(*rows)


def item_view(uid, item):
    if item == "shield":
        about = ("Tungi hujumdan 1 marta saqlaydi. Boshqa himoya ishlamagandagina sarflanadi, "
                 "bir o'yinda ko'pi bilan bittasi ishlaydi.")
    else:
        role = ROLES[item[5:]]
        about = (f"{role.desc}\n\nKamida <b>{catalog.ROLE_SHOP[item[5:]][1]}</b> kishilik o'yinda chiqadi.")
    text = (f"<b>{catalog.title_of(item)}</b>\n\n{about}\n\n"
            f"Narx: <b>{catalog.price_of(item)}</b> 💰\n"
            f"Balans: {db.get_user(uid)['coins']} 💰 · Sizda bor: {db.qty(uid, item)}")
    return text, kb([("✅ Sotib olish", f"sh:buy:{item}")], [("⬅ Do'kon", "sh:home")])


def inventory_view(uid):
    items = db.inventory(uid)
    active = db.next_role(uid)
    lines = [f"• {catalog.title_of(i)} × {n}" for i, n in items.items()] or ["Hozircha bo'sh."]
    rows = [[(f"{'✅ ' if i[5:] == active else ''}{ROLES[i[5:]].name}ni tanlash", f"sh:use:{i[5:]}")]
            for i in items if i.startswith("role:")]
    if active:
        rows.append([("🚫 Chiptani ishlatmay turish", "sh:use:none")])
    rows.append([("⬅ Do'kon", "sh:home")])
    now = f"{ROLES[active].emoji} {ROLES[active].name}" if active else "tanlanmagan"
    return ("🎒 <b>Inventar</b>\n\n" + "\n".join(lines) +
            f"\n\nKeyingi o'yin uchun rol: <b>{now}</b>"), kb(*rows)


def packs_view(uid):
    if not db.get_user(uid)["terms_ok"]:
        return terms_text(), kb([("✅ Roziman", "sh:agree")], [("⬅ Do'kon", "sh:home")])
    rows = [[(f"{p.title}: {p.coins}💰 = {p.stars}⭐", f"sh:pack:{key}")] for key, p in catalog.PACKS.items()]
    rows.append([("⬅ Do'kon", "sh:home")])
    return "💎 <b>Donat paketlar</b>\n\nTo'lov Telegram Stars (⭐) orqali.", kb(*rows)


async def send_view(message: Message, view):
    user = message.from_user
    db.touch_user(user.id, user.full_name[:40])
    text, markup = view(user.id)
    await message.answer(text, reply_markup=markup)


# ---------- buyruqlar ----------
@router.message(Command("shop", "buy", "inventory"), ~PRIVATE)
async def cmd_shop_in_group(message: Message):
    me = await message.bot.me()
    await message.answer("🏪 Do'kon botning shaxsiy chatida.", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Do'konni ochish",
                                               url=f"https://t.me/{me.username}?start=shop")]]))


@router.message(Command("shop"), PRIVATE)
async def cmd_shop(message: Message):
    await send_view(message, shop_view)


@router.message(Command("buy"), PRIVATE)
async def cmd_buy(message: Message):
    await send_view(message, packs_view)


@router.message(Command("inventory"), PRIVATE)
async def cmd_inventory(message: Message):
    await send_view(message, inventory_view)


@router.message(Command("balance"))
async def cmd_balance(message: Message):
    user = db.get_user(message.from_user.id)
    await message.answer(f"💰 {esc(message.from_user.full_name)}: <b>{user['coins'] if user else 0}</b> tanga")


@router.message(Command("myid"), PRIVATE)
async def cmd_myid(message: Message):
    await message.answer(f"Sizning ID: <code>{message.from_user.id}</code>")


@router.message(Command("terms"))
async def cmd_terms(message: Message):
    await message.answer(terms_text())


@router.message(Command("paysupport"))
async def cmd_paysupport(message: Message):
    await message.answer(
        f"🧾 To'lov bo'yicha yordam: {esc(config.SUPPORT_CONTACT)}\n"
        f"Murojaatda ID raqamingizni yozing: <code>{message.from_user.id}</code>")


# ---------- tugmalar ----------
@router.callback_query(F.data.startswith("sh:"))
async def cb_shop(call: CallbackQuery):
    message = call.message
    if not isinstance(message, Message) or message.chat.type != ChatType.PRIVATE:
        await call.answer("Do'konni qayta oching: /shop", show_alert=True)
        return
    uid = call.from_user.id
    db.touch_user(uid, call.from_user.full_name[:40])
    _, action, *rest = call.data.split(":", 2)
    arg = rest[0] if rest else ""
    notice, view = None, None

    if action == "home":
        view = shop_view(uid)
    elif action == "inv":
        view = inventory_view(uid)
    elif action == "packs":
        view = packs_view(uid)
    elif action == "agree":
        db.accept_terms(uid)
        view = packs_view(uid)
    elif action == "item" and catalog.price_of(arg) is not None:
        view = item_view(uid, arg)
    elif action == "buy" and catalog.price_of(arg) is not None:
        # Tugmani avval olib tashlaymiz: ikki marta bosilsa ikki marta sotilmaydi
        try:
            await message.edit_reply_markup(reply_markup=None)
        except TelegramAPIError:
            await call.answer()
            return
        if db.buy(uid, arg, catalog.price_of(arg)):
            notice, view = "✅ Sotib olindi!", inventory_view(uid)
        else:
            notice, view = "💰 Tanga yetarli emas.", item_view(uid, arg)
    elif action == "use":
        if arg == "none":
            db.set_next_role(uid, None)
        elif arg in ROLES and db.qty(uid, f"role:{arg}") > 0:
            db.set_next_role(uid, arg)
        view = inventory_view(uid)
    elif action == "pack" and arg in catalog.PACKS:
        if not db.get_user(uid)["terms_ok"]:
            view = packs_view(uid)
        else:
            pack = catalog.PACKS[arg]
            await call.answer()
            await message.answer_invoice(
                title=pack.title, description=f"{pack.coins} tanga", payload=f"pack:{arg}",
                currency="XTR", prices=[LabeledPrice(label=f"{pack.coins} tanga", amount=pack.stars)],
                provider_token="")
            return

    await call.answer(notice, show_alert=bool(notice))
    if view:
        try:
            await message.edit_text(view[0], reply_markup=view[1])
        except TelegramAPIError:
            pass  # matn o'zgarmagan


# ---------- to'lov ----------
def pack_from_payload(payload: str):
    kind, _, key = payload.partition(":")
    return (key, catalog.PACKS[key]) if kind == "pack" and key in catalog.PACKS else (None, None)


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    """Telegram 10 soniya ichida javob kutadi."""
    _, pack = pack_from_payload(query.invoice_payload)
    user = db.get_user(query.from_user.id)
    if not pack or query.currency != "XTR" or query.total_amount != pack.stars:
        await query.answer(ok=False, error_message="Paket o'zgargan. /buy orqali qaytadan tanlang.")
    elif not user or not user["terms_ok"]:
        await query.answer(ok=False, error_message="Avval botda /buy orqali shartlarga rozilik bering.")
    else:
        await query.answer(ok=True)


@router.message(F.successful_payment)
async def paid(message: Message):
    pay = message.successful_payment
    user = message.from_user
    # Baza ishlamay qolsa ham to'lov izi logda qoladi
    log.info("TO'LOV user=%s payload=%s stars=%s charge=%s", user.id, pay.invoice_payload,
             pay.total_amount, pay.telegram_payment_charge_id)
    key, pack = pack_from_payload(pay.invoice_payload)
    if not pack:
        log.error("Noma'lum paket uchun to'lov: %s", pay.telegram_payment_charge_id)
        await message.answer("To'lov qabul qilindi, lekin paket topilmadi. /paysupport ga yozing.")
        return
    if not db.add_payment(pay.telegram_payment_charge_id, user.id, user.full_name[:40], key,
                          pay.total_amount, pack.coins):
        return  # bu to'lov allaqachon hisoblangan
    await message.answer(f"🎉 Rahmat! <b>+{pack.coins}</b> 💰\nBalans: {db.get_user(user.id)['coins']} 💰\n/shop")
    for owner in config.ADMIN_IDS:
        try:
            await message.bot.send_message(
                owner, f"💳 Yangi to'lov: {esc(user.full_name)} (<code>{user.id}</code>) — {pay.total_amount}⭐")
        except TelegramAPIError:
            pass
