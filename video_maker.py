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


def _encode_segment(ffmpeg_exe: str, slide_path: str, audio_path: str, seg_path: str) -> None:
    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop", "1",
        "-framerate", "1",
        "-i", slide_path,
        "-i", audio_path,
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-preset", "ultrafast",
        "-crf", "28",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-ar", "24000",
        "-ac", "1",
        "-b:a", "96k",
        "-shortest",
        seg_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg segment error: {result.stderr[-400:]}")


def make_multi_slide_video(segments: list[tuple[str, str]], output_path: str) -> str:
    """
    একাধিক (slide_image_path, audio_path) জুড়ে একটি পূর্ণাঙ্গ MP4 ভিডিও তৈরি করে।
    প্রতিটি স্লাইড তার অডিও দৈর্ঘ্য অনুযায়ী স্ক্রিনে থাকবে।
    """
    if not segments:
        raise ValueError("ভিডিও তৈরির জন্য কোনো স্লাইড পাওয়া যায়নি।")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    ffmpeg_exe = _find_ffmpeg()

    if len(segments) == 1:
        _encode_segment(ffmpeg_exe, segments[0][0], segments[0][1], output_path)
        return output_path

    seg_files = []
    list_file = f"{output_path}.concat.txt"
    try:
        for idx, (slide_path, audio_path) in enumerate(segments):
            seg_path = f"{output_path}.seg_{idx}.mp4"
            _encode_segment(ffmpeg_exe, slide_path, audio_path, seg_path)
            seg_files.append(seg_path)

        with open(list_file, "w", encoding="utf-8") as f:
            for seg in seg_files:
                abs_seg = os.path.abspath(seg).replace("\\", "/")
                f.write(f"file '{abs_seg}'\n")

        concat_cmd = [
            ffmpeg_exe,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", list_file,
            "-c", "copy",
            "-movflags", "+faststart",
            output_path,
        ]
        result = subprocess.run(concat_cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg concat error: {result.stderr[-400:]}")
    finally:
        for path in seg_files + [list_file]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    return output_path


def make_video(slide_image_path: str, audio_path: str, output_path: str) -> str:
    """সিঙ্গেল-স্লাইড ভিডিও তৈরির র‍্যাপার।"""
    return make_multi_slide_video([(slide_image_path, audio_path)], output_path)
