import asyncio
import logging
import os
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

from script_writer import prepare_video_content
from tts_client import bangla_tts_async
from slide_generator import generate_mcq_slide, generate_info_slide
from video_maker import make_multi_slide_video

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
        "স্বাগতম! আমাকে যেকোনো বাংলা MCQ অথবা তথ্য/টপিক পাঠান:\n"
        "• MCQ হলে প্রশ্ন, ৪টি অপশন ও সঠিক উত্তর হাইলাইটসহ ভিডিও হবে।\n"
        "• তথ্য/টপিক হলে প্রতি স্ক্রিনে ১টি করে পয়েন্টসহ মাল্টি-স্লাইড ভিডিও হবে।"
    )


async def create_and_send_video(chat_id: int, message_id: int, text: str, context: ContextTypes.DEFAULT_TYPE):
    """Gemini -> NVIDIA পাইপলাইন দিয়ে MCQ বা প্রতি-স্ক্রিন-এক-তথ্য ভিডিও বানিয়ে টেলিগ্রামে পাঠায়।"""
    prefix = f"{chat_id}_{message_id}"
    video_path = os.path.join(OUTPUT_DIR, f"video_{prefix}.mp4")
    temp_files: list[str] = [video_path]

    try:
        # ১. Gemini প্রম্পট সাজিয়ে NVIDIA-কে পাঠাবে -> চূড়ান্ত স্ট্রাকচার তৈরি
        content = await asyncio.to_thread(prepare_video_content, text)
        logger.info("Pipeline: %s | Mode: %s | Topic: %s", content.get("pipeline"), content.get("mode"), content.get("topic"))

        tasks = []
        segments: list[tuple[str, str]] = []

        if content["mode"] == "mcq":
            q_slide = os.path.join(OUTPUT_DIR, f"slide_{prefix}_q.png")
            q_audio = os.path.join(OUTPUT_DIR, f"voice_{prefix}_q.mp3")
            a_slide = os.path.join(OUTPUT_DIR, f"slide_{prefix}_a.png")
            a_audio = os.path.join(OUTPUT_DIR, f"voice_{prefix}_a.mp3")
            temp_files.extend([q_slide, q_audio, a_slide, a_audio])
            segments = [(q_slide, q_audio), (a_slide, a_audio)]

            tasks.extend([
                asyncio.to_thread(
                    generate_mcq_slide,
                    content["question"],
                    content["options"],
                    q_slide,
                    None,
                    SLIDE_WIDTH,
                    SLIDE_HEIGHT,
                ),
                bangla_tts_async(content["question_voice"], q_audio),
                asyncio.to_thread(
                    generate_mcq_slide,
                    content["question"],
                    content["options"],
                    a_slide,
                    content["correct_index"],
                    SLIDE_WIDTH,
                    SLIDE_HEIGHT,
                ),
                bangla_tts_async(content["answer_voice"], a_audio),
            ])
            caption = f"[{content['topic']}] {content['question']}"
        else:
            slides = content["slides"]
            total = len(slides)
            for idx, item in enumerate(slides, start=1):
                s_path = os.path.join(OUTPUT_DIR, f"slide_{prefix}_{idx}.png")
                a_path = os.path.join(OUTPUT_DIR, f"voice_{prefix}_{idx}.mp3")
                temp_files.extend([s_path, a_path])
                segments.append((s_path, a_path))
                tasks.extend([
                    asyncio.to_thread(
                        generate_info_slide,
                        item["heading"],
                        item["point"],
                        s_path,
                        content["topic"],
                        idx,
                        total,
                        SLIDE_WIDTH,
                        SLIDE_HEIGHT,
                    ),
                    bangla_tts_async(item["voice"], a_path),
                ])
            caption = f"[{content['topic']}] {slides[0]['heading']}" if slides else "আপনার বাংলা ভিডিও তৈরি হলো! 🎬"

        # ২. সব স্লাইড ও বাংলা ভয়েস একসাথে (প্যারালালে) তৈরি
        await asyncio.gather(*tasks)

        # ৩. সব স্লাইড ও অডিও জুড়ে একটি MP4 ভিডিও বানানো
        await asyncio.to_thread(make_multi_slide_video, segments, video_path)

        # ৪. টেলিগ্রামে ভিডিও পাঠানো
        with open(video_path, "rb") as video_file:
            await context.bot.send_video(
                chat_id=chat_id,
                video=video_file,
                width=SLIDE_WIDTH,
                height=SLIDE_HEIGHT,
                supports_streaming=True,
                caption=caption[:1024],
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
        for path in temp_files:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    chat_id = update.effective_chat.id
    message_id = update.message.message_id

    await update.message.reply_text("আপনার লেখাটি পেলাম। Gemini + NVIDIA দিয়ে সাজিয়ে ভিডিও তৈরি করছি...")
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
