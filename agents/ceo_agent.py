"""Executive Layer: CEO Agent sets daily strategic goals from Dual-Brain sync."""

from typing import Any


def set_daily_directive(
    dual_brain_state: dict[str, Any], insights: dict[str, Any]
) -> dict[str, Any]:
    """Produce today's strategic campaign brief without burning an extra LLM call."""
    internal = dual_brain_state.get("internal", {})
    world = dual_brain_state.get("world", {})

    top_cats = internal.get("top_categories", ["Wearables", "Audio Gadgets"])
    directives = internal.get("active_directives", [])

    return {
        "mission": "Maximize high-trust affiliate conversion on Indian short-form video.",
        "priority_categories": top_cats,
        "min_trust_score": 8.0,
        "target_duration_sec": "25-32s",
        "publish_slot_ist": insights.get("optimal_publish_ist", "19:00"),
        "world_signals_available": (
            len(world.get("youtube_india_trending", []))
            + len(world.get("google_news_india_gadgets", []))
        ),
        "active_learnings": directives,
    }
