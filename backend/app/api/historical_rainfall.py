"""Historical IMD RF25 District Rainfall Analytics API routes."""
from __future__ import annotations

from datetime import date
from typing import Callable, Optional, TypeVar

from fastapi import APIRouter, HTTPException, Query

from app.schemas.historical_rainfall import (
    HistoricalAnnualResponse,
    HistoricalCompareResponse,
    HistoricalDailyResponse,
    HistoricalDistrictListResponse,
    HistoricalMonthlyResponse,
    HistoricalSeasonalResponse,
    HistoricalSummaryResponse,
)
from app.services.drought.historical_rainfall import (
    HistoricalRainfallDataError,
    HistoricalRainfallInputError,
    HistoricalRainfallNotFoundError,
    HistoricalRainfallUnavailableError,
    historical_rainfall_service,
)

router = APIRouter(prefix="/api/rainfall/historical", tags=["Historical Rainfall Analytics"])

T = TypeVar("T")


def _execute(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except HistoricalRainfallInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HistoricalRainfallNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (HistoricalRainfallUnavailableError, HistoricalRainfallDataError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/districts", response_model=HistoricalDistrictListResponse)
def list_historical_districts() -> HistoricalDistrictListResponse:
    """List all 36 canonical districts with RF25 spatial coverage and quality metadata."""
    return _execute(historical_rainfall_service.list_districts)


@router.get("/summary", response_model=HistoricalSummaryResponse)
def historical_district_summary(
    district: str = Query(..., min_length=1, description="Maharashtra district name or alias"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalSummaryResponse:
    """Return summary rainfall metrics and IMD threshold counts for a district."""
    return _execute(lambda: historical_rainfall_service.get_summary(district, start_date, end_date))


@router.get("/daily", response_model=HistoricalDailyResponse)
def historical_district_daily(
    district: str = Query(..., min_length=1, description="Maharashtra district name or alias"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalDailyResponse:
    """Return daily area-weighted rainfall series for a district."""
    return _execute(lambda: historical_rainfall_service.get_daily(district, start_date, end_date))


@router.get("/monthly", response_model=HistoricalMonthlyResponse)
def historical_district_monthly(
    district: str = Query(..., min_length=1, description="Maharashtra district name or alias"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalMonthlyResponse:
    """Return chronological monthly rainfall analytics for a district."""
    return _execute(lambda: historical_rainfall_service.get_monthly(district, start_date, end_date))


@router.get("/seasonal", response_model=HistoricalSeasonalResponse)
def historical_district_seasonal(
    district: str = Query(..., min_length=1, description="Maharashtra district name or alias"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalSeasonalResponse:
    """Return IMD meteorological seasonal rainfall analytics for a district."""
    return _execute(lambda: historical_rainfall_service.get_seasonal(district, start_date, end_date))


@router.get("/annual", response_model=HistoricalAnnualResponse)
def historical_district_annual(
    district: str = Query(..., min_length=1, description="Maharashtra district name or alias"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalAnnualResponse:
    """Return annual rainfall totals and inter-annual year-over-year changes for a district."""
    return _execute(lambda: historical_rainfall_service.get_annual(district, start_date, end_date))


@router.get("/compare", response_model=HistoricalCompareResponse)
def compare_historical_districts(
    districts: list[str] = Query(..., description="District names or aliases to compare (repeatable or comma-separated)"),
    start_date: Optional[date] = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
) -> HistoricalCompareResponse:
    """Compare selected districts over a common historical date range."""
    expanded: list[str] = []
    for item in districts:
        expanded.extend(part.strip() for part in item.split(",") if part.strip())
    return _execute(lambda: historical_rainfall_service.compare_districts(expanded, start_date, end_date))

