"""Agent 5: Studio Pro 1080x1920 Video Engine (Edge-TTS + Pillow HUD + FFmpeg + Optional AI Hooks)."""

import asyncio
import math
import os
import random
import re
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from agents.utils import get_ffmpeg_exe, retry_call

VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
TRANSITION_SEC = 0.35
USER_AGENT = (
    "SocialMediaAutomation/1.0 "
    "(https://github.com/Dheerajkumar3622/social-media-automation)"
)


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Locate a crisp bold TrueType font across Windows and Ubuntu runners."""
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def parse_image_urls(raw_urls: str | list[str]) -> list[str]:
    """Normalize comma-separated string or list into clean URL list."""
    if isinstance(raw_urls, list):
        return [u.strip() for u in raw_urls if u.strip()]
    return [u.strip() for u in raw_urls.split(",") if u.strip()]


def prepare_canvas_image(src_path: Path, out_path: Path) -> None:
    """Build a 1.25x dark-luxury 9:16 studio canvas with warm rim glow & framed product card."""
    canvas_w, canvas_h = int(VIDEO_WIDTH * 1.25), int(VIDEO_HEIGHT * 1.25)
    with Image.open(src_path) as img:
        rgb = img.convert("RGB")

        # Blurred darkened atmospheric background
        bg_scale = max(canvas_w / rgb.width, canvas_h / rgb.height)
        bg = rgb.resize(
            (int(rgb.width * bg_scale), int(rgb.height * bg_scale)),
            Image.Resampling.LANCZOS,
        )
        left = (bg.width - canvas_w) // 2
        top = (bg.height - canvas_h) // 2
        bg = bg.crop((left, top, left + canvas_w, top + canvas_h))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=56))
        bg = ImageEnhance.Brightness(bg).enhance(0.24)
        bg_rgba = bg.convert("RGBA")

        # Subtle golden studio rim-light behind the product card
        fg_max_w = int(canvas_w * 0.86)
        fg_max_h = int(canvas_h * 0.56)
        fg_scale = min(fg_max_w / rgb.width, fg_max_h / rgb.height)
        fg_w = int(rgb.width * fg_scale)
        fg_h = int(rgb.height * fg_scale)
        fg = ImageEnhance.Contrast(rgb.resize((fg_w, fg_h), Image.Resampling.LANCZOS)).enhance(1.06)

        pos_x = (canvas_w - fg_w) // 2
        pos_y = int((canvas_h - fg_h) * 0.44)

        glow = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        g_draw = ImageDraw.Draw(glow)
        pad = 24
        g_draw.rounded_rectangle(
            [(pos_x - pad, pos_y - pad), (pos_x + fg_w + pad, pos_y + fg_h + pad)],
            radius=64,
            fill=(255, 200, 60, 72),
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=38))
        bg_rgba = Image.alpha_composite(bg_rgba, glow)

        # Rounded product card + subtle golden rim border
        mask = Image.new("L", (fg_w, fg_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [(0, 0), (fg_w - 1, fg_h - 1)], radius=48, fill=255
        )
        fg_rgba = fg.convert("RGBA")
        bg_rgba.paste(fg_rgba, (pos_x, pos_y), mask)

        border_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        ImageDraw.Draw(border_layer).rounded_rectangle(
            [(pos_x, pos_y), (pos_x + fg_w - 1, pos_y + fg_h - 1)],
            radius=48,
            outline=(255, 215, 90, 175),
            width=4,
        )
        bg_rgba = Image.alpha_composite(bg_rgba, border_layer)
        bg_rgba.convert("RGB").save(out_path, "JPEG", quality=94)


def create_studio_hud_overlay(
    product: dict[str, Any], hook_badge: str, out_png: Path
) -> None:
    """Create a crisp 1080x1920 static RGBA HUD overlay (top title + price badge + CTA)."""
    hud = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(hud)

    # Top gradient scrim for crisp typography contrast
    for y in range(0, 320):
        alpha = int(200 * (1.0 - y / 320.0))
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=(8, 10, 16, alpha))

    # Bottom gradient scrim behind captions & CTA
    for y in range(1520, VIDEO_HEIGHT):
        alpha = int(210 * ((y - 1520) / 400.0))
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=(8, 10, 16, alpha))

    badge_font = _load_bold_font(30)
    title_font = _load_bold_font(44)
    price_font = _load_bold_font(42)
    cta_font = _load_bold_font(30)

    # Top golden hook badge pill
    badge_text = f"  {hook_badge.strip() or 'TRENDING TECH PICK'}  "
    bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    bw, bh = bbox[2] - bbox[0] + 36, bbox[3] - bbox[1] + 24
    bx = (VIDEO_WIDTH - bw) // 2
    by = 86
    draw.rounded_rectangle([(bx, by), (bx + bw, by + bh)], radius=28, fill=(255, 208, 0, 245))
    draw.text((bx + 18, by + 10), badge_text, font=badge_font, fill=(15, 15, 18, 255))

    # Product Title centered below badge (truncated neatly if long)
    title_text = str(product.get("Product_Name", ""))[:36]
    tb = draw.textbbox((0, 0), title_text, font=title_font)
    tx = (VIDEO_WIDTH - (tb[2] - tb[0])) // 2
    ty = by + bh + 24
    draw.text((tx + 2, ty + 2), title_text, font=title_font, fill=(0, 0, 0, 200))
    draw.text((tx, ty), title_text, font=title_font, fill=(255, 255, 255, 255))

    # Floating Price Tag Pill above caption zone
    price_text = f"  ONLY ₹{product.get('Price', '')}  "
    pb = draw.textbbox((0, 0), price_text, font=price_font)
    pw, ph = pb[2] - pb[0] + 36, pb[3] - pb[1] + 22
    px = (VIDEO_WIDTH - pw) // 2
    py = 1280
    draw.rounded_rectangle(
        [(px, py), (px + pw, py + ph)],
        radius=30,
        fill=(18, 20, 28, 225),
        outline=(255, 210, 50, 240),
        width=3,
    )
    draw.text((px + 18, py + 8), price_text, font=price_font, fill=(255, 220, 65, 255))

    # Subtle bottom CTA reminder above progress bar
    cta_text = "COMMENT 'LINK' FOR DIRECT DM"
    cb = draw.textbbox((0, 0), cta_text, font=cta_font)
    cx = (VIDEO_WIDTH - (cb[2] - cb[0])) // 2
    cy = 1810
    draw.text((cx + 2, cy + 2), cta_text, font=cta_font, fill=(0, 0, 0, 210))
    draw.text((cx, cy), cta_text, font=cta_font, fill=(220, 225, 235, 235))

    hud.save(out_png, "PNG")


def _try_nano_banana_hero(product: dict[str, Any], out_path: Path) -> bool:
    """Optional Nano Banana (gemini-2.5-flash-image) hero scene when ENABLE_NANO_BANANA=1."""
    if os.environ.get("ENABLE_NANO_BANANA", "").strip() != "1":
        return False
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False
    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        prompt = (
            f"Cinematic commercial studio product showcase background for {product['Product_Name']} "
            f"({product.get('Category', 'gadget')}), dark moody luxury podium, golden rim lighting, "
            f"no text, 9:16 vertical"
        )
        resp = client.models.generate_content(model="gemini-2.5-flash-image", contents=prompt)
        parts = resp.candidates[0].content.parts
        img_bytes = next((p.inline_data.data for p in parts if getattr(p, "inline_data", None)), None)
        if not img_bytes:
            return False
        raw = out_path.with_suffix(".nb.png")
        raw.write_bytes(img_bytes)
        prepare_canvas_image(raw, out_path)
        return True
    except Exception as exc:
        print(f"[WARN] Nano Banana optional hero skipped (using studio product photos): {exc}")
        return False


def download_product_images(
    urls: list[str], work_dir: Path, product: dict[str, Any] | None = None
) -> list[Path]:
    """Download and prepare vertical studio canvas images; raise if fewer than 2 succeed."""
    prepared: list[Path] = []
    headers = {"User-Agent": USER_AGENT}

    if product:
        nb_canvas = work_dir / "scene_nb.jpg"
        if _try_nano_banana_hero(product, nb_canvas):
            prepared.append(nb_canvas)

    for idx, url in enumerate(urls[:5]):
        raw_path = work_dir / f"raw_{idx}.img"
        canvas_path = work_dir / f"scene_{idx}.jpg"

        def _fetch() -> None:
            resp = requests.get(url, headers=headers, timeout=20)
            resp.raise_for_status()
            ctype = resp.headers.get("Content-Type", "")
            if "image" not in ctype and len(resp.content) < 5000:
                raise ValueError(f"Invalid image response ({ctype})")
            raw_path.write_bytes(resp.content)

        try:
            retry_call(_fetch, f"Image download #{idx + 1}", attempts=3, delay=1.5)
            prepare_canvas_image(raw_path, canvas_path)
            prepared.append(canvas_path)
        except Exception as exc:
            print(f"[WARN] Skipping broken image {url}: {exc}")

    if len(prepared) < 2:
        raise RuntimeError(f"Only {len(prepared)} valid product images downloaded.")
    return prepared[:5]


async def _synthesize_tts_async(
    text: str, voice: str, out_mp3: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run edge-tts and collect both SentenceBoundary and WordBoundary timings."""
    communicate = edge_tts.Communicate(text, voice=voice, rate="+10%")
    sentences: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []

    with out_mp3.open("wb") as audio_fh:
        async for chunk in communicate.stream():
            ctype = chunk["type"]
            if ctype == "audio":
                audio_fh.write(chunk["data"])
            elif ctype == "WordBoundary":
                words.append(
                    {
                        "text": chunk["text"],
                        "start": chunk["offset"] / 10_000_000.0,
                        "end": (chunk["offset"] + chunk["duration"]) / 10_000_000.0,
                    }
                )
            elif ctype == "SentenceBoundary":
                sentences.append(
                    {
                        "text": chunk["text"],
                        "start": chunk["offset"] / 10_000_000.0,
                        "end": (chunk["offset"] + chunk["duration"]) / 10_000_000.0,
                    }
                )
    return words, sentences


def get_media_duration(ffmpeg_exe: str, media_path: Path) -> float:
    """Inspect duration in seconds by parsing ffmpeg stderr output."""
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(media_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not match:
        return 25.0
    hours, mins, secs = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return hours * 3600 + mins * 60 + secs


def _build_word_timings(
    script_text: str,
    word_events: list[dict[str, Any]],
    sentence_events: list[dict[str, Any]],
    total_duration: float,
) -> list[dict[str, Any]]:
    """Produce non-overlapping word timestamps from WordBoundary or SentenceBoundary."""
    timings: list[dict[str, Any]] = []
    if word_events:
        timings = word_events
    elif sentence_events:
        for sent in sentence_events:
            tokens = sent["text"].split()
            if not tokens:
                continue
            weights = [max(len(re.sub(r"[^\w]", "", t)), 1) for t in tokens]
            total_w = sum(weights)
            cursor = sent["start"]
            span = max(sent["end"] - sent["start"], 0.25)
            for token, weight in zip(tokens, weights):
                dur = span * (weight / total_w)
                timings.append({"text": token, "start": cursor, "end": cursor + dur})
                cursor += dur

    if not timings:
        tokens = script_text.split()
        if not tokens:
            return []
        weights = [max(len(t), 1) for t in tokens]
        total_w = sum(weights)
        cursor = 0.15
        usable = max(total_duration - 0.3, 1.0)
        for token, weight in zip(tokens, weights):
            dur = usable * (weight / total_w)
            timings.append({"text": token, "start": cursor, "end": cursor + dur})
            cursor += dur

    prev_end = 0.0
    for item in timings:
        item["start"] = max(item["start"], prev_end)
        item["end"] = max(item["end"], item["start"] + 0.08)
        prev_end = item["end"]
    return timings


def _format_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _write_word_by_word_ass(word_timings: list[dict[str, Any]], ass_path: Path) -> None:
    """Generate bold centered 3-word-chunk ASS captions with yellow active-word highlight."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,78,&H00FFFFFF,&H0000FFFF,&H00000000,&HB0000000,-1,0,0,0,100,100,0,0,1,8,4,2,70,70,290,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    chunk_size = 3
    for i in range(0, len(word_timings), chunk_size):
        group = word_timings[i : i + chunk_size]
        for active_idx, active_word in enumerate(group):
            start_t = _format_ass_time(active_word["start"])
            end_t = _format_ass_time(max(active_word["end"], active_word["start"] + 0.08))
            parts: list[str] = []
            for j, word in enumerate(group):
                clean_w = _escape_ass_text(word["text"].upper())
                if j == active_idx:
                    parts.append(
                        r"{\c&H0000FFFF&\fscx114\fscy114}"
                        + clean_w
                        + r"{\c&H00FFFFFF&\fscx100\fscy100}"
                    )
                else:
                    parts.append(clean_w)
            lines.append(f"Dialogue: 0,{start_t},{end_t},Caption,,0,0,0,,{' '.join(parts)}\n")

    ass_path.write_text("".join(lines), encoding="utf-8")


def _synthesize_cinematic_bed(
    out_wav: Path, duration: float, transition_times: list[float]
) -> None:
    """Synthesize zero-cost dark luxury ambient beat + bass drop + transition whooshes."""
    sample_rate = 22050
    total_samples = int(duration * sample_rate)
    rng = random.Random(42)
    prev_noise = 0.0
    fade_in_samples = int(0.8 * sample_rate)
    fade_out_samples = int(1.2 * sample_rate)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        chunk_frames = 4410
        for start_idx in range(0, total_samples, chunk_frames):
            buf = bytearray()
            end_idx = min(start_idx + chunk_frames, total_samples)
            for idx in range(start_idx, end_idx):
                t = idx / sample_rate
                pad = (
                    0.35 * math.sin(2 * math.pi * 55.0 * t)
                    + 0.20 * math.sin(2 * math.pi * 82.41 * t)
                    + 0.12 * math.sin(2 * math.pi * 130.81 * t)
                )
                beat_phase = (t * (110.0 / 60.0)) % 1.0
                pulse = math.exp(-beat_phase * 6.5) * 0.45 * math.sin(2 * math.pi * 55.0 * t)

                bass_drop = 0.0
                if t < 1.1:
                    freq = 115.0 * math.exp(-t * 1.8) + 38.0
                    bass_drop = 0.75 * math.exp(-t * 2.6) * math.sin(2 * math.pi * freq * t)

                raw_noise = rng.uniform(-1.0, 1.0)
                prev_noise = 0.88 * prev_noise + 0.12 * raw_noise
                whoosh = 0.0
                for cut_t in transition_times:
                    dist = abs(t - cut_t)
                    if dist < 0.35:
                        env = math.exp(-((dist / 0.14) ** 2))
                        whoosh += 0.55 * env * prev_noise

                master_env = 1.0
                if idx < fade_in_samples:
                    master_env = idx / max(fade_in_samples, 1)
                elif idx > total_samples - fade_out_samples:
                    master_env = (total_samples - idx) / max(fade_out_samples, 1)

                val = master_env * (0.22 * (pad + pulse) + bass_drop + whoosh)
                sample = max(-32767, min(32767, int(val * 26000)))
                buf += struct.pack("<h", sample)
            wf.writeframes(buf)


def produce_cinematic_reel(
    spoken_script: str,
    images: list[Path],
    voice: str,
    work_dir: Path,
    output_mp4: Path,
    product: dict[str, Any] | None = None,
    hook_badge: str = "TRENDING SMART PICK",
) -> float:
    """Synthesize TTS voiceover, build Studio HUD & ASS captions, and render 1080x1920 video."""
    ffmpeg_exe = get_ffmpeg_exe()
    voice_mp3 = work_dir / "voiceover.mp3"
    word_events, sentence_events = retry_call(
        lambda: asyncio.run(_synthesize_tts_async(spoken_script, voice, voice_mp3)),
        "Edge-TTS synthesis",
        attempts=3,
        delay=2.5,
    )
    voice_duration = get_media_duration(ffmpeg_exe, voice_mp3)
    word_timings = _build_word_timings(
        spoken_script, word_events, sentence_events, voice_duration
    )

    ass_path = work_dir / "captions.ass"
    _write_word_by_word_ass(word_timings, ass_path)

    hud_png = work_dir / "studio_hud.png"
    create_studio_hud_overlay(
        product or {"Product_Name": "Featured Gadget", "Price": "999"},
        hook_badge,
        hud_png,
    )

    total_duration = voice_duration + 0.6
    n_clips = len(images)
    clip_duration = (total_duration + TRANSITION_SEC * (n_clips - 1)) / n_clips
    clip_frames = max(int(math.ceil(clip_duration * VIDEO_FPS)), VIDEO_FPS * 2)

    clip_paths: list[Path] = []
    xfade_styles = ["fade", "slideleft", "circleopen", "dissolve"]

    for idx, img_path in enumerate(images):
        clip_path = work_dir / f"clip_{idx}.mp4"
        if idx % 2 == 0:
            zoom_expr = "min(zoom+0.0013,1.18)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            zoom_expr = "if(lte(zoom,1.0),1.16,max(1.0,zoom-0.0012))"
            x_expr = "iw/2-(iw/zoom/2)+sin(on/45)*18"
            y_expr = "ih/2-(ih/zoom/2)"

        vf = (
            f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':"
            f"d={clip_frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={VIDEO_FPS},"
            f"unsharp=5:5:0.7:5:5:0.0,"
            f"eq=contrast=1.08:saturation=1.15:brightness=0.01,"
            f"vignette=PI/4,format=yuv420p"
        )
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(img_path),
                "-vf",
                vf,
                "-t",
                f"{clip_duration:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                str(clip_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        clip_paths.append(clip_path)

    transition_times = [
        round((i + 1) * (clip_duration - TRANSITION_SEC), 3)
        for i in range(n_clips - 1)
    ]

    custom_bgm = Path("assets/bgm.mp3")
    bed_wav = work_dir / "bed.wav"
    _synthesize_cinematic_bed(bed_wav, total_duration, transition_times)

    cmd: list[str] = [ffmpeg_exe, "-y"]
    for cp in clip_paths:
        cmd.extend(["-i", str(cp)])
    hud_idx = len(clip_paths)
    voice_idx = hud_idx + 1
    bed_idx = voice_idx + 1
    cmd.extend(["-i", str(hud_png), "-i", str(voice_mp3), "-i", str(bed_wav)])

    custom_bgm_idx = None
    if custom_bgm.exists():
        custom_bgm_idx = bed_idx + 1
        cmd.extend(["-stream_loop", "-1", "-i", str(custom_bgm)])

    filter_parts: list[str] = []
    if n_clips == 1:
        v_label = "[0:v]"
    else:
        prev = "[0:v]"
        offset = clip_duration - TRANSITION_SEC
        for i in range(1, n_clips):
            out_v = f"[vx{i}]"
            style = xfade_styles[(i - 1) % len(xfade_styles)]
            filter_parts.append(
                f"{prev}[{i}:v]xfade=transition={style}:duration={TRANSITION_SEC}:offset={offset:.3f}{out_v}"
            )
            prev = out_v
            offset += clip_duration - TRANSITION_SEC
        v_label = prev

    ass_escaped = ass_path.resolve().as_posix().replace(":", r"\:")
    # Composite static Studio HUD + burn bold captions + animate golden progress bar
    filter_parts.append(
        f"{v_label}[{hud_idx}:v]overlay=0:0,"
        f"ass='{ass_escaped}',"
        f"drawbox=x=0:y=1910:w='iw*t/{total_duration:.2f}':h=10:color=0xFFD000@0.95:t=fill,"
        f"format=yuv420p[vout]"
    )

    if custom_bgm_idx is not None:
        filter_parts.append(
            f"[{voice_idx}:a]volume=1.15[vo];"
            f"[{bed_idx}:a]volume=0.45[sfx];"
            f"[{custom_bgm_idx}:a]volume=0.15,atrim=0:{total_duration:.3f}[bgm];"
            f"[vo][sfx][bgm]amix=inputs=3:duration=first:dropout_transition=2,loudnorm[aout]"
        )
    else:
        filter_parts.append(
            f"[{voice_idx}:a]volume=1.15[vo];"
            f"[{bed_idx}:a]volume=0.40[sfx];"
            f"[vo][sfx]amix=inputs=2:duration=first:dropout_transition=2,loudnorm[aout]"
        )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{total_duration:.3f}",
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )

    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return total_duration
