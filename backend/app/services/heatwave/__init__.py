"""Separate heatwave monitoring foundation (IMD criteria & provisional Open-Meteo support)."""
from app.services.heatwave.baseline import (
    COASTAL_DISTRICTS,
    DEFAULT_BASELINE_PATH,
    RegionType,
    calculate_departure,
    get_region_type,
    load_baseline_csv,
    validate_baseline_records,
)
from app.services.heatwave.detection import (
    classify_daily_heatwave,
    evaluate_district_series,
)
from app.services.heatwave.schemas import (
    BaselineRecord,
    DailyTemperatureObservation,
    HeatwaveClassification,
)

__all__ = [
    "COASTAL_DISTRICTS",
    "DEFAULT_BASELINE_PATH",
    "RegionType",
    "BaselineRecord",
    "DailyTemperatureObservation",
    "HeatwaveClassification",
    "calculate_departure",
    "get_region_type",
    "load_baseline_csv",
    "validate_baseline_records",
    "classify_daily_heatwave",
    "evaluate_district_series",
]

