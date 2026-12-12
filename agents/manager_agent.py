"""Manager Agent: Coordinates Creative <-> Supervisor QA loops and task retries."""

from typing import Any

from agents.script_agent import generate_psychology_script
from agents.supervisor_agent import audit_script_compliance


def manage_script_production(
    product_brief: dict[str, Any],
    research_brief: dict[str, Any],
    insights: dict[str, Any],
    ceo_directive: dict[str, Any],
    max_rewrites: int = 2,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run Script Writer <-> Supervisor Fact-Check loop until trust threshold passes."""
    product = product_brief["product"]
    min_trust = float(ceo_directive.get("min_trust_score", 8.0))
    enriched_insights = {
        **insights,
        "research_hooks": research_brief.get("hook_hypotheses", []),
        "pain_points": research_brief.get("hot_buyer_pain_points", []),
        "active_learnings": ceo_directive.get("active_learnings", []),
    }

    feedback = ""
    script_data: dict[str, Any] = {}
    audit: dict[str, Any] = {}

    for attempt in range(1, max_rewrites + 2):
        script_data = generate_psychology_script(
            product, product_brief, enriched_insights, feedback
        )
        audit = audit_script_compliance(product, script_data, min_trust=min_trust)
        print(
            f"[SUPERVISOR] Fact-Check attempt {attempt}: "
            f"status={audit['status']}, score={audit['trust_score']}/10"
        )
        if audit["status"] == "PASS":
            return script_data, audit
        issues_str = "; ".join(audit.get("issues", []))
        feedback = f"{audit.get('fix_instruction', '')} Issues: {issues_str}".strip()

    print("[WARN] Manager: Max script rewrites reached; proceeding with best revision.")
    return script_data, audit
