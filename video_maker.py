import os
from moviepy.editor import ImageClip, AudioFileClip


def make_video(slide_image_path: str, audio_path: str, output_path: str) -> str:
    """
    স্লাইড ইমেজ এবং বাংলা ভয়েসওভার অডিও মিলিয়ে মোবাইল-ফ্রেন্ডলি MP4 ভিডিও তৈরি করে।
    """
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    temp_audio = f"{output_path}.temp-audio.m4a"

    audio = AudioFileClip(audio_path)
    clip = None
    try:
        clip = ImageClip(slide_image_path, duration=audio.duration).set_audio(audio)
        clip.write_videofile(
            output_path,
            fps=10,
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            temp_audiofile=temp_audio,
            remove_temp=True,
            logger=None,
        )
    finally:
        if clip is not None:
            clip.close()
        audio.close()

    return output_path
