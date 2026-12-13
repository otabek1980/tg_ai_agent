# Avtonom Telegram AI Bot (Cloud 24/7)

Ushbu bot **terminal yopiq** va **kompyuter o'chiq** bo'lganda ham 24/7 bulutli serverda ishlash uchun tayyorlangan.

## Imkoniyatlari
- **AI suhbat va vazifalar:** Google Gemini (`models/gemini-flash-latest`) asosida matnli topshiriqlarni bajaradi va suhbat tarixini eslab qoladi.
- **Screenshot va rasm tahlili:** Telegramga rasm/screenshot yuborsangiz, uni o'qib tushuntiradi.
- **Fayllar bilan ishlash:** `.pdf`, `.docx`, `.txt`, `.py`, `.json` fayllarni o'qiydi va `/word <mavzu>` buyrug'i bilan `.docx` yaratib yuboradi.
- **Xavfsizlik:** Faqat `ALLOWED_USER_ID` (sizning Telegram ID'ingiz) ga javob beradi.

## Bulutli serverga joylashtirish (Railway / Render / VPS)

> **Muhim xavfsizlik eslatmasi:** `.env` fayli `.gitignore` ga qo'shilgan. GitHub'ga yuklayotganda `.env` faylini yuklamang — tokenlarni bulutli hosting panelining **Environment Variables** bo'limiga kiriting!

### 1-usul: Railway / Render (Tavsiya etiladi)
1. `C:\Users\devuz\tg_ai_bot` papkasini **private** GitHub repozitoriyga yuklang (`.env` avtomatik chetlab o'tiladi).
2. [Render.com](https://render.com) yoki [Railway.app](https://railway.app) da yangi **Web Service** (yoki Docker service) yarating va GitHub repozitoriyni ulang.
3. Hostingning **Environment Variables** bo'limiga quyidagilarni kiriting:
   - `TELEGRAM_BOT_TOKEN`
   - `GEMINI_API_KEY`
   - `GEMINI_MODEL` = `models/gemini-flash-latest`
   - `ALLOWED_USER_ID` = `7891267890`
4. Deploy tugagach, bot kompyuteringiz o'chiq bo'lganda ham 24/7 ishlaydi.

### 2-usul: Docker / Linux VPS
```bash
docker build -t tg-ai-bot .
docker run -d --restart unless-stopped --env-file .env -p 8080:8080 tg-ai-bot
```
