"""Supervisor Agent: Brand Safety Fact-Checker + Rendered Media Technical QA."""

import re
import subprocess
from pathlib import Path
from typing import Any

from agents.fact_check_agent import verify_script
from agents.utils import get_ffmpeg_exe


def audit_script_compliance(
    product: dict[str, Any], script_data: dict[str, Any], min_trust: float = 8.0
) -> dict[str, Any]:
    """Delegate script fact-check and enforce minimum trust threshold."""
    audit = verify_script(product, script_data)
    if audit["trust_score"] < min_trust:
        audit["status"] = "FAIL"
    return audit


def audit_rendered_video(video_path: Path) -> dict[str, Any]:
    """Verify output.mp4 codec, 1080x1920 resolution, yuv420p compatibility, and duration."""
    if not video_path.exists():
        return {"passed": False, "reason": "output.mp4 missing"}

    size_mb = video_path.stat().st_size / (1024 * 1024)
    if size_mb < 0.5:
        return {"passed": False, "reason": f"Video too small ({size_mb:.2f} MB)"}

    ffmpeg_exe = get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(video_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    stderr = proc.stderr
    has_1080x1920 = "1080x1920" in stderr
    has_yuv420 = "yuv420p" in stderr or "yuvj420p" in stderr
    has_audio = "Audio: aac" in stderr

    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", stderr)
    duration = 0.0
    if dur_match:
        duration = (
            int(dur_match.group(1)) * 3600
            + int(dur_match.group(2)) * 60
            + float(dur_match.group(3))
        )

    passed = has_1080x1920 and has_yuv420 and has_audio and (15.0 <= duration <= 58.0)
    return {
        "passed": passed,
        "duration_sec": round(duration, 2),
        "size_mb": round(size_mb, 2),
        "resolution_ok": has_1080x1920,
        "yuv420p_ok": has_yuv420,
        "aac_audio_ok": has_audio,
    }
