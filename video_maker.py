import gc
import os
import re
import shutil
import subprocess
from PIL import Image, ImageDraw

from slide_generator import PALETTE


def _find_ffmpeg() -> str:
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        return ffmpeg_path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise RuntimeError(f"FFmpeg পাওয়া যায়নি: {e}")


def _get_audio_durations_batch(ffmpeg_exe: str, audio_paths: list[str]) -> list[float]:
    """একটি মাত্র ffmpeg প্রসেস দিয়ে সবগুলো অডিও ক্লিপের দৈর্ঘ্য বের করে।"""
    valid_indices = [i for i, p in enumerate(audio_paths) if p and os.path.exists(p)]
    durations = [0.0] * len(audio_paths)
    if not valid_indices:
        return durations

    cmd = [ffmpeg_exe]
    for idx in valid_indices:
        cmd.extend(["-i", audio_paths[idx]])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    matches = re.findall(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    for pos, idx in enumerate(valid_indices):
        if pos < len(matches):
            h, m, s = int(matches[pos][0]), int(matches[pos][1]), float(matches[pos][2])
            durations[idx] = max(0.2, h * 3600 + m * 60 + s)
        else:
            durations[idx] = 1.5
    return durations


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _draw_animated_box(
    canvas: Image.Image,
    rect: tuple[int, int, int, int],
    progress: float,
    color: tuple[int, int, int, int],
    width: int = 6,
) -> Image.Image:
    """
    রেফারেন্স Shorts (step_21_shot_6.png)-এর মতো ৪-ধার স্ট্রোক এনিমেশনে উত্তর বক্স আঁকে:
    বাম ধার নিচে -> নিচের ধার ডানে -> উপরের ধার ডানে ও ডান ধার উপরে।
    """
    out = canvas.copy()
    draw = ImageDraw.Draw(out)
    x1, y1, x2, y2 = rect
    half = width // 2

    if progress >= 0.999:
        draw.rectangle([x1, y1, x2, y2], outline=color, width=width)
        return out

    # 1. Left edge (top -> bottom)
    p1 = min(1.0, progress / 0.35)
    if p1 > 0:
        ly2 = y1 + int((y2 - y1) * p1)
        draw.line([(x1 + half, y1), (x1 + half, ly2)], fill=color, width=width)

    # 2. Bottom edge (left -> right)
    p2 = max(0.0, min(1.0, (progress - 0.25) / 0.35))
    if p2 > 0:
        bx2 = x1 + int((x2 - x1) * p2)
        draw.line([(x1, y2 - half), (bx2, y2 - half)], fill=color, width=width)

    # 3. Top edge (left -> right) & Right edge (bottom -> top)
    p3 = max(0.0, min(1.0, (progress - 0.55) / 0.45))
    if p3 > 0:
        tx2 = x1 + int((x2 - x1) * p3)
        ry1 = y2 - int((y2 - y1) * p3)
        draw.line([(x1, y1 + half), (tx2, y1 + half)], fill=color, width=width)
        draw.line([(x2 - half, y2), (x2 - half, ry1)], fill=color, width=width)

    return out


def _build_mcq_audio_track(
    ffmpeg_exe: str,
    audio_clips: list[str],
    think_pause: float,
    end_hold: float,
    out_audio_path: str,
) -> list[float]:
    """
    প্রশ্ন + ৪টি অপশন + চিন্তা করার বিরতি + উত্তর ভয়েস + শেষ হোল্ড একসাথে মিশিয়ে
    সিঙ্কড অডিও ট্র্যাক বানায় এবং প্রতিটি ক্লিপের দৈর্ঘ্য ফেরত দেয়।
    clips: [q_audio, opt0, opt1, opt2, opt3, ans_audio]
    """
    clip_durations = _get_audio_durations_batch(ffmpeg_exe, audio_clips)

    cmd = [ffmpeg_exe, "-y"]
    filter_parts = []
    concat_inputs = []
    in_idx = 0

    def _add_audio_input(path: str) -> str:
        nonlocal in_idx
        cmd.extend(["-i", path])
        lbl = f"a{in_idx}"
        filter_parts.append(f"[{in_idx}:a]aresample=24000,aformat=sample_fmts=fltp:channel_layouts=mono[{lbl}]")
        in_idx += 1
        return f"[{lbl}]"

    def _add_silence(dur: float, tag: str) -> str:
        filter_parts.append(f"aevalsrc=0:s=24000:c=mono:d={dur:.3f}[{tag}]")
        return f"[{tag}]"

    # Question + Options (indices 0..4)
    for idx in range(5):
        if clip_durations[idx] > 0 and audio_clips[idx]:
            concat_inputs.append(_add_audio_input(audio_clips[idx]))

    # Thinking pause before answer reveal
    if think_pause > 0.05:
        concat_inputs.append(_add_silence(think_pause, "sil_think"))

    # Answer voice (index 5)
    if clip_durations[5] > 0 and audio_clips[5]:
        concat_inputs.append(_add_audio_input(audio_clips[5]))

    # End hold pause
    if end_hold > 0.05:
        concat_inputs.append(_add_silence(end_hold, "sil_end"))

    n = len(concat_inputs)
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={n}:v=0:a=1[aout]")
    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-c:a", "aac",
        "-ar", "24000",
        "-ac", "1",
        "-b:a", "96k",
        out_audio_path,
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg audio concat error: {res.stderr[-400:]}")

    return clip_durations


def _encode_animated_mcq_segment(
    ffmpeg_exe: str,
    item: dict,
    seg_prefix: str,
    seg_output_path: str,
    think_pause: float = 1.1,
    end_hold: float = 0.5,
) -> None:
    assets = item["assets"]
    options = item["options"]
    correct_idx = item["correct_index"]
    clips = [
        item["q_audio"],
        item["opt_audios"][0],
        item["opt_audios"][1],
        item["opt_audios"][2],
        item["opt_audios"][3],
        item["ans_audio"],
    ]

    seg_audio = f"{seg_prefix}_audio.m4a"
    frames_txt = f"{seg_prefix}_frames.txt"
    frame_files: list[str] = []

    try:
        durations = _build_mcq_audio_track(ffmpeg_exe, clips, think_pause, end_hold, seg_audio)
        d_q = max(0.8, durations[0])
        d_opts = durations[1:5]
        d_ans = max(0.8, durations[5])

        width = assets["width"]
        height = assets["height"]
        band_y = assets["band_y"]
        band_h = assets["band_h"]
        num_q_steps = assets["num_q_steps"]
        opts_y_start = assets["opts_y_start"]
        opt_h = assets["opt_h"]

        base_img = Image.open(assets["base_path"]).convert("RGBA")
        q_sheet = Image.open(assets["q_sheet_path"]).convert("RGBA")
        opts_sheet = Image.open(assets["opts_sheet_path"]).convert("RGBA")

        timeline: list[tuple[str, float]] = []
        f_counter = 0

        def _save_frame(img: Image.Image, dur: float) -> None:
            nonlocal f_counter
            f_path = f"{seg_prefix}_f{f_counter:03d}.jpg"
            f_counter += 1
            img.convert("RGB").save(f_path, format="JPEG", quality=92, subsampling=0)
            frame_files.append(f_path)
            timeline.append((f_path, dur))

        # 1. Question Typewriter Phase
        type_dur = min(1.5, max(0.6, d_q * 0.78))
        if num_q_steps > 1:
            step_dt = type_dur / (num_q_steps - 1)
            for s in range(num_q_steps - 1):
                canvas = base_img.copy()
                q_slice = q_sheet.crop((0, s * band_h, width, (s + 1) * band_h))
                canvas.alpha_composite(q_slice, (0, band_y))
                _save_frame(canvas, step_dt)
            hold_q = max(0.08, d_q - step_dt * (num_q_steps - 1))
        else:
            hold_q = d_q

        # Full question canvas
        running_canvas = base_img.copy()
        full_q_slice = q_sheet.crop((0, (num_q_steps - 1) * band_h, width, num_q_steps * band_h))
        running_canvas.alpha_composite(full_q_slice, (0, band_y))
        _save_frame(running_canvas, hold_q)

        # 2. Sequential Options Top-to-Bottom Wipe-In
        opt_crops: list[Image.Image] = []
        for idx in range(4):
            opt_crop = opts_sheet.crop((0, idx * opt_h, width, (idx + 1) * opt_h))
            opt_crops.append(opt_crop)

        active_opt_indices = [i for i in range(4) if (options[i] if i < len(options) else "") and d_opts[i] > 0]
        last_active_idx = active_opt_indices[-1] if active_opt_indices else None

        for idx in active_opt_indices:
            d_opt = d_opts[idx]
            y_pos = opts_y_start + idx * opt_h
            opt_crop = opt_crops[idx]

            wipe_steps = 5
            wipe_dur = min(0.24, d_opt * 0.45)
            wipe_dt = wipe_dur / wipe_steps

            for s in range(1, wipe_steps):
                crop_h = max(2, round(opt_h * s / wipe_steps))
                partial = opt_crop.crop((0, 0, width, crop_h))
                frame = running_canvas.copy()
                frame.alpha_composite(partial, (0, y_pos))
                _save_frame(frame, wipe_dt)

            running_canvas.alpha_composite(opt_crop, (0, y_pos))
            hold_opt = max(0.06, d_opt - wipe_dt * (wipe_steps - 1))
            if idx == last_active_idx:
                hold_opt += think_pause
            _save_frame(running_canvas, hold_opt)

        # 3. Answer Reveal Stroke-Drawing Rectangular Outline
        win_crop = opt_crops[correct_idx]
        bbox = win_crop.getbbox()
        win_y = opts_y_start + correct_idx * opt_h
        if bbox:
            bx1 = max(60, bbox[0] - 24)
            by1 = win_y + max(4, bbox[1] - 14)
            bx2 = min(width - 60, bbox[2] + 24)
            by2 = win_y + min(opt_h - 4, bbox[3] + 14)
        else:
            bx1, by1, bx2, by2 = (90, win_y + 12, width - 90, win_y + opt_h - 12)

        box_color = _hex_to_rgba(PALETTE["gold"], 255)
        box_steps = 6
        box_dur = min(0.36, d_ans * 0.5)
        box_dt = box_dur / box_steps

        for s in range(1, box_steps):
            prog = s / box_steps
            boxed = _draw_animated_box(running_canvas, (bx1, by1, bx2, by2), prog, box_color, width=6)
            _save_frame(boxed, box_dt)

        final_boxed = _draw_animated_box(running_canvas, (bx1, by1, bx2, by2), 1.0, box_color, width=6)
        hold_ans = max(0.15, d_ans + end_hold - box_dt * (box_steps - 1))
        _save_frame(final_boxed, hold_ans)

        # Free Pillow image buffers before launching FFmpeg (prevents 512MB container OOM)
        del base_img, q_sheet, opts_sheet, running_canvas, opt_crops, final_boxed
        gc.collect()

        with open(frames_txt, "w", encoding="utf-8") as f:
            for f_path, dur in timeline:
                abs_p = os.path.abspath(f_path).replace("\\", "/")
                f.write(f"file '{abs_p}'\n")
                f.write(f"duration {dur:.4f}\n")
            last_abs = os.path.abspath(timeline[-1][0]).replace("\\", "/")
            f.write(f"file '{last_abs}'\n")

        ff_threads = os.getenv("FFMPEG_THREADS", "1")
        cmd = [
            ffmpeg_exe,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", frames_txt,
            "-i", seg_audio,
            "-vf", "fps=20,format=yuv420p",
            "-c:v", "libx264",
            "-threads", ff_threads,
            "-preset", "ultrafast",
            "-crf", "24",
            "-c:a", "copy",
            "-shortest",
            "-movflags", "+faststart",
            seg_output_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg MCQ encode error: {res.stderr[-400:]}")
    finally:
        for p in frame_files + [seg_audio, frames_txt]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def make_animated_mcq_video(
    mcq_items: list[dict],
    output_path: str,
    think_pause: float | None = None,
    end_hold: float | None = None,
) -> str:
    """
    একাধিক অ্যানিমেটেড MCQ সেগমেন্ট তৈরি করে একটি পূর্ণাঙ্গ 9:16 YouTube Shorts / Reels MP4 বানায়।
    """
    if not mcq_items:
        raise ValueError("MCQ ভিডিও তৈরির জন্য কোনো প্রশ্ন পাওয়া যায়নি।")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    ffmpeg_exe = _find_ffmpeg()

    pause_sec = float(os.getenv("MCQ_THINK_PAUSE", "1.1")) if think_pause is None else think_pause
    hold_sec = float(os.getenv("MCQ_END_HOLD", "0.5")) if end_hold is None else end_hold

    if len(mcq_items) == 1:
        _encode_animated_mcq_segment(
            ffmpeg_exe,
            mcq_items[0],
            f"{output_path}.q0",
            output_path,
            think_pause=pause_sec,
            end_hold=hold_sec,
        )
        return output_path

    seg_files: list[str] = [f"{output_path}.qseg_{idx}.mp4" for idx in range(len(mcq_items))]
    list_file = f"{output_path}.mcq_concat.txt"
    try:
        for idx, item in enumerate(mcq_items):
            _encode_animated_mcq_segment(
                ffmpeg_exe,
                item,
                f"{output_path}.q{idx}",
                seg_files[idx],
                pause_sec,
                hold_sec,
            )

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
        res = subprocess.run(concat_cmd, capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg MCQ concat error: {res.stderr[-400:]}")
    finally:
        for path in seg_files + [list_file]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    return output_path


def _encode_segment(ffmpeg_exe: str, slide_path: str, audio_path: str, seg_path: str) -> None:
    ff_threads = os.getenv("FFMPEG_THREADS", "1")
    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop", "1",
        "-framerate", "1",
        "-i", slide_path,
        "-i", audio_path,
        "-c:v", "libx264",
        "-threads", ff_threads,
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
