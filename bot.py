import os
import re
import tempfile
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)
import yt_dlp

TIKTOK_PATTERN = re.compile(r"https?://(?:www\.|vm\.|vt\.)?tiktok\.com/\S+")

FORMAT_MAP = {
    "hd": "best[ext=mp4]/best",
    "fast": "worst[ext=mp4]/worst",
}


async def start(update: Update, context):
    await update.message.reply_text("أهلاً بك في LaqtaH HD، أرسل رابط فيديو تيك توك.")


def download_tiktok_video(url: str, out_dir: str, quality: str = "hd") -> str:
    ydl_opts = {
        "outtmpl": os.path.join(out_dir, "%(title)s.%(ext)s"),
        "format": FORMAT_MAP.get(quality, "best[ext=mp4]/best"),
        "noplaylist": True,
        "quiet": True,
        "socket_timeout": 20,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


async def handle_message(update: Update, context):
    text = (update.message.text or "").strip()
    match = TIKTOK_PATTERN.search(text)
    if not match:
        await update.message.reply_text("أرسل رابط فيديو تيك توك صحيح.")
        return

    url = match.group(0)
    context.user_data["pending_tiktok_url"] = url

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("جودة عالية (HD)", callback_data="q:hd"),
                InlineKeyboardButton("متوسطة / سريعة", callback_data="q:fast"),
            ]
        ]
    )
    await update.message.reply_text("اختر دقة التحميل:", reply_markup=keyboard)


async def handle_quality_callback(update: Update, context):
    query = update.callback_query
    await query.answer()

    url = context.user_data.get("pending_tiktok_url")
    if not url:
        await query.edit_message_text("انتهت صلاحية الرابط، أرسل رابط تيك توك من جديد.")
        return

    quality = (query.data or "").split(":", 1)[-1]
    label = "جودة عالية (HD)" if quality == "hd" else "متوسطة / سريعة"
    status_msg = await query.edit_message_text(f"جاري تحميل الفيديو ({label})...")

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            file_path = download_tiktok_video(url, tmp_dir, quality=quality)
            with open(file_path, "rb") as video_file:
                await query.message.reply_video(video=video_file)
        await status_msg.delete()
        await query.message.reply_text("اللهم صل وسلم على نبينا محمد ﷺ")
    except Exception as e:
        await status_msg.edit_text(f"تعذر تحميل الفيديو: {e}")


def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is missing")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_quality_callback, pattern=r"^q:(hd|fast)$"))
    app.run_polling()


if __name__ == "__main__":
    main()
