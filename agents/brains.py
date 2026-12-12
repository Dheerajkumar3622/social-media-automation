"""Dual-Brain Architecture: Internal SystemBrain <-> Live RealWorldBrain."""

import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from agents.utils import load_json, read_daily_cache, save_json, write_daily_cache

MEMORY_DIR = Path("memory")
SYSTEM_BRAIN_PATH = MEMORY_DIR / "system_brain.json"
WORLD_BRAIN_PATH = MEMORY_DIR / "world_brain.json"
DIALOGUE_LOG_PATH = MEMORY_DIR / "brain_dialogue.json"


def _fetch_google_news_tech_india() -> list[str]:
    """Fetch live Indian tech & gadget headlines from Google News RSS (free, no key)."""
    url = "https://news.google.com/rss/search?q=best+gadgets+OR+smartwatch+OR+earbuds+India&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        resp = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        titles: list[str] = []
        for item in root.findall(".//item/title")[:8]:
            if item.text:
                titles.append(item.text.strip())
        return titles
    except Exception as exc:
        print(f"[WARN] Google News RSS fetch skipped: {exc}")
        return []


def _fetch_youtube_india_gadgets(api_key: str) -> list[dict[str, Any]]:
    """Fetch live popular Indian gadget video signals via YouTube Data API v3."""
    if not api_key:
        return []
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": "best tech gadgets India shorts",
                "type": "video",
                "regionCode": "IN",
                "order": "viewCount",
                "maxResults": 6,
                "key": api_key,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            for item in resp.json().get("items", []):
                sn = item.get("snippet", {})
                results.append(
                    {
                        "title": sn.get("title", ""),
                        "channel": sn.get("channelTitle", ""),
                        "published_at": sn.get("publishedAt", ""),
                    }
                )
    except Exception as exc:
        print(f"[WARN] YouTube live feed skipped: {exc}")
    return results


def _fetch_pytrends_india() -> dict[str, int]:
    """Fetch Google Trends 7-day average interest for core gadget categories."""
    try:
        from pytrends.request import TrendReq

        pt = TrendReq(hl="en-IN", tz=330, timeout=(8, 12))
        kws = ["smartwatch", "bluetooth speaker", "earbuds", "mini vacuum", "desk lamp"]
        pt.build_payload(kws, geo="IN", timeframe="now 7-d")
        df = pt.interest_over_time()
        if df.empty:
            return {}
        return {k: int(df[k].mean()) for k in kws if k in df.columns}
    except Exception as exc:
        print(f"[WARN] pytrends skipped (rate-limit/network): {exc}")
        return {}


class SystemBrain:
    """Internal Brain: remembers runs, learnings, directives, and quality baselines."""

    def __init__(self, path: Path = SYSTEM_BRAIN_PATH) -> None:
        self.path = path
        self.state: dict[str, Any] = load_json(
            path,
            default={
                "total_runs": 0,
                "winning_categories": {"Wearables": 1, "Audio Gadgets": 1},
                "active_directives": [
                    "Open with a sharp 0-2s pattern interrupt question.",
                    "Keep spoken Hinglish script concise (45-62 words) for 25-32s retention.",
                    "Never state unverified specs not present in Product Record.",
                ],
                "avg_trust_score": 10.0,
                "last_errors": [],
                "updated_at": "",
            },
        )

    def query_internal_focus(self) -> dict[str, Any]:
        """Return current internal priorities to guide RealWorldBrain sensing."""
        return {
            "total_runs": self.state.get("total_runs", 0),
            "top_categories": list(self.state.get("winning_categories", {}).keys()),
            "active_directives": self.state.get("active_directives", [])[-5:],
            "avg_trust_score": self.state.get("avg_trust_score", 10.0),
        }

    def apply_feedback(self, feedback_report: dict[str, Any]) -> None:
        """Persist Feedback Analyzer learnings back into internal long-term memory."""
        self.state["total_runs"] = int(self.state.get("total_runs", 0)) + 1
        cat = feedback_report.get("category")
        if cat:
            cats = self.state.setdefault("winning_categories", {})
            cats[cat] = int(cats.get(cat, 0)) + 1

        new_directives = feedback_report.get("next_run_directives", [])
        if new_directives:
            merged = list(dict.fromkeys(self.state.get("active_directives", []) + new_directives))
            self.state["active_directives"] = merged[-8:]

        prev_avg = float(self.state.get("avg_trust_score", 10.0))
        latest_score = float(feedback_report.get("trust_score", prev_avg))
        self.state["avg_trust_score"] = round((prev_avg * 0.7) + (latest_score * 0.3), 2)
        self.state["updated_at"] = datetime.now(timezone.utc).isoformat()
        save_json(self.path, self.state)


class RealWorldBrain:
    """External Brain: streams live real-world trends, news, and platform signals."""

    def __init__(self, path: Path = WORLD_BRAIN_PATH) -> None:
        self.path = path

    def sense_world(self, internal_focus: dict[str, Any]) -> dict[str, Any]:
        """Pull live real-world signals (cached 12h) aligned with SystemBrain focus."""
        cached = read_daily_cache("world_brain_live", max_age_hours=12)
        if cached:
            print("[BRAIN 2] RealWorldBrain: loaded 12h live datacenter snapshot.")
            return cached

        yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        snapshot = {
            "sensed_at_utc": datetime.now(timezone.utc).isoformat(),
            "focus_categories": internal_focus.get("top_categories", []),
            "youtube_india_trending": _fetch_youtube_india_gadgets(yt_key),
            "google_news_india_gadgets": _fetch_google_news_tech_india(),
            "google_trends_7d": _fetch_pytrends_india(),
        }
        save_json(self.path, snapshot)
        write_daily_cache("world_brain_live", snapshot)
        return snapshot


class DualBrainBus:
    """Continuous bidirectional communication bridge between SystemBrain and RealWorldBrain."""

    def __init__(self) -> None:
        self.system_brain = SystemBrain()
        self.world_brain = RealWorldBrain()

    def sync_before_run(self) -> dict[str, Any]:
        """Exchange state between Internal SystemBrain and External RealWorldBrain."""
        internal_msg = self.system_brain.query_internal_focus()
        world_msg = self.world_brain.sense_world(internal_msg)

        dialogue_entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "phase": "PRE_RUN_SYNC",
            "system_to_world": internal_msg,
            "world_to_system_counts": {
                "yt_videos": len(world_msg.get("youtube_india_trending", [])),
                "news_headlines": len(world_msg.get("google_news_india_gadgets", [])),
                "trends_terms": len(world_msg.get("google_trends_7d", {})),
            },
        }
        log = load_json(DIALOGUE_LOG_PATH, default=[])
        log.append(dialogue_entry)
        save_json(DIALOGUE_LOG_PATH, log[-30:])

        return {"internal": internal_msg, "world": world_msg}

    def sync_after_run(self, feedback_report: dict[str, Any]) -> None:
        """Commit Feedback Team insights into SystemBrain and log post-run dialogue."""
        self.system_brain.apply_feedback(feedback_report)
        log = load_json(DIALOGUE_LOG_PATH, default=[])
        log.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "phase": "POST_RUN_LEARNING",
                "directives_added": feedback_report.get("next_run_directives", []),
                "avg_trust_score": self.system_brain.state.get("avg_trust_score"),
            }
        )
        save_json(DIALOGUE_LOG_PATH, log[-30:])
