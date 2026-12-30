"""Rollar ro'yxati. Yangi rol qo'shish uchun shu faylga yozing."""
from dataclasses import dataclass

TOWN, MAFIA, NEUTRAL = "town", "mafia", "neutral"

TEAM_TITLES = {TOWN: "🟢 Shahar", MAFIA: "🔴 Mafiya", NEUTRAL: "🟣 Yakka"}


@dataclass(frozen=True)
class Role:
    emoji: str
    name: str
    anime: str
    team: str
    desc: str


ROLES = {
    # ---------- Mafiya ----------
    "kira": Role("📓", "Kira", "Death Note", MAFIA,
                 "Mafiya sardori. Har tunda bitta o'yinchini o'ldirasiz. "
                 "Siz halok bo'lsangiz, bu huquq boshqa mafiyaga o'tadi."),
    "misa": Role("💋", "Misa Amane", "Death Note", MAFIA,
                 "Har tunda bir o'yinchini jim qilasiz: u ertasi kuni gapira va ovoz bera olmaydi."),
    "aizen": Role("🦋", "Aizen", "Bleach", MAFIA,
                  "Har tunda bir o'yinchining (yoki o'zingizning) tekshiruv natijasini teskari qilasiz."),
    "madara": Role("🔥", "Madara", "Naruto", MAFIA,
                   "Kunduzi osilsangiz, sizga ovoz berganlardan bittasini o'zingiz bilan olib ketasiz."),
    # ---------- Shahar ----------
    "l": Role("🔍", "L", "Death Note", TOWN,
              "Detektiv. Har tunda yo'l tanlaysiz: bir o'yinchi mafiya yoki yo'qligini tekshirish YOKI "
                    "🔫 to'pponchadan o'q uzish (butun o'yinda cheklangan o'q bor). Begunohni otib qo'ymang!"),
    "chopper": Role("🩺", "Chopper", "One Piece", TOWN,
                    "Doktor. Har tunda bir o'yinchini davolaysiz. O'zingizni faqat 1 marta davolay olasiz."),
    "kakashi": Role("🛡", "Kakashi", "Naruto", TOWN,
                    "Qo'riqchi. Himoya qilgan o'yinchingizga hujum bo'lsa, uning o'rniga siz halok bo'lasiz."),
    "gojo": Role("♾", "Gojo Satoru", "Jujutsu Kaisen", TOWN,
                 "Sizga qilingan birinchi tungi hujum o'tmaydi."),
    "levi": Role("⚔", "Levi", "Attack on Titan", TOWN,
                 "Butun o'yinda 1 marta tunda xohlagan o'yinchini o'ldira olasiz."),
    "hinata": Role("👁", "Hinata", "Naruto", TOWN,
                   "Kuzatuvchi. Tanlagan o'yinchingiz tunda kimni ziyorat qilganini ko'rasiz."),
    "armin": Role("🧠", "Armin", "Attack on Titan", TOWN,
                  "Strateg. Kunduzgi ovozingiz 2 ta ovozga teng."),
    "usopp": Role("🎯", "Usopp", "One Piece", TOWN,
                  "Oddiy fuqaro. Tunda harakatingiz yo'q — kunduzi mafiyani fosh qiling!"),
    # ---------- Yakka ----------
    "johan": Role("👤", "Johan Liebert", "Monster", NEUTRAL,
                  "Yakka qotil. Har tunda bir kishini yo'q qilasiz. "
                  "Oxirgi 2 kishi orasida qolsangiz, g'alaba sizniki."),
    "hisoka": Role("🃏", "Hisoka", "Hunter x Hunter", NEUTRAL,
                   "Maqsadingiz — kunduzi ovoz bilan osilish. Osilsangiz, yolg'iz o'zingiz g'olib bo'lasiz."),
}
