"""Product Manager Agent: Selects winning Pending SKU and builds verified Product Brief."""

from typing import Any

from agents.llm_router import call_llm_json


def select_and_brief_product(
    pending_products: list[dict[str, Any]],
    ceo_directive: dict[str, Any],
    research_brief: dict[str, Any],
) -> dict[str, Any]:
    """Score Pending products against Research & CEO goals and return verified spec brief."""
    if not pending_products:
        raise ValueError("Product Manager: No Pending products available.")

    candidates = [
        {
            "index": idx,
            "Product_Name": p["Product_Name"],
            "Category": p.get("Category", ""),
            "Price": p.get("Price", ""),
        }
        for idx, p in enumerate(pending_products)
    ]

    prompt = f"""You are the Product Manager at an Indian Affiliate Studio.
Choose the best Pending product today and prepare a strictly factual Product Brief.

Candidates: {candidates}
CEO Priority Categories: {ceo_directive.get("priority_categories", [])}
Research Team Top Demand Category: {research_brief.get("top_demand_category", "")}
Hot Pain Points: {research_brief.get("hot_buyer_pain_points", [])}

Output strictly valid JSON:
{{
  "selected_index": <int>,
  "trend_score": <number 1-10>,
  "target_buyer": "<short persona>",
  "hook_badge_text": "<2-4 uppercase words max for video top banner, e.g. TRENDING SMART TECH>",
  "trending_angle": "<1 short Hinglish angle>",
  "verified_claims_only": ["<only facts directly supported by product name/category/price>"]
}}"""

    try:
        res = call_llm_json(prompt, temperature=0.3)
        idx = int(res.get("selected_index", 0))
        if not (0 <= idx < len(pending_products)):
            idx = 0
        chosen = pending_products[idx]
        return {
            "product": chosen,
            "trend_score": float(res.get("trend_score", 8.5)),
            "target_buyer": str(res.get("target_buyer", "Young Indian professionals & students")),
            "hook_badge_text": str(res.get("hook_badge_text", "TRENDING SMART PICK"))[:26].upper(),
            "trending_angle": str(res.get("trending_angle", "Daily smart convenience at budget price")),
            "verified_claims_only": list(res.get("verified_claims_only", [])),
        }
    except Exception as exc:
        print(f"[WARN] Product Manager fallback to first pending SKU: {exc}")
        chosen = pending_products[0]
        return {
            "product": chosen,
            "trend_score": 8.0,
            "target_buyer": "Budget Indian tech buyers",
            "hook_badge_text": "TRENDING SMART PICK",
            "trending_angle": "High-value daily upgrade",
            "verified_claims_only": [chosen["Product_Name"], f"Price ₹{chosen['Price']}"],
        }
