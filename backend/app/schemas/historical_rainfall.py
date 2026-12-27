"""Pydantic response schemas for Historical IMD RF25 Rainfall Analytics API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SourceMetadataResponse(BaseModel):
    source_name: str
    processing_version: str
    units: str = "mm"
    date_start: str
    date_end: str
    total_days: int
    district_count: int
    crs_definition: str
    boundary_provenance_status: str
    limitations: list[str]


class SpatialQualityMetadataResponse(BaseModel):
    district: str
    grid_cells_intersected: int
    spatial_coverage_pct: float
    aggregation_method: str
    spatial_quality_flag: str
    spatial_note: str


class HistoricalDistrictListResponse(BaseModel):
    source: SourceMetadataResponse
    count: int
    districts: list[SpatialQualityMetadataResponse]


class HistoricalSummaryResponse(BaseModel):
    district: str
    date_start: str
    date_end: str
    observation_count: int
    missing_count: int
    total_rainfall_mm: Optional[float] = None
    mean_daily_rainfall_mm: Optional[float] = None
    max_daily_rainfall_mm: Optional[float] = None
    min_daily_rainfall_mm: Optional[float] = None
    wet_days: int = Field(description="Days with rainfall > 2.5 mm")
    dry_days: int = Field(description="Days with rainfall <= 1.0 mm")
    heavy_rainfall_days: int = Field(description="Days with rainfall >= 64.5 mm")
    very_heavy_rainfall_days: int = Field(description="Days with rainfall >= 115.6 mm")
    spatial_quality: SpatialQualityMetadataResponse
    source: SourceMetadataResponse


class DailyObservationResponse(BaseModel):
    date: str
    district: str
    rainfall_mm: Optional[float] = None


class HistoricalDailyResponse(BaseModel):
    district: str
    date_start: str
    date_end: str
    observation_count: int
    missing_count: int
    spatial_quality: SpatialQualityMetadataResponse
    source: SourceMetadataResponse
    observations: list[DailyObservationResponse]


class MonthlyMetricResponse(BaseModel):
    year: int
    month: int
    year_month: str
    total_rainfall_mm: Optional[float] = None
    mean_daily_rainfall_mm: Optional[float] = None
    wet_days: int
    max_daily_rainfall_mm: Optional[float] = None
    observation_count: int
    missing_count: int


class HistoricalMonthlyResponse(BaseModel):
    district: str
    date_start: str
    date_end: str
    spatial_quality: SpatialQualityMetadataResponse
    source: SourceMetadataResponse
    months: list[MonthlyMetricResponse]


class SeasonalMetricResponse(BaseModel):
    year: int
    season: str
    months: str
    total_rainfall_mm: Optional[float] = None
    mean_daily_rainfall_mm: Optional[float] = None
    wet_days: int
    heavy_rainfall_days: int
    observation_count: int
    missing_count: int


class HistoricalSeasonalResponse(BaseModel):
    district: str
    date_start: str
    date_end: str
    spatial_quality: SpatialQualityMetadataResponse
    source: SourceMetadataResponse
    seasons: list[SeasonalMetricResponse]


class AnnualMetricResponse(BaseModel):
    year: int
    total_rainfall_mm: Optional[float] = None
    mean_daily_rainfall_mm: Optional[float] = None
    wet_days: int
    max_daily_rainfall_mm: Optional[float] = None
    observation_count: int
    missing_count: int
    yoy_absolute_change_mm: Optional[float] = None
    yoy_pct_change: Optional[float] = None
    yoy_note: Optional[str] = None


class HistoricalAnnualResponse(BaseModel):
    district: str
    date_start: str
    date_end: str
    comparison_note: str
    spatial_quality: SpatialQualityMetadataResponse
    source: SourceMetadataResponse
    years: list[AnnualMetricResponse]


class DistrictComparisonItemResponse(BaseModel):
    district: str
    total_rainfall_mm: Optional[float] = None
    mean_daily_rainfall_mm: Optional[float] = None
    wet_days: int
    heavy_rainfall_days: int
    observation_count: int
    missing_count: int
    spatial_coverage_pct: float
    spatial_quality_flag: str
    aggregation_method: str
    spatial_note: str


class HistoricalCompareResponse(BaseModel):
    date_start: str
    date_end: str
    district_count: int
    source: SourceMetadataResponse
    districts: list[DistrictComparisonItemResponse]

