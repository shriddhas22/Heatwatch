"""Heatwave Screening API routes (separate from rainfall anomaly pipeline)."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException

from app.services.heatwave import (
    DEFAULT_BASELINE_PATH,
    BaselineRecord,
    DailyTemperatureObservation,
    classify_daily_heatwave,
    evaluate_district_series,
    load_baseline_csv,
)
from app.services.weather_service import (
    get_maharashtra_district_daily_tmax,
    get_maharashtra_district_weather,
)

router = APIRouter(prefix="/api/heatwave", tags=["Heatwave Screening"])

INDICATOR_NAME = "District Heatwave Screening Indicator (IMD-criteria-based)"
SCREENING_DISCLAIMER = (
    "Single representative district coordinate screening using a provisional Open-Meteo Archive "
    "(1991-2020) baseline; not an official IMD subdivision heatwave declaration."
)
METADATA_PATH = DEFAULT_BASELINE_PATH.with_suffix(".metadata.json")

_baseline_cache: dict[tuple[str, int, int], BaselineRecord] | None = None


def get_baseline_index() -> dict[tuple[str, int, int], BaselineRecord]:
    """Load the provisional baseline once into memory when available."""
    global _baseline_cache
    if _baseline_cache is None and DEFAULT_BASELINE_PATH.is_file():
        _baseline_cache = load_baseline_csv(DEFAULT_BASELINE_PATH)
    return _baseline_cache or {}


def _load_baseline_metadata() -> dict[str, Any]:
    if not METADATA_PATH.is_file():
        return {}
    return json.loads(METADATA_PATH.read_text(encoding="utf-8"))


@router.get("/health")
def heatwave_health() -> dict[str, Any]:
    baseline = get_baseline_index()
    metadata = _load_baseline_metadata()
    return {
        "status": "ok",
        "indicator_name": INDICATOR_NAME,
        "screening_disclaimer": SCREENING_DISCLAIMER,
        "baseline_loaded": bool(baseline),
        "baseline_records": len(baseline),
        "baseline_source": metadata.get("baseline_source", "open_meteo_archive_provisional"),
        "is_provisional": True,
        "official_imd_normal": False,
        "reference_period": metadata.get("reference_period"),
    }


@router.get("/baseline/{district}")
def district_baseline(district: str) -> dict[str, Any]:
    baseline = get_baseline_index()
    if not baseline:
        raise HTTPException(status_code=503, detail="Provisional heatwave baseline is not loaded")
    key_district = district.strip().casefold()
    rows = [
        {
            "month": rec.month,
            "day": rec.day,
            "normal_tmax_c": rec.normal_tmax_c,
            "years_covered": rec.years_covered,
        }
        for (dist, _, _), rec in sorted(baseline.items(), key=lambda item: (item[0][1], item[0][2]))
        if dist == key_district
    ]
    if not rows:
        raise HTTPException(status_code=404, detail="District not found in provisional baseline")
    return {
        "district": district,
        "baseline_source": "open_meteo_archive_provisional",
        "is_provisional": True,
        "official_imd_normal": False,
        "days": rows,
    }


@router.get("/districts")
def screen_maharashtra_districts() -> dict[str, Any]:
    """Screen all 36 Maharashtra districts using 3-day daily Tmax against the provisional 1991-2020 baseline."""
    baseline = get_baseline_index()
    daily_payload = get_maharashtra_district_daily_tmax()
    live_payload = get_maharashtra_district_weather()
    live_by_district = {
        item["district"].strip().casefold(): item
        for item in live_payload.get("districts", [])
        if item.get("district")
    }
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    results: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    for entry in daily_payload.get("districts", []):
        district_name = entry["district"]
        is_fallback = bool(entry.get("is_fallback", False))
        source = entry.get("source", "open_meteo_forecast_daily")
        live_entry = live_by_district.get(district_name.strip().casefold(), {})
        humidity_pct = live_entry.get("humidity") if not live_entry.get("is_fallback") else None

        series: list[DailyTemperatureObservation] = []
        for day_item in entry.get("daily", []):
            raw_date = day_item.get("date")
            if not isinstance(raw_date, str):
                continue
            try:
                obs_date = date.fromisoformat(raw_date[:10])
            except ValueError:
                continue
            series.append(
                DailyTemperatureObservation(
                    district=district_name,
                    observation_date=obs_date,
                    tmax_c=day_item.get("tmax_c"),
                    humidity_pct=humidity_pct if obs_date == today_ist else None,
                    source=source,
                    is_fallback=is_fallback,
                )
            )

        if series:
            evaluated = evaluate_district_series(series, baseline)
            classified = evaluated[-1]
        else:
            fallback_obs = DailyTemperatureObservation(
                district=district_name,
                observation_date=today_ist,
                tmax_c=None,
                source=source,
                is_fallback=is_fallback,
            )
            rec = baseline.get((district_name.strip().casefold(), today_ist.month, today_ist.day))
            classified = classify_daily_heatwave(fallback_obs, rec, prior_consecutive_days=0)

        counts[classified.classification] = counts.get(classified.classification, 0) + 1
        results.append(
            {
                **classified.model_dump(mode="json"),
                "latitude": entry.get("latitude"),
                "longitude": entry.get("longitude"),
                "current_temperature_c": live_entry.get("temperature"),
                "apparent_temperature_c": live_entry.get("apparent_temperature"),
                "humidity_pct": live_entry.get("humidity"),
                "wind_speed_kmh": live_entry.get("wind_speed"),
                "is_fallback": is_fallback,
            }
        )

    return {
        "indicator_name": INDICATOR_NAME,
        "screening_disclaimer": SCREENING_DISCLAIMER,
        "observation_basis": "daily_temperature_2m_max_representative_coordinate",
        "baseline_source": "open_meteo_archive_provisional" if baseline else None,
        "is_provisional": True,
        "official_imd_normal": False,
        "weather_source": daily_payload.get("source"),
        "is_fallback": daily_payload.get("is_fallback", False),
        "has_fallback": daily_payload.get("has_fallback", False),
        "summary_counts": counts,
        "districts": results,
    }

