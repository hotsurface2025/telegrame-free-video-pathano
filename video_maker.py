import os
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips


def make_video(slide_image_path: str, audio_path: str, output_path: str) -> str:
    """
    স্লাইড ইমেজ এবং বাংগলা ভয়েসওভার অডিও মিলিয়ে মোবাইল-ফ্রেন্ডলি ভিডিও তৈরি করে।
    """
    # অডিও দৈর্ঘ्यानুসারে ক্লিপ তৈরি
    audio = AudioFileClip(audio_path)
    duration = audio.duration

    # স্লাইড ইমেজ থেকে ভিডিও ক্লিপ
    clip = ImageClip(slide_image_path, duration=duration)
    clip = clip.set_audio(audio)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    clip.write_videofile(
        output_path,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile="temp-audio.m4a",
        remove_temp=True,
    )

    return output_path