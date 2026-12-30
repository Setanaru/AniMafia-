"""Ma'lumotlar bazasi (SQLite): statistika, tanga, inventar, to'lovlar, adminlar."""
import sqlite3
import time
from contextlib import closing

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS stats (
    user_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
    games INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
    coins INTEGER NOT NULL DEFAULT 0, next_role TEXT,
    terms_ok INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS inventory (
    user_id INTEGER NOT NULL, item TEXT NOT NULL, qty INTEGER NOT NULL,
    PRIMARY KEY (user_id, item));
CREATE TABLE IF NOT EXISTS payments (
    charge_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, pack TEXT NOT NULL,
    stars INTEGER NOT NULL, coins INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'paid', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS temp_admins (
    user_id INTEGER PRIMARY KEY, until INTEGER NOT NULL, granted_by INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS admin_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, action TEXT NOT NULL,
    target_id INTEGER, amount INTEGER, created INTEGER NOT NULL);
"""


def _connect():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def _one(sql, args=()):
    with closing(_connect()) as con:
        return con.execute(sql, args).fetchone()


def _all(sql, args=()):
    with closing(_connect()) as con:
        return con.execute(sql, args).fetchall()


def _run(sql, args=()) -> int:
    """O'zgartiruvchi so'rov. Nechta qator o'zgarganini qaytaradi."""
    with closing(_connect()) as con, con:
        return con.execute(sql, args).rowcount


def init():
    with closing(_connect()) as con:
        con.executescript(SCHEMA)


# ---------- foydalanuvchi ----------
_TOUCH = ("INSERT INTO users (user_id, name) VALUES (?, ?) "
          "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name")
_ADD_ITEM = ("INSERT INTO inventory (user_id, item, qty) VALUES (?, ?, 1) "
             "ON CONFLICT(user_id, item) DO UPDATE SET qty = qty + 1")


def touch_user(user_id, name):
    _run(_TOUCH, (user_id, name))


def get_user(user_id):
    return _one("SELECT * FROM users WHERE user_id = ?", (user_id,))


def all_user_ids():
    return [r["user_id"] for r in _all("SELECT user_id FROM users")]


def accept_terms(user_id):
    _run("UPDATE users SET terms_ok = 1 WHERE user_id = ?", (user_id,))


def change_coins(user_id, delta) -> bool:
    """Balans manfiy bo'lib qoladigan yoki foydalanuvchi yo'q bo'lsa False."""
    if delta < 0:
        return _run("UPDATE users SET coins = coins + ? WHERE user_id = ? AND coins + ? >= 0",
                    (delta, user_id, delta)) == 1
    return _run("UPDATE users SET coins = coins + ? WHERE user_id = ?", (delta, user_id)) == 1


# ---------- inventar ----------
def qty(user_id, item) -> int:
    row = _one("SELECT qty FROM inventory WHERE user_id = ? AND item = ?", (user_id, item))
    return row["qty"] if row else 0


def inventory(user_id) -> dict:
    rows = _all("SELECT item, qty FROM inventory WHERE user_id = ? AND qty > 0 ORDER BY item", (user_id,))
    return {r["item"]: r["qty"] for r in rows}


def buy(user_id, item, price) -> bool:
    """Tanga yechish va buyumni berish bitta tranzaksiyada."""
    with closing(_connect()) as con, con:
        paid = con.execute("UPDATE users SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
                           (price, user_id, price)).rowcount
        if not paid:
            return False
        con.execute(_ADD_ITEM, (user_id, item))
        if item.startswith("role:"):
            con.execute("UPDATE users SET next_role = ? WHERE user_id = ? AND next_role IS NULL",
                        (item[5:], user_id))
    return True


def give_item(user_id, item):
    _run(_ADD_ITEM, (user_id, item))


def consume(user_id, item) -> bool:
    return _run("UPDATE inventory SET qty = qty - 1 WHERE user_id = ? AND item = ? AND qty > 0",
                (user_id, item)) == 1


def set_next_role(user_id, role):
    _run("UPDATE users SET next_role = ? WHERE user_id = ?", (role, user_id))


def next_role(user_id):
    """Faollashtirilgan va chiptasi bor rol, aks holda None."""
    user = get_user(user_id)
    if user and user["next_role"] and qty(user_id, f"role:{user['next_role']}") > 0:
        return user["next_role"]
    return None


# ---------- o'yin natijalari ----------
def save_game(results):
    """results: [(user_id, name, won, reward), ...]"""
    with closing(_connect()) as con, con:
        for uid, name, won, reward in results:
            con.execute(
                "INSERT INTO stats (user_id, name, games, wins) VALUES (?, ?, 1, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, "
                "games = games + 1, wins = wins + excluded.wins", (uid, name, int(won)))
            con.execute(_TOUCH, (uid, name))
            con.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (reward, uid))


def get_stats(user_id):
    """(games, wins)"""
    row = _one("SELECT games, wins FROM stats WHERE user_id = ?", (user_id,))
    return (row["games"], row["wins"]) if row else (0, 0)


def top(limit=10):
    """[(name, games, wins), ...]"""
    return [tuple(r) for r in _all(
        "SELECT name, games, wins FROM stats ORDER BY wins DESC, games ASC LIMIT ?", (limit,))]


# ---------- to'lovlar ----------
def add_payment(charge_id, user_id, name, pack, stars, coins) -> bool:
    """To'lovni yozib, tanga beradi. Shu to'lov avval yozilgan bo'lsa False."""
    with closing(_connect()) as con, con:
        new = con.execute(
            "INSERT OR IGNORE INTO payments (charge_id, user_id, pack, stars, coins, created) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (charge_id, user_id, pack, stars, coins, int(time.time()))).rowcount
        if not new:
            return False
        con.execute(_TOUCH, (user_id, name))
        con.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (coins, user_id))
    return True


def recent_payments(limit=8):
    return _all("SELECT rowid AS id, * FROM payments ORDER BY created DESC, rowid DESC LIMIT ?", (limit,))


def get_payment(payment_id):
    return _one("SELECT rowid AS id, * FROM payments WHERE rowid = ?", (payment_id,))


def start_refund(payment_id) -> bool:
    """Bir to'lov ikki marta qaytarilmasligi uchun avval band qilamiz."""
    return _run("UPDATE payments SET status = 'refunding' WHERE rowid = ? AND status = 'paid'",
                (payment_id,)) == 1


def cancel_refund(payment_id):
    _run("UPDATE payments SET status = 'paid' WHERE rowid = ? AND status = 'refunding'", (payment_id,))


def finish_refund(payment_id):
    """Tangani qaytarib oladi. Sarflab bo'lingan bo'lsa balans manfiyga tushadi."""
    with closing(_connect()) as con, con:
        done = con.execute("UPDATE payments SET status = 'refunded' WHERE rowid = ? AND status = 'refunding'",
                           (payment_id,)).rowcount
        if done:
            row = con.execute("SELECT user_id, coins FROM payments WHERE rowid = ?", (payment_id,)).fetchone()
            con.execute("UPDATE users SET coins = coins - ? WHERE user_id = ?", (row["coins"], row["user_id"]))


def release_stuck_refunds():
    """Bot qaytarish paytida o'chib qolgan bo'lsa, qayta urinish mumkin bo'lsin."""
    _run("UPDATE payments SET status = 'paid' WHERE status = 'refunding'")


# ---------- adminlar ----------
def grant_temp_admin(user_id, hours, granted_by):
    until = int(time.time()) + hours * 3600
    _run("INSERT OR REPLACE INTO temp_admins (user_id, until, granted_by) VALUES (?, ?, ?)",
         (user_id, until, granted_by))
    return until


def revoke_temp_admin(user_id) -> bool:
    return _run("DELETE FROM temp_admins WHERE user_id = ?", (user_id,)) == 1


def temp_admin_until(user_id) -> int:
    """Muddati tugamagan bo'lsa tugash vaqti, aks holda 0."""
    row = _one("SELECT until FROM temp_admins WHERE user_id = ? AND until > ?", (user_id, int(time.time())))
    return row["until"] if row else 0


def temp_admins():
    return _all("SELECT t.user_id, t.until, u.name FROM temp_admins t "
                "LEFT JOIN users u USING (user_id) WHERE t.until > ? ORDER BY t.until", (int(time.time()),))


def log_admin(admin_id, action, target_id=None, amount=None):
    _run("INSERT INTO admin_log (admin_id, action, target_id, amount, created) VALUES (?, ?, ?, ?, ?)",
         (admin_id, action, target_id, amount, int(time.time())))


def given_today(admin_id) -> int:
    """Oxirgi 24 soatda shu admin bergan tanga."""
    return _one("SELECT COALESCE(SUM(amount), 0) AS s FROM admin_log "
                "WHERE admin_id = ? AND action = 'coins' AND amount > 0 AND created > ?",
                (admin_id, int(time.time()) - 86400))["s"]


def summary():
    return _one(
        "SELECT (SELECT COUNT(*) FROM users) AS users,"
        " (SELECT COUNT(*) FROM stats) AS players,"
        " (SELECT COALESCE(SUM(coins), 0) FROM users) AS coins,"
        " (SELECT COUNT(*) FROM payments WHERE status = 'paid') AS payments,"
        " (SELECT COALESCE(SUM(stars), 0) FROM payments WHERE status = 'paid') AS stars,"
        " (SELECT COUNT(*) FROM payments WHERE status = 'refunded') AS refunded")
