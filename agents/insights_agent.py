"""Agent 2: Channel performance insights and optimal schedule time analyzer."""

import os
from pathlib import Path
from typing import Any

import requests

from agents.llm_router import call_llm_json
from agents.utils import load_json, read_daily_cache, save_json, write_daily_cache


def _refresh_youtube_stats(history: list[dict[str, Any]], api_key: str) -> bool:
    """Update views, likes, and comments for posted YouTube videos using Data API v3."""
    if not api_key:
        return False
    video_ids = [item["youtube_video_id"] for item in history if item.get("youtube_video_id")]
    if not video_ids:
        return False

    updated = False
    try:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "statistics",
                "id": ",".join(video_ids[-20:]),
                "key": api_key,
            },
            timeout=15,
        )
        if resp.status_code != 200:
            return False
        stats_map = {
            item["id"]: item.get("statistics", {})
            for item in resp.json().get("items", [])
        }
        for entry in history:
            vid = entry.get("youtube_video_id")
            if vid and vid in stats_map:
                st = stats_map[vid]
                entry["yt_views"] = int(st.get("viewCount", 0))
                entry["yt_likes"] = int(st.get("likeCount", 0))
                entry["yt_comments"] = int(st.get("commentCount", 0))
                updated = True
    except Exception as exc:
        print(f"[WARN] Failed refreshing YouTube stats: {exc}")
    return updated


def analyze_channel_insights(history_path: Path = Path("history.json")) -> dict[str, Any]:
    """Analyze recent video performance and return category, hook, and peak IST upload time."""
    history: list[dict[str, Any]] = load_json(history_path, default=[])
    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()

    if _refresh_youtube_stats(history, yt_key):
        save_json(history_path, history)

    if not history:
        return {
            "best_category": "Wearables",
            "best_hook_style": "Relatable daily frustration pattern-interrupt",
            "optimal_publish_ist": "19:00",
            "total_posted": 0,
            "total_views": 0,
            "insight_summary": "Baseline India prime-time defaults (no historical posts yet).",
        }

    cache_key = f"insights_{len(history)}"
    cached = read_daily_cache(cache_key, max_age_hours=24)
    if cached:
        print("[INFO] Insights Agent: loaded 24h cached channel insights.")
        return cached

    recent = history[-10:]
    total_views = sum(int(r.get("yt_views", 0)) for r in history)
    compact_rows = [
        {
            "product": r.get("product"),
            "category": r.get("category"),
            "price": r.get("price"),
            "views": r.get("yt_views", 0),
            "likes": r.get("yt_likes", 0),
            "comments": r.get("yt_comments", 0),
            "scheduled_ist": r.get("scheduled_ist", "19:00"),
        }
        for r in recent
    ]

    prompt = f"""You are a YouTube Shorts & Instagram Reels Growth Analyst for an Indian gadget affiliate channel.
Analyze the last {len(compact_rows)} runs:
{compact_rows}

Output strictly valid JSON:
{{
  "best_category": "<top performing category>",
  "best_hook_style": "<short description of best hook angle>",
  "optimal_publish_ist": "<HH:MM in 24h IST format between 17:00 and 21:30>",
  "insight_summary": "<1-2 sentence takeaway>"
}}"""

    try:
        analysis = call_llm_json(prompt, temperature=0.3)
        result = {
            "best_category": str(analysis.get("best_category", "Wearables")),
            "best_hook_style": str(analysis.get("best_hook_style", "Pain-point pattern interrupt")),
            "optimal_publish_ist": str(analysis.get("optimal_publish_ist", "19:00")),
            "total_posted": len(history),
            "total_views": total_views,
            "insight_summary": str(analysis.get("insight_summary", "Focus on under-1500 problem-solving gadgets.")),
        }
        write_daily_cache(cache_key, result)
        return result
    except Exception as exc:
        print(f"[WARN] Insights LLM fallback: {exc}")
        return {
            "best_category": "Wearables",
            "best_hook_style": "Pain-point pattern interrupt",
            "optimal_publish_ist": "19:00",
            "total_posted": len(history),
            "total_views": total_views,
            "insight_summary": "Using fallback evening IST prime-time slot.",
        }
