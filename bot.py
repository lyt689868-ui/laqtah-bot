import asyncio
import logging
import os
import re
import tempfile
import urllib.request
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TIKTOK_PATTERN = re.compile(
    r"https?://(?:www\.|vm\.|vt\.|m\.)?tiktok\.com/\S+",
    re.IGNORECASE,
)

BLESSING_TEXT = "اللهم صل وسلم على نبينا محمد ﷺ"

FORMAT_MAP: Dict[str, str] = {
    "hd": "best[ext=mp4]/best",
    "sd": "worst[ext=mp4]/worst",
}

# تخزين مؤقت للروابط المرتبطة بكل زر (token -> url)
PENDING_URLS: Dict[str, str] = {}


def extract_tiktok_url(text: str) -> Optional[str]:
    if not text:
        return None
    match = TIKTOK_PATTERN.search(text.strip())
    return match.group(0) if match else None


def build_quality_keyboard(token: str) -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("جودة عالية (HD)", callback_data=f"dl|hd|{token}"),
            InlineKeyboardButton("متوسطة / سريعة", callback_data=f"dl|sd|{token}"),
        ],
        [
            InlineKeyboardButton("تنزيل الصور 🖼️", callback_data=f"dl|img|{token}"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def download_tiktok_video(url: str, out_dir: str, quality: str) -> str:
    fmt = FORMAT_MAP.get(quality, FORMAT_MAP["hd"])
    ydl_opts = {
        "outtmpl": os.path.join(out_dir, "%(id)s.%(ext)s"),
        "format": fmt,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        file_path = ydl.prepare_filename(info)

    if not os.path.exists(file_path):
        base, _ = os.path.splitext(file_path)
        for ext in (".mp4", ".mkv", ".webm", ".mov"):
            candidate = base + ext
            if os.path.exists(candidate):
                return candidate
        raise FileNotFoundError("تعذر العثور على ملف الفيديو بعد التحميل.")
    return file_path


def extract_tiktok_images(url: str) -> List[str]:
    ydl_opts = {
        "skip_download": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    urls: List[str] = []
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    def collect_from_entry(entry: dict) -> None:
        if not isinstance(entry, dict):
            return
        # بعض نسخ yt-dlp تضع صور منشورات تيك توك في formats أو thumbnails أو entries
        if isinstance(entry.get("entries"), list):
            for sub in entry["entries"]:
                collect_from_entry(sub)
            return

        formats = entry.get("formats") or []
        for fmt in formats:
            if not isinstance(fmt, dict):
                continue
            vcodec = fmt.get("vcodec")
            ext = (fmt.get("ext") or "").lower()
            fmt_url = fmt.get("url")
            if fmt_url and (vcodec == "none" or ext in ("jpg", "jpeg", "png", "webp")):
                if fmt_url not in urls:
                    urls.append(fmt_url)

        if not urls:
            thumbs = entry.get("thumbnails") or []
            for th in thumbs:
                if isinstance(th, dict) and th.get("url"):
                    u = th["url"]
                    if u not in urls:
                        urls.append(u)

    collect_from_entry(info)
    return urls


def download_image_file(img_url: str, out_dir: str, idx: int) -> Optional[str]:
    try:
        req = urllib.request.Request(
            img_url,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            ext = ".jpg"
            if "png" in content_type:
                ext = ".png"
            elif "webp" in content_type:
                ext = ".webp"
            data = resp.read()
        if not data:
            return None
        path = os.path.join(out_dir, f"photo_{idx}{ext}")
        with open(path, "wb") as f:
            f.write(data)
        return path
    except Exception as exc:
        logger.warning("Failed downloading image %s: %s", img_url, exc)
        return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(
        "أهلاً بك في البوت.\n"
        "أرسل رابط مقطع أو منشور صور من تيك توك، ثم اختر الجودة أو تنزيل الصور."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return

    url = extract_tiktok_url(update.message.text)
    if not url:
        return

    token = uuid4().hex[:12]
    PENDING_URLS[token] = url

    # إبقاء حجم القاموس المؤقت محدوداً
    if len(PENDING_URLS) > 500:
        oldest_keys = list(PENDING_URLS.keys())[:-250]
        for k in oldest_keys:
            PENDING_URLS.pop(k, None)

    await update.message.reply_text(
        "اختر دقة التحميل أو تنزيل الصور:",
        reply_markup=build_quality_keyboard(token),
    )


async def handle_quality_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()

    parts = query.data.split("|")
    if len(parts) != 3 or parts[0] != "dl":
        await query.edit_message_text("طلب غير صالح.")
        return

    _, mode, token = parts
    url = PENDING_URLS.get(token)
    if not url:
        await query.edit_message_text("انتهت صلاحية الرابط، أرسل الرابط من جديد.")
        return

    status_msg = await query.edit_message_text(
        "جاري استخراج الصور..." if mode == "img" else "جاري تحميل الفيديو..."
    )

    loop = asyncio.get_running_loop()

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            if mode == "img":
                img_urls = await loop.run_in_executor(None, extract_tiktok_images, url)
                if not img_urls:
                    await status_msg.edit_text(
                        "لم يتم العثور على صور في هذا الرابط (قد يكون فيديو فقط أو محمياً)."
                    )
                    return

                saved_paths: List[str] = []
                for idx, img_url in enumerate(img_urls[:10], start=1):
                    p = await loop.run_in_executor(
                        None, download_image_file, img_url, tmp_dir, idx
                    )
                    if p:
                        saved_paths.append(p)

                if not saved_paths:
                    await status_msg.edit_text("تعذر تنزيل الصور من الرابط.")
                    return

                if len(saved_paths) == 1:
                    with open(saved_paths[0], "rb") as photo_file:
                        await query.message.reply_photo(photo=photo_file)
                else:
                    media_group = []
                    opened_files = []
                    try:
                        for p in saved_paths:
                            f = open(p, "rb")
                            opened_files.append(f)
                            media_group.append(InputMediaPhoto(media=f))
                        await query.message.reply_media_group(media=media_group)
                    finally:
                        for f in opened_files:
                            f.close()
            else:
                quality = mode if mode in FORMAT_MAP else "hd"
                video_path = await loop.run_in_executor(
                    None, download_tiktok_video, url, tmp_dir, quality
                )
                with open(video_path, "rb") as video_file:
                    await query.message.reply_video(
                        video=video_file,
                        supports_streaming=True,
                    )

        try:
            await status_msg.delete()
        except Exception:
            pass

        await query.message.reply_text(BLESSING_TEXT)

    except Exception as exc:
        logger.exception("Download failed: %s", exc)
        try:
            await status_msg.edit_text("تعذر تحميل المحتوى، تأكد من أن الرابط عام وصحيح.")
        except Exception:
            pass


def main() -> None:
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("متغير البيئة BOT_TOKEN غير مضبوط.")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_quality_callback, pattern=r"^dl\|"))

    logger.info("Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
