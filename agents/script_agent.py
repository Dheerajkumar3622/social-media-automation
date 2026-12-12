"""Agent 3: Behavioral psychology Hinglish PAS ad scriptwriter."""

import re
from typing import Any

from agents.llm_router import call_llm_json

PSYCHOLOGY_PROMPT = """Tum ek elite Indian direct-response video ad copywriter ho.
Product: {product_name}
Category: {category}
Price: ₹{price}
Trending Angle: {trending_angle}
Best Performing Hook Style: {hook_style}
Research Hook Ideas: {research_hooks}
Buyer Pain Points: {pain_points}
Self-Improvement Directives: {active_learnings}
{feedback_block}

25-30 second ka ek viral Hinglish Reel/Short script likho jo 4 human psychology triggers use kare:
1. Hook (0-2 sec — Pattern Interrupt): Rozmarra ki ek relatable frustration par seedha attack karo.
2. Agitate (2-8 sec — Loss Aversion): Viewer ko feel karao ki bina is solution ke unka waqt, paisa, ya comfort kaise waste ho raha hai.
3. Solution (8-18 sec — Specific Benefit): Product introduce karo aur sirf 2 concrete, realistic benefits batao (bina kisi fake ya exaggerated claim ke).
4. Value Anchor & FOMO (18-24 sec): Price (₹{price}) ko smart daily comparison se frame karo aur honest urgency do.
5. Direct CTA (24-30 sec): Seedha bolo "Link chahiye toh comment mein LINK likho, seedha DM mein bhej dunga."

Strict Rules:
- spoken_script sirf bolne layak clean Hinglish dialogue hona chahiye (no stage directions, emojis, asterisks, or brackets).
- Target length: 45 se 62 words (25-30 sec voiceover).
- Koi bhi fake medical, warranty, ya unverified claim mat likhna.
- Output strictly valid JSON:
{{
  "spoken_script": "<dialogue>",
  "caption": "<1 punchy viral caption>",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5"]
}}"""


def clean_spoken_script(text: str) -> str:
    """Strip any stray stage directions or markdown symbols from spoken copy."""
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)
    text = re.sub(r"[*_`#]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def generate_psychology_script(
    product: dict[str, Any],
    trend_info: dict[str, Any],
    insights: dict[str, Any],
    audit_feedback: str = "",
) -> dict[str, Any]:
    """Generate a psychology-driven Hinglish sales script, optionally incorporating fact-check feedback."""
    feedback_block = (
        f"\nCRITICAL REWRITE FEEDBACK FROM FACT-CHECKER (fix all issues):\n{audit_feedback}\n"
        if audit_feedback
        else ""
    )
    prompt = PSYCHOLOGY_PROMPT.format(
        product_name=product["Product_Name"],
        category=product.get("Category", "Gadgets"),
        price=product["Price"],
        trending_angle=trend_info.get("trending_angle", "Smart everyday upgrade"),
        hook_style=insights.get("best_hook_style", "Pain-point pattern interrupt"),
        research_hooks=insights.get("research_hooks", [])[:2],
        pain_points=insights.get("pain_points", [])[:2],
        active_learnings=insights.get("active_learnings", [])[:3],
        feedback_block=feedback_block,
    )

    data = call_llm_json(prompt, temperature=0.8)
    spoken = clean_spoken_script(str(data.get("spoken_script", "")))
    if not spoken:
        raise ValueError("Script Agent produced empty spoken_script")

    return {
        "spoken_script": spoken,
        "caption": str(data.get("caption", product["Product_Name"])).strip(),
        "hashtags": [str(t).strip() for t in data.get("hashtags", [])][:5],
    }
