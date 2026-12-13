import logging
import os
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

from nvidia_client import nvidia_tts
from slide_generator import generate_bangla_slide
from video_maker import make_video

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
os.makedirs(OUTPUT_DIR, exist_ok=True)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    chat_id = update.effective_chat.id

    await update.message.reply_text("আপনার বাংগলা টেক্সট পেলাম। ভিডিও তৈরি করছি, দয়া করে অপেক্ষা করুন...")

    try:
        # ১. স্লাইড তৈরি
        slide_path = os.path.join(OUTPUT_DIR, f"slide_{chat_id}.png")
        generate_bangla_slide(user_text, slide_path)

        # ২. NVIDIA NIM দিয়ে বাংগলা ভয়েসওভার
        audio_path = os.path.join(OUTPUT_DIR, f"voice_{chat_id}.mp3")
        nvidia_tts(user_text, audio_path, language="bn")

        # ৩. ভিডিও বানানো
        video_path = os.path.join(OUTPUT_DIR, f"video_{chat_id}.mp4")
        make_video(slide_path, audio_path, video_path)

        # ৪. টেলিগ্রামে ভিডিও পাঠানো
        with open(video_path, "rb") as video_file:
            await context.bot.send_video(
                chat_id=chat_id,
                video=video_file,
                caption="আপনার বাংগলা ভিডিও তৈরি হলো! 🎬",
            )

    except Exception as e:
        logger.error(f"Error: {e}")
        await update.message.reply_text(f"দুঃখিত, ভিডিও তৈরি করতে সমস্যা হয়েছে: {e}")


def run_bot(token: str):
    app = Application.builder().token(token).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot শুরু হয়েছে...")
    app.run_polling()