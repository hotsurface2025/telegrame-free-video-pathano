import asyncio
import os
import weakref
import edge_tts

# উপলব্ধ ভয়েস:
# English: en-IN-PrabhatNeural, en-IN-NeerjaNeural, en-US-GuyNeural, en-US-JennyNeural
# Bangla : bn-BD-PradeepNeural, bn-BD-NabanitaNeural, bn-IN-BashkarNeural, bn-IN-TanishaaNeural
DEFAULT_BANGLA_VOICE = os.getenv("BANGLA_VOICE", "bn-BD-PradeepNeural")
DEFAULT_ENGLISH_VOICE = os.getenv("ENGLISH_VOICE", "en-IN-PrabhatNeural")
DEFAULT_TTS_RATE = os.getenv("TTS_RATE", "+5%")

_LOOP_SEMAPHORES: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _get_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _LOOP_SEMAPHORES.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(4)
        _LOOP_SEMAPHORES[loop] = sem
    return sem


def resolve_voice(language: str = "en", voice: str | None = None) -> str:
    if voice:
        return voice
    return DEFAULT_ENGLISH_VOICE if str(language).lower().startswith("en") else DEFAULT_BANGLA_VOICE


async def tts_async(
    text: str,
    output_path: str,
    language: str = "en",
    voice: str | None = None,
    rate: str = DEFAULT_TTS_RATE,
) -> str:
    """
    টেক্সটকে ভয়েসওভার অডিও ফাইলে রূপান্তর করে edge-tts দিয়ে (সম্পূর্ণ ফ্রি, English ও Bangla সাপোর্টেড)।
    """
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("TTS-এর জন্য ফাঁকা টেক্সট পাওয়া গেছে।")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    selected_voice = resolve_voice(language, voice)

    last_err: Exception | None = None
    async with _get_semaphore():
        for attempt in range(2):
            try:
                communicate = edge_tts.Communicate(clean_text, selected_voice, rate=rate)
                await asyncio.wait_for(communicate.save(output_path), timeout=25)
                if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                    return output_path
                raise RuntimeError("edge-tts খালি অডিও ফাইল তৈরি করেছে।")
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    await asyncio.sleep(0.4)

    raise RuntimeError(f"edge-tts অডিও ফাইল তৈরি করতে পারেনি: {last_err}")


async def bangla_tts_async(text: str, output_path: str, voice: str = DEFAULT_BANGLA_VOICE) -> str:
    """ব্যাকওয়ার্ড কম্প্যাটিবিলিটির জন্য বাংলা TTS র‍্যাপার।"""
    return await tts_async(text, output_path, language="bn", voice=voice)


def bangla_tts(text: str, output_path: str, voice: str = DEFAULT_BANGLA_VOICE) -> str:
    """bangla_tts_async-এর সিঙ্ক্রোনাস র‍্যাপার।"""
    return asyncio.run(bangla_tts_async(text, output_path, voice))
