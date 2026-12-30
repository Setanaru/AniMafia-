"""Do'kon narxlari va donat paketlari. Narxlarni shu yerda o'zgartiring."""
from dataclasses import dataclass

from roles import ROLES

# rol chiptasi: rol -> (narx tangada, rol chiqishi mumkin bo'lgan eng kam o'yinchi soni)
ROLE_SHOP = {
    "kira": (200, 4), "misa": (120, 7), "aizen": (120, 7), "madara": (140, 7),
    "l": (120, 5), "chopper": (100, 6), "kakashi": (80, 7), "gojo": (130, 8),
    "levi": (120, 9), "hinata": (80, 10), "armin": (100, 12),
    "johan": (180, 10), "hisoka": (100, 7),
}
SHIELD_PRICE = 60


@dataclass(frozen=True)
class Pack:
    title: str
    coins: int
    stars: int  # narxi Telegram Stars da


PACKS = {
    "s": Pack("🥉 Genin paketi", 100, 25),
    "m": Pack("🥈 Chunin paketi", 300, 65),
    "l": Pack("🥇 Jonin paketi", 700, 130),
    "xl": Pack("👑 Hokage paketi", 1600, 250),
}


def price_of(item: str):
    """Buyum narxi; bunday buyum bo'lmasa None."""
    if item == "shield":
        return SHIELD_PRICE
    if item.startswith("role:") and item[5:] in ROLE_SHOP:
        return ROLE_SHOP[item[5:]][0]
    return None


def title_of(item: str) -> str:
    if item == "shield":
        return "🛡 Himoya qalqoni"
    role = ROLES[item[5:]]
    return f"🎟 {role.emoji} {role.name} chiptasi"
