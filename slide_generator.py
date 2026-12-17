from concurrent.futures import ThreadPoolExecutor
import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont

WINDOWS_EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

# Exam Warriors palette sampled from user banner
PALETTE = {
    "orange": "#FC8C45",
    "apricot": "#FCAC59",
    "coral": "#C86577",
    "plum": "#68256E",
    "royal_purple": "#4A248C",
    "deep_violet": "#35156A",
    "ink_dark": "#1D083B",
    "band_cream": "#FFF2E2",
    "gold": "#FFD23F",
    "white": "#FFFFFF",
    "soft_cream": "#FFE8D0",
}

FONT_STACK = "'Noto Sans Bengali', 'Nirmala UI', 'DejaVu Sans', 'Liberation Sans', 'Arial', sans-serif"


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


def _svg_tspans(lines: list[str], x: int, line_height: int, anchor: str = "middle") -> str:
    parts = []
    for i, line in enumerate(lines):
        dy = "0" if i == 0 else str(line_height)
        parts.append(f'<tspan x="{x}" dy="{dy}" text-anchor="{anchor}">{html.escape(line)}</tspan>')
    return "".join(parts)


def _split_typewriter_clusters(text: str) -> list[str]:
    """Split English or Bengali text into grapheme/akshara clusters so vowel signs never break."""
    pattern = re.compile(
        r"[\u0980-\u09FF](?:\u09CD[\u0980-\u09FF])*[\u09BC\u09BE-\u09CC\u09D7\u09E2\u09E3\u0981-\u0983]*"
        r"|.",
        re.DOTALL,
    )
    return pattern.findall(text or "")


def _build_typewriter_prefixes(text: str, max_steps: int = 12) -> list[str]:
    clusters = _split_typewriter_clusters(text.strip())
    if not clusters:
        return [""]
    total = len(clusters)
    if total <= max_steps:
        indices = list(range(1, total + 1))
    else:
        indices = []
        for i in range(1, max_steps + 1):
            idx = max(1, round(i * total / max_steps))
            if not indices or idx > indices[-1]:
                indices.append(idx)
        if indices[-1] != total:
            indices.append(total)

    prefixes: list[str] = []
    for idx in indices:
        chunk = "".join(clusters[:idx]).rstrip()
        if chunk and (not prefixes or chunk != prefixes[-1]):
            prefixes.append(chunk)
    if not prefixes or prefixes[-1] != text.strip():
        prefixes.append(text.strip())
    return prefixes


def _render_svg_via_rsvg(svg_content: str, output_path: str, width: int, height: int, rsvg_path: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".svg", encoding="utf-8", delete=False) as tmp:
        tmp.write(svg_content)
        svg_path = tmp.name
    try:
        abs_out = os.path.abspath(output_path)
        cmd = [rsvg_path, "-w", str(width), "-h", str(height), svg_path, "-o", abs_out]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        return result.returncode == 0 and os.path.exists(abs_out) and os.path.getsize(abs_out) > 0
    finally:
        if os.path.exists(svg_path):
            os.remove(svg_path)


def _render_svg_via_edge(
    svg_content: str,
    output_path: str,
    width: int,
    height: int,
    browser_path: str,
    transparent: bool = False,
) -> bool:
    bg_css = "transparent" if transparent else PALETTE["deep_violet"]
    html_doc = (
        '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        f"<style>*{{margin:0;padding:0;box-sizing:border-box;}}"
        f"html,body{{width:{width}px;height:{height}px;overflow:hidden;background:{bg_css};}}"
        f"svg{{display:block;width:{width}px;height:{height}px;}}</style>"
        f"</head><body>{svg_content}</body></html>"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tmp:
        tmp.write(html_doc)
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
        ]
        if transparent:
            cmd.append("--default-background-color=00000000")
        cmd.append(file_url)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return result.returncode == 0 and os.path.exists(abs_out) and os.path.getsize(abs_out) > 0
    finally:
        if os.path.exists(html_path):
            os.remove(html_path)


def _render_svg(svg_content: str, output_path: str, width: int, height: int, transparent: bool = False) -> bool:
    rsvg_path = _find_rsvg()
    if rsvg_path and _render_svg_via_rsvg(svg_content, output_path, width, height, rsvg_path):
        return True
    browser_path = _find_browser()
    if browser_path and _render_svg_via_edge(svg_content, output_path, width, height, browser_path, transparent):
        return True
    return False


def _exam_warriors_bg_svg(width: int, height: int, topic: str, band_y: int | None = None, band_h: int | None = None) -> str:
    brand_title = html.escape(os.getenv("BRAND_TITLE", "Exam Warriors"))
    footer_tag = html.escape(os.getenv("BRAND_FOOTER_LINK", "t.me/examwarriors_online").replace("https://", ""))
    topic_esc = html.escape((topic or "Daily Quiz").upper())

    band_svg = ""
    if band_y is not None and band_h is not None:
        band_svg = (
            f'<rect x="0" y="{band_y}" width="{width}" height="{band_h}" fill="{PALETTE["band_cream"]}"/>'
            f'<rect x="0" y="{band_y}" width="{width}" height="5" fill="{PALETTE["orange"]}"/>'
            f'<rect x="0" y="{band_y + band_h - 5}" width="{width}" height="5" fill="{PALETTE["orange"]}"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="ewBg" x1="0%" y1="0%" x2="85%" y2="100%">
      <stop offset="0%" stop-color="{PALETTE['orange']}"/>
      <stop offset="22%" stop-color="{PALETTE['coral']}"/>
      <stop offset="48%" stop-color="{PALETTE['plum']}"/>
      <stop offset="78%" stop-color="{PALETTE['royal_purple']}"/>
      <stop offset="100%" stop-color="{PALETTE['deep_violet']}"/>
    </linearGradient>
    <radialGradient id="warmGlow" cx="18%" cy="14%" r="48%">
      <stop offset="0%" stop-color="{PALETTE['apricot']}" stop-opacity="0.48"/>
      <stop offset="100%" stop-color="{PALETTE['apricot']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="purpleGlow" cx="85%" cy="62%" r="52%">
      <stop offset="0%" stop-color="#7C5CE6" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#7C5CE6" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="{width}" height="{height}" fill="url(#ewBg)"/>
  <rect width="{width}" height="{height}" fill="url(#warmGlow)"/>
  <rect width="{width}" height="{height}" fill="url(#purpleGlow)"/>

  <!-- Subtle Exam Warriors decorative doodles -->
  <g fill="{PALETTE['white']}" fill-opacity="0.12" font-family="{FONT_STACK}" font-weight="bold">
    <text x="88" y="130" font-size="42">+</text>
    <text x="955" y="155" font-size="46">%</text>
    <text x="945" y="845" font-size="44">✦</text>
    <text x="72" y="1380" font-size="40">✦</text>
    <text x="948" y="1425" font-size="42">+</text>
    <circle cx="150" cy="245" r="5"/>
    <circle cx="910" cy="240" r="6"/>
    <circle cx="975" cy="1160" r="4"/>
  </g>

  <!-- Exam Warriors Top Header -->
  <text x="{width // 2}" y="152" text-anchor="middle" font-family="{FONT_STACK}" font-size="68" font-weight="900"
        fill="{PALETTE['ink_dark']}" stroke="{PALETTE['ink_dark']}" stroke-width="14" stroke-linejoin="round">{brand_title}</text>
  <text x="{width // 2}" y="152" text-anchor="middle" font-family="{FONT_STACK}" font-size="68" font-weight="900"
        fill="{PALETTE['white']}">{brand_title}</text>

  <rect x="260" y="182" width="560" height="46" rx="23" fill="{PALETTE['ink_dark']}" fill-opacity="0.52" stroke="{PALETTE['gold']}" stroke-opacity="0.7" stroke-width="2"/>
  <text x="{width // 2}" y="214" text-anchor="middle" font-family="{FONT_STACK}" font-size="25" font-weight="800" fill="{PALETTE['gold']}" letter-spacing="1.5">{topic_esc}</text>

  {band_svg}

  <!-- Safe-zone bottom branding (above Shorts/Reels UI overlay) -->
  <rect x="275" y="1450" width="530" height="50" rx="25" fill="{PALETTE['ink_dark']}" fill-opacity="0.50" stroke="{PALETTE['soft_cream']}" stroke-opacity="0.35" stroke-width="1.5"/>
  <text x="{width // 2}" y="1484" text-anchor="middle" font-family="{FONT_STACK}" font-size="27" font-weight="700" fill="{PALETTE['soft_cream']}">{footer_tag}</text>
</svg>"""


def _has_complex_script(text: str) -> bool:
    """Bengali/Indic scripts need HarfBuzz (rsvg-convert or Edge) for proper conjunct shaping."""
    return bool(re.search(r"[\u0900-\u0DFF]", text or ""))


def _load_english_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    path = next((p for p in candidates if os.path.exists(p)), None)
    return ImageFont.truetype(path, size=size) if path else _load_fallback_font(size)


def _has_english_ttf() -> bool:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    return any(os.path.exists(p) for p in candidates)


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _generate_ew_gradient_bg(width: int, height: int) -> Image.Image:
    """
    Pillow দিয়ে ১ মিলিসেকেন্ডে Exam Warriors ব্যানারের অরেঞ্জ->কোরাল->প্লাম->রয়্যাল পার্পল গ্রেডিয়েন্ট তৈরি করে
    (Render ফ্রি টায়ারে ভারী rsvg-convert গ্রেডিয়েন্ট এড়াতে)।
    """
    gw, gh = 48, 85
    small = Image.new("RGB", (gw, gh))
    px = small.load()
    stops = [
        (0.00, _hex_rgb(PALETTE["orange"])),
        (0.22, _hex_rgb(PALETTE["coral"])),
        (0.48, _hex_rgb(PALETTE["plum"])),
        (0.78, _hex_rgb(PALETTE["royal_purple"])),
        (1.00, _hex_rgb(PALETTE["deep_violet"])),
    ]
    apricot = _hex_rgb(PALETTE["apricot"])
    glow_p = (124, 92, 230)

    for y in range(gh):
        yn = y / (gh - 1)
        for x in range(gw):
            xn = x / (gw - 1)
            # Diagonal blend matching x1=0,y1=0 -> x2=85%,y2=100%
            t = min(1.0, 0.32 * xn + 0.78 * yn)
            col = stops[-1][1]
            for i in range(len(stops) - 1):
                s0, c0 = stops[i]
                s1, c1 = stops[i + 1]
                if s0 <= t <= s1:
                    col = _lerp_rgb(c0, c1, (t - s0) / (s1 - s0))
                    break
            # Top-left warm apricot glow
            d1 = ((xn - 0.18) ** 2 + (yn - 0.14) ** 2) ** 0.5
            if d1 < 0.48:
                col = _lerp_rgb(col, apricot, 0.42 * (1.0 - d1 / 0.48))
            # Mid-right purple glow
            d2 = ((xn - 0.85) ** 2 + (yn - 0.62) ** 2) ** 0.5
            if d2 < 0.52:
                col = _lerp_rgb(col, glow_p, 0.24 * (1.0 - d2 / 0.52))
            px[x, y] = col

    return small.resize((width, height), Image.Resampling.BILINEAR)


def _render_english_base_pillow(
    width: int,
    height: int,
    topic: str,
    band_y: int,
    band_h: int,
    base_path: str,
) -> None:
    bg = _generate_ew_gradient_bg(width, height).convert("RGBA")
    draw = ImageDraw.Draw(bg)

    brand_title = os.getenv("BRAND_TITLE", "Exam Warriors")
    footer_tag = os.getenv("BRAND_FOOTER_LINK", "t.me/examwarriors_online").replace("https://", "")
    topic_txt = (topic or "Daily Quiz").upper()

    ink_dark = _hex_rgb(PALETTE["ink_dark"])
    gold = _hex_rgb(PALETTE["gold"])
    orange = _hex_rgb(PALETTE["orange"])
    band_cream = _hex_rgb(PALETTE["band_cream"])
    soft_cream = _hex_rgb(PALETTE["soft_cream"])

    # Subtle decorative dots/plus marks
    doodle_col = (255, 255, 255, 34)
    doodle_font = _load_english_bold_font(42)
    draw.text((88, 115), "+", font=doodle_font, fill=doodle_col)
    draw.text((955, 130), "%", font=doodle_font, fill=doodle_col)
    draw.text((945, 820), "+", font=doodle_font, fill=doodle_col)
    draw.text((72, 1350), "+", font=doodle_font, fill=doodle_col)

    # Top title with dark purple outline
    title_font = _load_english_bold_font(66)
    draw.text(
        (width // 2, 132),
        brand_title,
        font=title_font,
        fill=(255, 255, 255, 255),
        stroke_width=8,
        stroke_fill=(*ink_dark, 255),
        anchor="mm",
    )

    # Topic pill
    draw.rounded_rectangle(
        [260, 182, 820, 228],
        radius=23,
        fill=(*ink_dark, 135),
        outline=(*gold, 185),
        width=2,
    )
    topic_font = _load_english_bold_font(25)
    draw.text((width // 2, 205), topic_txt, font=topic_font, fill=(*gold, 255), anchor="mm")

    # Question cream band + orange accent lines
    draw.rectangle([0, band_y, width, band_y + band_h], fill=(*band_cream, 255))
    draw.rectangle([0, band_y, width, band_y + 4], fill=(*orange, 255))
    draw.rectangle([0, band_y + band_h - 5, width, band_y + band_h - 1], fill=(*orange, 255))

    # Safe-zone bottom pill
    draw.rounded_rectangle(
        [275, 1450, 805, 1500],
        radius=25,
        fill=(*ink_dark, 130),
        outline=(*soft_cream, 95),
        width=2,
    )
    foot_font = _load_english_bold_font(26)
    draw.text((width // 2, 1475), footer_tag, font=foot_font, fill=(*soft_cream, 255), anchor="mm")

    bg.convert("RGB").save(base_path, compress_level=1)


def _render_english_q_sheet_pillow(
    prefixes: list[str],
    q_max_chars: int,
    q_font_size: int,
    q_line_h: int,
    band_h: int,
    width: int,
    q_sheet_path: str,
) -> None:
    font = _load_english_bold_font(q_font_size)
    sheet = Image.new("RGB", (width, band_h * len(prefixes)), (255, 242, 226))
    draw = ImageDraw.Draw(sheet)
    orange = (252, 140, 69)
    ink = (29, 8, 59)

    for i, pref in enumerate(prefixes):
        slice_y = i * band_h
        draw.rectangle([0, slice_y, width, slice_y + 4], fill=orange)
        draw.rectangle([0, slice_y + band_h - 5, width, slice_y + band_h - 1], fill=orange)
        lines = _wrap_text(pref, q_max_chars)[:4]
        block_h = len(lines) * q_line_h
        y0 = slice_y + (band_h - block_h) // 2 + q_line_h // 2
        for li, line in enumerate(lines):
            draw.text((width // 2, y0 + li * q_line_h), line, font=font, fill=ink, anchor="mm")
    sheet.save(q_sheet_path)


def _render_english_opts_sheet_pillow(
    options: list[str],
    opt_max_chars: int,
    opt_font_size: int,
    opt_line_h: int,
    opt_h: int,
    width: int,
    opts_sheet_path: str,
) -> None:
    font = _load_english_bold_font(opt_font_size)
    sheet = Image.new("RGBA", (width, opt_h * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    labels = ["A", "B", "C", "D"]
    shadow = (29, 8, 59, 140)
    white = (255, 255, 255, 255)

    for idx, opt in enumerate(options[:4]):
        clean_opt = (opt or "").strip()
        if not clean_opt:
            continue
        row_y = idx * opt_h
        lines = _wrap_text(f"{labels[idx]}. {clean_opt}", opt_max_chars)[:2]
        block_h = len(lines) * opt_line_h
        y0 = row_y + (opt_h - block_h) // 2 + opt_line_h // 2
        for li, line in enumerate(lines):
            yy = y0 + li * opt_line_h
            draw.text((118, yy + 3), line, font=font, fill=shadow, anchor="lm")
            draw.text((118, yy), line, font=font, fill=white, anchor="lm")
    sheet.save(opts_sheet_path)
def _load_fallback_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/Nirmala.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
        "C:/Windows/Fonts/Arial.ttf",
    ]
    path = next((p for p in candidates if os.path.exists(p)), None)
    return ImageFont.truetype(path, size=size) if path else ImageFont.load_default()


def _fallback_mcq_assets(
    question: str,
    options: list[str],
    topic: str,
    prefixes: list[str],
    band_y: int,
    band_h: int,
    opt_h: int,
    width: int,
    height: int,
    base_path: str,
    q_sheet_path: str,
    opts_sheet_path: str,
) -> None:
    base = Image.new("RGBA", (width, height), (74, 36, 140, 255))
    draw = ImageDraw.Draw(base)
    draw.rectangle([0, band_y, width, band_y + band_h], fill=(255, 242, 226, 255))
    title_font = _load_fallback_font(54)
    draw.text((width // 2, 120), "Exam Warriors", font=title_font, fill=(255, 255, 255, 255), anchor="mm")
    base.convert("RGB").save(base_path)

    q_font = _load_fallback_font(44)
    q_sheet = Image.new("RGB", (width, band_h * len(prefixes)), (255, 242, 226))
    q_draw = ImageDraw.Draw(q_sheet)
    for idx, pref in enumerate(prefixes):
        lines = _wrap_text(pref, 34)[:4]
        y0 = idx * band_h + (band_h - len(lines) * 56) // 2 + 24
        for li, line in enumerate(lines):
            q_draw.text((width // 2, y0 + li * 56), line, font=q_font, fill=(29, 8, 59), anchor="mm")
    q_sheet.save(q_sheet_path)

    opt_font = _load_fallback_font(44)
    opts_sheet = Image.new("RGBA", (width, opt_h * 4), (0, 0, 0, 0))
    o_draw = ImageDraw.Draw(opts_sheet)
    labels = ["A", "B", "C", "D"]
    for idx, opt in enumerate(options[:4]):
        if not opt:
            continue
        lines = _wrap_text(f"{labels[idx]}. {opt}", 30)[:2]
        y0 = idx * opt_h + 24
        for li, line in enumerate(lines):
            o_draw.text((115, y0 + li * 52), line, font=opt_font, fill=(255, 255, 255, 255))
    opts_sheet.save(opts_sheet_path)


def render_mcq_assets(
    question: str,
    options: list[str],
    output_prefix: str,
    topic: str = "Daily Quiz",
    width: int = 1080,
    height: int = 1920,
) -> dict:
    """
    YouTube Shorts (c3ZPjsVLY7s) স্টাইলের MCQ অ্যানিমেশনের জন্য ৩টি লেয়ার ইমেজ তৈরি করে:
    1. base_path: Exam Warriors ব্যাকগ্রাউন্ড + খালি প্রশ্ন ব্যান্ড + ব্র্যান্ডিং
    2. q_sheet_path: প্রশ্ন টাইপরাইটার অ্যানিমেশনের প্রোগ্রেসিভ স্লাইস শিট
    3. opts_sheet_path: ৪টি অপশনের (A., B., C., D.) ট্রান্সপারেন্ট RGBA শিট
    """
    os.makedirs(os.path.dirname(output_prefix) or ".", exist_ok=True)
    base_path = f"{output_prefix}_base.png"
    q_sheet_path = f"{output_prefix}_qsheet.png"
    opts_sheet_path = f"{output_prefix}_optsheet.png"

    q_clean = (question or "").strip()
    q_len = len(q_clean)
    if q_len <= 48:
        q_font_size, q_max_chars, q_line_h = 54, 28, 68
    elif q_len <= 88:
        q_font_size, q_max_chars, q_line_h = 48, 32, 62
    else:
        q_font_size, q_max_chars, q_line_h = 42, 36, 54

    full_q_lines = _wrap_text(q_clean, q_max_chars)[:4]
    num_q_lines = max(1, len(full_q_lines))
    band_y = 310
    band_h = max(210, num_q_lines * q_line_h + 76)

    prefixes = _build_typewriter_prefixes(q_clean, max_steps=8)
    q_slices_svg = []
    for i, pref in enumerate(prefixes):
        slice_y = i * band_h
        lines = _wrap_text(pref, q_max_chars)[:4]
        text_block_h = len(lines) * q_line_h
        first_baseline = slice_y + (band_h - text_block_h) // 2 + int(q_font_size * 0.82)
        tspans = _svg_tspans(lines, width // 2, q_line_h, anchor="middle")
        q_slices_svg.append(
            f'<rect x="0" y="{slice_y}" width="{width}" height="{band_h}" fill="{PALETTE["band_cream"]}"/>'
            f'<rect x="0" y="{slice_y}" width="{width}" height="5" fill="{PALETTE["orange"]}"/>'
            f'<rect x="0" y="{slice_y + band_h - 5}" width="{width}" height="5" fill="{PALETTE["orange"]}"/>'
            f'<text x="{width // 2}" y="{first_baseline}" font-family="{FONT_STACK}" '
            f'font-size="{q_font_size}" font-weight="800" fill="{PALETTE["ink_dark"]}">{tspans}</text>'
        )

    q_sheet_h = band_h * len(prefixes)
    q_sheet_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{q_sheet_h}" viewBox="0 0 {width} {q_sheet_h}">'
        + "".join(q_slices_svg)
        + "</svg>"
    )

    # Options layout (directly on gradient, left-aligned column like reference Short)
    labels = ["A", "B", "C", "D"]
    max_opt_len = max((len(o or "") for o in options[:4]), default=10)
    if max_opt_len <= 24:
        opt_font_size, opt_max_chars, opt_line_h, opt_h = 50, 26, 62, 134
    elif max_opt_len <= 42:
        opt_font_size, opt_max_chars, opt_line_h, opt_h = 44, 30, 54, 146
    else:
        opt_font_size, opt_max_chars, opt_line_h, opt_h = 38, 34, 48, 152

    opts_y_start = band_y + band_h + 70
    # Ensure options never reach bottom Shorts overlay (y <= 1410)
    available_h = 1410 - opts_y_start
    if opt_h * 4 > available_h:
        opt_h = max(110, available_h // 4)

    opt_rows_svg = []
    for idx, opt in enumerate(options[:4]):
        clean_opt = (opt or "").strip()
        if not clean_opt:
            continue
        row_y = idx * opt_h
        opt_lines = _wrap_text(f"{labels[idx]}. {clean_opt}", opt_max_chars)[:2]
        block_h = len(opt_lines) * opt_line_h
        first_baseline = row_y + (opt_h - block_h) // 2 + int(opt_font_size * 0.80)
        tspans = _svg_tspans(opt_lines, 118, opt_line_h, anchor="start")
        # Subtle dark purple outline behind white text for crisp contrast + white foreground
        opt_rows_svg.append(
            f'<text x="118" y="{first_baseline + 3}" font-family="{FONT_STACK}" '
            f'font-size="{opt_font_size}" font-weight="800" fill="{PALETTE["ink_dark"]}" fill-opacity="0.55">{tspans}</text>'
            f'<text x="118" y="{first_baseline}" font-family="{FONT_STACK}" '
            f'font-size="{opt_font_size}" font-weight="800" fill="{PALETTE["white"]}">{tspans}</text>'
        )

    opts_sheet_h = opt_h * 4
    opts_sheet_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{opts_sheet_h}" viewBox="0 0 {width} {opts_sheet_h}">'
        + "".join(opt_rows_svg)
        + "</svg>"
    )

    base_svg = _exam_warriors_bg_svg(width, height, topic, band_y=band_y, band_h=band_h)

    # Reuse cached base background PNG when topic & band geometry match (saves full-frame render on Q2+ & repeat requests)
    cache_dir = os.path.join(os.path.dirname(output_prefix) or ".", ".bg_cache")
    os.makedirs(cache_dir, exist_ok=True)
    cache_key = hashlib.md5(f"{width}x{height}|{topic}|{band_y}|{band_h}".encode("utf-8")).hexdigest()[:12]
    cached_base = os.path.join(cache_dir, f"base_{cache_key}.png")

    def _ensure_base() -> bool:
        if os.path.exists(cached_base) and os.path.getsize(cached_base) > 0:
            shutil.copyfile(cached_base, base_path)
            return True
        ok = _render_svg(base_svg, base_path, width, height, transparent=False)
        if ok:
            try:
                shutil.copyfile(base_path, cached_base)
            except OSError:
                pass
        return ok

    # Fast Pillow path for non-Indic (English) text: runs in ~60ms on BOTH Linux & Windows without rsvg-convert OOM/timeout!
    use_fast_pillow = _has_english_ttf() and (not _has_complex_script(q_clean + " ".join(options) + " " + (topic or "")))

    def _ensure_base() -> bool:
        if os.path.exists(cached_base) and os.path.getsize(cached_base) > 0:
            shutil.copyfile(cached_base, base_path)
            return True
        if use_fast_pillow:
            _render_english_base_pillow(width, height, topic, band_y, band_h, base_path)
            ok = os.path.exists(base_path) and os.path.getsize(base_path) > 0
        else:
            ok = _render_svg(base_svg, base_path, width, height, transparent=False)
        if ok:
            try:
                shutil.copyfile(base_path, cached_base)
            except OSError:
                pass
        return ok

    def _render_q_layer() -> bool:
        if use_fast_pillow:
            _render_english_q_sheet_pillow(prefixes, q_max_chars, q_font_size, q_line_h, band_h, width, q_sheet_path)
            return True
        return _render_svg(q_sheet_svg, q_sheet_path, width, q_sheet_h, False)

    def _render_opts_layer() -> bool:
        if use_fast_pillow:
            _render_english_opts_sheet_pillow(options, opt_max_chars, opt_font_size, opt_line_h, opt_h, width, opts_sheet_path)
            return True
        return _render_svg(opts_sheet_svg, opts_sheet_path, width, opts_sheet_h, True)

    if use_fast_pillow:
        ok_base = _ensure_base()
        ok_q = _render_q_layer()
        ok_opts = _render_opts_layer()
    else:
        # Run rsvg-convert sequentially on low-RAM Linux containers to avoid CPU starvation & OOM
        ok_base = _ensure_base()
        ok_q = _render_q_layer()
        ok_opts = _render_opts_layer()

    if not (ok_base and ok_q and ok_opts):
        _fallback_mcq_assets(
            q_clean, options, topic, prefixes, band_y, band_h, opt_h,
            width, height, base_path, q_sheet_path, opts_sheet_path,
        )

    return {
        "base_path": base_path,
        "q_sheet_path": q_sheet_path,
        "opts_sheet_path": opts_sheet_path,
        "width": width,
        "height": height,
        "band_y": band_y,
        "band_h": band_h,
        "num_q_steps": len(prefixes),
        "opts_y_start": opts_y_start,
        "opt_h": opt_h,
    }


def generate_mcq_slide(
    question: str,
    options: list[str],
    output_path: str,
    highlight_index: int | None = None,
    width: int = 1080,
    height: int = 1920,
    topic: str = "Daily Quiz",
) -> str:
    """স্ট্যাটিক MCQ স্লাইড (ব্যাকওয়ার্ড কম্প্যাটিবিলিটির জন্য; প্রিভিউ বা থাম্বনেইল তৈরিতেও ব্যবহারযোগ্য)।"""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    tmp_prefix = output_path + ".tmp"
    assets = render_mcq_assets(question, options, tmp_prefix, topic=topic, width=width, height=height)
    try:
        frame = Image.open(assets["base_path"]).convert("RGBA")
        q_sheet = Image.open(assets["q_sheet_path"]).convert("RGBA")
        opts_sheet = Image.open(assets["opts_sheet_path"]).convert("RGBA")

        last_idx = assets["num_q_steps"] - 1
        q_crop = q_sheet.crop((0, last_idx * assets["band_h"], width, (last_idx + 1) * assets["band_h"]))
        frame.alpha_composite(q_crop, (0, assets["band_y"]))

        opt_h = assets["opt_h"]
        for i in range(4):
            if not (options[i] if i < len(options) else ""):
                continue
            opt_crop = opts_sheet.crop((0, i * opt_h, width, (i + 1) * opt_h))
            y_pos = assets["opts_y_start"] + i * opt_h
            frame.alpha_composite(opt_crop, (0, y_pos))
            if highlight_index is not None and i == highlight_index:
                bbox = opt_crop.getbbox()
                if bbox:
                    bx1 = max(60, bbox[0] - 24)
                    by1 = y_pos + max(4, bbox[1] - 14)
                    bx2 = min(width - 60, bbox[2] + 24)
                    by2 = y_pos + min(opt_h - 4, bbox[3] + 14)
                    draw = ImageDraw.Draw(frame)
                    draw.rectangle([bx1, by1, bx2, by2], outline=(255, 210, 63, 255), width=6)

        frame.convert("RGB").save(output_path)
    finally:
        for p in (assets["base_path"], assets["q_sheet_path"], assets["opts_sheet_path"]):
            if os.path.exists(p):
                os.remove(p)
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
    """তথ্যভিত্তিক ভিডিওর জন্য Exam Warriors থিমে প্রতি স্ক্রিনে একটি করে পয়েন্ট রেন্ডার করে।"""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    counter_text = f"{slide_num} / {total_slides}" if total_slides > 1 else ""
    h_lines = _wrap_text(heading, 24)[:2]
    p_lines = _wrap_text(point, 26)[:7]

    h_tspans = _svg_tspans(h_lines, width // 2, 62, anchor="middle")
    p_tspans = _svg_tspans(p_lines, 132, 62, anchor="start")

    base_svg = _exam_warriors_bg_svg(width, height, topic or "Daily Fact")
    inner = f"""
    <rect x="64" y="310" width="952" height="1060" rx="34" fill="{PALETTE['ink_dark']}" fill-opacity="0.58" stroke="{PALETTE['gold']}" stroke-opacity="0.7" stroke-width="3"/>
    <text x="955" y="370" text-anchor="end" fill="{PALETTE['gold']}" font-family="{FONT_STACK}" font-size="30" font-weight="bold">{counter_text}</text>
    <text x="{width // 2}" y="445" font-family="{FONT_STACK}" font-size="50" font-weight="900" fill="{PALETTE['gold']}">{h_tspans}</text>
    <line x1="115" y1="575" x2="965" y2="575" stroke="{PALETTE['orange']}" stroke-opacity="0.6" stroke-width="3"/>
    <rect x="104" y="620" width="872" height="660" rx="26" fill="{PALETTE['band_cream']}"/>
    <text x="132" y="715" font-family="{FONT_STACK}" font-size="44" font-weight="800" fill="{PALETTE['ink_dark']}">{p_tspans}</text>
    """
    full_svg = base_svg.replace("</svg>", inner + "\n</svg>")
    if _render_svg(full_svg, output_path, width, height, transparent=False):
        return output_path

    img = Image.new("RGB", (width, height), (74, 36, 140))
    draw = ImageDraw.Draw(img)
    font = _load_fallback_font(44)
    y = 400
    for line in h_lines + [""] + p_lines:
        draw.text((80, y), line, font=font, fill=(255, 255, 255))
        y += 62
    img.save(output_path)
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
