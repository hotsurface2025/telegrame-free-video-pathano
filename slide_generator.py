from PIL import Image, ImageDraw, ImageFont
import os


def generate_bangla_slide(text: str, output_path: str, width: int = 1080, height: int = 1920) -> str:
    """
    বাংগলা টেক্সটসহ মোবাইল-ফ্রেন্ডলি (9:16) স্লাইড ইমেজ তৈরি করে।
    নোট: বাংগলা ফন্ট রেন্ডার করার জন্য সিস্টেমে বांग্লা ফন্ট (.ttf) থাকা প্রয়োজন।
    """
    # সাদা ব্যাকগ্রাউন্ড
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # ফন্ট পথ (উইন্ডোজের জন্য উদাহরণ; লিনাক্স/macOS এ পরিবর্তন করুন)
    font_candidates = [
        "C:/Windows/Fonts/NotoNaskh-Arabic.ttf",  # বাংগলা সাপোর্টিং ফন্ট
        "C:/Windows/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskh-Arabic.ttf",
    ]
    font_path = None
    for path in font_candidates:
        if os.path.exists(path):
            font_path = path
            break

    if not font_path:
        # ডিফল্ট ফন্ট (বাংগলা সঠিকভাবে রেন্ডার নাও হতে পারে)
        font = ImageFont.load_default()
    else:
        font = ImageFont.truetype(font_path, size=60)

    # টেক্সট র‍্যাপ করা (সরল ভার্সন)
    words = text.split()
    lines = []
    current = ""
    for word in words:
        test = current + (" " if current else "") + word
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] < width - 100:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)

    # টেক্সট ವರ್ತICAL aligned.CENTER
    line_height = 80
    total_height = len(lines) * line_height
    y = (height - total_height) // 2

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        w = bbox[2] - bbox[0]
        x = (width - w) // 2
        draw.text((x, y), line, font=font, fill=(20, 20, 20))
        y += line_height

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    img.save(output_path)
    return output_path