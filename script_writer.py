import json
import os
import re
import requests

GEMINI_MODELS = ["gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview"]

EN_KEYS = ["A", "B", "C", "D"]
BN_KEYS = ["ক", "খ", "গ", "ঘ"]
LETTER_TO_INDEX = {
    "A": 0, "B": 1, "C": 2, "D": 3,
    "ক": 0, "খ": 1, "গ": 2, "ঘ": 3,
    "অ": 0, "আ": 1, "ই": 2, "ঈ": 3,
    "1": 0, "2": 1, "3": 2, "4": 3,
}


def strip_option_prefix(text: str) -> str:
    """Remove leading A., B), Option A:, ক., অ), etc. from an option string."""
    cleaned = str(text or "").strip()
    cleaned = re.sub(r"^(?:option\s*)?[A-Dকখগঘঅআইঈ1-4]\s*[).:\-]\s*", "", cleaned, flags=re.IGNORECASE | re.UNICODE)
    return cleaned.strip()


def _build_gemini_prompt(language: str, force_mode: str | None) -> str:
    lang_name = "English" if language == "en" else "Bengali (pure Bengali script)"
    mode_rule = (
        f'The mode MUST be "{force_mode}".'
        if force_mode in ("mcq", "info")
        else (
            'Prefer "mcq" mode whenever the user sends a question, MCQ, quiz request, exam topic, '
            'or general study topic (e.g. "science", "pharma", "history", "gk"). '
            'Use "info" mode ONLY when the user explicitly asks for facts/news/story/explanation slides without questions.'
        )
    )

    return f"""You are a senior short-video quiz & educational content planner for Exam Warriors.
Analyze the user's input (which may be in English, Bengali, or Banglish).
{mode_rule}
Target output language for all questions, options, topics, and voiceovers: {lang_name}.

If mode is "mcq":
- If the user pasted 1 or more MCQs, preserve all of them accurately (up to 5 MCQs).
- If the user asked for N MCQs (e.g. "3 mcq", "5 questions"), generate exactly N MCQs (capped at 5).
- If the user gave a study topic without a number (e.g. "Pharma MCQ", "Human Anatomy", "Indian Polity"), generate 2 crisp, high-retention exam MCQs back-to-back (ideal for a 20-35 second YouTube Short / Reel).
- Keep each question concise (under 18 words) and each option crisp (1-6 words) so it fits cleanly on a mobile screen.
- Do NOT prefix options with A., B., C., D. in the JSON array (just the clean option text).

Return ONLY valid JSON with:
{{
  "mode": "mcq" or "info",
  "language": "{language}",
  "topic": "Short 1-3 word category badge in {lang_name}",
  "nvidia_prompt": "Detailed instruction for NVIDIA model to output crisp JSON in {lang_name} matching mode",
  "questions": [
    {{
      "question": "Clear concise question in {lang_name}",
      "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
      "correct_index": 0,
      "question_voice": "Natural spoken {lang_name} reading ONLY the question",
      "option_voices": [
        "Spoken {lang_name} for option A",
        "Spoken {lang_name} for option B",
        "Spoken {lang_name} for option C",
        "Spoken {lang_name} for option D"
      ],
      "answer_voice": "Natural spoken {lang_name} announcing the right answer (e.g. 'Right answer is A, Alexander Fleming.')"
    }}
  ],
  "slides": [
    {{"heading": "Short heading", "point": "Single clear fact for one screen", "voice": "Natural narration for this screen"}}
  ]
}}
Return ONLY the JSON object."""


def _build_nvidia_system_prompt(language: str) -> str:
    if language == "en":
        lang_rules = (
            "- Output 100% clear, crisp, natural English.\n"
            "- For option_voices use natural spoken format like: 'Option A, Alexander Fleming', 'Option B, Watson and Crick', etc.\n"
            "- For answer_voice use punchy Shorts style: 'Right answer is Option A, Alexander Fleming.' (optionally add 1 very short 5-8 word fact)."
        )
    else:
        lang_rules = (
            "- Output 100% pure, natural Bengali script and Bengali digits (০-৯) where appropriate.\n"
            "- For option_voices use natural spoken Bengali like: 'অপশন এ, ...', 'অপশন বি, ...', 'অপশন সি, ...', 'অপশন ডি, ...'.\n"
            "- For answer_voice use punchy Bengali Shorts style: 'সঠিক উত্তর হলো অপশন এ, ...'."
        )

    return f"""You are an expert short-video MCQ & educational scriptwriter for Exam Warriors.
Follow the prompt and Original User Info to produce ONLY valid JSON in ONE of these two formats:

FORMAT A (when mode is "mcq"):
{{
  "mode": "mcq",
  "language": "{language}",
  "topic": "Short 1-3 word category badge",
  "questions": [
    {{
      "question": "Crisp question text without Q1 numbering",
      "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
      "correct_index": 0,
      "question_voice": "Natural voiceover reading ONLY the question (no symbols like *, #, /)",
      "option_voices": ["Option A voice", "Option B voice", "Option C voice", "Option D voice"],
      "answer_voice": "Natural voiceover announcing the correct option and answer"
    }}
  ]
}}

FORMAT B (when mode is "info" - strictly ONE fact/point per screen):
{{
  "mode": "info",
  "language": "{language}",
  "topic": "Short 1-3 word category badge",
  "slides": [
    {{
      "heading": "Short heading (2-5 words)",
      "point": "ONLY ONE concise fact/point for this screen (max 25 words)",
      "voice": "Natural voiceover explaining this single point"
    }}
  ]
}}

Rules:
{lang_rules}
- Keep MCQ questions (max 18 words) and options (max 7 words each) short and punchy for 9:16 Reels/Shorts.
- Never put A./B./C./D. prefixes inside the "options" array strings.
- Support 1 to 5 questions in "questions". If a topic is given without a count, generate 2 MCQs.
- Return ONLY the JSON object."""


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


def _call_gemini(user_text: str, language: str, force_mode: str | None) -> dict | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    prompt = _build_gemini_prompt(language, force_mode)
    payload = {
        "contents": [{"parts": [{"text": f"{prompt}\n\nUser input:\n{user_text}"}]}],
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


def _call_nvidia(prompt_for_nvidia: str, language: str) -> dict | None:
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
            {"role": "system", "content": _build_nvidia_system_prompt(language)},
            {"role": "user", "content": prompt_for_nvidia},
        ],
        "temperature": 0.35,
        "max_tokens": 2200,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=35)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"].get("content") or ""
    return _extract_json(text)


def _parse_raw_mcq_text(user_text: str, language: str) -> dict | None:
    """
    Deterministic parser for pasted MCQs like:
    Who discovered penicillin?
    A. Alexander Fleming
    B. Watson and Crick
    C. Edward Jenner
    D. Robert Koch
    Answer: A
    Supports multiple MCQs separated by blank lines or Q1./1. prefixes.
    """
    text = (user_text or "").strip()
    if not text:
        return None

    blocks = re.split(r"\n\s*\n+", text)
    parsed_questions = []

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3:
            continue

        q_lines = []
        opts: list[str] = []
        ans_raw = ""
        for ln in lines:
            ans_m = re.match(r"^(?:ans(?:wer)?|correct|উত্তর|সঠিক\s*উত্তর)\s*[:：\-]?\s*(.+)$", ln, flags=re.IGNORECASE)
            if ans_m:
                ans_raw = ans_m.group(1).strip()
                continue
            opt_m = re.match(r"^(?:option\s*)?([A-Dকখগঘঅআইঈ1-4])\s*[).:\-]\s*(.+)$", ln, flags=re.IGNORECASE)
            if opt_m and len(opts) < 4:
                opts.append(opt_m.group(2).strip())
                continue
            if not opts:
                cleaned_q = re.sub(r"^(?:Q(?:uestion)?\s*\d*[).:\-]\s*|[0-9০-৯]+[).]\s*)", "", ln, flags=re.IGNORECASE)
                q_lines.append(cleaned_q)

        if q_lines and len(opts) >= 2:
            question_str = " ".join(q_lines).strip()
            while len(opts) < 4:
                opts.append("")
            correct_idx = 0
            if ans_raw:
                prefix_m = re.match(r"^(?:option\s*)?([A-Dকখগঘঅআইঈ1-4])(?:\s*[).:\-]|$)", ans_raw, flags=re.IGNORECASE)
                if prefix_m:
                    key = prefix_m.group(1).upper()
                    correct_idx = LETTER_TO_INDEX.get(key, LETTER_TO_INDEX.get(prefix_m.group(1), 0))
                else:
                    ans_clean = strip_option_prefix(ans_raw).lower()
                    for idx, opt in enumerate(opts):
                        if opt and (opt.lower() == ans_clean or ans_clean in opt.lower() or opt.lower() in ans_clean):
                            correct_idx = idx
                            break
            parsed_questions.append({
                "question": question_str,
                "options": opts[:4],
                "correct_index": correct_idx,
                "has_answer": bool(ans_raw),
            })

    if not parsed_questions:
        return None

    return {
        "mode": "mcq",
        "language": language,
        "topic": "Daily Quiz" if language == "en" else "সাধারণ জ্ঞান",
        "questions": parsed_questions[:5],
        "all_have_answers": all(q.get("has_answer") for q in parsed_questions[:5]),
    }


def _is_valid_content(data: dict | None) -> bool:
    if not isinstance(data, dict):
        return False
    mode = data.get("mode")
    if mode == "mcq":
        questions = data.get("questions")
        if isinstance(questions, list) and len(questions) >= 1:
            return any(
                q.get("question") and isinstance(q.get("options"), list) and len(q.get("options")) >= 2
                for q in questions
            )
        opts = data.get("options")
        return bool(data.get("question") and isinstance(opts, list) and len(opts) >= 2)
    if mode == "info":
        slides = data.get("slides")
        return bool(isinstance(slides, list) and len(slides) >= 1 and all(s.get("point") and s.get("voice") for s in slides))
    return False


def _normalize_single_mcq(raw_q: dict, language: str) -> dict:
    raw_opts = raw_q.get("options") or []
    options = [strip_option_prefix(o) for o in raw_opts[:4]]
    while len(options) < 4:
        options.append("")

    try:
        correct_idx = int(raw_q.get("correct_index", 0))
    except (TypeError, ValueError):
        correct_idx = 0
    correct_idx = max(0, min(correct_idx, 3))

    question = re.sub(r"^(?:Q(?:uestion)?\s*\d*[).:\-]\s*)", "", str(raw_q.get("question") or "").strip(), flags=re.IGNORECASE)
    label_letter = EN_KEYS[correct_idx]
    correct_text = options[correct_idx]

    q_voice = str(raw_q.get("question_voice") or "").strip() or question

    raw_opt_voices = raw_q.get("option_voices")
    option_voices: list[str] = []
    for idx in range(4):
        opt_text = options[idx]
        if not opt_text:
            option_voices.append("")
            continue
        custom_voice = (
            str(raw_opt_voices[idx]).strip()
            if isinstance(raw_opt_voices, list) and idx < len(raw_opt_voices) and str(raw_opt_voices[idx]).strip()
            else ""
        )
        if custom_voice:
            option_voices.append(custom_voice)
        elif language == "en":
            option_voices.append(f"Option {EN_KEYS[idx]}, {opt_text}")
        else:
            option_voices.append(f"অপশন {EN_KEYS[idx]}, {opt_text}")

    ans_voice = str(raw_q.get("answer_voice") or "").strip()
    if not ans_voice:
        if language == "en":
            ans_voice = f"Right answer is {label_letter}, {correct_text}."
        else:
            ans_voice = f"সঠিক উত্তর হলো {label_letter}, {correct_text}."

    return {
        "question": question,
        "options": options,
        "correct_index": correct_idx,
        "question_voice": q_voice,
        "option_voices": option_voices,
        "answer_voice": ans_voice,
    }


def _normalize(data: dict, used_pipeline: str, language: str, force_mode: str | None) -> dict:
    mode = force_mode if force_mode in ("mcq", "info") else data.get("mode")
    if mode not in ("mcq", "info"):
        mode = "mcq"

    lang = str(data.get("language") or language).lower()
    if lang not in ("en", "bn"):
        lang = language

    default_topic = "Daily Quiz" if lang == "en" else "সাধারণ জ্ঞান"
    topic = str(data.get("topic") or default_topic).strip()
    video_prompt = str(data.get("video_prompt") or "").strip()

    if mode == "mcq":
        raw_questions = data.get("questions")
        if not isinstance(raw_questions, list) or not raw_questions:
            raw_questions = [data]

        questions = [
            _normalize_single_mcq(item, lang)
            for item in raw_questions[:5]
            if isinstance(item, dict) and str(item.get("question") or "").strip()
        ]
        if not questions:
            questions = [_normalize_single_mcq(data, lang)]

        first = questions[0]
        return {
            "mode": "mcq",
            "language": lang,
            "topic": topic,
            "questions": questions,
            # Backward-compatible top-level keys for single-question callers
            "question": first["question"],
            "options": first["options"],
            "correct_index": first["correct_index"],
            "question_voice": first["question_voice"],
            "answer_voice": first["answer_voice"],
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
        "language": lang,
        "topic": topic,
        "slides": slides,
        "video_prompt": video_prompt,
        "pipeline": used_pipeline,
    }


def prepare_video_content(
    user_text: str,
    language: str | None = None,
    force_mode: str | None = None,
) -> dict:
    """
    ১. ইউজার সরাসরি ফরম্যাটেড MCQ পেস্ট করলে আগে লোকাল পার্সার চেক করে (০ সেকেন্ড ল্যাটেন্সি)।
    ২. নাহলে Gemini দিয়ে দ্রুত স্ক্রিপ্ট তৈরি করে; কেবল প্রয়োজনে NVIDIA ফলব্যাক (বা USE_DUAL_LLM=true হলে ডুয়াল পাইপলাইন) চালায়।
    """
    target_lang = (language or os.getenv("MCQ_LANGUAGE", "en")).strip().lower()
    if target_lang not in ("en", "bn"):
        target_lang = "en"

    # If user pasted complete structured MCQ(s) with explicit answers, preserve them directly & skip LLM latency
    raw_mcq = _parse_raw_mcq_text(user_text, target_lang) if force_mode != "info" else None
    if raw_mcq and raw_mcq.get("all_have_answers"):
        return _normalize(raw_mcq, "parser", target_lang, "mcq")

    gemini_data = _call_gemini(user_text, target_lang, force_mode)
    use_dual = os.getenv("USE_DUAL_LLM", "false").strip().lower() == "true"

    # Fast single-LLM path: if Gemini already returned valid structured MCQs/slides, skip 2nd LLM roundtrip
    if not use_dual and _is_valid_content(gemini_data):
        return _normalize(gemini_data, "gemini", target_lang, force_mode)

    nvidia_data = None
    try:
        if gemini_data and gemini_data.get("nvidia_prompt"):
            eff_mode = force_mode or gemini_data.get("mode", "mcq")
            combined_brief = (
                f"Mode: {eff_mode}\n"
                f"Language: {target_lang}\n"
                f"Gemini Prepared Prompt:\n{gemini_data['nvidia_prompt']}\n\n"
                f"Original User Info:\n{user_text}"
            )
            nvidia_data = _call_nvidia(combined_brief, target_lang)
        elif not gemini_data and not raw_mcq:
            mode_hint = f"Mode: {force_mode}\n" if force_mode else ""
            nvidia_data = _call_nvidia(f"{mode_hint}Language: {target_lang}\n\n{user_text}", target_lang)
    except Exception:
        nvidia_data = None

    if _is_valid_content(nvidia_data):
        used = "gemini+nvidia" if gemini_data else "nvidia"
        return _normalize(nvidia_data, used, target_lang, force_mode)

    if _is_valid_content(gemini_data):
        return _normalize(gemini_data, "gemini", target_lang, force_mode)

    if raw_mcq:
        return _normalize(raw_mcq, "parser", target_lang, "mcq")

    return {
        "mode": "info",
        "language": target_lang,
        "topic": "Daily Fact" if target_lang == "en" else "তথ্য",
        "slides": [{"heading": "Key Information" if target_lang == "en" else "গুরুত্বপূর্ণ তথ্য", "point": user_text.strip(), "voice": user_text.strip()}],
        "video_prompt": "",
        "pipeline": "fallback",
    }
