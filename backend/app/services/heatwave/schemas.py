"""Schemas for the separate heatwave monitoring service."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field

RegionType = Literal["coastal", "plains"]
BaselineSource = Literal["imd_historical", "open_meteo_archive_provisional"]
HeatwaveLabel = Literal[
    "Normal",
    "Screening Watch (Day 1)",
    "Heatwave Screening",
    "Severe Heatwave Screening",
    "Insufficient Data",
    "Excluded (Fallback Data)",
]


class BaselineRecord(BaseModel):
    """Historical normal Tmax for a district and calendar day/month."""

    district: str = Field(min_length=1)
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    normal_tmax_c: float
    baseline_source: BaselineSource
    years_covered: Optional[int] = Field(default=None, ge=1)
    is_provisional: bool = True


class DailyTemperatureObservation(BaseModel):
    """Single-day temperature observation for heatwave evaluation."""

    district: str = Field(min_length=1)
    observation_date: date
    tmax_c: Optional[float] = None
    tmin_c: Optional[float] = None
    humidity_pct: Optional[float] = Field(default=None, ge=0, le=100)
    source: str = Field(min_length=1)
    is_fallback: bool = False


class HeatwaveClassification(BaseModel):
    """Structured district heatwave screening result with provenance and provisional flags."""

    indicator_name: str = "District Heatwave Screening Indicator (IMD-criteria-based)"
    screening_disclaimer: str = (
        "Single representative district coordinate screening only; "
        "not an official IMD subdivision heatwave declaration (which requires >=2 stations for >=2 consecutive days)."
    )
    district: str
    observation_date: date
    region_type: RegionType
    tmax_c: Optional[float] = None
    normal_tmax_c: Optional[float] = None
    departure_c: Optional[float] = None
    heat_index_c: Optional[float] = None
    consecutive_days: int = 0
    classification: HeatwaveLabel
    criteria_triggered: list[str] = Field(default_factory=list)
    observation_source: str
    baseline_source: Optional[str] = None
    is_provisional: bool = True
    validation_status: str = "provisional_open_meteo_not_imd_validated"

