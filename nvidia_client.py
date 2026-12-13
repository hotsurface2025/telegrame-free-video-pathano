import os
import requests
from dotenv import load_dotenv

load_dotenv()

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")
NVIDIA_TTS_URL = os.getenv("NVIDIA_TTS_URL")
NVIDIA_VIDEO_URL = os.getenv("NVIDIA_VIDEO_URL")


def nvidia_tts(text: str, output_path: str, language: str = "bn") -> str:
    """
    বাংগলা টেক্সটকে ভয়েসওভার অডিও ফাইলে রূপান্তর করতে NVIDIA NIM TTS API ব্যবহার করা হয়।
    """
    headers = {
        "Authorization": f"Bearer {NVIDIA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "input": text,
        "model": "nvidia/parakeet-tts",  # বা উপলব্ধ বাংগলা-সাপোর্টিং TTS মডেল
        "voice": "female",  # পছন্দ অনুযায়ী পরিবর্তন করুন
        "response_format": "mp3",
    }

    try:
        response = requests.post(NVIDIA_TTS_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(response.content)
        return output_path
    except Exception as e:
        raise RuntimeError(f"NVIDIA TTS error: {e}")


def nvidia_video_generate(prompt: str, output_path: str) -> str:
    """
    NVIDIA NIM ভিডিও জেনারেশন API থেকে ভিডিও তৈরি করা হয়।
    """
    headers = {
        "Authorization": f"Bearer {NVIDIA_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "prompt": prompt,
        "duration": 10,
        "resolution": "1080x1920",
    }

    try:
        response = requests.post(NVIDIA_VIDEO_URL, headers=headers, json=payload, timeout=120)
        response.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(response.content)
        return output_path
    except Exception as e:
        raise RuntimeError(f"NVIDIA Video error: {e}")