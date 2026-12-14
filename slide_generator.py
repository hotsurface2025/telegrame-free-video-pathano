import html
import os
import shutil
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont

WINDOWS_EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def _find_browser() -> str | None:
    for path in WINDOWS_EDGE_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def _find_rsvg() -> str | None:
    return shutil.which("rsvg-convert")


def _wrap_text(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    for paragraph in (text or "").splitlines() or [""]:
        words = paragraph.split()
        if not words:
            continue
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines or [""]


def _svg_tspans(lines: list[str], x: int, start_y: int, line_height: int) -> str:
    parts = []
    for i, line in enumerate(lines):
        dy = "0" if i == 0 else str(line_height)
        parts.append(f'<tspan x="{x}" dy="{dy}">{html.escape(line)}</tspan>')
    return "".join(parts)


def _svg_shell(width: int, height: int, inner_svg: str) -> str:
    brand_header = html.escape(os.getenv("BRAND_HEADER", "www.examwarriors.online"))
    footer_label = html.escape(os.getenv("BRAND_FOOTER_LABEL", "Instant Update Telegram Link:"))
    footer_link = html.escape(os.getenv("BRAND_FOOTER_LINK", "https://t.me/examwarriors_online"))
    font_stack = "'Noto Sans Bengali', 'Lohit Bengali', 'Nirmala UI', sans-serif"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#06182c"/>
      <stop offset="50%" stop-color="#0b2d45"/>
      <stop offset="100%" stop-color="#07192d"/>
    </linearGradient>
    <linearGradient id="goldGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#c59b38"/>
      <stop offset="50%" stop-color="#e0bd63"/>
      <stop offset="100%" stop-color="#c59b38"/>
    </linearGradient>
    <linearGradient id="greenGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#10b981"/>
      <stop offset="100%" stop-color="#059669"/>
    </linearGradient>
    <pattern id="diagGrid" width="160" height="160" patternUnits="userSpaceOnUse">
      <path d="M0 160 L160 0 M-40 40 L40 -40 M120 200 L200 120" stroke="#d4af37" stroke-opacity="0.13" stroke-width="1.5"/>
    </pattern>
  </defs>

  <rect width="{width}" height="{height}" fill="url(#bgGrad)"/>
  <rect width="{width}" height="{height}" fill="url(#diagGrid)"/>

  <!-- Top Header -->
  <rect x="0" y="76" width="{width}" height="106" fill="#07172c" fill-opacity="0.93"/>
  <line x1="0" y1="76" x2="{width}" y2="76" stroke="#d4af37" stroke-opacity="0.55" stroke-width="2"/>
  <line x1="0" y1="182" x2="{width}" y2="182" stroke="#d4af37" stroke-opacity="0.55" stroke-width="2"/>
  <text x="{width // 2}" y="144" text-anchor="middle" fill="#ffffff" font-family="{font_stack}" font-size="44" font-weight="bold">{brand_header}</text>

  {inner_svg}

  <!-- Bottom Footer -->
  <rect x="0" y="1675" width="{width}" height="74" fill="url(#goldGrad)"/>
  <text x="{width // 2}" y="1725" text-anchor="middle" fill="#ffffff" font-family="{font_stack}" font-size="34" font-weight="bold">{footer_label}</text>
  <rect x="0" y="1749" width="{width}" height="92" fill="#07172c" fill-opacity="0.96"/>
  <line x1="0" y1="1841" x2="{width}" y2="1841" stroke="#d4af37" stroke-opacity="0.55" stroke-width="2"/>
  <text x="{width // 2}" y="1808" text-anchor="middle" fill="#ffffff" font-family="{font_stack}" font-size="36" font-weight="bold">{footer_link}</text>
</svg>"""


def _render_svg_to_png(svg_content: str, output_path: str, width: int, height: int, rsvg_path: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".svg", encoding="utf-8", delete=False) as tmp:
        tmp.write(svg_content)
        svg_path = tmp.name

    try:
        abs_out = os.path.abspath(output_path)
        cmd = [rsvg_path, "-w", str(width), "-h", str(height), svg_path, "-o", abs_out]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return result.returncode == 0 and os.path.exists(abs_out) and os.path.getsize(abs_out) > 0
    finally:
        if os.path.exists(svg_path):
            os.remove(svg_path)


def _base_page_shell(width: int, height: int, inner_html: str) -> str:
    brand_header = html.escape(os.getenv("BRAND_HEADER", "www.examwarriors.online"))
    footer_label = html.escape(os.getenv("BRAND_FOOTER_LABEL", "Instant Update Telegram Link:"))
    footer_link = html.escape(os.getenv("BRAND_FOOTER_LINK", "https://t.me/examwarriors_online"))

    return f"""<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    font-family: "Nirmala UI", "Noto Sans Bengali", "Lohit Bengali", "SolaimanLipi", sans-serif;
  }}
  body {{
    background:
      radial-gradient(circle at 20% 20%, rgba(20, 120, 145, 0.35) 0%, transparent 50%),
      radial-gradient(circle at 80% 75%, rgba(212, 175, 55, 0.14) 0%, transparent 45%),
      linear-gradient(155deg, #06182c 0%, #0b2d45 48%, #07192d 100%);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    position: relative;
  }}
  body::before {{
    content: "";
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(35deg, rgba(212, 175, 55, 0.14) 1px, transparent 1px),
      linear-gradient(-35deg, rgba(212, 175, 55, 0.08) 1px, transparent 1px);
    background-size: 160px 160px;
    pointer-events: none;
  }}
  .top-bar {{
    position: relative;
    z-index: 2;
    margin-top: 72px;
    background: rgba(7, 23, 44, 0.92);
    border-top: 2px solid rgba(212, 175, 55, 0.45);
    border-bottom: 2px solid rgba(212, 175, 55, 0.45);
    padding: 26px 40px;
    text-align: center;
    color: #ffffff;
    font-size: 46px;
    font-weight: 800;
    letter-spacing: 0.5px;
  }}
  .main-stage {{
    position: relative;
    z-index: 2;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 40px 56px;
  }}
  .quiz-box {{
    width: 100%;
    background: rgba(8, 28, 52, 0.86);
    border: 3px solid rgba(212, 175, 55, 0.6);
    border-radius: 34px;
    padding: 44px 40px;
    box-shadow: 0 28px 65px rgba(0, 0, 0, 0.55);
  }}
  .q-header {{
    display: flex;
    align-items: center;
    gap: 28px;
    margin-bottom: 40px;
  }}
  .trophy-box {{
    flex-shrink: 0;
    width: 128px;
    height: 128px;
    border-radius: 22px;
    border: 2.5px solid rgba(212, 175, 55, 0.7);
    background: linear-gradient(145deg, rgba(16, 48, 78, 0.95), rgba(6, 22, 42, 0.95));
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 72px;
  }}
  .question-text {{
    color: #ffffff;
    font-size: 46px;
    font-weight: 800;
    line-height: 1.4;
    word-wrap: break-word;
  }}
  .options {{
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}
  .option-pill {{
    background: #f6eedc;
    color: #0f172a;
    border-radius: 22px;
    padding: 28px 34px;
    font-size: 40px;
    font-weight: 700;
    line-height: 1.35;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .option-pill.correct {{
    background: linear-gradient(135deg, #10b981, #059669);
    color: #ffffff;
    border: 4px solid #fde68a;
    transform: scale(1.02);
  }}
  .info-meta {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 28px;
  }}
  .badge {{
    background: linear-gradient(135deg, #d4af37, #b4861c);
    color: #07182c;
    font-size: 32px;
    font-weight: 800;
    padding: 10px 28px;
    border-radius: 999px;
  }}
  .counter {{
    color: #e2e8f0;
    font-size: 32px;
    font-weight: 700;
  }}
  .info-heading {{
    color: #fde68a;
    font-size: 52px;
    font-weight: 800;
    line-height: 1.35;
    margin-bottom: 34px;
    padding-bottom: 22px;
    border-bottom: 2px solid rgba(212, 175, 55, 0.35);
  }}
  .info-point-box {{
    background: #f6eedc;
    color: #0f172a;
    border-radius: 26px;
    padding: 46px 40px;
    font-size: 46px;
    font-weight: 700;
    line-height: 1.55;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.3);
  }}
  .bottom-banner {{
    position: relative;
    z-index: 2;
    margin-bottom: 64px;
    text-align: center;
  }}
  .banner-gold {{
    background: linear-gradient(90deg, #c59b38, #e0bd63, #c59b38);
    color: #ffffff;
    font-size: 36px;
    font-weight: 800;
    padding: 16px 32px;
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.35);
  }}
  .banner-link {{
    background: rgba(7, 23, 44, 0.95);
    color: #ffffff;
    font-size: 38px;
    font-weight: 700;
    padding: 20px 32px;
    border-bottom: 2px solid rgba(212, 175, 55, 0.45);
  }}
</style>
</head>
<body>
  <div class="top-bar">{brand_header}</div>
  <div class="main-stage">
    <div class="quiz-box">
      {inner_html}
    </div>
  </div>
  <div class="bottom-banner">
    <div class="banner-gold">{footer_label}</div>
    <div class="banner-link">{footer_link}</div>
  </div>
</body>
</html>"""


def _screenshot_html(html_content: str, output_path: str, width: int, height: int, browser_path: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tmp:
        tmp.write(html_content)
        html_path = tmp.name

    try:
        file_url = "file:///" + html_path.replace("\\", "/")
        abs_out = os.path.abspath(output_path)
        cmd = [
            browser_path,
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            f"--screenshot={abs_out}",
            file_url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return result.returncode == 0 and os.path.exists(abs_out) and os.path.getsize(abs_out) > 0
    finally:
        if os.path.exists(html_path):
            os.remove(html_path)


def _render_with_pillow(text: str, output_path: str, width: int, height: int) -> None:
    img = Image.new("RGB", (width, height), color=(10, 34, 60))
    draw = ImageDraw.Draw(img)

    font_candidates = [
        "C:/Windows/Fonts/Nirmala.ttc",
        "C:/Windows/Fonts/Vrinda.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf",
        "C:/Windows/Fonts/Arial.ttf",
    ]
    font_path = next((p for p in font_candidates if os.path.exists(p)), None)
    font = ImageFont.truetype(font_path, size=48) if font_path else ImageFont.load_default()

    lines = _wrap_text(text, 30)
    line_height = 72
    total_height = len(lines) * line_height
    y = max(120, (height - total_height) // 2)

    for line in lines:
        draw.text((60, y), line, font=font, fill=(255, 255, 255))
        y += line_height

    img.save(output_path)


def generate_mcq_slide(
    question: str,
    options: list[str],
    output_path: str,
    highlight_index: int | None = None,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """MCQ ফরম্যাটের 9:16 মোবাইল স্লাইড তৈরি করে (প্রশ্ন ও ৪টি অপশন কার্ডসহ)।"""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    font_stack = "'Noto Sans Bengali', 'Lohit Bengali', 'Nirmala UI', sans-serif"

    rsvg_path = _find_rsvg()
    if rsvg_path:
        q_lines = _wrap_text(question, 26)[:5]
        q_tspans = _svg_tspans(q_lines, 268, 430, 56)

        opts_svg = []
        opt_y = 660
        for idx, opt in enumerate(options[:4]):
            if not opt:
                continue
            is_correct = highlight_index is not None and idx == highlight_index
            fill = "url(#greenGrad)" if is_correct else "#f6eedc"
            text_color = "#ffffff" if is_correct else "#0f172a"
            stroke = ' stroke="#fde68a" stroke-width="5"' if is_correct else ""
            opt_lines = _wrap_text(opt, 30)[:2]
            text_y = opt_y + (64 if len(opt_lines) == 1 else 46)
            tspans = _svg_tspans(opt_lines, 138, text_y, 44)
            check_svg = (
                f'<circle cx="910" cy="{opt_y + 52}" r="24" fill="#ffffff"/>'
                f'<path d="M899 {opt_y + 52} l8 9 l15 -17" stroke="#059669" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
                if is_correct else ""
            )
            opts_svg.append(
                f'<rect x="104" y="{opt_y}" width="872" height="106" rx="22" fill="{fill}"{stroke}/>'
                f'<text x="138" y="{text_y}" fill="{text_color}" font-family="{font_stack}" font-size="36" font-weight="bold">{tspans}</text>'
                f'{check_svg}'
            )
            opt_y += 134

        inner_svg = f"""
        <rect x="56" y="310" width="968" height="1140" rx="34" fill="#081c34" fill-opacity="0.88" stroke="#d4af37" stroke-opacity="0.65" stroke-width="3"/>
        <rect x="104" y="365" width="132" height="132" rx="22" fill="#0d2a49" stroke="#d4af37" stroke-opacity="0.7" stroke-width="2.5"/>
        <!-- Vector Trophy -->
        <path d="M146 398 h48 v30 c0 16 -10 28 -24 31 v14 h18 v10 h-36 v-10 h18 v-14 c-14 -3 -24 -15 -24 -31 z" fill="#f5c542"/>
        <path d="M146 406 h-12 c0 16 6 24 12 24 M194 406 h12 c0 16 -6 24 -12 24" stroke="#f5c542" stroke-width="4" fill="none"/>
        <text x="268" y="430" fill="#ffffff" font-family="{font_stack}" font-size="44" font-weight="bold">{q_tspans}</text>
        {''.join(opts_svg)}
        """
        svg_content = _svg_shell(width, height, inner_svg)
        if _render_svg_to_png(svg_content, output_path, width, height, rsvg_path):
            return output_path

    browser_path = _find_browser()
    if browser_path:
        q_html = html.escape(question)
        opts_html = []
        for idx, opt in enumerate(options[:4]):
            if not opt:
                continue
            is_correct = highlight_index is not None and idx == highlight_index
            cls = "option-pill correct" if is_correct else "option-pill"
            tick = "<span>✅</span>" if is_correct else ""
            opts_html.append(f'<div class="{cls}"><span>{html.escape(opt)}</span>{tick}</div>')

        inner = f"""
        <div class="q-header">
          <div class="trophy-box">🏆</div>
          <div class="question-text">{q_html}</div>
        </div>
        <div class="options">
          {''.join(opts_html)}
        </div>
        """
        full_html = _base_page_shell(width, height, inner)
        if _screenshot_html(full_html, output_path, width, height, browser_path):
            return output_path

    fallback = question + "\n\n" + "\n".join(options)
    _render_with_pillow(fallback, output_path, width, height)
    return output_path


def generate_info_slide(
    heading: str,
    point: str,
    output_path: str,
    topic: str = "",
    slide_num: int = 1,
    total_slides: int = 1,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """তথ্যভিত্তিক ভিডিওর জন্য প্রতি স্ক্রিনে একটি করে পয়েন্ট/তথ্য রেন্ডার করে।"""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    font_stack = "'Noto Sans Bengali', 'Lohit Bengali', 'Nirmala UI', sans-serif"

    rsvg_path = _find_rsvg()
    if rsvg_path:
        badge_text = html.escape(topic or "তথ্য")
        counter_text = f"{slide_num} / {total_slides}" if total_slides > 1 else ""
        h_lines = _wrap_text(heading, 24)[:2]
        h_tspans = _svg_tspans(h_lines, 108, 520, 62)

        p_lines = _wrap_text(point, 26)[:7]
        p_tspans = _svg_tspans(p_lines, 140, 770, 64)

        inner_svg = f"""
        <rect x="56" y="340" width="968" height="1060" rx="34" fill="#081c34" fill-opacity="0.88" stroke="#d4af37" stroke-opacity="0.65" stroke-width="3"/>
        <rect x="108" y="395" width="320" height="58" rx="29" fill="url(#goldGrad)"/>
        <text x="268" y="435" text-anchor="middle" fill="#07182c" font-family="{font_stack}" font-size="30" font-weight="bold">{badge_text}</text>
        <text x="968" y="435" text-anchor="end" fill="#e2e8f0" font-family="{font_stack}" font-size="32" font-weight="bold">{counter_text}</text>
        <text x="108" y="520" fill="#fde68a" font-family="{font_stack}" font-size="48" font-weight="bold">{h_tspans}</text>
        <line x1="108" y1="640" x2="972" y2="640" stroke="#d4af37" stroke-opacity="0.35" stroke-width="2"/>
        <rect x="104" y="685" width="872" height="560" rx="26" fill="#f6eedc"/>
        <text x="140" y="770" fill="#0f172a" font-family="{font_stack}" font-size="44" font-weight="bold">{p_tspans}</text>
        """
        svg_content = _svg_shell(width, height, inner_svg)
        if _render_svg_to_png(svg_content, output_path, width, height, rsvg_path):
            return output_path

    browser_path = _find_browser()
    if browser_path:
        badge_text = html.escape(topic or "তথ্য")
        counter_text = f"{slide_num} / {total_slides}" if total_slides > 1 else ""
        inner = f"""
        <div class="info-meta">
          <div class="badge">{badge_text}</div>
          <div class="counter">{counter_text}</div>
        </div>
        <div class="info-heading">{html.escape(heading)}</div>
        <div class="info-point-box">{html.escape(point)}</div>
        """
        full_html = _base_page_shell(width, height, inner)
        if _screenshot_html(full_html, output_path, width, height, browser_path):
            return output_path

    _render_with_pillow(f"{heading}\n\n{point}", output_path, width, height)
    return output_path


def generate_bangla_slide(
    text: str,
    output_path: str,
    width: int = 1080,
    height: int = 1920,
    topic: str = "",
    title: str = "",
    theme: str = "emerald",
) -> str:
    """ব্যাকওয়ার্ড কম্প্যাটিবিলিটির জন্য সিঙ্গেল-স্লাইড র‍্যাপার।"""
    return generate_info_slide(
        heading=title or topic or "গুরুত্বপূর্ণ তথ্য",
        point=text,
        output_path=output_path,
        topic=topic,
        width=width,
        height=height,
    )
