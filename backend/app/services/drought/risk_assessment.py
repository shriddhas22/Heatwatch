"""Rule-based drought-risk baseline; this is not a trained ML prediction."""
from __future__ import annotations

from typing import Any


def assess(record: dict[str, Any]) -> dict[str, Any]:
    indicators: dict[str, Any] = {}
    score = 0
    evidence = []
    deficit = record.get("rainfall_deficit_pct")
    if deficit is not None:
        indicators["rainfall_deficit_pct"] = deficit
        if deficit <= -50:
            score += 2
            evidence.append("rainfall deficit is at least 50% below the supplied normal")
        elif deficit <= -25:
            score += 1
            evidence.append("rainfall deficit is between 25% and 50% below the supplied normal")
    if record.get("soil_moisture_anomaly") is not None:
        value = record["soil_moisture_anomaly"]
        indicators["soil_moisture_anomaly"] = value
        if value <= -2:
            score += 2
            evidence.append("soil-moisture anomaly is at or below -2")
        elif value < 0:
            score += 1
            evidence.append("soil-moisture anomaly is negative")
    if record.get("ndvi_anomaly") is not None:
        value = record["ndvi_anomaly"]
        indicators["ndvi_anomaly"] = value
        if value <= -0.2:
            score += 1
            evidence.append("NDVI anomaly is at or below -0.2")
    category = "No assessment" if not indicators else ("High" if score >= 3 else "Watch" if score >= 1 else "Low")
    return {
        "region_id": record.get("region_id"),
        "observation_date": record.get("observation_date"),
        "category": category,
        "score": score if indicators else None,
        "method": "transparent-rule-baseline",
        "indicators": indicators,
        "evidence": evidence,
        "limitations": ["Rules are not validated drought declarations or future forecasts.", "An environmental anomaly is not by itself a drought classification."] if indicators else ["Required drought indicators are unavailable."],
    }
