import os
import shutil
import subprocess


def _find_ffmpeg() -> str:
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        return ffmpeg_path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise RuntimeError(f"FFmpeg পাওয়া যায়নি: {e}")


def make_video(slide_image_path: str, audio_path: str, output_path: str) -> str:
    """
    সরাসরি FFmpeg দিয়ে (MoviePy ছাড়াই) খুব দ্রুত ও কম মেমোরিতে
    স্লাইড ইমেজ এবং বাংলা ভয়েসওভার অডিও মিলিয়ে MP4 ভিডিও তৈরি করে।
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    ffmpeg_exe = _find_ffmpeg()

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop", "1",
        "-framerate", "1",
        "-i", slide_image_path,
        "-i", audio_path,
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-preset", "ultrafast",
        "-crf", "28",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {result.stderr[-500:]}")

    return output_path
