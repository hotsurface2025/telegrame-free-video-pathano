import asyncio
import logging
import os
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

from script_writer import prepare_video_content
from tts_client import bangla_tts_async
from slide_generator import generate_bangla_slide
from video_maker import make_video

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
SLIDE_WIDTH = int(os.getenv("SLIDE_WIDTH", "1080"))
SLIDE_HEIGHT = int(os.getenv("SLIDE_HEIGHT", "1920"))
os.makedirs(OUTPUT_DIR, exist_ok=True)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "স্বাগতম! আমাকে যেকোনো বাংলা লেখা বা টপিক পাঠান—আমি সেটি আকর্ষণীয়ভাবে সাজিয়ে মোবাইল-ফ্রেন্ডলি বাংলা স্লাইড ও ভয়েসওভারসহ ভিডিও বানিয়ে পাঠাবো।"
    )


async def create_and_send_video(chat_id: int, message_id: int, text: str, context: ContextTypes.DEFAULT_TYPE):
    """ব্যাকগ্রাউন্ডে লেখা সাজিয়ে ভিডিও তৈরি করে টেলিগ্রামে পাঠায়।"""
    prefix = f"{chat_id}_{message_id}"
    slide_path = os.path.join(OUTPUT_DIR, f"slide_{prefix}.png")
    audio_path = os.path.join(OUTPUT_DIR, f"voice_{prefix}.mp3")
    video_path = os.path.join(OUTPUT_DIR, f"video_{prefix}.mp4")

    try:
        # ১. টপিক অনুযায়ী আকর্ষণীয় স্লাইড টেক্সট, ভয়েস স্ক্রিপ্ট ও প্রম্পট তৈরি
        content = await asyncio.to_thread(prepare_video_content, text)
        logger.info("Pipeline: %s | Topic: %s", content.get("pipeline"), content.get("topic"))

        # ২. স্লাইড ও বাংলা ভয়েসওভার একসাথে (প্যারালালে) তৈরি
        await asyncio.gather(
            asyncio.to_thread(
                generate_bangla_slide,
                content["slide_text"],
                slide_path,
                SLIDE_WIDTH,
                SLIDE_HEIGHT,
                content["topic"],
                content["title"],
                content["theme"],
            ),
            bangla_tts_async(content["voice_text"], audio_path),
        )

        # ৩. সরাসরি FFmpeg দিয়ে দ্রুত ভিডিও বানানো
        await asyncio.to_thread(make_video, slide_path, audio_path, video_path)

        caption = content["title"] or "আপনার বাংলা ভিডিও তৈরি হলো! 🎬"
        if content["topic"]:
            caption = f"[{content['topic']}] {caption}"

        # ৪. টেলিগ্রামে ভিডিও পাঠানো
        with open(video_path, "rb") as video_file:
            await context.bot.send_video(
                chat_id=chat_id,
                video=video_file,
                width=SLIDE_WIDTH,
                height=SLIDE_HEIGHT,
                supports_streaming=True,
                caption=caption,
                read_timeout=120,
                write_timeout=120,
                connect_timeout=60,
                pool_timeout=60,
            )
    except Exception as e:
        logger.exception("Video creation error")
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"দুঃখিত, ভিডিও তৈরি করতে সমস্যা হয়েছে: {e}",
        )
    finally:
        for path in (slide_path, audio_path, video_path):
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    chat_id = update.effective_chat.id
    message_id = update.message.message_id

    await update.message.reply_text("আপনার লেখাটি পেলাম। টপিক অনুযায়ী সাজিয়ে ভিডিও তৈরি করছি...")
    asyncio.create_task(create_and_send_video(chat_id, message_id, user_text, context))


def run_bot(token: str):
    request = HTTPXRequest(
        connection_pool_size=8,
        read_timeout=60,
        write_timeout=60,
        connect_timeout=60,
        pool_timeout=60,
    )
    app = Application.builder().token(token).request(request).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot শুরু হয়েছে...")
    app.run_polling()
