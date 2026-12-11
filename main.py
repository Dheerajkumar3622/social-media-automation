"""Phase 1 Cinematic AI Affiliate Reel Generator & Telegram Uploader."""

import argparse
import asyncio
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Callable, TypeVar

import edge_tts
import imageio_ffmpeg
import requests
from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

load_dotenv()

T = TypeVar("T")

VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
TRANSITION_SEC = 0.35
USER_AGENT = (
    "SocialMediaAutomation/1.0 "
    "(https://github.com/Dheerajkumar3622/social-media-automation)"
)
GEMINI_MODELS = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"]

PAS_PROMPT_TEMPLATE = """Tum ek top-level Indian direct-response video ad copywriter ho.
Product: {product_name}, Price: ₹{price}.
25-30 second ka ek viral Hinglish Reel/Short ad script likho jo buyer ke dimaag mein urgency aur zaroorat paida kare.

Strict Formula follow karo:
1. Hook (0-3 sec): Kisi daily-life frustration ya pain point par direct attack karo (jaise "Roz subah ye ek galti aapka 20 minute barbaad karti hai...").
2. Agitate (3-8 sec): Us problem ko thoda aur feel karao taaki viewer relate kare.
3. Cinematic Reveal / Solution (8-18 sec): Product ko hero ki tarah introduce karo aur sirf uske 2 sabse killer benefits batao (features nahi, benefits).
4. Value Anchor & FOMO (18-24 sec): Price ko aise frame karo ki sasta lage ("Sirf ek pizza ki keemat mein... aur stock jaldi khatam hota hai").
5. Direct CTA (24-30 sec): Seedha bolo "Link chahiye toh comment mein LINK likho, seedha DM mein bhej dunga."

Rules:
- spoken_script sirf bolne layak clean Hinglish dialogue hona chahiye (bina kisi stage directions, emojis, asterisks, ya brackets ke).
- Target length: 45 se 62 words (25-30 second speech).
- Output strictly valid JSON with keys: "spoken_script" (string), "caption" (string), "hashtags" (array of 5 hashtag strings)."""


def retry_call(func: Callable[[], T], label: str, attempts: int = 3, delay: float = 2.0) -> T:
    """Execute a callable up to `attempts` times with exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_exc = exc
            print(f"[WARN] {label} failed (attempt {attempt}/{attempts}): {exc}")
            if attempt < attempts:
                time.sleep(delay * attempt)
    raise RuntimeError(f"{label} failed after {attempts} attempts: {last_exc}")


def get_ffmpeg_exe() -> str:
    """Return system ffmpeg if on PATH, otherwise imageio-ffmpeg bundled binary."""
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def load_products(path: Path) -> list[dict[str, Any]]:
    """Load product catalog JSON."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_products(path: Path, products: list[dict[str, Any]]) -> None:
    """Persist updated product statuses back to JSON."""
    with path.open("w", encoding="utf-8") as fh:
        json.dump(products, fh, indent=2, ensure_ascii=False)


def parse_image_urls(raw_urls: str | list[str]) -> list[str]:
    """Normalize comma-separated string or list into clean URL list."""
    if isinstance(raw_urls, list):
        return [u.strip() for u in raw_urls if u.strip()]
    return [u.strip() for u in raw_urls.split(",") if u.strip()]


def prepare_canvas_image(src_path: Path, out_path: Path) -> None:
    """Build a 1.25x upscaled dark-luxury 9:16 vertical frame for fast, smooth Ken Burns zoompan."""
    canvas_w, canvas_h = int(VIDEO_WIDTH * 1.25), int(VIDEO_HEIGHT * 1.25)
    with Image.open(src_path) as img:
        rgb = img.convert("RGB")

        # Blurred darkened atmospheric background filling full 9:16 canvas
        bg_scale = max(canvas_w / rgb.width, canvas_h / rgb.height)
        bg = rgb.resize(
            (int(rgb.width * bg_scale), int(rgb.height * bg_scale)),
            Image.Resampling.LANCZOS,
        )
        left = (bg.width - canvas_w) // 2
        top = (bg.height - canvas_h) // 2
        bg = bg.crop((left, top, left + canvas_w, top + canvas_h))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=48))
        bg = ImageEnhance.Brightness(bg).enhance(0.28)

        # Crisp centered foreground product card with soft shadow border
        fg_max_w = int(canvas_w * 0.88)
        fg_max_h = int(canvas_h * 0.62)
        fg_scale = min(fg_max_w / rgb.width, fg_max_h / rgb.height)
        fg_w = int(rgb.width * fg_scale)
        fg_h = int(rgb.height * fg_scale)
        fg = rgb.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

        # Rounded mask for sleek modern product card look
        mask = Image.new("L", (fg_w, fg_h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle([(0, 0), (fg_w - 1, fg_h - 1)], radius=48, fill=255)

        pos_x = (canvas_w - fg_w) // 2
        pos_y = int((canvas_h - fg_h) * 0.42)
        bg.paste(fg, (pos_x, pos_y), mask)
        bg.save(out_path, "JPEG", quality=94)


def download_product_images(urls: list[str], work_dir: Path) -> list[Path]:
    """Download and prepare vertical canvas images; raise if fewer than 2 succeed."""
    prepared: list[Path] = []
    headers = {"User-Agent": USER_AGENT}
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
    return prepared


def clean_spoken_script(text: str) -> str:
    """Strip any stray stage directions or markdown symbols from spoken copy."""
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)
    text = re.sub(r"[*_`#]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def generate_sales_script(product: dict[str, Any], api_key: str) -> dict[str, Any]:
    """Generate a Hinglish PAS sales script JSON using Gemini."""
    client = genai.Client(api_key=api_key)
    prompt = PAS_PROMPT_TEMPLATE.format(
        product_name=product["Product_Name"],
        price=product["Price"],
    )

    last_err: Exception | None = None
    for model_name in GEMINI_MODELS:
        try:
            def _call() -> dict[str, Any]:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.85,
                    ),
                )
                raw = (response.text or "").strip()
                data = json.loads(raw)
                if not data.get("spoken_script"):
                    raise ValueError("Missing spoken_script in Gemini JSON")
                data["spoken_script"] = clean_spoken_script(data["spoken_script"])
                data["hashtags"] = list(data.get("hashtags", []))[:5]
                return data

            return retry_call(_call, f"Gemini script ({model_name})", attempts=3, delay=2.0)
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Model {model_name} unavailable: {exc}")

    raise RuntimeError(f"All Gemini models failed: {last_err}")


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


def build_word_timings(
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

    # Clamp adjacent words so two caption lines never overlap on screen
    prev_end = 0.0
    for item in timings:
        item["start"] = max(item["start"], prev_end)
        item["end"] = max(item["end"], item["start"] + 0.08)
        prev_end = item["end"]
    return timings


def format_ass_time(seconds: float) -> str:
    """Format seconds into H:MM:SS.cc ASS timestamp."""
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    """Escape braces and backslashes for ASS dialogue lines."""
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def write_word_by_word_ass(word_timings: list[dict[str, Any]], ass_path: Path) -> None:
    """Generate bold centered 3-word-chunk ASS captions with yellow active-word highlight."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,74,&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,7,3,2,70,70,360,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    chunk_size = 3
    for i in range(0, len(word_timings), chunk_size):
        group = word_timings[i : i + chunk_size]
        for active_idx, active_word in enumerate(group):
            start_t = format_ass_time(active_word["start"])
            end_t = format_ass_time(max(active_word["end"], active_word["start"] + 0.08))
            parts: list[str] = []
            for j, word in enumerate(group):
                clean_w = escape_ass_text(word["text"].upper())
                if j == active_idx:
                    parts.append(r"{\c&H0000FFFF&\fscx112\fscy112}" + clean_w + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parts.append(clean_w)
            dialogue_text = " ".join(parts)
            lines.append(f"Dialogue: 0,{start_t},{end_t},Caption,,0,0,0,,{dialogue_text}\n")

    ass_path.write_text("".join(lines), encoding="utf-8")


def synthesize_cinematic_bed(
    out_wav: Path, duration: float, transition_times: list[float]
) -> None:
    """Synthesize zero-cost dark luxury ambient beat + bass drop + transition whooshes."""
    sample_rate = 22050
    total_samples = int(duration * sample_rate)
    rng = random.Random(42)

    # Precompute smooth filtered noise envelope for whooshes and ambient pad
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

                # Subtle dark minor ambient drone (A1 + E2 + C3)
                pad = (
                    0.35 * math.sin(2 * math.pi * 55.0 * t)
                    + 0.20 * math.sin(2 * math.pi * 82.41 * t)
                    + 0.12 * math.sin(2 * math.pi * 130.81 * t)
                )
                # Gentle 110 BPM cinematic pulse
                beat_phase = (t * (110.0 / 60.0)) % 1.0
                pulse = math.exp(-beat_phase * 6.5) * 0.45 * math.sin(2 * math.pi * 55.0 * t)

                # Intro bass drop (0.0s - 1.1s)
                bass_drop = 0.0
                if t < 1.1:
                    freq = 115.0 * math.exp(-t * 1.8) + 38.0
                    bass_drop = 0.75 * math.exp(-t * 2.6) * math.sin(2 * math.pi * freq * t)

                # Filtered white-noise whoosh centered at each scene cut
                raw_noise = rng.uniform(-1.0, 1.0)
                prev_noise = 0.88 * prev_noise + 0.12 * raw_noise
                whoosh = 0.0
                for cut_t in transition_times:
                    dist = abs(t - cut_t)
                    if dist < 0.35:
                        env = math.exp(-((dist / 0.14) ** 2))
                        whoosh += 0.55 * env * prev_noise

                # Overall fade in/out
                master_env = 1.0
                if idx < fade_in_samples:
                    master_env = idx / max(fade_in_samples, 1)
                elif idx > total_samples - fade_out_samples:
                    master_env = (total_samples - idx) / max(fade_out_samples, 1)

                val = master_env * (0.22 * (pad + pulse) + bass_drop + whoosh)
                sample = max(-32767, min(32767, int(val * 26000)))
                buf += struct.pack("<h", sample)
            wf.writeframes(buf)


def render_cinematic_video(
    ffmpeg_exe: str,
    images: list[Path],
    voice_mp3: Path,
    ass_path: Path,
    work_dir: Path,
    output_mp4: Path,
) -> float:
    """Render 1080x1920 vertical video with Ken Burns zoom, vignette, SFX, and captions."""
    voice_duration = get_media_duration(ffmpeg_exe, voice_mp3)
    total_duration = voice_duration + 0.6
    n_clips = len(images)

    # Account for xfade overlap between consecutive clips
    clip_duration = (total_duration + TRANSITION_SEC * (n_clips - 1)) / n_clips
    clip_frames = max(int(math.ceil(clip_duration * VIDEO_FPS)), VIDEO_FPS * 2)

    clip_paths: list[Path] = []
    xfade_styles = ["fade", "slideleft", "circleopen", "dissolve"]

    for idx, img_path in enumerate(images):
        clip_path = work_dir / f"clip_{idx}.mp4"
        if idx % 2 == 0:
            # Slow cinematic zoom-in
            zoom_expr = "min(zoom+0.0012,1.18)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            # Slow cinematic zoom-out with subtle horizontal drift
            zoom_expr = "if(lte(zoom,1.0),1.16,max(1.0,zoom-0.0011))"
            x_expr = "iw/2-(iw/zoom/2)+sin(on/45)*18"
            y_expr = "ih/2-(ih/zoom/2)"

        vf = (
            f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':"
            f"d={clip_frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={VIDEO_FPS},"
            f"eq=contrast=1.06:saturation=1.12,"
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

    # Compute exact transition timestamps for whoosh sound placement
    transition_times = [
        round((i + 1) * (clip_duration - TRANSITION_SEC), 3)
        for i in range(n_clips - 1)
    ]

    # Build background music / SFX bed (use user assets/bgm.mp3 if available, else synthesize)
    custom_bgm = Path("assets/bgm.mp3")
    bed_wav = work_dir / "bed.wav"
    synthesize_cinematic_bed(bed_wav, total_duration, transition_times)

    cmd: list[str] = [ffmpeg_exe, "-y"]
    for cp in clip_paths:
        cmd.extend(["-i", str(cp)])
    voice_idx = len(clip_paths)
    bed_idx = voice_idx + 1
    cmd.extend(["-i", str(voice_mp3), "-i", str(bed_wav)])

    custom_bgm_idx = None
    if custom_bgm.exists():
        custom_bgm_idx = bed_idx + 1
        cmd.extend(["-stream_loop", "-1", "-i", str(custom_bgm)])

    filter_parts: list[str] = []
    # Chain xfade across all video clips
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

    # Escape ASS path cleanly for FFmpeg filtergraph (especially Windows drive colons)
    ass_escaped = ass_path.resolve().as_posix().replace(":", r"\:")
    filter_parts.append(f"{v_label}ass='{ass_escaped}',format=yuv420p[vout]")

    # Audio mix: crisp voiceover + 15% BGM/SFX bed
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
            "20",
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


def send_telegram_video(
    token: str,
    chat_id: str,
    video_path: Path,
    product: dict[str, Any],
    script_data: dict[str, Any],
) -> None:
    """Upload the rendered reel MP4 to Telegram with retry."""
    hashtags = " ".join(script_data.get("hashtags", []))
    caption = (
        f"🔥 {product['Product_Name']} (₹{product['Price']})\n\n"
        f"{script_data.get('caption', '')}\n\n"
        f"🔗 Affiliate Link: {product['Affiliate_Link']}\n"
        f"{hashtags}"
    )[:1020]

    url = f"https://api.telegram.org/bot{token}/sendVideo"

    def _post() -> None:
        with video_path.open("rb") as vf:
            resp = requests.post(
                url,
                data={
                    "chat_id": chat_id,
                    "caption": caption,
                    "supports_streaming": "true",
                },
                files={"video": (video_path.name, vf, "video/mp4")},
                timeout=90,
            )
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram API error: {payload}")

    retry_call(_post, "Telegram sendVideo", attempts=3, delay=3.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cinematic AI Affiliate Reel Generator")
    parser.add_argument("--dry-run", action="store_true", help="Skip Telegram upload and keep status Pending")
    parser.add_argument("--keep-status", action="store_true", help="Do not mark product as Posted")
    args = parser.parse_args()

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise EnvironmentError("GEMINI_API_KEY environment variable is required.")

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    voice = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural").strip()
    products_path = Path(os.environ.get("PRODUCTS_FILE", "products.json"))
    output_mp4 = Path(os.environ.get("OUTPUT_VIDEO", "output.mp4"))

    products = load_products(products_path)
    ffmpeg_exe = get_ffmpeg_exe()
    work_dir = Path("temp_assets")

    for product in products:
        if product.get("Status", "").lower() != "pending":
            continue

        print(f"[INFO] Selected product: {product['Product_Name']} (₹{product['Price']})")
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)

        # 1. Self-healing image fetch
        try:
            urls = parse_image_urls(product["Image_URLs"])
            images = download_product_images(urls, work_dir)
        except Exception as exc:
            print(f"[ERROR] Product images failed for {product['Product_Name']}: {exc}")
            product["Status"] = "Image_Error"
            save_products(products_path, products)
            continue

        # 2. Gemini PAS Sales Script
        print("[INFO] Generating Hinglish PAS sales script via Gemini...")
        script_data = generate_sales_script(product, gemini_key)
        print(f"[INFO] Script: {script_data['spoken_script']}")

        # 3. Studio Voiceover via Edge-TTS
        print(f"[INFO] Synthesizing voiceover ({voice})...")
        voice_mp3 = work_dir / "voiceover.mp3"
        word_events, sentence_events = asyncio.run(
            _synthesize_tts_async(script_data["spoken_script"], voice, voice_mp3)
        )
        voice_dur = get_media_duration(ffmpeg_exe, voice_mp3)
        word_timings = build_word_timings(
            script_data["spoken_script"], word_events, sentence_events, voice_dur
        )

        # 4. Bold Word-by-Word Captions & Cinematic Video Render
        ass_path = work_dir / "captions.ass"
        write_word_by_word_ass(word_timings, ass_path)

        print("[INFO] Rendering 1080x1920 cinematic video with FFmpeg...")
        total_dur = render_cinematic_video(
            ffmpeg_exe, images, voice_mp3, ass_path, work_dir, output_mp4
        )
        size_mb = output_mp4.stat().st_size / (1024 * 1024)
        print(f"[SUCCESS] Rendered {output_mp4} ({total_dur:.1f}s, {size_mb:.2f} MB)")

        # 5. Telegram Video Upload
        if args.dry_run:
            print("[INFO] --dry-run enabled; skipping Telegram upload and status update.")
        elif tg_token and tg_chat_id:
            print(f"[INFO] Uploading {output_mp4} to Telegram chat {tg_chat_id}...")
            send_telegram_video(tg_token, tg_chat_id, output_mp4, product, script_data)
            print("[SUCCESS] Video delivered to Telegram!")
            if not args.keep_status:
                product["Status"] = "Posted"
                save_products(products_path, products)
        else:
            print(
                "[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set; "
                "skipping Telegram upload. Video saved locally."
            )

        return

    print("[INFO] No Pending products found in products.json.")


if __name__ == "__main__":
    main()
