# Telegram Bangla Video Bot

টেলিগ্রাম থেকে বাংগলা টেক্সট নেওয়া → বাংগলা স্লাইড ভিডিও তৈরি → বাংগলা ভয়েসওভার যোগ → টেলিগ্রামে ভিডিও পাঠানো।

## প্রয়োজনীয় API কী
- **NVIDIA NIM API Key** — `build.nvidia.com` থেকে (বাংগলা TTS / ভিজ্যুয়াল জেনারেশনের জন্য)
- **Telegram Bot Token** — `@BotFather` থেকে নিতে হবে

## সেটআপ

```bash
pip install -r requirements.txt
```

`.env.example` কপি করে `.env` তৈরি করুন এবং নিজের API কী দিন:

```bash
cp .env.example .env
```

বট রান করুন:

```bash
python main.py
```

## ফাইল কাঠামো
- `main.py` — বটের এন্ট্রি পয়েন্ট
- `telegram_bot.py` — টেলিগ্রাম হ্যান্ডলার
- `slide_generator.py` — বাংগলা স্লাইড ইমেজ তৈরি (মোবাইল-ফ্রেন্ডলি)
- `video_maker.py` — FFmpeg/MoviePy দিয়ে স্লাইড + ভয়েস মিলিয়ে ভিডিও বানানো
- `nvidia_client.py` — NVIDIA NIM API কল (TTS / ভিডিও জেনারেশন)

## নোট
নামকরণে "NVIDIA API" বললেও টেলিগ্রামে মেসেজ পাঠানোর জন্য টেলিগ্রামের নিজস্ব Bot API ব্যবহার করা হয়। NVIDIA API শুধু ভয়েসওভার এবং ভিজ্যুয়াল জেনারেশনের জন্য প্রয়োজন।