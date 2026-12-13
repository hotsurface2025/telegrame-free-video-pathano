import os
from dotenv import load_dotenv
from telegram_bot import run_bot

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN সেট করা নেই। .env ফাইলে যোগ করুন।")

if __name__ == "__main__":
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    run_bot(TELEGRAM_BOT_TOKEN)