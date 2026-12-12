"""Research Team Agent: Deep market, competitor hook, and pain-point intelligence."""

from typing import Any

from agents.llm_router import call_llm_json
from agents.utils import read_daily_cache, write_daily_cache


def run_market_research(
    dual_brain_state: dict[str, Any], insights: dict[str, Any]
) -> dict[str, Any]:
    """Synthesize live world feeds into actionable viral hooks and buyer pain points."""
    cached = read_daily_cache("research_brief", max_age_hours=12)
    if cached:
        print("[RESEARCH TEAM] Loaded 12h cached market research brief.")
        return cached

    world = dual_brain_state.get("world", {})
    yt_titles = [v.get("title", "") for v in world.get("youtube_india_trending", [])]
    news_titles = world.get("google_news_india_gadgets", [])
    trends_map = world.get("google_trends_7d", {})

    prompt = f"""You are the Head of Market Research for an Indian Tech Affiliate Studio.
Analyze today's live real-world feeds and extract high-converting short-video insights.

Live Data:
- YouTube India Trending Gadget Videos: {yt_titles}
- Google News India Tech Headlines: {news_titles}
- Google Trends 7-Day Interest: {trends_map}
- Historical Best Hook Style: {insights.get("best_hook_style", "Pain-point pattern interrupt")}

Output strictly valid JSON:
{{
  "hot_buyer_pain_points": ["<pain point 1>", "<pain point 2>", "<pain point 3>"],
  "hook_hypotheses": ["<0-2s Hinglish hook idea 1>", "<hook idea 2>", "<hook idea 3>"],
  "top_demand_category": "<category name>",
  "research_summary": "<2-sentence market intelligence summary>"
}}"""

    try:
        research = call_llm_json(prompt, temperature=0.4)
        write_daily_cache("research_brief", research)
        return research
    except Exception as exc:
        print(f"[WARN] Research Team fallback brief used: {exc}")
        return {
            "hot_buyer_pain_points": [
                "Missing calls/messages while phone is in pocket or bag",
                "Low speaker volume or distortion outdoors",
                "Overpaying for branded gadgets vs smart value picks",
            ],
            "hook_hypotheses": [
                "Har baar call ke liye pocket se phone nikalna band karo!",
                "Sirf ek pizza ki keemat mein ye smart upgrade dekha kya?",
                "Saste gadgets par paise barbad karna aaj hi band karo.",
            ],
            "top_demand_category": insights.get("best_category", "Wearables"),
            "research_summary": "Budget Indian buyers respond strongly to daily time-saving and value-for-money hooks.",
        }
