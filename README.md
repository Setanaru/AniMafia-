# 🎌 Anime Mafia — Telegram bot (2-qism)

14 ta anime roli, 4–15 o'yinchi.

## Ishga tushirish

1. Telegramda **@BotFather** → `/newbot` → tokenni nusxalang.
2. Python 3.10 yoki undan yangisini o'rnating (Windowsda "Add Python to PATH" belgisini qo'ying).
3. `.env.example` faylidan nusxa olib, nomini `.env` qiling va `BOT_TOKEN=` dan keyin tokenni yozing.
4. Loyiha papkasida terminal oching:

```
pip install -r requirements.txt
python bot.py
```

5. Botni guruhga qo'shing va **admin** qiling (**xabarlarni o'chirish** huquqi bilan).
6. Guruhda `/game` yozing.

Bot faqat `python bot.py` ishlab turgan paytda javob beradi. Doimiy ishlashi uchun serverga (VPS) qo'yish kerak.
Tokenni hech kimga bermang.

## 1-qismdan yangilash

Eski papkadagi `.env` va `stats.db` fayllarini yangi papkaga ko'chiring. `.env` ga `ADMIN_IDS` va `SUPPORT_CONTACT` qatorlarini qo'shing.

## Admin panel

1. Botga `/myid` yozing, chiqqan raqamni `.env` dagi `ADMIN_IDS=` ga qo'ying.
2. Botni qayta ishga tushiring va shaxsiy chatda `/admin` yozing.

- **Egasi:** statistika, foydalanuvchi ma'lumoti, tanga berish/olish, vaqtinchalik admin tayinlash, to'lovlarni qaytarish, hammaga xabar.
- **Vaqtinchalik admin** (1–720 soat): statistika, foydalanuvchi ma'lumoti, boshqalarga tanga berish (24 soatlik limit bilan). Muddat tugasa huquq o'zi yopiladi.

## Do'kon va donat

- O'yindan keyin: qatnashgani uchun +10 tanga, g'alaba uchun yana +25.
- `/shop`: rol chiptalari va himoya qalqoni. Narxlar va paketlar `catalog.py` da.
- `/buy`: tanga paketlari Telegram Stars (⭐) bilan. Telegram qoidasiga ko'ra bot ichidagi raqamli tovarlar faqat Stars orqali sotiladi; karta to'lovi (provider token) kerak emas.
- `stats.db` faylida balanslar va to'lovlar saqlanadi: undan muntazam nusxa oling.

## Buyruqlar

`/game` `/startgame` `/extend` `/leave` `/players` `/stop` `/roles` `/stats` `/top` `/help` `/shop` `/buy` `/inventory` `/balance` `/myid` `/terms` `/paysupport` `/admin` `/cancel`

## Rollar nechta o'yinchida chiqadi

| O'yinchi | Qo'shiladigan rollar |
|---|---|
| 4 | Kira, Usopp |
| 5 | + L |
| 6 | + Chopper |
| 7 | + Kakashi, Hisoka, ikkinchi mafiya |
| 8 | + Gojo |
| 9 | + Levi |
| 10 | + Hinata, Johan |
| 11 | uchinchi mafiya |
| 12 | + Armin |
| 15 | to'rtinchi mafiya |

Ikkinchi va undan keyingi mafiyalar Misa, Aizen, Madara orasidan tasodifiy tanlanadi.

## L ning to'pponchasi

L har tunda bitta harakat tanlaydi: 🔍 tekshirish yoki tekshirish tugmalari ostidagi 🔫 **Otish** tugmasi. O'q butun o'yinda cheklangan (`L_BULLETS`, odatda 3). Otilgan o'yinchi doktor, Kakashi, Gojo yoki qalqon himoyasi bo'lmasa o'ladi. Begunoh shaharlikni otib qo'yish mumkin, shuning uchun ehtiyot bo'ling.

## G'alaba shartlari

- **Shahar:** barcha mafiya va Johan yo'q qilinsa.
- **Mafiya:** Johan o'lgan va mafiya soni qolganlardan kam bo'lmasa.
- **Johan:** u tirik va o'yinda ko'pi bilan 2 kishi qolsa.
- **Hisoka:** kunduzi osilsa (o'yin shu zahoti tugaydi).
- **Durang:** hamma o'lsa yoki ketma-ket 4 raund hech kim o'lmasa.

## Fayllar

- `bot.py` — buyruqlar va tugmalar
- `game.py` — o'yin mantig'i
- `roles.py` — rollar
- `config.py`, `.env` — sozlamalar
- `db.py` — ma'lumotlar bazasi
- `shop.py`, `catalog.py` — do'kon, donat, narxlar
- `admin.py` — admin panel
