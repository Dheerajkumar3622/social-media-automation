"""Agent 4: Strict Fact-Checker & Brand Safety Guardrail."""

from typing import Any

from agents.llm_router import call_llm_json

FACT_CHECK_PROMPT = """You are a strict Fact-Checker & Brand Compliance Auditor for an Indian affiliate media channel.
Verify the ad script against the actual product record to protect channel credibility.

Actual Product Record:
- Name: {product_name}
- Category: {category}
- Price: ₹{price}

Generated Ad Copy:
- Spoken Script: "{spoken_script}"
- Caption: "{caption}"

Check these 3 strict rules:
1. No unverified or exaggerated claims (e.g., "doctor approved", "lifetime guarantee", "100% unbreakable", "world's best", battery days/IP ratings not present in product record).
2. Price (₹{price}) and product name/type match the product record accurately.
3. Complies with YouTube Shorts & Instagram affiliate policies (no misleading financial/health promises or spam).

Output strictly valid JSON:
{{
  "trust_score": <number 0 to 10>,
  "status": "PASS" or "FAIL",
  "issues": ["<issue if any>"],
  "fix_instruction": "<specific rewrite instruction if FAIL, else empty string>"
}}"""


def verify_script(product: dict[str, Any], script_data: dict[str, Any]) -> dict[str, Any]:
    """Audit script accuracy and return trust score (PASS requires trust_score >= 8)."""
    prompt = FACT_CHECK_PROMPT.format(
        product_name=product["Product_Name"],
        category=product.get("Category", "Gadgets"),
        price=product["Price"],
        spoken_script=script_data["spoken_script"],
        caption=script_data.get("caption", ""),
    )

    audit = call_llm_json(prompt, temperature=0.1)
    score = float(audit.get("trust_score", 0))
    status = "PASS" if (str(audit.get("status", "")).upper() == "PASS" and score >= 8.0) else "FAIL"

    return {
        "trust_score": score,
        "status": status,
        "issues": list(audit.get("issues", [])),
        "fix_instruction": str(audit.get("fix_instruction", "")).strip(),
    }
