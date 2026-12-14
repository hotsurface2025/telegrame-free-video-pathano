import json
import os
import re
import requests

GEMINI_PROMPT_BUILDER = """You are a senior Bengali content planner.
Analyze the user's Telegram input (which may be a rough topic, facts, MCQ, or duration request in Bengali, Banglish, or English).
Return ONLY valid JSON with:
{
  "nvidia_prompt": "A clear, detailed instruction prompt in English + Bengali key points for the NVIDIA script model to generate a 9:16 Bengali short-video slide, natural Bengali voiceover narration, and visual background prompt based accurately on the user's info and any requested duration.",
  "topic": "Short 1-3 word Bengali category badge (e.g. সাধারণ জ্ঞান, বিজ্ঞান, ইতিহাস, প্রযুক্তি, অনুপ্রেরণা)",
  "title": "Catchy short Bengali headline (max 10 words)",
  "slide_text": "Accurate, well-formatted Bengali text for a 9:16 mobile slide. Preserve MCQ options if the input is an MCQ.",
  "voice_text": "Natural, smooth Bengali voiceover script for TTS (avoid symbols like *, #, /).",
  "theme": "One of: emerald, blue, purple, amber, rose",
  "video_prompt": "Vivid English visual prompt describing a cinematic 9:16 background matching this topic (no text in image)."
}
Return ONLY the JSON object."""

NVIDIA_SYSTEM_PROMPT = """You are an expert Bengali short-video scriptwriter.
Using the prepared brief/prompt from Gemini and the original user input, produce the final polished Bengali short-video output as ONLY valid JSON:
{
  "topic": "Short 1-3 word Bengali category badge",
  "title": "Catchy short Bengali headline (max 10 words, pure Bengali script)",
  "slide_text": "Attractive, well-structured Bengali text for a 9:16 mobile slide (use clean line breaks, pure Bengali script and Bengali digits where natural, keep MCQ options intact if present).",
  "voice_text": "Natural, fluent, 100% pure Bengali voiceover script for TTS (no English words unless it is a proper noun, no markdown symbols like *, #, /; match requested duration ~2 words/sec).",
  "theme": "One of: emerald, blue, purple, amber, rose",
  "video_prompt": "Refined English visual prompt for a cinematic 9:16 background (no text in image)."
}
Return ONLY the JSON object."""

GEMINI_MODELS = ["gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview"]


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
    payload = {
        "contents": [{"parts": [{"text": f"{GEMINI_PROMPT_BUILDER}\n\nUser input:\n{user_text}"}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.5},
    }
    for model in GEMINI_MODELS:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            resp = requests.post(url, json=payload, timeout=25)
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json(text)
            if parsed:
                return parsed
        except Exception:
            continue
    return None


def _call_nvidia(prompt_for_nvidia: str) -> dict | None:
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
            {"role": "system", "content": NVIDIA_SYSTEM_PROMPT},
            {"role": "user", "content": prompt_for_nvidia},
        ],
        "temperature": 0.4,
        "max_tokens": 1000,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"].get("content") or ""
    return _extract_json(text)


def prepare_video_content(user_text: str) -> dict:
    """
    ১. প্রথমে Gemini দিয়ে ইউজারের ইনফরমেশন বিশ্লেষণ করে NVIDIA-র জন্য প্রম্পট সাজায়।
    ২. এরপর সেই প্রম্পট NVIDIA NIM-কে পাঠিয়ে চূড়ান্ত বাংলা স্লাইড, ভয়েস স্ক্রিপ্ট ও প্রম্পট তৈরি করে।
    যেকোনো একটি API না থাকলে বা ব্যর্থ হলে অন্যটি বা মূল টেক্সটে ফলব্যাক করে।
    """
    gemini_data = _call_gemini(user_text)

    nvidia_data = None
    try:
        if gemini_data and gemini_data.get("nvidia_prompt"):
            combined_brief = (
                f"Gemini Prepared Prompt:\n{gemini_data['nvidia_prompt']}\n\n"
                f"Original User Info:\n{user_text}"
            )
            nvidia_data = _call_nvidia(combined_brief)
        elif not gemini_data:
            nvidia_data = _call_nvidia(user_text)
    except Exception:
        nvidia_data = None

    data = None
    if nvidia_data and nvidia_data.get("slide_text") and nvidia_data.get("voice_text"):
        data = nvidia_data
        used_pipeline = "gemini+nvidia" if gemini_data else "nvidia"
    elif gemini_data and gemini_data.get("slide_text") and gemini_data.get("voice_text"):
        data = gemini_data
        used_pipeline = "gemini"
    else:
        used_pipeline = "fallback"

    if not data:
        return {
            "topic": "তথ্য",
            "title": "",
            "slide_text": user_text,
            "voice_text": user_text,
            "theme": "emerald",
            "video_prompt": "",
            "pipeline": used_pipeline,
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
        "pipeline": used_pipeline,
    }
