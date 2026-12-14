import json
import os
import re
import requests

GEMINI_PROMPT_BUILDER = """You are a senior Bengali short-video content planner.
Analyze the user's Telegram input (Bengali, Banglish, or English). Determine whether the input is:
1. "mcq" (a multiple-choice question, quiz, or question with options/answer), OR
2. "info" (general facts, topic explanation, news, history, science, or requested duration video).

Return ONLY valid JSON with:
{
  "mode": "mcq" or "info",
  "nvidia_prompt": "Detailed instruction prompt in English + Bengali key facts for the NVIDIA model. If mode is 'mcq', instruct NVIDIA to format a crisp Bengali MCQ with 4 options, correct_index (0-3), a question_voice script, and an answer_voice script. If mode is 'info', instruct NVIDIA to break the topic into 3 to 5 concise screens with ONLY ONE fact/point per screen and one short Bengali narration per screen (matching any requested duration).",
  "topic": "Short 1-3 word Bengali category badge",
  "question": "If mcq: Bengali question text",
  "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
  "correct_index": 0,
  "question_voice": "If mcq: natural Bengali narration reading the question and options",
  "answer_voice": "If mcq: natural Bengali narration revealing the correct answer",
  "slides": [
    {"heading": "Short heading", "point": "Single clear Bengali fact for one screen", "voice": "Natural Bengali narration for this screen"}
  ],
  "video_prompt": "Vivid English visual prompt matching this topic (no text)"
}
Return ONLY the JSON object."""

NVIDIA_SYSTEM_PROMPT = """You are an expert Bengali short-video scriptwriter.
Follow the Gemini Prepared Prompt and Original User Info to produce ONLY valid JSON in ONE of these two exact formats:

FORMAT A (when mode is "mcq"):
{
  "mode": "mcq",
  "topic": "Short 1-3 word Bengali category badge",
  "question": "Clear Bengali question in pure Bengali script",
  "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
  "correct_index": 0,
  "question_voice": "Natural pure Bengali voiceover reading the question and 4 options smoothly (no symbols like *, #, /)",
  "answer_voice": "Natural pure Bengali voiceover announcing the correct option and 1 short line explaining why",
  "video_prompt": "Concise English cinematic background prompt (no text)"
}

FORMAT B (when mode is "info" - strictly ONE fact/point per screen):
{
  "mode": "info",
  "topic": "Short 1-3 word Bengali category badge",
  "slides": [
    {
      "heading": "Short Bengali heading (2-5 words)",
      "point": "ONLY ONE concise Bengali fact/point for this screen (max 25 words, pure Bengali script and Bengali digits)",
      "voice": "Natural pure Bengali voiceover explaining this single point (no symbols like *, #, /)"
    }
  ],
  "video_prompt": "Concise English cinematic background prompt (no text)"
}

Rules:
- Use 100% pure, natural Bengali script and Bengali digits (০-৯) where appropriate; avoid mixing random English words when a Bengali word exists.
- In "info" mode, generate 3 to 5 slides (never put multiple separate facts on one slide — strictly 1 point per screen).
- Return ONLY the JSON object."""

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
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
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
        "max_tokens": 1400,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"].get("content") or ""
    return _extract_json(text)


def _is_valid_content(data: dict | None) -> bool:
    if not isinstance(data, dict):
        return False
    mode = data.get("mode")
    if mode == "mcq":
        opts = data.get("options")
        return bool(data.get("question") and isinstance(opts, list) and len(opts) >= 2 and data.get("question_voice"))
    if mode == "info":
        slides = data.get("slides")
        return bool(isinstance(slides, list) and len(slides) >= 1 and all(s.get("point") and s.get("voice") for s in slides))
    return False


def _normalize(data: dict, used_pipeline: str) -> dict:
    mode = data.get("mode")
    topic = str(data.get("topic") or "সাধারণ জ্ঞান").strip()
    video_prompt = str(data.get("video_prompt") or "").strip()

    if mode == "mcq":
        options = [str(o).strip() for o in data.get("options", [])[:4]]
        while len(options) < 4:
            options.append("")
        try:
            correct_idx = int(data.get("correct_index", 0))
        except (TypeError, ValueError):
            correct_idx = 0
        correct_idx = max(0, min(correct_idx, len(options) - 1))

        return {
            "mode": "mcq",
            "topic": topic,
            "question": str(data.get("question") or "").strip(),
            "options": options,
            "correct_index": correct_idx,
            "question_voice": str(data.get("question_voice") or "").strip(),
            "answer_voice": str(data.get("answer_voice") or f"সঠিক উত্তর হলো {options[correct_idx]}").strip(),
            "video_prompt": video_prompt,
            "pipeline": used_pipeline,
        }

    slides = []
    for item in data.get("slides", [])[:6]:
        point = str(item.get("point") or "").strip()
        voice = str(item.get("voice") or point).strip()
        heading = str(item.get("heading") or topic).strip()
        if point:
            slides.append({"heading": heading, "point": point, "voice": voice})

    return {
        "mode": "info",
        "topic": topic,
        "slides": slides,
        "video_prompt": video_prompt,
        "pipeline": used_pipeline,
    }


def prepare_video_content(user_text: str) -> dict:
    """
    ১. Gemini দিয়ে ইউজারের ইনফো বিশ্লেষণ করে NVIDIA-র জন্য প্রম্পট সাজায়।
    ২. NVIDIA সেই প্রম্পট অনুযায়ী MCQ বা এক-স্ক্রিন-এক-তথ্য (multi-slide) ফরম্যাট তৈরি করে।
    """
    gemini_data = _call_gemini(user_text)

    nvidia_data = None
    try:
        if gemini_data and gemini_data.get("nvidia_prompt"):
            combined_brief = (
                f"Mode: {gemini_data.get('mode', 'info')}\n"
                f"Gemini Prepared Prompt:\n{gemini_data['nvidia_prompt']}\n\n"
                f"Original User Info:\n{user_text}"
            )
            nvidia_data = _call_nvidia(combined_brief)
        elif not gemini_data:
            nvidia_data = _call_nvidia(user_text)
    except Exception:
        nvidia_data = None

    if _is_valid_content(nvidia_data):
        used = "gemini+nvidia" if gemini_data else "nvidia"
        return _normalize(nvidia_data, used)

    if _is_valid_content(gemini_data):
        return _normalize(gemini_data, "gemini")

    return {
        "mode": "info",
        "topic": "তথ্য",
        "slides": [{"heading": "গুরুত্বপূর্ণ তথ্য", "point": user_text.strip(), "voice": user_text.strip()}],
        "video_prompt": "",
        "pipeline": "fallback",
    }
