"""Agent 1: India gadget trend analysis and Pending product prioritization."""

import os
from typing import Any

import requests

from agents.llm_router import call_llm_json
from agents.utils import read_daily_cache, write_daily_cache


def _fetch_youtube_gadget_trends(api_key: str) -> list[str]:
    """Query YouTube Data API v3 for popular recent Indian gadget videos."""
    if not api_key:
        return []
    titles: list[str] = []
    for query in ("trending tech gadgets India shorts", "useful gadgets under 1500 India"):
        try:
            resp = requests.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "regionCode": "IN",
                    "order": "viewCount",
                    "maxResults": 5,
                    "key": api_key,
                },
                timeout=15,
            )
            if resp.status_code == 200:
                for item in resp.json().get("items", []):
                    title = item.get("snippet", {}).get("title", "").strip()
                    if title:
                        titles.append(title)
        except Exception as exc:
            print(f"[WARN] YouTube trend search skipped: {exc}")
    return titles[:8]


def _fetch_pytrends_signals(keywords: list[str]) -> dict[str, int]:
    """Fetch relative Google Trends India scores; degrade gracefully on rate limits."""
    if not keywords:
        return {}
    try:
        from pytrends.request import TrendReq

        pytrends = TrendReq(hl="en-IN", tz=330, timeout=(8, 15))
        pytrends.build_payload(keywords[:5], geo="IN", timeframe="now 7-d")
        df = pytrends.interest_over_time()
        if df.empty:
            return {}
        return {kw: int(df[kw].mean()) for kw in keywords[:5] if kw in df.columns}
    except Exception as exc:
        print(f"[WARN] Google Trends (pytrends) unavailable, using YouTube/LLM signals: {exc}")
        return {}


def gather_india_trends() -> dict[str, Any]:
    """Collect and cache daily India gadget trends for 24 hours."""
    cached = read_daily_cache("india_trends", max_age_hours=24)
    if cached:
        print("[INFO] Trend Agent: loaded 24h cached India trend signals.")
        return cached

    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    yt_titles = _fetch_youtube_gadget_trends(yt_key)
    py_scores = _fetch_pytrends_signals(["smartwatch", "bluetooth speaker", "mini vacuum", "desk lamp"])

    data = {
        "youtube_trending_titles": yt_titles,
        "google_trends_7d_avg": py_scores,
    }
    write_daily_cache("india_trends", data)
    return data


def select_best_product(
    pending_products: list[dict[str, Any]],
    insights: dict[str, Any],
) -> dict[str, Any]:
    """Score Pending products against live trends and insights, returning the top pick."""
    if not pending_products:
        raise ValueError("No Pending products available.")

    trends = gather_india_trends()
    candidates = [
        {
            "index": idx,
            "Product_Name": p["Product_Name"],
            "Category": p.get("Category", ""),
            "Price": p.get("Price", ""),
        }
        for idx, p in enumerate(pending_products)
    ]

    prompt = f"""You are an Indian e-commerce Trend Analyst.
Pick the single best Pending product to promote today based on India trends and past channel insights.

Pending Candidates:
{candidates}

India Market Signals:
- YouTube Trending Gadget Titles: {trends.get("youtube_trending_titles", [])}
- Google Trends 7d Avg: {trends.get("google_trends_7d_avg", {})}
- Channel Best Performing Category: {insights.get("best_category", "Wearables")}

Output strictly valid JSON:
{{
  "selected_index": <integer index from candidates>,
  "trend_score": <number 1 to 10>,
  "trending_angle": "<short Hinglish angle connecting product to current demand>",
  "reason": "<1 sentence explanation>"
}}"""

    try:
        result = call_llm_json(prompt, temperature=0.3)
        idx = int(result.get("selected_index", 0))
        if not (0 <= idx < len(pending_products)):
            idx = 0
        return {
            "product": pending_products[idx],
            "trend_score": float(result.get("trend_score", 8.0)),
            "trending_angle": str(result.get("trending_angle", "Daily productivity & smart lifestyle upgrade")),
            "reason": str(result.get("reason", "Strong impulse-buy fit under ₹1500.")),
        }
    except Exception as exc:
        print(f"[WARN] Trend LLM scoring fallback to first pending product: {exc}")
        return {
            "product": pending_products[0],
            "trend_score": 7.5,
            "trending_angle": "Everyday smart upgrade at budget price",
            "reason": "Fallback first pending item.",
        }
