import os
import re
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

TIKTOK_PATTERN = re.compile(r"https?://(?:www\.|vm\.|vt\.)?tiktok\.com/\S+", re.IGNORECASE)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "أهلاً بك في 『Laqtah HD』. أرسل رابط تيك توك لتلاوة قرآنية وسأتحقق منه."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text or ""
    match = TIKTOK_PATTERN.search(text)
    if not match:
        await update.message.reply_text("يرجى إرسال رابط تيك توك صالح.")
        return

    url = match.group(0)
    await update.message.reply_text(
        f"تم استلام الرابط: {url}\nجاري تجهيز خطوة التحميل والفلترة القرآنية."
    )


def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("يرجى ضبط متغير البيئة BOT_TOKEN قبل التشغيل.")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()


if __name__ == "__main__":
    main()
