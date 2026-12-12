"""Feedback & Self-Improvement Team Agent: Evaluates run quality and updates SystemBrain."""

from typing import Any

from agents.llm_router import call_llm_json


def evaluate_and_learn(
    summary: dict[str, Any],
    media_qa: dict[str, Any],
    research_brief: dict[str, Any],
    insights: dict[str, Any],
) -> dict[str, Any]:
    """Analyze run outcomes and generate actionable directives for future runs."""
    prompt = f"""You are the Lead Feedback & Quality Improvement Analyst for an AI Affiliate Video Studio.
Review today's production & market metrics and generate 1-2 concrete improvements for the next run.

Run Summary:
- Product: {summary.get("product")} ({summary.get("category")})
- Trend Score: {summary.get("trend_score")}/10
- Fact-Check Trust Score: {summary.get("trust_score")}/10
- Video QA: duration={media_qa.get("duration_sec")}s, size={media_qa.get("size_mb")}MB, passed={media_qa.get("passed")}
- Historical Total Views: {insights.get("total_views", 0)} across {insights.get("total_posted", 0)} posts
- Research Summary: {research_brief.get("research_summary", "")}

Output strictly valid JSON:
{{
  "quality_grade": "A" | "B" | "C",
  "what_worked": "<1 concise observation>",
  "next_run_directives": ["<concrete actionable directive 1>", "<directive 2>"]
}}"""

    try:
        fb = call_llm_json(prompt, temperature=0.3)
        return {
            "category": summary.get("category", ""),
            "trust_score": summary.get("trust_score", 8.0),
            "quality_grade": str(fb.get("quality_grade", "A")),
            "what_worked": str(fb.get("what_worked", "High-trust compliant Hinglish script.")),
            "next_run_directives": [str(d).strip() for d in fb.get("next_run_directives", [])][:2],
        }
    except Exception as exc:
        print(f"[WARN] Feedback Analyzer fallback: {exc}")
        directives = []
        if float(media_qa.get("duration_sec", 30)) > 34:
            directives.append("Tighten spoken_script closer to 45-55 words for snappier sub-32s Reels.")
        return {
            "category": summary.get("category", ""),
            "trust_score": summary.get("trust_score", 8.0),
            "quality_grade": "A" if media_qa.get("passed") else "B",
            "what_worked": "Pipeline completed cleanly with zero broken assets.",
            "next_run_directives": directives,
        }
