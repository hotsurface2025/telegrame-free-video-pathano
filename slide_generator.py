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

LINUX_BROWSER_NAMES = ["chromium", "chromium-browser", "google-chrome", "msedge"]

THEMES = {
    "emerald": ("#064e3b", "#0f172a", "#10b981"),
    "blue": ("#1e3a8a", "#0f172a", "#3b82f6"),
    "purple": ("#4c1d95", "#0f172a", "#8b5cf6"),
    "amber": ("#78350f", "#0f172a", "#f59e0b"),
    "rose": ("#881337", "#0f172a", "#f43f5e"),
}


def _find_browser() -> str | None:
    for path in WINDOWS_EDGE_CANDIDATES:
        if os.path.exists(path):
            return path
    for name in LINUX_BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def _render_with_browser(
    text: str,
    output_path: str,
    width: int,
    height: int,
    browser_path: str,
    topic: str = "",
    title: str = "",
    theme: str = "emerald",
) -> bool:
    escaped_text = html.escape(text)
    escaped_topic = html.escape(topic) if topic else ""
    escaped_title = html.escape(title) if title else ""

    bg_top, bg_bottom, accent = THEMES.get(theme, THEMES["emerald"])
    total_len = len(text) + len(title)
    font_size = 50 if total_len < 220 else (42 if total_len < 450 else 34)

    badge_html = f'<div class="badge">{escaped_topic}</div>' if escaped_topic else ""
    title_html = f'<div class="title">{escaped_title}</div>' if escaped_title else ""

    html_content = f"""<!DOCTYPE html>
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
    background: linear-gradient(160deg, {bg_top} 0%, {bg_bottom} 70%);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 72px 56px;
  }}
  .card {{
    width: 100%;
    background: rgba(255, 255, 255, 0.97);
    border-radius: 38px;
    padding: 58px 52px;
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.48);
    border-top: 14px solid {accent};
  }}
  .badge {{
    display: inline-block;
    background: {accent};
    color: #ffffff;
    font-size: 32px;
    font-weight: 700;
    padding: 10px 26px;
    border-radius: 999px;
    margin-bottom: 26px;
  }}
  .title {{
    color: {bg_top};
    font-size: 54px;
    font-weight: 800;
    line-height: 1.3;
    margin-bottom: 28px;
    border-bottom: 3px solid #e2e8f0;
    padding-bottom: 20px;
  }}
  .text {{
    color: #0f172a;
    font-size: {font_size}px;
    line-height: 1.55;
    font-weight: 600;
    white-space: pre-wrap;
    word-wrap: break-word;
  }}
</style>
</head>
<body>
  <div class="card">
    {badge_html}
    {title_html}
    <div class="text">{escaped_text}</div>
  </div>
</body>
</html>"""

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
    img = Image.new("RGB", (width, height), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)

    font_candidates = [
        "C:/Windows/Fonts/Nirmala.ttc",
        "C:/Windows/Fonts/Vrinda.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf",
        "C:/Windows/Fonts/Arial.ttf",
    ]
    font_path = next((p for p in font_candidates if os.path.exists(p)), None)
    font = ImageFont.truetype(font_path, size=52) if font_path else ImageFont.load_default()

    lines = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            test = f"{current} {word}".strip()
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] < width - 120:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)

    line_height = 76
    total_height = len(lines) * line_height
    y = max(80, (height - total_height) // 2)

    for line in lines:
        draw.text((60, y), line, font=font, fill=(15, 23, 42))
        y += line_height

    img.save(output_path)


def generate_bangla_slide(
    text: str,
    output_path: str,
    width: int = 1080,
    height: int = 1920,
    topic: str = "",
    title: str = "",
    theme: str = "emerald",
) -> str:
    """
    বাংলা টেক্সটসহ মোবাইল-ফ্রেন্ডলি (9:16) আকর্ষণীয় স্লাইড ইমেজ তৈরি করে।
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    browser_path = _find_browser()
    if browser_path and _render_with_browser(text, output_path, width, height, browser_path, topic, title, theme):
        return output_path

    combined = f"{title}\n\n{text}".strip() if title else text
    _render_with_pillow(combined, output_path, width, height)
    return output_path
