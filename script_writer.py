import json
import os
import re
import requests

SYSTEM_PROMPT = """You are a Bengali short-video scriptwriter and visual prompt designer.
Given any user text or topic (in Bengali, Banglish, or English), return ONLY valid JSON with these exact keys:
{
  "topic": "Short 1-3 word Bengali category badge (e.g. সাধারণ জ্ঞান, বিজ্ঞান, ইতিহাস, প্রযুক্তি, অনুপ্রেরণা)",
  "title": "Catchy short Bengali headline (max 10 words)",
  "slide_text": "Well-formatted, attractive Bengali text for a 9:16 mobile slide. Keep it concise, clear, and easy to read on mobile. Preserve MCQ options if the input is an MCQ.",
  "voice_text": "Natural, smooth Bengali voiceover script for TTS (avoid symbols like *, #, /). If the user mentioned a duration, match the word count to that duration (~2 words per second).",
  "theme": "One of: emerald, blue, purple, amber, rose",
  "video_prompt": "A concise, vivid English visual prompt describing a cinematic 9:16 background video matching this topic (no text in image)."
}
Return ONLY the JSON object, no markdown fences or extra commentary."""


def _extract_json(raw: str) -> dict | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def _call_gemini(user_text: str) -> dict | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": f"{SYSTEM_PROMPT}\n\nUser input:\n{user_text}"}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
    }
    resp = requests.post(url, json=payload, timeout=25)
    resp.raise_for_status()
    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json(text)


def _call_nvidia(user_text: str) -> dict | None:
    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        return None
    url = "https://integrate.api.nvidia.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
        "temperature": 0.4,
        "max_tokens": 900,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"].get("content") or ""
    return _extract_json(text)


def prepare_video_content(user_text: str) -> dict:
    """
    টেলিগ্রামের টেক্সটকে Gemini বা NVIDIA NIM দিয়ে আকর্ষণীয় বাংলা স্লাইড,
    ভয়েসওভার স্ক্রিপ্ট এবং ভিডিও প্রম্পটে সাজিয়ে দেয়।
    """
    data = None
    for provider in (_call_gemini, _call_nvidia):
        try:
            data = provider(user_text)
            if data and data.get("slide_text") and data.get("voice_text"):
                break
        except Exception:
            data = None

    if not data:
        return {
            "topic": "তথ্য",
            "title": "",
            "slide_text": user_text,
            "voice_text": user_text,
            "theme": "emerald",
            "video_prompt": "",
        }

    theme = data.get("theme", "emerald")
    if theme not in ("emerald", "blue", "purple", "amber", "rose"):
        theme = "emerald"

    return {
        "topic": str(data.get("topic") or "তথ্য").strip(),
        "title": str(data.get("title") or "").strip(),
        "slide_text": str(data.get("slide_text") or user_text).strip(),
        "voice_text": str(data.get("voice_text") or user_text).strip(),
        "theme": theme,
        "video_prompt": str(data.get("video_prompt") or "").strip(),
    }
