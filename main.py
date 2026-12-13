import os
from dotenv import load_dotenv
from telegram_bot import run_bot

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN সেট করা নেই। .env ফাইলে যোগ করুন।")

if __name__ == "__main__":
    run_bot(TELEGRAM_BOT_TOKEN)