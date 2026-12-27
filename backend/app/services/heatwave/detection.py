"""IMD-aligned heatwave classification and consecutive-day persistence tracking."""
from __future__ import annotations

import math
from typing import Iterable, Optional

from app.services.heatwave.baseline import calculate_departure, get_region_type
from app.services.heatwave.schemas import (
    BaselineRecord,
    DailyTemperatureObservation,
    HeatwaveClassification,
    HeatwaveLabel,
    RegionType,
)
from app.utils import calculate_heat_index


def _evaluate_single_day_condition(
    *,
    region_type: RegionType,
    tmax_c: float,
    departure_c: Optional[float],
) -> tuple[Optional[str], list[str]]:
    """Determine if single-day IMD heatwave or severe heatwave criteria are met.

    Returns (raw_severity, triggered_rules) where raw_severity is one of:
    'Severe Heatwave', 'Heatwave', or None.
    """
    triggered: list[str] = []

    # 1. Absolute Tmax override applies strictly to plains regions regardless of normal departure.
    if region_type == "plains":
        if tmax_c >= 47.0:
            triggered.append("plains_absolute_tmax>=47C")
            return "Severe Heatwave Screening", triggered
        if tmax_c >= 45.0:
            triggered.append("plains_absolute_tmax>=45C")
            # Severe classification takes precedence if departure > 6.4 C.
            if departure_c is not None and departure_c > 6.4:
                triggered.append("departure>6.4C")
                return "Severe Heatwave Screening", triggered
            return "Heatwave Screening", triggered

    # 2. Departure-from-normal criteria require regional base floor + valid departure.
    base_floor = 37.0 if region_type == "coastal" else 40.0
    if tmax_c < base_floor:
        return None, triggered

    if departure_c is None:
        return None, triggered

    if departure_c > 6.4:
        triggered.append(f"{region_type}_floor>={base_floor:.0f}C")
        triggered.append("departure>6.4C")
        return "Severe Heatwave Screening", triggered

    if departure_c >= 4.5:
        triggered.append(f"{region_type}_floor>={base_floor:.0f}C")
        triggered.append("departure>=4.5C")
        return "Heatwave Screening", triggered

    return None, triggered


def classify_daily_heatwave(
    observation: DailyTemperatureObservation,
    baseline: Optional[BaselineRecord],
    *,
    prior_consecutive_days: int = 0,
) -> HeatwaveClassification:
    """Classify a single daily observation, enforcing fallback exclusion and persistence."""
    region_type = get_region_type(observation.district)
    is_provisional = True
    validation_status = "provisional_open_meteo_not_imd_validated"
    if baseline is not None and baseline.baseline_source == "imd_historical" and not baseline.is_provisional:
        is_provisional = False
        validation_status = "imd_historical_baseline"

    # Never classify synthetic fallback values.
    if observation.is_fallback or observation.source == "synthetic_fallback":
        return HeatwaveClassification(
            district=observation.district,
            observation_date=observation.observation_date,
            region_type=region_type,
            tmax_c=observation.tmax_c,
            normal_tmax_c=baseline.normal_tmax_c if baseline else None,
            departure_c=None,
            consecutive_days=0,
            classification="Excluded (Fallback Data)",
            criteria_triggered=["excluded_synthetic_fallback"],
            observation_source=observation.source,
            baseline_source=baseline.baseline_source if baseline else None,
            is_provisional=True,
            validation_status="excluded_synthetic_fallback",
        )

    # Require valid finite Tmax.
    if observation.tmax_c is None or not math.isfinite(observation.tmax_c):
        return HeatwaveClassification(
            district=observation.district,
            observation_date=observation.observation_date,
            region_type=region_type,
            tmax_c=None,
            normal_tmax_c=baseline.normal_tmax_c if baseline else None,
            departure_c=None,
            consecutive_days=0,
            classification="Insufficient Data",
            criteria_triggered=["missing_tmax"],
            observation_source=observation.source,
            baseline_source=baseline.baseline_source if baseline else None,
            is_provisional=is_provisional,
            validation_status=validation_status,
        )

    normal_tmax = baseline.normal_tmax_c if baseline else None
    departure = calculate_departure(observation.tmax_c, normal_tmax)

    # Require baseline for departure-dependent classification (unless plains absolute >= 45C).
    if departure is None and not (region_type == "plains" and observation.tmax_c >= 45.0):
        return HeatwaveClassification(
            district=observation.district,
            observation_date=observation.observation_date,
            region_type=region_type,
            tmax_c=observation.tmax_c,
            normal_tmax_c=normal_tmax,
            departure_c=None,
            consecutive_days=0,
            classification="Insufficient Data",
            criteria_triggered=["missing_historical_baseline"],
            observation_source=observation.source,
            baseline_source=baseline.baseline_source if baseline else None,
            is_provisional=is_provisional,
            validation_status=validation_status,
        )

    heat_index = (
        round(calculate_heat_index(observation.tmax_c, observation.humidity_pct), 2)
        if observation.humidity_pct is not None
        else None
    )

    raw_severity, triggered = _evaluate_single_day_condition(
        region_type=region_type,
        tmax_c=observation.tmax_c,
        departure_c=departure,
    )

    if raw_severity is None:
        return HeatwaveClassification(
            district=observation.district,
            observation_date=observation.observation_date,
            region_type=region_type,
            tmax_c=observation.tmax_c,
            normal_tmax_c=normal_tmax,
            departure_c=departure,
            heat_index_c=heat_index,
            consecutive_days=0,
            classification="Normal",
            criteria_triggered=[],
            observation_source=observation.source,
            baseline_source=baseline.baseline_source if baseline else None,
            is_provisional=is_provisional,
            validation_status=validation_status,
        )

    consecutive = prior_consecutive_days + 1
    label: HeatwaveLabel = (
        raw_severity  # type: ignore[assignment]
        if consecutive >= 2
        else "Screening Watch (Day 1)"
    )
    if consecutive >= 2:
        triggered.append(f"consecutive_days={consecutive}")
    else:
        triggered.append("single_day_pending_persistence")

    return HeatwaveClassification(
        district=observation.district,
        observation_date=observation.observation_date,
        region_type=region_type,
        tmax_c=observation.tmax_c,
        normal_tmax_c=normal_tmax,
        departure_c=departure,
        heat_index_c=heat_index,
        consecutive_days=consecutive,
        classification=label,
        criteria_triggered=triggered,
        observation_source=observation.source,
        baseline_source=baseline.baseline_source if baseline else None,
        is_provisional=is_provisional,
        validation_status=validation_status,
    )


def evaluate_district_series(
    observations: Iterable[DailyTemperatureObservation],
    baselines: dict[tuple[str, int, int], BaselineRecord],
) -> list[HeatwaveClassification]:
    """Evaluate a chronological series of observations for a district, tracking consecutive days."""
    ordered = sorted(observations, key=lambda item: item.observation_date)
    results: list[HeatwaveClassification] = []
    streak = 0
    previous_date = None

    for obs in ordered:
        if previous_date is not None and (obs.observation_date - previous_date).days != 1:
            streak = 0
        key = (obs.district.strip().casefold(), obs.observation_date.month, obs.observation_date.day)
        baseline = baselines.get(key)
        res = classify_daily_heatwave(obs, baseline, prior_consecutive_days=streak)
        streak = res.consecutive_days
        previous_date = obs.observation_date
        results.append(res)

    return results

