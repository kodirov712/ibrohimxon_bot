# Ibrohimxon TV — video buyurtma boti

Bot "AI | Buva" botiga oʻxshab ishlaydi, faqat sizning brendingiz va rasmingiz bilan.

**Mijoz uchun jarayon:**
1. Mijoz botda **Start** tugmasini bosadi.
2. Mini-ilovadan yoki xizmatlar roʻyxatidan video turini tanlaydi.
3. Hikoyasini yozadi (ovozli xabar ham boʻladi) va xohlasa rasm qoʻshadi.
4. Bot karta raqamini koʻrsatadi. Mijoz pul oʻtkazib, chek skrinshotini botga yuboradi.
5. Buyurtma, materiallar va chek **sizga (adminga)** keladi. Siz **✅ Tasdiqlash** yoki **❌ Rad etish** tugmasini bosasiz.
6. Video tayyor boʻlgach, uni buyurtma xabariga **reply** qilib (javob sifatida) botga yuborasiz — bot videoni oʻzi mijozga joʻnatadi.

## Papkalar
| Fayl | Nima |
|---|---|
| `bot.py` | Botning oʻzi |
| `webapp/` | Bot ichida ochiladigan chiroyli sahifa (mini-ilova) |
| `webapp/config.json` | **Xizmatlar, narxlar, matnlar** — shu faylni tahrirlaysiz |
| `assets/avatar.png` | Bot profil rasmi (qalamcha olib tashlangan, toʻliq) |
| `.env.example` | Sozlamalar namunasi |

---

## 1-qadam. Botni yaratish (@BotFather)
Telegram'da **@BotFather** ga kiring va quyidagilarni bajaring:
1. `/newbot` → nomi: `Ibrohimxon TV` → username, masalan: `ibrohimxon_tv_bot`. Username `_bot` bilan tugashi shart.
2. BotFather bergan **token**ni saqlab qoʻying. Uni hech kimga koʻrsatmang.
3. `/setuserpic` → botingizni tanlang → `assets/avatar.png` rasmini yuboring.
4. Agar username boshqacha chiqsa, `webapp/config.json` dagi `bot_username` qatorini toʻgʻrilang.

## 2-qadam. Admin ID raqamingizni bilish
**@userinfobot** ga `/start` deb yozing. U sizning ID raqamingizni beradi (masalan, `123456789`).

## 3-qadam. Mini-ilovani internetga joylash (bepul)
1. **app.netlify.com/drop** saytiga kiring. Roʻyxatdan oʻtish 1 daqiqa.
2. `webapp` papkasini sichqoncha bilan sudrab sahifaga tashlang.
3. Sayt `https://...netlify.app` manzilini beradi. Shu **havolani** saqlang.

## 4-qadam. Sozlamalar
`.env.example` faylidan nusxa olib, nomini `.env` qiling va toʻldiring:
```
BOT_TOKEN=BotFather bergan token
ADMIN_IDS=sizning ID raqamingiz
WEBAPP_URL=https://...netlify.app/
CARD_NUMBER=8600 ....
CARD_OWNER=Karta egasining ismi
```

## 5-qadam. Ishga tushirish
Botni kompyuterda sinab koʻrish uchun Python 3.10+ kerak:
```
pip install -r requirements.txt
python bot.py
```
Kompyuter oʻchsa, bot ham toʻxtaydi. Shuning uchun **24/7 ishlashi** uchun botni serverga qoʻying:
- **VPS** (oyiga ~5$, masalan Hetzner yoki DigitalOcean): fayllarni serverga yuklang va yuqoridagi buyruqlarni `screen` yoki `systemd` ichida ishga tushiring.
- Yoki **Railway.app** / **Render.com** kabi xizmatlar: loyihani GitHub'ga yuklab ulaysiz. Ishga tushirish buyrugʻi: `python bot.py`. `.env` dagi qiymatlarni xizmatning "Variables" boʻlimiga kiritasiz.

> ⚠️ Bot birinchi marta adminga xabar yubora olishi uchun, admin ham botga bir marta `/start` bosishi kerak.

---

## 📱 Faqat telefon bilan ishga tushirish (Railway)
Bu usulda bot va mini-ilova bitta joyda — Railway'da ishlaydi, Netlify kerak emas.
1. Telefon brauzerida **railway.com** saytini oching va **GitHub** akkauntingiz bilan kiring.
2. **New Project → Deploy from GitHub repo** ni bosib, `ibrohimxon_bot` repozitoriysini tanlang.
3. Loyiha ichida **Variables** boʻlimiga quyidagilarni qoʻshing:
   - `BOT_TOKEN` — BotFather bergan token
   - `ADMIN_IDS` — @userinfobot bergan ID raqamingiz
   - `CARD_NUMBER` — karta raqami
   - `CARD_OWNER` — karta egasining ismi
4. **Settings → Networking → Generate Domain** ni bosing, keyin **Redeploy** qiling.
5. Tayyor! Telegram'da botingizga `/start` deb yozing.

> Railway bepul sinov kreditini beradi, keyin oyiga taxminan 5$ turadi.
> Buyurtmalar tarixi saqlanib qolishi uchun: **+ New → Volume** yarating, uni `/data` ga ulang (mount) va Variables'ga `DB_PATH=/data/orders.db` qoʻshing.

## Admin buyruqlari
- `/active` — toʻlangan va jarayondagi buyurtmalar roʻyxati.
- `/stats` — foydalanuvchilar soni va daromad.
- `/broadcast matn` — barcha foydalanuvchilarga xabar yuborish.
- Buyurtma xabariga **reply** qilib video yuborsangiz, video mijozga ketadi. Reply qilib matn yozsangiz, matn mijozga ketadi.

## Narx yoki xizmatni oʻzgartirish
1. `webapp/config.json` faylini oching va `price` (narx), `title` (nom), `desc` (tavsif) qiymatlarini oʻzgartiring.
2. Botni qayta ishga tushiring.
3. `webapp` papkasini Netlify'ga qayta yuklang.
