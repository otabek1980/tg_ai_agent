import asyncio
import io
import logging
import os
import tempfile
from collections import defaultdict, deque

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from docx import Document as DocxDocument
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("tg-ai-bot")

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "models/gemini-flash-latest").strip()
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID", "0").strip() or "0")
PORT = int(os.getenv("PORT", "8080").strip() or "8080")

SYSTEM_INSTRUCTION = (
    "Sen foydalanuvchining shaxsiy avtonom AI yordamchisisiz. "
    "Asosiy muloqot tili: o'zbek tili (agar foydalanuvchi boshqa tilda yozsa, o'sha tilda javob ber). "
    "Yuborilgan savollar, kodlar, matnlar, hujjatlar va screenshot/rasmlarni aniq, tushunarli va amaliy tarzda tahlil qil. "
    "Agar rasm/screenshot yuborilsa, undagi matn, xatolik yoki interfeysni batafsil o'qib yechim ber."
)

genai_client = genai.Client(api_key=GEMINI_API_KEY)
user_histories: dict[int, deque[types.Content]] = defaultdict(lambda: deque(maxlen=16))
user_models: dict[int, str] = {}

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()


def is_authorized(message: Message) -> bool:
    if ALLOWED_USER_ID == 0:
        return True
    uid = message.from_user.id if message.from_user else 0
    return uid == ALLOWED_USER_ID


def get_model(user_id: int) -> str:
    return user_models.get(user_id, DEFAULT_MODEL)


async def send_long_text(message: Message, text: str):
    text = (text or "").strip() or "Bo'sh javob qaytdi."
    chunk_size = 4000
    for i in range(0, len(text), chunk_size):
        await message.answer(text[i : i + chunk_size])


def _generate_sync(model: str, contents: list[types.Content]) -> str:
    resp = genai_client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.6,
        ),
    )
    return resp.text or ""


async def ask_gemini(user_id: int, parts: list[types.Part]) -> str:
    history = user_histories[user_id]
    user_content = types.Content(role="user", parts=parts)
    contents = list(history) + [user_content]
    model = get_model(user_id)

    reply_text = await asyncio.to_thread(_generate_sync, model, contents)

    # Save text-safe history to keep context lightweight
    summary_parts = [p for p in parts if p.text] or [types.Part.from_text(text="[Rasm/Fayl yuborildi]")]
    history.append(types.Content(role="user", parts=summary_parts))
    history.append(types.Content(role="model", parts=[types.Part.from_text(text=reply_text)]))
    return reply_text


@dp.message(Command("start", "help"))
async def cmd_start(message: Message):
    if not is_authorized(message):
        await message.answer("Kechirasiz, bu shaxsiy bot. Sizga ruxsat berilmagan.")
        return
    await message.answer(
        "Assalomu alaykum! Men bulutda 24/7 ishlovchi shaxsiy AI botman.\n\n"
        "Imkoniyatlarim:\n"
        "• Matnli savol-javob, kod yozish va vazifalarni bajarish\n"
        "• Screenshot va rasmlarni o'qib tahlil qilish (shunchaki rasm yuboring)\n"
        "• Fayllarni (.txt, .py, .pdf, .docx, .json) o'qish va tahlil qilish\n"
        "• /word <mavzu> — berilgan mavzuda tayyor Word (.docx) hujjat yaratish\n"
        "• /model <nomi> — Gemini modelini almashtirish\n"
        "• /reset — suhbat xotirasini tozalash\n"
        "• /status — joriy holat va modelni ko'rish"
    )


@dp.message(Command("reset"))
async def cmd_reset(message: Message):
    if not is_authorized(message):
        return
    uid = message.from_user.id
    user_histories[uid].clear()
    await message.answer("Suhbat xotirasi tozalandi.")


@dp.message(Command("status"))
async def cmd_status(message: Message):
    if not is_authorized(message):
        return
    uid = message.from_user.id
    await message.answer(
        f"Holat: Faol (24/7 Cloud)\n"
        f"Joriy model: {get_model(uid)}\n"
        f"Xotiradagi xabarlar: {len(user_histories[uid])}"
    )


@dp.message(Command("model"))
async def cmd_model(message: Message):
    if not is_authorized(message):
        return
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            f"Joriy model: {get_model(message.from_user.id)}\n"
            "Namuna: /model models/gemini-3-flash-preview"
        )
        return
    new_model = args[1].strip()
    user_models[message.from_user.id] = new_model
    await message.answer(f"Model yangilandi: {new_model}")


@dp.message(Command("word"))
async def cmd_word(message: Message):
    if not is_authorized(message):
        return
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Foydalanish: /word <mavzu yoki topshiriq>")
        return

    topic = args[1].strip()
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    prompt = (
        f"Quyidagi mavzu bo'yicha o'zbek tilida tartibli, tuzilgan matn yozib ber (sarlavhalar va aniq bo'limlar bilan): {topic}"
    )
    try:
        content = await ask_gemini(message.from_user.id, [types.Part.from_text(text=prompt)])
        doc = DocxDocument()
        doc.add_heading(topic, level=1)
        for line in content.splitlines():
            clean = line.strip()
            if not clean:
                continue
            if clean.startswith("#"):
                doc.add_heading(clean.lstrip("# ").strip(), level=2)
            else:
                doc.add_paragraph(clean.replace("**", ""))
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        file_doc = BufferedInputFile(buf.read(), filename="hujjat.docx")
        await message.answer_document(file_doc, caption=f"Tayyor Word fayl: {topic[:100]}")
    except Exception as exc:
        logger.exception("Word yaratishda xatolik")
        await message.answer(f"Xatolik yuz berdi: {exc}")


@dp.message(F.photo)
async def handle_photo(message: Message):
    if not is_authorized(message):
        return
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    try:
        best_photo = message.photo[-1]
        buf = io.BytesIO()
        await bot.download(best_photo, destination=buf)
        img_bytes = buf.getvalue()
        caption = (message.caption or "").strip() or (
            "Ushbu screenshot/rasmda nima ko'rsatilganini batafsil tahlil qil. "
            "Agar xatolik yoki vazifa bo'lsa, yechimini tushuntir."
        )
        parts = [
            types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
            types.Part.from_text(text=caption),
        ]
        reply = await ask_gemini(message.from_user.id, parts)
        await send_long_text(message, reply)
    except Exception as exc:
        logger.exception("Rasm tahlilida xatolik")
        await message.answer(f"Rasmni tahlil qilishda xatolik: {exc}")


@dp.message(F.document)
async def handle_document(message: Message):
    if not is_authorized(message):
        return
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    doc = message.document
    fname = doc.file_name or "fayl"
    mime = doc.mime_type or "application/octet-stream"
    caption = (message.caption or "").strip() or f"Ushbu '{fname}' faylini o'qib tahlil qil va xulosa ber."

    try:
        buf = io.BytesIO()
        await bot.download(doc, destination=buf)
        raw = buf.getvalue()

        if mime.startswith("image/") or fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            img_mime = mime if mime.startswith("image/") else "image/png"
            parts = [
                types.Part.from_bytes(data=raw, mime_type=img_mime),
                types.Part.from_text(text=caption),
            ]
        elif mime == "application/pdf" or fname.lower().endswith(".pdf"):
            parts = [
                types.Part.from_bytes(data=raw, mime_type="application/pdf"),
                types.Part.from_text(text=caption),
            ]
        elif fname.lower().endswith(".docx"):
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tf:
                tf.write(raw)
                tmp_path = tf.name
            try:
                d = DocxDocument(tmp_path)
                extracted = "\n".join(p.text for p in d.paragraphs if p.text.strip())
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            parts = [types.Part.from_text(text=f"Fayl ({fname}) matni:\n{extracted[:25000]}\n\nTopshiriq: {caption}")]
        else:
            decoded = raw.decode("utf-8", errors="replace")
            parts = [types.Part.from_text(text=f"Fayl ({fname}) mazmuni:\n{decoded[:25000]}\n\nTopshiriq: {caption}")]

        reply = await ask_gemini(message.from_user.id, parts)
        await send_long_text(message, reply)
    except Exception as exc:
        logger.exception("Faylni qayta ishlashda xatolik")
        await message.answer(f"Faylni o'qishda xatolik: {exc}")


@dp.message(F.text)
async def handle_text(message: Message):
    if not is_authorized(message):
        await message.answer("Kechirasiz, bu shaxsiy bot.")
        return
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    try:
        reply = await ask_gemini(message.from_user.id, [types.Part.from_text(text=message.text)])
        await send_long_text(message, reply)
    except Exception as exc:
        logger.exception("Matn javobida xatolik")
        await message.answer(f"Xatolik yuz berdi: {exc}")


async def health_handler(_request: web.Request) -> web.Response:
    return web.Response(text="OK - Telegram AI Bot is running")


async def start_health_server():
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("Health server listening on port %s", PORT)
    return runner


async def main():
    runner = await start_health_server()
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Starting polling for ALLOWED_USER_ID=%s with model=%s", ALLOWED_USER_ID, DEFAULT_MODEL)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
