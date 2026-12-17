import asyncio
import logging
import os
import weakref
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

from script_writer import prepare_video_content
from tts_client import tts_async
from slide_generator import render_mcq_assets, generate_info_slide
from video_maker import make_animated_mcq_video, make_multi_slide_video

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
SLIDE_WIDTH = int(os.getenv("SLIDE_WIDTH", "1080"))
SLIDE_HEIGHT = int(os.getenv("SLIDE_HEIGHT", "1920"))
os.makedirs(OUTPUT_DIR, exist_ok=True)

_LOOP_JOB_LOCKS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()


def _get_job_lock() -> asyncio.Lock:
    """একসাথে একাধিক ভিডিও জব রান হলে 512MB কন্টেইনার OOM হয়, তাই কিউ লক দিয়ে ১টি করে প্রসেস করে।"""
    loop = asyncio.get_running_loop()
    lock = _LOOP_JOB_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _LOOP_JOB_LOCKS[loop] = lock
    return lock


HELP_TEXT = (
    "Exam Warriors MCQ Reel Bot-এ স্বাগতম! 🎬\n\n"
    "যেভাবে ব্যবহার করবেন:\n"
    "• যেকোনো টপিক বা প্রশ্ন পাঠান (যেমন: `Pharma MCQ`, `3 Science GK`, বা সরাসরি MCQ পেস্ট করুন) — ইংরেজিতে YouTube Shorts স্টাইলে অ্যানিমেটেড MCQ রিল তৈরি হবে।\n"
    "• `/mcq <topic বা প্রশ্ন>` — ইংরেজি MCQ রিল তৈরি\n"
    "• `/mcqbn <topic বা প্রশ্ন>` — বাংলা MCQ রিল তৈরি\n"
    "• `/info <topic>` — ইনফো স্লাইড রিল তৈরি\n"
    "• `/ping` — বট অনলাইন আছে কিনা চেক\n"
    "• অথবা `.txt` ফাইলে MCQ লিখে পাঠান — মাল্টি-MCQ রিল তৈরি হবে!"
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode="Markdown")


async def ping_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✅ Exam Warriors MCQ Bot অনলাইন এবং প্রস্তুত!")


async def _update_status(status_msg, text: str):
    if not status_msg:
        return
    try:
        await status_msg.edit_text(text)
    except Exception:
        pass


async def create_and_send_video(
    chat_id: int,
    message_id: int,
    text: str,
    context: ContextTypes.DEFAULT_TYPE,
    status_msg=None,
    language: str | None = None,
    force_mode: str | None = None,
):
    """Gemini/NVIDIA পাইপলাইন দিয়ে অ্যানিমেটেড MCQ বা Info রিল বানিয়ে টেলিগ্রামে পাঠায়।"""
    prefix = f"{chat_id}_{message_id}"
    video_path = os.path.join(OUTPUT_DIR, f"video_{prefix}.mp4")
    temp_files: list[str] = [video_path]
    stage = "১/৩ স্ক্রিপ্ট ও প্রশ্ন তৈরি"

    job_lock = _get_job_lock()
    if job_lock.locked():
        await _update_status(status_msg, "⏳ আগের ভিডিও তৈরি হচ্ছে, আপনার রিকোয়েস্ট কিউতে আছে...")

    try:
      async with job_lock:
        await _update_status(status_msg, "⏳ ১/৩ প্রশ্ন ও স্ক্রিপ্ট সাজানো হচ্ছে...")
        content = await asyncio.to_thread(prepare_video_content, text, language, force_mode)
        lang = content.get("language", "en")
        logger.info(
            "Pipeline: %s | Mode: %s | Lang: %s | Topic: %s",
            content.get("pipeline"),
            content.get("mode"),
            lang,
            content.get("topic"),
        )

        if content["mode"] == "mcq":
            questions = content.get("questions") or []
            stage = f"২/৩ ভয়েসওভার ও স্লাইড ({len(questions)}টি MCQ)"
            await _update_status(status_msg, f"🎙️ ২/৩ ভয়েসওভার ও স্লাইড তৈরি হচ্ছে ({len(questions)}টি MCQ)...")

            tasks = []
            mcq_items_pending: list[dict] = []

            for q_idx, q in enumerate(questions):
                q_prefix = os.path.join(OUTPUT_DIR, f"mcq_{prefix}_{q_idx}")
                q_audio = os.path.join(OUTPUT_DIR, f"voice_{prefix}_{q_idx}_q.mp3")
                ans_audio = os.path.join(OUTPUT_DIR, f"voice_{prefix}_{q_idx}_ans.mp3")
                opt_audios = [
                    os.path.join(OUTPUT_DIR, f"voice_{prefix}_{q_idx}_opt{i}.mp3") if q["options"][i] else ""
                    for i in range(4)
                ]
                temp_files.extend([q_audio, ans_audio] + [p for p in opt_audios if p])

                render_idx = len(tasks)
                tasks.append(asyncio.to_thread(
                    render_mcq_assets,
                    q["question"],
                    q["options"],
                    q_prefix,
                    content["topic"],
                    SLIDE_WIDTH,
                    SLIDE_HEIGHT,
                ))
                tasks.append(tts_async(q["question_voice"], q_audio, language=lang))
                for i in range(4):
                    if opt_audios[i] and q["option_voices"][i]:
                        tasks.append(tts_async(q["option_voices"][i], opt_audios[i], language=lang))
                tasks.append(tts_async(q["answer_voice"], ans_audio, language=lang))

                mcq_items_pending.append({
                    "render_idx": render_idx,
                    "options": q["options"],
                    "correct_index": q["correct_index"],
                    "q_audio": q_audio,
                    "opt_audios": opt_audios,
                    "ans_audio": ans_audio,
                })

            results = await asyncio.gather(*tasks)

            mcq_items = []
            for item in mcq_items_pending:
                assets = results[item["render_idx"]]
                temp_files.extend([assets["base_path"], assets["q_sheet_path"], assets["opts_sheet_path"]])
                mcq_items.append({
                    "assets": assets,
                    "options": item["options"],
                    "correct_index": item["correct_index"],
                    "q_audio": item["q_audio"],
                    "opt_audios": item["opt_audios"],
                    "ans_audio": item["ans_audio"],
                })

            stage = "৩/৩ অ্যানিমেটেড ভিডিও এনকোডিং"
            await _update_status(status_msg, "🎬 ৩/৩ অ্যানিমেটেড ভিডিও রেন্ডার হচ্ছে...")
            await asyncio.to_thread(make_animated_mcq_video, mcq_items, video_path)
            q_count = len(questions)
            first_q = questions[0]["question"] if questions else ""
            caption = f"[{content['topic']}] ({q_count} MCQ) {first_q}"
        else:
            slides = content["slides"]
            total = len(slides)
            stage = f"২/৩ ইনফো ভয়েসওভার ও স্লাইড ({total}টি)"
            await _update_status(status_msg, f"🎙️ ২/৩ ভয়েসওভার ও স্লাইড তৈরি হচ্ছে ({total}টি)...")

            tasks = []
            segments: list[tuple[str, str]] = []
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
                    tts_async(item["voice"], a_path, language=lang),
                ])

            await asyncio.gather(*tasks)
            stage = "৩/৩ ইনফো ভিডিও এনকোডিং"
            await _update_status(status_msg, "🎬 ৩/৩ ভিডিও রেন্ডার হচ্ছে...")
            await asyncio.to_thread(make_multi_slide_video, segments, video_path)
            caption = f"[{content['topic']}] {slides[0]['heading']}" if slides else "Your Exam Warriors Reel is ready! 🎬"

        stage = "৪/৪ টেলিগ্রামে আপলোড"
        await _update_status(status_msg, "📤 টেলিগ্রামে ভিডিও পাঠানো হচ্ছে...")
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
        if status_msg:
            try:
                await status_msg.delete()
            except Exception:
                pass
    except Exception as e:
        logger.exception("Video creation error at stage: %s", stage)
        err_text = f"❌ দুঃখিত, [{stage}] ধাপে সমস্যা হয়েছে:\n{e}"
        try:
            if status_msg:
                await status_msg.edit_text(err_text[:4000])
            else:
                await context.bot.send_message(chat_id=chat_id, text=err_text[:4000])
        except Exception:
            pass
    finally:
        for path in temp_files:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


async def _dispatch_job(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    language: str | None = None,
    force_mode: str | None = None,
):
    clean = (text or "").strip()
    if not clean:
        await update.message.reply_text("দয়া করে একটি টপিক বা MCQ লিখুন। যেমন: `/mcq Pharma Quiz`", parse_mode="Markdown")
        return
    status_msg = await update.message.reply_text("আপনার রিকোয়েস্ট পেলাম! Exam Warriors স্টাইলে অ্যানিমেটেড রিল তৈরি করছি...")
    asyncio.create_task(
        create_and_send_video(
            update.effective_chat.id,
            update.message.message_id,
            clean,
            context,
            status_msg=status_msg,
            language=language,
            force_mode=force_mode,
        )
    )


async def mcq_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    arg_text = " ".join(context.args) if context.args else ""
    await _dispatch_job(update, context, arg_text, language="en", force_mode="mcq")


async def mcq_bn_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    arg_text = " ".join(context.args) if context.args else ""
    await _dispatch_job(update, context, arg_text, language="bn", force_mode="mcq")


async def info_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    arg_text = " ".join(context.args) if context.args else ""
    await _dispatch_job(update, context, arg_text, language=None, force_mode="info")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _dispatch_job(update, context, update.message.text or "")


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc:
        return
    if doc.file_size and doc.file_size > 200_000:
        await update.message.reply_text("ফাইলটি অনেক বড় (সর্বোচ্চ 200KB `.txt` ফাইল দিন)।")
        return
    tg_file = await doc.get_file()
    raw_bytes = await tg_file.download_as_bytearray()
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1", errors="ignore")
    await _dispatch_job(update, context, text, language=None, force_mode="mcq")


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
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("ping", ping_command))
    app.add_handler(CommandHandler(["mcq", "mcqen"], mcq_command))
    app.add_handler(CommandHandler("mcqbn", mcq_bn_command))
    app.add_handler(CommandHandler("info", info_command))
    app.add_handler(MessageHandler(filters.Document.MimeType("text/plain"), handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Exam Warriors MCQ Video Bot শুরু হয়েছে...")
    app.run_polling()
