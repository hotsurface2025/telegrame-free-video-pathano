import asyncio
import os
import edge_tts

# উপলব্ধ বাংলা ভয়েস:
# bn-BD-NabanitaNeural (বাংলাদেশ - মহিলা)
# bn-BD-PradeepNeural  (বাংলাদেশ - পুরুষ)
# bn-IN-TanishaaNeural (ভারত - মহিলা)
# bn-IN-BashkarNeural  (ভারত - পুরুষ)
DEFAULT_BANGLA_VOICE = os.getenv("BANGLA_VOICE", "bn-BD-PradeepNeural")


async def bangla_tts_async(text: str, output_path: str, voice: str = DEFAULT_BANGLA_VOICE) -> str:
    """
    বাংলা টেক্সটকে ভয়েসওভার অডিও ফাইলে রূপান্তর করে edge-tts দিয়ে (সম্পূর্ণ ফ্রি)।
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("edge-tts অডিও ফাইল তৈরি করতে পারেনি।")
    return output_path


def bangla_tts(text: str, output_path: str, voice: str = DEFAULT_BANGLA_VOICE) -> str:
    """bangla_tts_async-এর সিঙ্ক্রোনাস র‍্যাপার।"""
    return asyncio.run(bangla_tts_async(text, output_path, voice))
