"""Agent 6: Smart scheduler, YouTube Shorts uploader, Telegram reporter, and cleanup."""

import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from agents.utils import retry_call

IST = timezone(timedelta(hours=5, minutes=30))


def compute_publish_at_utc(ist_hhmm: str) -> str:
    """Convert target HH:MM IST into the next valid future UTC ISO-8601 timestamp."""
    try:
        hour_str, min_str = ist_hhmm.strip().split(":")
        hour, minute = int(hour_str), int(min_str)
    except Exception:
        hour, minute = 19, 0

    now_ist = datetime.now(IST)
    target_ist = now_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target_ist <= now_ist + timedelta(minutes=15):
        target_ist += timedelta(days=1)
    return target_ist.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def upload_youtube_short(
    video_path: Path,
    product: dict[str, Any],
    script_data: dict[str, Any],
    publish_ist: str,
) -> dict[str, str] | None:
    """Upload MP4 as a scheduled YouTube Short when OAuth credentials are configured."""
    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN", "").strip()

    if not (client_id and client_secret and refresh_token):
        print("[WARN] YT OAuth refresh token not configured; skipping YouTube upload.")
        return None

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )
    youtube = build("youtube", "v3", credentials=creds)

    hashtags = " ".join(script_data.get("hashtags", []))
    title = f"{product['Product_Name']} (₹{product['Price']}) #Shorts"[:98]
    description = (
        f"{script_data.get('caption', '')}\n\n"
        f"Buy Here: {product['Affiliate_Link']}\n\n"
        f"#Shorts {hashtags}"
    )
    publish_at_utc = compute_publish_at_utc(publish_ist)

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["Shorts", "Gadgets", "TechIndia", product.get("Category", "Gadgets")],
            "categoryId": "28",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at_utc,
            "selfDeclaredMadeForKids": False,
        },
    }

    def _upload() -> dict[str, Any]:
        media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
        req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        return resp

    result = retry_call(_upload, "YouTube Shorts upload", attempts=3, delay=3.0)
    video_id = result["id"]
    return {
        "youtube_video_id": video_id,
        "youtube_url": f"https://youtube.com/shorts/{video_id}",
        "scheduled_utc": publish_at_utc,
    }


def send_telegram_report(
    token: str,
    chat_id: str,
    video_path: Path,
    summary: dict[str, Any],
) -> None:
    """Deliver rendered MP4 and daily 6-agent run report to Telegram."""
    yt_line = summary.get("youtube_url") or "Skipped (OAuth pending)"
    caption = (
        f"All Systems Green | {summary['product']} (₹{summary['price']})\n"
        f"Trend: {summary['trend_score']}/10 | Fact-Check: {summary['trust_score']}/10\n"
        f"YT Short ({summary['scheduled_ist']} IST): {yt_line}\n"
        f"Errors: {summary['errors']}\n\n"
        f"Link: {summary['affiliate_link']}"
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


def cleanup_temp_assets(work_dir: Path) -> None:
    """Remove temporary clips, raw images, and audio beds to keep storage near 0 MB."""
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
