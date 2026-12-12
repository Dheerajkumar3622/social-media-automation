"""Shared retry, JSON persistence, caching, and FFmpeg binary utilities."""

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

import imageio_ffmpeg

T = TypeVar("T")

CACHE_DIR = Path("cache")


def retry_call(func: Callable[[], T], label: str, attempts: int = 3, delay: float = 2.0) -> T:
    """Execute a callable up to `attempts` times with linear backoff."""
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


def load_json(path: Path, default: Any = None) -> Any:
    """Read JSON from disk or return `default` when missing."""
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: Path, data: Any) -> None:
    """Write formatted UTF-8 JSON to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def read_daily_cache(name: str, max_age_hours: int = 24) -> Any | None:
    """Return cached payload if written within `max_age_hours`, else None."""
    cache_path = CACHE_DIR / f"{name}.json"
    if not cache_path.exists():
        return None
    try:
        payload = load_json(cache_path)
        ts = datetime.fromisoformat(payload["cached_at"])
        age_hours = (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0
        if age_hours <= max_age_hours:
            return payload.get("data")
    except Exception:
        return None
    return None


def write_daily_cache(name: str, data: Any) -> None:
    """Persist JSON cache with a UTC timestamp."""
    cache_path = CACHE_DIR / f"{name}.json"
    save_json(
        cache_path,
        {
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "data": data,
        },
    )
