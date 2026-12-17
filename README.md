# Exam Warriors MCQ & Shorts Video Bot

টেলিগ্রাম থেকে টপিক বা MCQ নিয়ে **YouTube Shorts / Reels (9:16)** স্টাইলে অ্যানিমেটেড MCQ ভিডিও তৈরি করে সরাসরি টেলিগ্রামে পাঠায়।

## বৈশিষ্ট্যসমূহ
- **YouTube Shorts স্টাইল অ্যানিমেশন**:
  - প্রশ্ন ব্যান্ডে **Typewriter** অ্যানিমেশন
  - ভয়েসওভারের সাথে সিঙ্ক করে `A.`, `B.`, `C.`, `D.` অপশনগুলোর **Top-to-Bottom Wipe-In**
  - থিংকিং পজ শেষে সঠিক উত্তরের চারপাশে **Stroke-Drawing Highlight Box**
  - একাধিক MCQ একসাথে একটি রিল-এ (Back-to-Back Multi-MCQ Reel)
- **Exam Warriors কালার থিম**: সানসেট অরেঞ্জ (`#FC8C45`) → কোরাল (`#C86577`) → রয়্যাল পার্পল (`#4A248C`), অফ-হোয়াইট প্রশ্ন ব্যান্ড (`#FFF2E2`) ও গোল্ডেন-অ্যাম্বার (`#FFD23F`) উত্তর হাইলাইট।
- **English MCQ ডিফল্ট + বাংলা সাপোর্ট**:
  - `/mcq <topic বা প্রশ্ন>` বা সাধারণ টেক্সট → ইংরেজি অ্যানিমেটেড MCQ রিল
  - `/mcqbn <topic বা প্রশ্ন>` → বাংলা অ্যানিমেটেড MCQ রিল
  - `/info <topic>` → ইনফো স্লাইড রিল
  - `.txt` ফাইল পাঠিয়ে সরাসরি মাল্টি-MCQ রিল তৈরি

## সেটআপ

```bash
pip install -r requirements.txt
cp .env.example .env
python main.py
```

## ফাইল কাঠামো
- `main.py` — বটের এন্ট্রি পয়েন্ট ও হেলথ সার্ভার
- `telegram_bot.py` — টেলিগ্রাম কমান্ড (`/start`, `/mcq`, `/mcqbn`, `/info`, `.txt` হ্যান্ডলার)
- `script_writer.py` — ডিরেক্ট MCQ পার্সার + Gemini & NVIDIA AI মাল্টি-MCQ স্ক্রিপ্ট জেনারেটর
- `slide_generator.py` — Exam Warriors থিমের SVG/PNG লেয়ার রেন্ডারার
- `video_maker.py` — টাইপরাইটার, ওয়াইপ-ইন ও বক্স-ড্রয়িং অ্যানিমেশনসহ FFmpeg রিল জেনারেটর
- `tts_client.py` — ফ্রি `edge-tts` দিয়ে English ও Bangla ভয়েসওভার
