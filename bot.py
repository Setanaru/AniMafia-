"""Anime Mafia — botni ishga tushirish va buyruqlar."""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BotCommand, CallbackQuery, Message

import admin
import config
import db
import shop
from game import DAY, GAMES, LOBBY, NIGHT, USER_GAME, VOTING, Game, esc
from roles import MAFIA, NEUTRAL, ROLES, TEAM_TITLES, TOWN

log = logging.getLogger(__name__)
router = Router()

GROUP = F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP})
PRIVATE = F.chat.type == ChatType.PRIVATE

HELP = (
    "🎌 <b>Anime Mafia</b>\n\n"
    "1) Botni guruhga qo'shing va admin qiling (xabar o'chirish huquqi bilan).\n"
    "2) Guruhda /game yozing.\n"
    "3) O'yinchilar «Qo'shilish» tugmasini bosadi.\n\n"
    "/game — yangi o'yin\n"
    "/startgame — kutmasdan boshlash\n"
    "/extend — ro'yxatga 30 soniya qo'shish\n"
    "/leave — ro'yxatdan chiqish\n"
    "/players — o'yinchilar\n"
    "/stop — o'yinni to'xtatish\n"
    "/roles — rollar\n"
    "/stats — statistikam\n"
    "/top — eng zo'rlar\n\n"
    "💰 <b>Tanga va do'kon</b>\n"
    "/shop — do'kon (shaxsiy chatda)\n"
    "/buy — donat paketlar\n"
    "/inventory — inventar\n"
    "/balance — balans\n"
    "/terms — xarid shartlari\n"
    "/paysupport — to'lov bo'yicha yordam"
)


async def is_admin(message: Message) -> bool:
    if message.sender_chat and message.sender_chat.id == message.chat.id:
        return True  # anonim admin
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except TelegramAPIError:
        return False
    return member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)


async def can_manage(message: Message, game: Game) -> bool:
    return message.from_user.id == game.creator_id or await is_admin(message)


# ---------- shaxsiy chat ----------
@router.message(CommandStart(), PRIVATE)
async def cmd_start(message: Message, command: CommandObject):
    arg = command.args or ""
    db.touch_user(message.from_user.id, message.from_user.full_name[:40])
    if arg == "shop":
        await shop.send_view(message, shop.shop_view)
        return
    if not (arg.startswith("join") and arg[4:].isdigit()):
        await message.answer(HELP)
        return
    game = GAMES.get(-int(arg[4:]))
    if not game:
        await message.answer("Bu o'yin topilmadi yoki tugagan.")
        return
    user = message.from_user
    ok, reason = game.add_player(user.id, user.full_name[:40])
    if not ok:
        await message.answer(reason)
        return
    await message.answer(f"✅ <b>{esc(game.title)}</b> o'yiniga qo'shildingiz! O'yin boshlanishini kuting.")
    await game.say(f"➕ {esc(user.full_name[:40])} o'yinga qo'shildi ({len(game.players)}).")
    await game.refresh_lobby()
    if len(game.players) >= config.MAX_PLAYERS:
        game.force_start = True


# ---------- umumiy ----------
@router.message(Command("help"))
@router.message(CommandStart(), GROUP)
async def cmd_help(message: Message):
    await message.answer(HELP)


@router.message(Command("roles"))
async def cmd_roles(message: Message):
    blocks = []
    for team in (MAFIA, TOWN, NEUTRAL):
        lines = [f"{r.emoji} <b>{r.name}</b> <i>({r.anime})</i>\n{r.desc}"
                 for r in ROLES.values() if r.team == team]
        blocks.append(f"<b>{TEAM_TITLES[team]}</b>\n\n" + "\n\n".join(lines))
    await message.answer("\n\n➖➖➖\n\n".join(blocks))


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    games, wins = db.get_stats(message.from_user.id)
    rate = round(wins * 100 / games) if games else 0
    await message.answer(f"📊 <b>{esc(message.from_user.full_name)}</b>\n"
                         f"O'yinlar: {games}\nG'alabalar: {wins}\nFoiz: {rate}%")


@router.message(Command("top"))
async def cmd_top(message: Message):
    rows = db.top()
    if not rows:
        await message.answer("Hali o'yinlar o'ynalmagan.")
        return
    lines = [f"{i}. {esc(name)} — 🏆 {wins} / {games}" for i, (name, games, wins) in enumerate(rows, 1)]
    await message.answer("🏆 <b>Eng zo'r o'yinchilar</b>\n\n" + "\n".join(lines))


# ---------- guruh ----------
@router.message(Command("game"), GROUP)
async def cmd_game(message: Message):
    chat_id = message.chat.id
    if chat_id in GAMES:
        await message.answer("Bu guruhda o'yin allaqachon ketmoqda.")
        return
    me = await message.bot.me()
    if chat_id in GAMES:  # kutish paytida boshqa kimdir ochgan bo'lishi mumkin
        return
    game = Game(message.bot, chat_id, message.from_user.id, me.username, message.chat.title or "guruh")
    GAMES[chat_id] = game
    msg = await game.say(game.lobby_text(), game.lobby_markup())
    if msg is None:
        game.cleanup()
        return
    game.lobby_msg_id = msg.message_id
    game.task = asyncio.create_task(game.run())


@router.message(Command("startgame"), GROUP)
async def cmd_startgame(message: Message):
    game = GAMES.get(message.chat.id)
    if not game or game.state != LOBBY:
        await message.answer("Hozir ro'yxatga olish ochiq emas. Yangi o'yin: /game")
    elif not await can_manage(message, game):
        await message.answer("Buni faqat o'yinni ochgan odam yoki admin qila oladi.")
    elif len(game.players) < config.MIN_PLAYERS:
        await message.answer(f"Kamida {config.MIN_PLAYERS} kishi kerak.")
    else:
        game.force_start = True


@router.message(Command("extend"), GROUP)
async def cmd_extend(message: Message):
    game = GAMES.get(message.chat.id)
    if not game or game.state != LOBBY:
        await message.answer("Hozir ro'yxatga olish ochiq emas.")
    elif not await can_manage(message, game):
        await message.answer("Buni faqat o'yinni ochgan odam yoki admin qila oladi.")
    else:
        game.extend(30)
        await message.answer("⏳ Ro'yxatga olishga 30 soniya qo'shildi.")
        await game.refresh_lobby()


@router.message(Command("leave"), GROUP)
async def cmd_leave(message: Message):
    game = GAMES.get(message.chat.id)
    if game and game.remove_player(message.from_user.id):
        await message.answer(f"➖ {esc(message.from_user.full_name)} ro'yxatdan chiqdi.")
        await game.refresh_lobby()
    else:
        await message.answer("Chiqish faqat ro'yxatda bo'lsangiz va o'yin boshlanmagan bo'lsa mumkin.")


@router.message(Command("players"), GROUP)
async def cmd_players(message: Message):
    game = GAMES.get(message.chat.id)
    if not game:
        await message.answer("Hozir o'yin yo'q.")
        return
    lines = [f"{'🙂' if p.alive else '💀'} {esc(p.name)}" for p in game.players.values()]
    await message.answer("👥 <b>O'yinchilar:</b>\n" + ("\n".join(lines) or "—"))


@router.message(Command("stop"), GROUP)
async def cmd_stop(message: Message):
    game = GAMES.get(message.chat.id)
    if not game:
        await message.answer("Hozir o'yin yo'q.")
        return
    if not await can_manage(message, game):
        await message.answer("Buni faqat o'yinni ochgan odam yoki admin qila oladi.")
        return
    if game.task:
        game.task.cancel()
    game.cleanup()
    await message.answer("🛑 O'yin to'xtatildi.")


# ---------- tugmalar ----------
@router.callback_query(F.data.startswith("na:"))
async def cb_night(call: CallbackQuery):
    try:
        _, chat_id, kind, target = call.data.split(":")
        chat_id, target = int(chat_id), int(target)
    except ValueError:
        await call.answer()
        return
    game = GAMES.get(chat_id)
    if not game:
        await call.answer("O'yin tugagan.", show_alert=True)
        return
    if kind in ("gun", "back"):  # L: tekshirish <-> otish menyusi
        ok, text, markup = game.l_menu(call.from_user.id, kind == "gun")
        await call.answer(None if ok else text, show_alert=not ok)
        if ok and call.message:
            try:
                await call.message.edit_text(text, reply_markup=markup)
            except TelegramAPIError:
                pass
        return
    ok, text = await game.handle_night(call.from_user.id, kind, target)
    await call.answer(None if ok else text, show_alert=not ok)
    if ok and call.message:
        try:
            await call.message.edit_text(esc(text))
        except TelegramAPIError:
            pass


@router.callback_query(F.data.startswith("vt:"))
async def cb_vote(call: CallbackQuery):
    try:
        _, chat_id, target = call.data.split(":")
        chat_id, target = int(chat_id), int(target)
    except ValueError:
        await call.answer()
        return
    game = GAMES.get(chat_id)
    if not game:
        await call.answer("O'yin tugagan.", show_alert=True)
        return
    ok, text = await game.handle_vote(call.from_user.id, target)
    try:
        await call.answer(text, show_alert=not ok)
    except TelegramAPIError:
        pass


# ---------- oddiy xabarlar ----------
@router.message(PRIVATE, F.text, ~F.text.startswith("/"))
async def private_text(message: Message):
    """Tunda mafiya jamoasining yashirin chati."""
    game = GAMES.get(USER_GAME.get(message.from_user.id))
    if game:
        await game.mafia_chat(message.from_user.id, message.text[:1000])


@router.message(GROUP)
async def group_moderation(message: Message):
    """Tunda, shuningdek o'lgan va jim qilingan o'yinchilar xabarlarini o'chiradi."""
    game = GAMES.get(message.chat.id)
    if not game or not message.from_user:
        return
    p = game.players.get(message.from_user.id)
    if not p or game.state == LOBBY:
        return
    muted = (
        game.state == NIGHT
        or not p.alive
        or (game.state in (DAY, VOTING) and p.uid in game.silenced)
    )
    if muted:
        try:
            await message.delete()
        except TelegramAPIError:
            pass  # botda o'chirish huquqi yo'q


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env.example faylidan .env yarating va tokenni yozing.")
    db.init()
    db.release_stuck_refunds()
    if not config.ADMIN_IDS:
        log.warning("ADMIN_IDS bo'sh: admin panel hech kimga ochilmaydi.")
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_routers(admin.router, shop.router, router)  # tartib muhim
    await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in (
        ("game", "Yangi o'yin"), ("startgame", "Darhol boshlash"), ("extend", "+30 soniya"),
        ("leave", "Ro'yxatdan chiqish"), ("players", "O'yinchilar"), ("stop", "To'xtatish"),
        ("roles", "Rollar"), ("shop", "Do'kon"), ("buy", "Donat paketlar"),
        ("inventory", "Inventar"), ("balance", "Balans"), ("paysupport", "To'lov yordami"), ("stats", "Statistikam"), ("top", "Reyting"), ("help", "Yordam"))])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
