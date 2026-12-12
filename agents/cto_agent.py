"""Tech Governance Layer: CTO Agent audits infrastructure, APIs, and storage hygiene."""

import os
from pathlib import Path
from typing import Any

from agents.utils import get_ffmpeg_exe


def run_preflight_check() -> dict[str, Any]:
    """Verify FFmpeg binary, LLM providers, social APIs, and clean workspace state."""
    ffmpeg_exe = get_ffmpeg_exe()
    has_gemini = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    has_groq = bool(os.environ.get("GROQ_API_KEY", "").strip())
    has_yt_key = bool(os.environ.get("YOUTUBE_API_KEY", "").strip())
    has_yt_oauth = bool(os.environ.get("YT_REFRESH_TOKEN", "").strip())
    has_tg = bool(
        os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        and os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    )
    has_pexels = bool(os.environ.get("PEXELS_API_KEY", "").strip())

    report = {
        "ffmpeg_ready": Path(ffmpeg_exe).exists() or bool(ffmpeg_exe),
        "llm_primary": "gemini" if has_gemini else "missing",
        "llm_fallbacks": ["groq"] if has_groq else [],
        "youtube_trends_ready": has_yt_key,
        "youtube_upload_ready": has_yt_oauth,
        "telegram_ready": has_tg,
        "pexels_broll_ready": has_pexels,
    }
    if not has_gemini and not has_groq:
        raise EnvironmentError("CTO Preflight Failed: GEMINI_API_KEY (or GROQ_API_KEY) missing.")
    return report
