"""Sozlamalar. Qiymatlarni .env fayli orqali o'zgartirish mumkin."""
import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()

MIN_PLAYERS = max(4, _int("MIN_PLAYERS", 4))
MAX_PLAYERS = min(20, _int("MAX_PLAYERS", 15))

# vaqtlar (soniyada)
REG_TIME = _int("REG_TIME", 90)
NIGHT_TIME = _int("NIGHT_TIME", 45)
DAY_TIME = _int("DAY_TIME", 60)
VOTE_TIME = _int("VOTE_TIME", 45)

MAX_IDLE = _int("MAX_IDLE", 4)  # ketma-ket shuncha raundda hech kim o'lmasa — durang

# tanga mukofoti
REWARD_PLAY = _int("REWARD_PLAY", 10)  # har bir qatnashchiga
REWARD_WIN = _int("REWARD_WIN", 25)    # g'olibga qo'shimcha

# L ning to'pponchasi: butun o'yinda nechta o'q
L_BULLETS = _int("L_BULLETS", 3)

# admin
ADMIN_IDS = {int(x) for x in (os.getenv("ADMIN_IDS") or "").replace(" ", "").split(",") if x}
TEMP_ADMIN_DAILY_LIMIT = _int("TEMP_ADMIN_DAILY_LIMIT", 500)  # 24 soatda bera oladigan tanga
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT") or "bot egasi"

DB_PATH = os.path.join(BASE_DIR, "stats.db")
