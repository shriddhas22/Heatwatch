"""Tests for the separate heatwave monitoring foundation."""
from __future__ import annotations

from datetime import date

import pytest

from app.services.heatwave import (
    BaselineRecord,
    DailyTemperatureObservation,
    calculate_departure,
    classify_daily_heatwave,
    evaluate_district_series,
    get_region_type,
    validate_baseline_records,
)


def _baseline(district: str, month: int, day: int, normal: float, source: str = "open_meteo_archive_provisional") -> BaselineRecord:
    return BaselineRecord(
        district=district,
        month=month,
        day=day,
        normal_tmax_c=normal,
        baseline_source=source,  # type: ignore[arg-type]
        years_covered=10,
        is_provisional=(source != "imd_historical"),
    )


def test_temperature_departure_calculations():
    assert calculate_departure(42.5, 37.8) == 4.7
    assert calculate_departure(35.0, 36.2) == -1.2
    assert calculate_departure(None, 36.0) is None
    assert calculate_departure(40.0, None) is None
    assert calculate_departure(float("nan"), 36.0) is None


def test_regional_thresholds_plains_vs_coastal():
    assert get_region_type("Nagpur") == "plains"
    assert get_region_type("Pune") == "plains"
    assert get_region_type("Mumbai") == "coastal"
    assert get_region_type("Ratnagiri") == "coastal"

    # Coastal: 38.0 C with +5.0 C departure meets coastal floor (>= 37 C) and >= 4.5 C departure
    coastal_base = _baseline("Mumbai", 5, 10, 33.0)
    coastal_obs = DailyTemperatureObservation(
        district="Mumbai",
        observation_date=date(2026, 5, 10),
        tmax_c=38.0,
        source="open_meteo_live",
        is_fallback=False,
    )
    coastal_res = classify_daily_heatwave(coastal_obs, coastal_base, prior_consecutive_days=1)
    assert coastal_res.region_type == "coastal"
    assert coastal_res.classification == "Heatwave Screening"
    assert coastal_res.indicator_name == "District Heatwave Screening Indicator (IMD-criteria-based)"
    assert "not an official IMD subdivision heatwave declaration" in coastal_res.screening_disclaimer
    assert coastal_res.is_provisional is True

    # Coastal: 45.0 C with only +3.0 C departure must NOT trigger plains absolute override
    coastal_high_no_dep = classify_daily_heatwave(
        DailyTemperatureObservation(district="Mumbai", observation_date=date(2026, 5, 10), tmax_c=45.0, source="open_meteo_live"),
        _baseline("Mumbai", 5, 10, 42.0),
        prior_consecutive_days=1,
    )
    assert coastal_high_no_dep.classification == "Normal"

    # Plains: 38.0 C with +5.0 C departure does NOT meet plains floor (>= 40 C)
    plains_base = _baseline("Nagpur", 5, 10, 33.0)
    plains_obs = DailyTemperatureObservation(
        district="Nagpur",
        observation_date=date(2026, 5, 10),
        tmax_c=38.0,
        source="open_meteo_live",
        is_fallback=False,
    )
    plains_res = classify_daily_heatwave(plains_obs, plains_base, prior_consecutive_days=1)
    assert plains_res.region_type == "plains"
    assert plains_res.classification == "Normal"

    # Plains: 45.0 C with > 6.4 C departure -> Severe takes precedence over ordinary Heatwave
    plains_severe_precedence = classify_daily_heatwave(
        DailyTemperatureObservation(district="Nagpur", observation_date=date(2026, 5, 11), tmax_c=45.2, source="open_meteo_live"),
        _baseline("Nagpur", 5, 11, 38.0),
        prior_consecutive_days=1,
    )
    assert plains_severe_precedence.classification == "Severe Heatwave Screening"

    # Plains absolute override (>= 45 C Heatwave Screening, >= 47 C Severe Heatwave Screening)
    hot_obs = DailyTemperatureObservation(
        district="Nagpur",
        observation_date=date(2026, 5, 11),
        tmax_c=47.2,
        source="open_meteo_live",
        is_fallback=False,
    )
    severe_res = classify_daily_heatwave(hot_obs, None, prior_consecutive_days=1)
    assert severe_res.classification == "Severe Heatwave Screening"
    assert "plains_absolute_tmax>=47C" in severe_res.criteria_triggered


def test_consecutive_day_persistence_and_gap_reset():
    baselines = validate_baseline_records(
        [
            _baseline("Akola", 5, 1, 39.0),
            _baseline("Akola", 5, 2, 39.0),
            _baseline("Akola", 5, 4, 39.0),
        ]
    )
    series = [
        # Day 1: meets >= 40C and +5.0C departure -> Day 1 Watch
        DailyTemperatureObservation(district="Akola", observation_date=date(2026, 5, 1), tmax_c=44.0, source="open_meteo_live"),
        # Day 2: consecutive day -> Heatwave
        DailyTemperatureObservation(district="Akola", observation_date=date(2026, 5, 2), tmax_c=44.2, source="open_meteo_live"),
        # Day 4 (gap on May 3): streak resets -> Day 1 Watch, Severe criteria (> 6.4C) still waits for Day 2
        DailyTemperatureObservation(district="Akola", observation_date=date(2026, 5, 4), tmax_c=46.0, source="open_meteo_live"),
    ]
    results = evaluate_district_series(series, baselines)
    assert [r.classification for r in results] == [
        "Screening Watch (Day 1)",
        "Heatwave Screening",
        "Screening Watch (Day 1)",
    ]
    assert [r.consecutive_days for r in results] == [1, 2, 1]


def test_missing_observations_and_missing_baseline():
    base = _baseline("Pune", 4, 15, 37.0)
    missing_tmax = DailyTemperatureObservation(
        district="Pune",
        observation_date=date(2026, 4, 15),
        tmax_c=None,
        source="open_meteo_live",
    )
    res_missing = classify_daily_heatwave(missing_tmax, base, prior_consecutive_days=2)
    assert res_missing.classification == "Insufficient Data"
    assert res_missing.consecutive_days == 0
    assert "missing_tmax" in res_missing.criteria_triggered

    obs_no_base = DailyTemperatureObservation(
        district="Pune",
        observation_date=date(2026, 4, 15),
        tmax_c=41.5,
        source="open_meteo_live",
    )
    res_no_base = classify_daily_heatwave(obs_no_base, None, prior_consecutive_days=2)
    assert res_no_base.classification == "Insufficient Data"
    assert "missing_historical_baseline" in res_no_base.criteria_triggered


def test_fallback_data_excluded_from_classification():
    base = _baseline("Nagpur", 5, 20, 40.0)
    fallback_obs = DailyTemperatureObservation(
        district="Nagpur",
        observation_date=date(2026, 5, 20),
        tmax_c=48.0,
        source="synthetic_fallback",
        is_fallback=True,
    )
    res = classify_daily_heatwave(fallback_obs, base, prior_consecutive_days=3)
    assert res.classification == "Excluded (Fallback Data)"
    assert res.consecutive_days == 0
    assert res.validation_status == "excluded_synthetic_fallback"


def test_historical_baseline_validation():
    with pytest.raises(ValueError, match="At least one valid baseline"):
        validate_baseline_records([])

    with pytest.raises(ValueError, match="must be marked is_provisional=True"):
        validate_baseline_records(
            [
                BaselineRecord(
                    district="Pune",
                    month=5,
                    day=1,
                    normal_tmax_c=38.0,
                    baseline_source="open_meteo_archive_provisional",
                    is_provisional=False,
                )
            ]
        )

    with pytest.raises(ValueError, match="Duplicate baseline"):
        validate_baseline_records([_baseline("Pune", 5, 1, 38.0), _baseline("Pune", 5, 1, 38.5)])

