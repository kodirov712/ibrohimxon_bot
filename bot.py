"""
Ibrohimxon TV — video buyurtma boti (aiogram 3).

Ish tartibi:
  1. Mijoz /start bosadi -> salom + "Video buyurtma qilish" (mini-ilova) tugmasi.
  2. Xizmatni tanlaydi (mini-ilovada yoki chatdagi ro'yxatdan).
  3. Hikoyasini yozadi, xohlasa rasm/ovozli xabar qo'shadi.
  4. Karta raqami ko'rsatiladi, mijoz to'lov chekini (skrinshot) yuboradi.
  5. Buyurtma adminga keladi: ✅ Tasdiqlash / ❌ Rad etish.
  6. Admin tayyor videoni buyurtma xabariga "Javob berish" (reply) qilib yuboradi -> video mijozga boradi.

Sozlamalar: .env fayli (BOT_TOKEN, ADMIN_IDS, CARD_NUMBER, ...) va webapp/config.json (xizmatlar, narxlar).
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
    MenuButtonWebApp, Message, ReplyKeyboardMarkup, WebAppInfo,
)

BASE = Path(__file__).resolve().parent


# ----------------------------------------------------------------- settings
def load_env(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE per line), so no extra package is needed."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env(BASE / ".env")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [int(x) for x in re.split(r"[,\s]+", os.environ.get("ADMIN_IDS", "")) if x.strip().lstrip("-").isdigit()]
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")
if not WEBAPP_URL and os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
    # on Railway the bot serves the mini app itself at its public domain
    WEBAPP_URL = f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}/"
CARD_NUMBER = os.environ.get("CARD_NUMBER", "0000 0000 0000 0000")
CARD_OWNER = os.environ.get("CARD_OWNER", "ISM FAMILIYA")
DB_PATH = os.environ.get("DB_PATH", str(BASE / "orders.db"))

CFG = json.loads((BASE / "webapp" / "config.json").read_text(encoding="utf-8"))
SERVICES = {s["id"]: s for s in CFG["services"]}
BRAND = CFG.get("brand", "Ibrohimxon TV")
CUR = CFG.get("currency", "so'm")


def money(n: int) -> str:
    return f"{n:,}".replace(",", " ") + f" {CUR}"


STATUS = {
    "new": "📝 To'lov kutilmoqda",
    "paid": "⏳ To'lov tekshirilmoqda",
    "work": "🎬 Tayyorlanmoqda",
    "done": "✅ Tayyor",
    "rejected": "❌ Rad etildi",
    "canceled": "🚫 Bekor qilindi",
}


# ----------------------------------------------------------------- database
db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, username TEXT, joined INTEGER);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, service TEXT, price INTEGER,
  story TEXT, media TEXT DEFAULT '[]', status TEXT DEFAULT 'new', created INTEGER, updated INTEGER
);
""")
db.commit()


def save_user(m: Message) -> None:
    u = m.from_user
    db.execute("INSERT OR IGNORE INTO users VALUES (?,?,?,?)", (u.id, u.full_name, u.username, int(time.time())))
    db.commit()


def create_order(user_id: int, service: str, story: str, media: list) -> int:
    s = SERVICES[service]
    cur = db.execute(
        "INSERT INTO orders (user_id, service, price, story, media, status, created, updated) VALUES (?,?,?,?,?,?,?,?)",
        (user_id, service, s["price"], story, json.dumps(media), "new", int(time.time()), int(time.time())),
    )
    db.commit()
    return cur.lastrowid


def set_status(order_id: int, status: str) -> None:
    db.execute("UPDATE orders SET status=?, updated=? WHERE id=?", (status, int(time.time()), order_id))
    db.commit()


def get_order(order_id: int):
    return db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()


# ----------------------------------------------------------------- keyboards
def webapp_inline() -> InlineKeyboardMarkup:
    rows = []
    if WEBAPP_URL:
        rows.append([InlineKeyboardButton(text="🎬 Video buyurtma qilish", web_app=WebAppInfo(url=WEBAPP_URL))])
    rows.append([InlineKeyboardButton(text="📋 Xizmatlar va narxlar", callback_data="list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_reply_kb() -> ReplyKeyboardMarkup:
    first = (KeyboardButton(text="🎬 Buyurtma", web_app=WebAppInfo(url=WEBAPP_URL))
             if WEBAPP_URL else KeyboardButton(text="🎬 Buyurtma"))
    return ReplyKeyboardMarkup(
        keyboard=[[first], [KeyboardButton(text="📦 Buyurtmalarim"), KeyboardButton(text="🤝 Hamkorlik")]],
        resize_keyboard=True,
    )


def services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{s['emoji']} {s['title']} — {money(s['price'])}dan", callback_data=f"svc:{s['id']}")]
        for s in CFG["services"]
    ])


CANCEL_KB = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚫 Bekor qilish", callback_data="cancel")]])
MEDIA_KB = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="➡️ Davom etish (to'lov)", callback_data="to_pay")],
    [InlineKeyboardButton(text="🚫 Bekor qilish", callback_data="cancel")],
])


def admin_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"ok:{order_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"no:{order_id}"),
    ]])


# ----------------------------------------------------------------- order flow
class Order(StatesGroup):
    story = State()
    media = State()
    receipt = State()


router = Router()


async def start_order(msg: Message, state: FSMContext, service_id: str) -> None:
    s = SERVICES.get(service_id)
    if not s:
        await msg.answer("Bunday xizmat topilmadi. Ro'yxatdan tanlang:", reply_markup=services_kb())
        return
    await state.clear()
    await state.set_state(Order.story)
    await state.update_data(service=service_id, media=[])
    await msg.answer(
        f"{s['emoji']} <b>{s['title']}</b>\nNarxi: <b>{money(s['price'])}dan</b>\n\n"
        "✍️ Endi hikoyangizni batafsil yozing:\n"
        "• video kim uchun, ismlar\n• qanday voqea yoki tabrik\n• qo'shimcha istaklaringiz\n\n"
        "Ovozli xabar qilib aytsangiz ham bo'ladi.",
        reply_markup=CANCEL_KB,
    )


@router.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, state: FSMContext) -> None:
    save_user(msg)
    arg = (command.args or "").strip()
    if arg.startswith("order_"):
        await start_order(msg, state, arg[6:])
        return
    if arg == "orders":
        await my_orders(msg)
        return
    if arg == "help":
        await msg.answer(f"Savolingizni yozing yoki adminga murojaat qiling: @{CFG['admin_username']}")
        return
    await state.clear()
    await msg.answer(
        f"Assalomu alaykum! Men <b>{BRAND}</b> 😎\n\n"
        "Sizning hikoyangiz, tabrigingiz yoki biznesingiz uchun "
        "<b>Ibrohimxon uslubida</b> video tayyorlab beramiz.\n\n"
        "Buyurtma berish uchun pastdagi tugmani bosing.",
        reply_markup=webapp_inline(),
    )
    await msg.answer("👇 Asosiy menyu", reply_markup=main_reply_kb())


@router.message(F.web_app_data)
async def on_webapp_data(msg: Message, state: FSMContext) -> None:
    data = msg.web_app_data.data
    if data.startswith("order_"):
        await start_order(msg, state, data[6:])
    elif data == "orders":
        await my_orders(msg)
    else:
        await msg.answer(f"Savolingizni yozing yoki adminga murojaat qiling: @{CFG['admin_username']}")


@router.callback_query(F.data == "list")
async def cb_list(cb: CallbackQuery) -> None:
    await cb.message.answer("Qaysi video kerak? 👇", reply_markup=services_kb())
    await cb.answer()


@router.callback_query(F.data.startswith("svc:"))
async def cb_service(cb: CallbackQuery, state: FSMContext) -> None:
    await start_order(cb.message, state, cb.data[4:])
    await cb.answer()


@router.callback_query(F.data == "cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if data.get("order_id"):
        set_status(data["order_id"], "canceled")
    await state.clear()
    await cb.message.answer("Buyurtma bekor qilindi. Istalgan vaqtda qaytadan boshlashingiz mumkin 🙂", reply_markup=main_reply_kb())
    await cb.answer()


@router.message(Command("cancel"))
async def cmd_cancel(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("Bekor qilindi.", reply_markup=main_reply_kb())


@router.message(Order.story, F.text | F.voice)
async def got_story(msg: Message, state: FSMContext) -> None:
    media = []
    story = msg.text or "(ovozli xabar)"
    if msg.voice:
        media.append({"type": "voice", "file_id": msg.voice.file_id})
    await state.update_data(story=story, media=media)
    await state.set_state(Order.media)
    await msg.answer(
        "Rahmat! 📸 Agar rasmlar (yoki video) bo'lsa — hozir yuboring.\n"
        "Hammasini yuborib bo'lgach, <b>«Davom etish»</b> tugmasini bosing.",
        reply_markup=MEDIA_KB,
    )


@router.message(Order.story)
async def story_wrong(msg: Message) -> None:
    await msg.answer("Iltimos, hikoyangizni matn yoki ovozli xabar qilib yuboring ✍️", reply_markup=CANCEL_KB)


@router.message(Order.media, F.photo | F.video | F.document | F.voice | F.text)
async def got_media(msg: Message, state: FSMContext) -> None:
    data = await state.get_data()
    media = data.get("media", [])
    if msg.photo:
        media.append({"type": "photo", "file_id": msg.photo[-1].file_id})
    elif msg.video:
        media.append({"type": "video", "file_id": msg.video.file_id})
    elif msg.document:
        media.append({"type": "document", "file_id": msg.document.file_id})
    elif msg.voice:
        media.append({"type": "voice", "file_id": msg.voice.file_id})
    elif msg.text:
        await state.update_data(story=data.get("story", "") + "\n" + msg.text)
    await state.update_data(media=media)
    # an album arrives as several messages: confirm it only once
    if msg.media_group_id:
        if data.get("last_group") == msg.media_group_id:
            return
        await state.update_data(last_group=msg.media_group_id)
    await msg.answer(f"Qabul qilindi ✅ ({len(media)} ta fayl). Yana yuborishingiz yoki davom etishingiz mumkin.", reply_markup=MEDIA_KB)


@router.callback_query(Order.media, F.data == "to_pay")
async def cb_to_pay(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    order_id = create_order(cb.from_user.id, data["service"], data.get("story", ""), data.get("media", []))
    await state.update_data(order_id=order_id)
    await state.set_state(Order.receipt)
    s = SERVICES[data["service"]]
    await cb.message.answer(
        f"🧾 <b>Buyurtma #{order_id}</b>\n{s['emoji']} {s['title']}\n"
        f"Summa: <b>{money(s['price'])}</b>\n\n"
        f"💳 Karta: <code>{CARD_NUMBER}</code>\n👤 {CARD_OWNER}\n\n"
        "To'lovni amalga oshirib, <b>chek skrinshotini</b> shu yerga yuboring.",
        reply_markup=CANCEL_KB,
    )
    await cb.answer()


@router.message(Order.receipt, F.photo | F.document)
async def got_receipt(msg: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    order_id = data["order_id"]
    set_status(order_id, "paid")
    await state.clear()
    await msg.answer(
        f"Rahmat! 🙏 Buyurtma #{order_id} qabul qilindi.\n"
        "To'lov tekshirilgach, video tayyorlashni boshlaymiz. Tayyor video shu botga keladi.",
        reply_markup=main_reply_kb(),
    )
    await notify_admins(bot, order_id, msg)


@router.message(Order.receipt)
async def receipt_wrong(msg: Message) -> None:
    await msg.answer("Iltimos, to'lov chekini <b>rasm</b> (skrinshot) qilib yuboring 🧾", reply_markup=CANCEL_KB)


# ----------------------------------------------------------------- admin side
async def notify_admins(bot: Bot, order_id: int, receipt_msg: Message) -> None:
    o = get_order(order_id)
    s = SERVICES[o["service"]]
    u = receipt_msg.from_user
    who = f"{u.full_name}" + (f" (@{u.username})" if u.username else "") + f"\nID: <code>{u.id}</code>"
    text = (f"🆕 <b>Buyurtma #{order_id}</b>\n{s['emoji']} {s['title']} — {money(o['price'])}\n"
            f"👤 {who}\n\n📝 <b>Hikoya:</b>\n{o['story'][:3000]}\n\n"
            "Tayyor videoni shu xabarga <b>reply</b> qilib yuboring.")
    for admin in ADMIN_IDS:
        try:
            await bot.send_message(admin, text, reply_markup=admin_kb(order_id))
            for m in json.loads(o["media"]):
                cap = f"Buyurtma #{order_id} — material"
                sender = {"photo": bot.send_photo, "video": bot.send_video,
                          "document": bot.send_document, "voice": bot.send_voice}[m["type"]]
                await sender(admin, m["file_id"], caption=cap)
            await receipt_msg.copy_to(admin, caption=f"🧾 Buyurtma #{order_id} — to'lov cheki")
        except Exception as e:  # admin has not started the bot yet, etc.
            logging.warning("Admin %s ga yuborib bo'lmadi: %s", admin, e)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.callback_query(F.data.regexp(r"^(ok|no):(\d+)$"))
async def cb_admin_decision(cb: CallbackQuery, bot: Bot) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("Faqat admin uchun", show_alert=True)
        return
    action, oid = cb.data.split(":")
    o = get_order(int(oid))
    if not o:
        await cb.answer("Topilmadi")
        return
    if action == "ok":
        set_status(o["id"], "work")
        await bot.send_message(o["user_id"], f"✅ To'lov tasdiqlandi! Buyurtma #{o['id']} tayyorlanmoqda 🎬\nTayyor bo'lishi bilan shu yerga yuboramiz.")
        note = "✅ Tasdiqlandi — endi videoni reply qilib yuboring."
    else:
        set_status(o["id"], "rejected")
        await bot.send_message(o["user_id"], f"❌ Buyurtma #{o['id']} bo'yicha to'lov tasdiqlanmadi.\nSavollar bo'lsa: @{CFG['admin_username']}")
        note = "❌ Rad etildi."
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.reply(note)
    await cb.answer()


def order_id_from_reply(msg: Message):
    r = msg.reply_to_message
    if not r:
        return None
    m = re.search(r"#(\d+)", (r.text or r.caption or ""))
    return int(m.group(1)) if m else None


@router.message(F.reply_to_message, F.video | F.document | F.animation | F.photo | F.text)
async def admin_delivery(msg: Message, bot: Bot) -> None:
    """Admin replies to an order message with the finished video -> deliver to the customer."""
    if not is_admin(msg.from_user.id):
        return
    oid = order_id_from_reply(msg)
    o = get_order(oid) if oid else None
    if not o:
        await msg.reply("Buyurtma raqamini topa olmadim. Buyurtma xabariga (#raqam bor) reply qiling.")
        return
    if msg.text:
        await bot.send_message(o["user_id"], f"✉️ Buyurtma #{o['id']} bo'yicha xabar:\n\n{msg.text}")
        await msg.reply("Mijozga xabar yuborildi ✉️")
        return
    await msg.copy_to(o["user_id"], caption=f"🎉 Buyurtma #{o['id']} tayyor! {BRAND} tanlaganingiz uchun rahmat 🙏")
    set_status(o["id"], "done")
    await msg.reply(f"✅ Video mijozga yuborildi. Buyurtma #{o['id']} yopildi.")


@router.message(Command("stats"))
async def cmd_stats(msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    rows = db.execute("SELECT status, COUNT(*) c, COALESCE(SUM(price),0) s FROM orders GROUP BY status").fetchall()
    lines = [f"👥 Foydalanuvchilar: <b>{users}</b>", ""]
    for r in rows:
        lines.append(f"{STATUS.get(r['status'], r['status'])}: {r['c']} ta ({money(r['s'])})")
    await msg.answer("\n".join(lines) or "Hali buyurtma yo'q")


@router.message(Command("active"))
async def cmd_active(msg: Message) -> None:
    """Admin: list orders that are paid or in progress."""
    if not is_admin(msg.from_user.id):
        return
    rows = db.execute("SELECT * FROM orders WHERE status IN ('paid','work') ORDER BY id").fetchall()
    if not rows:
        await msg.answer("Faol buyurtmalar yo'q 👌")
        return
    for o in rows:
        s = SERVICES.get(o["service"], {"emoji": "", "title": o["service"]})
        await msg.answer(f"Buyurtma #{o['id']} — {s['emoji']} {s['title']}\n{STATUS[o['status']]}\n\n{o['story'][:500]}",
                         reply_markup=admin_kb(o["id"]) if o["status"] == "paid" else None)


@router.message(Command("broadcast"))
async def cmd_broadcast(msg: Message, command: CommandObject, bot: Bot) -> None:
    """Admin: /broadcast matn — send a message to every user."""
    if not is_admin(msg.from_user.id) or not command.args:
        return
    ok = 0
    for (uid,) in db.execute("SELECT id FROM users").fetchall():
        try:
            await bot.send_message(uid, command.args)
            ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.05)
    await msg.answer(f"Yuborildi: {ok} ta foydalanuvchiga")


# ----------------------------------------------------------------- customer menu
async def my_orders(msg: Message) -> None:
    rows = db.execute("SELECT * FROM orders WHERE user_id=? AND status!='canceled' ORDER BY id DESC LIMIT 10",
                      (msg.chat.id,)).fetchall()
    if not rows:
        await msg.answer("Sizda hali buyurtma yo'q. Birinchisini beramizmi? 👇", reply_markup=webapp_inline())
        return
    lines = ["📦 <b>Buyurtmalaringiz:</b>", ""]
    for o in rows:
        s = SERVICES.get(o["service"], {"emoji": "", "title": o["service"]})
        lines.append(f"#{o['id']} {s['emoji']} {s['title']} — {STATUS.get(o['status'], o['status'])}")
    await msg.answer("\n".join(lines))


@router.message(F.text == "📦 Buyurtmalarim")
async def btn_orders(msg: Message) -> None:
    await my_orders(msg)


@router.message(F.text == "🤝 Hamkorlik")
async def btn_partner(msg: Message) -> None:
    await msg.answer(f"🤝 <b>Hamkorlik</b>\n\n{CFG['partnership_text']}\n\nBog'lanish: @{CFG['admin_username']}")


@router.message(F.text == "🎬 Buyurtma")
async def btn_order(msg: Message) -> None:
    await msg.answer("Qaysi video kerak? 👇", reply_markup=services_kb())


@router.message()
async def fallback(msg: Message) -> None:
    if is_admin(msg.from_user.id):
        return
    await msg.answer("Buyurtma berish uchun pastdagi tugmani bosing 👇", reply_markup=webapp_inline())


# ----------------------------------------------------------------- run
async def setup_profile(bot: Bot) -> None:
    """Bot description, commands and the blue menu button next to the input field."""
    try:
        await bot.set_my_short_description(f"{BRAND} — hikoyangiz, tabrigingiz va biznesingiz uchun video 🎬")
        await bot.set_my_description(
            f"Assalomu alaykum! Men {BRAND} 😎\n\nHikoya, tabrik, love story, klip va biznes reklama videolarini "
            "Ibrohimxon uslubida tayyorlab beramiz.\n\n«Start» tugmasini bosing 👇")
        from aiogram.types import BotCommand
        await bot.set_my_commands([
            BotCommand(command="start", description="Bosh menyu"),
            BotCommand(command="cancel", description="Buyurtmani bekor qilish"),
        ])
        if WEBAPP_URL:
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Buyurtma", web_app=WebAppInfo(url=WEBAPP_URL)))
    except Exception as e:
        logging.warning("Profil sozlamalarida xato: %s", e)


async def start_web_server() -> None:
    """Serve the webapp/ folder over HTTP when the host gives us a PORT (Railway, Render...)."""
    port = os.environ.get("PORT")
    if not port:
        return
    from aiohttp import web
    folder = BASE / "webapp"
    app = web.Application()
    app.router.add_get("/", lambda request: web.FileResponse(folder / "index.html"))
    app.router.add_static("/", folder)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    logging.info("Mini-ilova %s portda ishlayapti (%s)", port, WEBAPP_URL or "domen hali yo'q")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini to'ldiring (README-UZ.md ga qarang).")
    if not ADMIN_IDS:
        logging.warning("ADMIN_IDS bo'sh — buyurtmalar hech kimga bormaydi!")
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await start_web_server()
    await setup_profile(bot)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
