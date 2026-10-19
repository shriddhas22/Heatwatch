"""Evidence-grounded deterministic explanation fallback."""
from __future__ import annotations


def explain(assessment: dict, passages: list[dict]) -> dict:
    if not passages:
        return {"text": "No indexed authoritative document matched this question. The structured assessment is available, but an evidence-grounded explanation cannot be generated.", "sources": [], "generator": "deterministic-no-evidence-fallback"}
    return {"text": f"{assessment.get('region_id')} has a {assessment.get('category')} rule-based assessment for {assessment.get('observation_date')}. The assessment uses supplied environmental indicators and does not replace an official drought declaration. Retrieved documents are supporting context only.", "sources": [{"title": item["title"], "source_url": item["source_url"]} for item in passages], "generator": "deterministic-evidence-fallback"}
