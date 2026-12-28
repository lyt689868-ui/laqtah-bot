import os
import re
import tempfile
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters
import yt_dlp

TIKTOK_PATTERN = re.compile(r"https?://(?:www\.|vm\.|vt\.)?tiktok\.com/\S+")


async def start(update: Update, context):
    await update.message.reply_text("أهلاً بك في LaqtaH HD، أرسل رابط فيديو تيك توك.")


def download_tiktok_video(url: str, out_dir: str) -> str:
    ydl_opts = {
        "outtmpl": os.path.join(out_dir, "%(title)s.%(ext)s"),
        "format": "mp4/best",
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
    status_msg = await update.message.reply_text("جاري تحميل الفيديو...")
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            file_path = download_tiktok_video(url, tmp_dir)
            with open(file_path, "rb") as video_file:
                await update.message.reply_video(video=video_file)
        await status_msg.delete()
        await update.message.reply_text("اللهم صل وسلم على نبينا محمد ﷺ")
    except Exception as e:
        await status_msg.edit_text(f"تعذر تحميل الفيديو: {e}")


def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is missing")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()


if __name__ == "__main__":
    main()
