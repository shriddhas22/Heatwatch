"""Historical IMD RF25 district-level rainfall analytics service."""
from __future__ import annotations

import json
import threading
from datetime import date
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from app.services.drought.district_analytics import CANONICAL_DISTRICTS, DistrictAnalytics

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATASET_PATH = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_district_daily.csv.gz"
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_district_daily.csv.gz.manifest.json"

REQUIRED_COLUMNS: tuple[str, ...] = (
    "date",
    "district",
    "rainfall_mm",
    "grid_cells_intersected",
    "spatial_coverage_pct",
    "aggregation_method",
    "spatial_quality_flag",
)

WET_DAY_MIN_MM = 2.5
DRY_DAY_MAX_MM = 1.0
HEAVY_DAY_MIN_MM = 64.5
VERY_HEAVY_DAY_MIN_MM = 115.6

IMD_SEASONS: tuple[tuple[str, tuple[int, ...], str], ...] = (
    ("Winter", (1, 2), "January-February"),
    ("Pre-Monsoon", (3, 4, 5), "March-May"),
    ("Southwest Monsoon", (6, 7, 8, 9), "June-September"),
    ("Post-Monsoon", (10, 11, 12), "October-December"),
)
MONTH_TO_SEASON: dict[int, tuple[int, str, str]] = {
    month: (idx, name, label)
    for idx, (name, months, label) in enumerate(IMD_SEASONS)
    for month in months
}

SCIENTIFIC_LIMITATIONS: tuple[str, ...] = (
    "Source is historical IMD RF25-derived area-weighted district rainfall (0.25-degree grid, 2023-2025).",
    "Covers three calendar years only; not a 30-year climatological baseline, SPI/SPEI, or drought prediction.",
    "Mumbai City (19.01% coverage) is a single-cell 0.25-degree coastal-grid proxy, not a district-wide urban gauge average.",
    "Mumbai Suburban (58.22% coverage) and Nandurbar (68.26% coverage) have partial spatial coverage due to excluded coastal/border cells.",
)


class HistoricalRainfallError(Exception):
    """Base error for historical rainfall service."""


class HistoricalRainfallUnavailableError(HistoricalRainfallError):
    """Raised when the historical RF25 dataset or manifest is missing or unreadable."""


class HistoricalRainfallDataError(HistoricalRainfallError):
    """Raised when the historical RF25 dataset fails structural or scientific validation."""


class HistoricalRainfallInputError(HistoricalRainfallError):
    """Raised on invalid query parameters (date range, ambiguous district, etc.)."""


class HistoricalRainfallNotFoundError(HistoricalRainfallError):
    """Raised when a district is unknown or no observations exist in the requested range."""


def _spatial_note(district: str, flag: str, coverage_pct: float) -> str:
    if district == "Mumbai City" or flag == "coastal_grid_proxy":
        return (
            f"Coarse 0.25-degree coastal-grid proxy ({coverage_pct:.2f}% spatial coverage); "
            "not a fully representative district-wide urban measurement."
        )
    if flag == "border_partial":
        return (
            f"Partial spatial coverage ({coverage_pct:.2f}%) due to excluded coastal or "
            "out-of-state border grid cells; not complete district-wide coverage."
        )
    if flag == "high_partial":
        return f"High partial spatial coverage ({coverage_pct:.2f}%) across intersecting RF25 cells."
    return f"Full spatial coverage ({coverage_pct:.2f}%) across intersecting RF25 cells."


class HistoricalRainfallService:
    """Thread-safe cached analytics service over maharashtra_rf25_district_daily.csv.gz."""

    def __init__(
        self,
        dataset_path: str | Path = DEFAULT_DATASET_PATH,
        manifest_path: Optional[str | Path] = None,
    ) -> None:
        self.dataset_path = Path(dataset_path)
        self.manifest_path = (
            Path(manifest_path)
            if manifest_path is not None
            else (
                DEFAULT_MANIFEST_PATH
                if Path(dataset_path) == DEFAULT_DATASET_PATH
                else Path(str(self.dataset_path) + ".manifest.json")
            )
        )
        self._lock = threading.Lock()
        self._frame: Optional[pd.DataFrame] = None
        self._manifest: Optional[dict[str, Any]] = None
        self._district_meta: Optional[dict[str, dict[str, Any]]] = None

    def _load_and_validate(self) -> tuple[pd.DataFrame, dict[str, Any], dict[str, dict[str, Any]]]:
        if not self.dataset_path.is_file():
            raise HistoricalRainfallUnavailableError(
                "Historical RF25 district rainfall dataset is not available."
            )
        try:
            df = pd.read_csv(self.dataset_path)
        except Exception as exc:
            raise HistoricalRainfallUnavailableError(
                f"Unable to read historical RF25 district rainfall dataset: {exc}"
            ) from exc

        missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
        if missing_cols:
            raise HistoricalRainfallDataError(
                f"Historical RF25 dataset is missing required columns: {missing_cols}"
            )
        if df.empty:
            raise HistoricalRainfallDataError("Historical RF25 dataset contains no observations.")

        parsed_dates = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
        if parsed_dates.isna().any():
            raise HistoricalRainfallDataError("Historical RF25 dataset contains invalid dates.")
        df = df.copy()
        df["date_dt"] = parsed_dates
        df["date_str"] = parsed_dates.dt.strftime("%Y-%m-%d")

        df["district"] = df["district"].astype(str).str.strip()
        canonical_set = set(CANONICAL_DISTRICTS)
        unknown_districts = sorted(set(df["district"]) - canonical_set)
        if unknown_districts:
            raise HistoricalRainfallDataError(
                f"Historical RF25 dataset contains non-canonical districts: {unknown_districts}"
            )

        if df.duplicated(subset=["date_str", "district"]).any():
            raise HistoricalRainfallDataError(
                "Historical RF25 dataset contains duplicate (date, district) records."
            )

        raw_rain = df["rainfall_mm"]
        rain = pd.to_numeric(raw_rain, errors="coerce")
        if (raw_rain.notna() & rain.isna()).any():
            raise HistoricalRainfallDataError("Historical RF25 dataset contains non-numeric rainfall values.")
        observed = rain.dropna().to_numpy(dtype=float)
        if not np.isfinite(observed).all() or (observed < 0).any():
            raise HistoricalRainfallDataError("Historical RF25 dataset contains invalid or negative rainfall values.")
        df["rainfall_mm"] = rain.astype(float)

        df["grid_cells_intersected"] = pd.to_numeric(df["grid_cells_intersected"], errors="raise").astype(int)
        df["spatial_coverage_pct"] = pd.to_numeric(df["spatial_coverage_pct"], errors="raise").astype(float)
        if ((df["spatial_coverage_pct"] <= 0) | (df["spatial_coverage_pct"] > 100)).any():
            raise HistoricalRainfallDataError("Historical RF25 dataset contains out-of-range spatial_coverage_pct.")

        meta_cols = ["grid_cells_intersected", "spatial_coverage_pct", "aggregation_method", "spatial_quality_flag"]
        district_meta: dict[str, dict[str, Any]] = {}
        for district, group in df.groupby("district", sort=True):
            for col in meta_cols:
                if group[col].nunique(dropna=False) != 1:
                    raise HistoricalRainfallDataError(
                        f"Inconsistent {col} metadata for district {district!r}."
                    )
            first = group.iloc[0]
            cov = float(first["spatial_coverage_pct"])
            flag = str(first["spatial_quality_flag"])
            district_meta[district] = {
                "district": district,
                "grid_cells_intersected": int(first["grid_cells_intersected"]),
                "spatial_coverage_pct": cov,
                "aggregation_method": str(first["aggregation_method"]),
                "spatial_quality_flag": flag,
                "spatial_note": _spatial_note(district, flag, cov),
            }

        manifest: dict[str, Any] = {}
        if self.manifest_path.is_file():
            try:
                manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            except Exception as exc:
                raise HistoricalRainfallUnavailableError(
                    f"Unable to read historical RF25 manifest: {exc}"
                ) from exc

        df = df.sort_values(["date_dt", "district"], kind="stable").reset_index(drop=True)
        return df, manifest, district_meta

    def _ensure_loaded(self) -> tuple[pd.DataFrame, dict[str, Any], dict[str, dict[str, Any]]]:
        if self._frame is not None and self._manifest is not None and self._district_meta is not None:
            return self._frame, self._manifest, self._district_meta
        with self._lock:
            if self._frame is None or self._manifest is None or self._district_meta is None:
                self._frame, self._manifest, self._district_meta = self._load_and_validate()
        return self._frame, self._manifest, self._district_meta

    def source_metadata(self) -> dict[str, Any]:
        df, manifest, _ = self._ensure_loaded()
        date_cov = manifest.get("date_coverage") or {}
        return {
            "source_name": "IMD RF25 Gridded Rainfall (Area-Weighted District Aggregation)",
            "processing_version": manifest.get("processing_version", "imd-rf25-district-area-v1"),
            "units": "mm",
            "date_start": date_cov.get("start") or df["date_str"].min(),
            "date_end": date_cov.get("end") or df["date_str"].max(),
            "total_days": int(df["date_str"].nunique()),
            "district_count": int(df["district"].nunique()),
            "crs_definition": manifest.get(
                "crs_definition",
                "WGS 84 Albers Equal-Area Conic (17.0N, 20.5N, 18.8N, 76.75E)",
            ),
            "boundary_provenance_status": manifest.get(
                "district_boundary_provenance_status",
                "unverified_external_source_and_license",
            ),
            "limitations": list(SCIENTIFIC_LIMITATIONS),
        }

    def resolve_district(self, name: str) -> str:
        _, _, district_meta = self._ensure_loaded()
        res = DistrictAnalytics.resolve_district_name(name)
        if res["status"] == "ambiguous":
            raise HistoricalRainfallInputError(res["message"])
        if res["status"] != "resolved" or res["canonical"] not in district_meta:
            raise HistoricalRainfallNotFoundError(
                f"Unknown Maharashtra district {name!r} in historical RF25 dataset."
            )
        return str(res["canonical"])

    def _validate_date_range(
        self, start_date: Optional[date], end_date: Optional[date]
    ) -> tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]:
        if start_date and end_date and start_date > end_date:
            raise HistoricalRainfallInputError("start_date must be less than or equal to end_date.")
        start_ts = pd.Timestamp(start_date) if start_date is not None else None
        end_ts = pd.Timestamp(end_date) if end_date is not None else None
        return start_ts, end_ts

    def _filter_district(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> tuple[str, pd.DataFrame, dict[str, Any]]:
        df, _, district_meta = self._ensure_loaded()
        canonical = self.resolve_district(district)
        start_ts, end_ts = self._validate_date_range(start_date, end_date)
        sub = df[df["district"] == canonical]
        if start_ts is not None:
            sub = sub[sub["date_dt"] >= start_ts]
        if end_ts is not None:
            sub = sub[sub["date_dt"] <= end_ts]
        if sub.empty:
            raise HistoricalRainfallNotFoundError(
                f"No historical RF25 observations found for {canonical} in the requested date range."
            )
        return canonical, sub, district_meta[canonical]

    @staticmethod
    def _metrics_from_series(rain: pd.Series) -> dict[str, Any]:
        valid = rain.dropna()
        if valid.empty:
            return {
                "observation_count": 0,
                "missing_count": int(len(rain)),
                "total_rainfall_mm": None,
                "mean_daily_rainfall_mm": None,
                "max_daily_rainfall_mm": None,
                "min_daily_rainfall_mm": None,
                "wet_days": 0,
                "dry_days": 0,
                "heavy_rainfall_days": 0,
                "very_heavy_rainfall_days": 0,
            }
        return {
            "observation_count": int(len(valid)),
            "missing_count": int(rain.isna().sum()),
            "total_rainfall_mm": round(float(valid.sum()), 3),
            "mean_daily_rainfall_mm": round(float(valid.mean()), 3),
            "max_daily_rainfall_mm": round(float(valid.max()), 3),
            "min_daily_rainfall_mm": round(float(valid.min()), 3),
            "wet_days": int((valid > WET_DAY_MIN_MM).sum()),
            "dry_days": int((valid <= DRY_DAY_MAX_MM).sum()),
            "heavy_rainfall_days": int((valid >= HEAVY_DAY_MIN_MM).sum()),
            "very_heavy_rainfall_days": int((valid >= VERY_HEAVY_DAY_MIN_MM).sum()),
        }

    def list_districts(self) -> dict[str, Any]:
        _, _, district_meta = self._ensure_loaded()
        return {
            "source": self.source_metadata(),
            "count": len(district_meta),
            "districts": [district_meta[name] for name in sorted(district_meta)],
        }

    def get_summary(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        canonical, sub, meta = self._filter_district(district, start_date, end_date)
        metrics = self._metrics_from_series(sub["rainfall_mm"])
        return {
            "district": canonical,
            "date_start": sub["date_str"].min(),
            "date_end": sub["date_str"].max(),
            "spatial_quality": meta,
            "source": self.source_metadata(),
            **metrics,
        }

    def get_daily(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        canonical, sub, meta = self._filter_district(district, start_date, end_date)
        records = [
            {
                "date": row.date_str,
                "district": canonical,
                "rainfall_mm": None if pd.isna(row.rainfall_mm) else round(float(row.rainfall_mm), 4),
            }
            for row in sub.itertuples(index=False)
        ]
        return {
            "district": canonical,
            "date_start": sub["date_str"].min(),
            "date_end": sub["date_str"].max(),
            "observation_count": int(sub["rainfall_mm"].notna().sum()),
            "missing_count": int(sub["rainfall_mm"].isna().sum()),
            "spatial_quality": meta,
            "source": self.source_metadata(),
            "observations": records,
        }

    def get_monthly(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        canonical, sub, meta = self._filter_district(district, start_date, end_date)
        work = sub.copy()
        work["year"] = work["date_dt"].dt.year
        work["month"] = work["date_dt"].dt.month
        rows: list[dict[str, Any]] = []
        for (year, month), grp in work.groupby(["year", "month"], sort=True):
            m = self._metrics_from_series(grp["rainfall_mm"])
            rows.append(
                {
                    "year": int(year),
                    "month": int(month),
                    "year_month": f"{int(year):04d}-{int(month):02d}",
                    "total_rainfall_mm": m["total_rainfall_mm"],
                    "mean_daily_rainfall_mm": m["mean_daily_rainfall_mm"],
                    "wet_days": m["wet_days"],
                    "max_daily_rainfall_mm": m["max_daily_rainfall_mm"],
                    "observation_count": m["observation_count"],
                    "missing_count": m["missing_count"],
                }
            )
        return {
            "district": canonical,
            "date_start": sub["date_str"].min(),
            "date_end": sub["date_str"].max(),
            "spatial_quality": meta,
            "source": self.source_metadata(),
            "months": rows,
        }

    def get_seasonal(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        canonical, sub, meta = self._filter_district(district, start_date, end_date)
        work = sub.copy()
        work["year"] = work["date_dt"].dt.year
        season_info = work["date_dt"].dt.month.map(MONTH_TO_SEASON)
        work["season_order"] = [item[0] for item in season_info]
        work["season"] = [item[1] for item in season_info]
        work["months_label"] = [item[2] for item in season_info]

        rows: list[dict[str, Any]] = []
        for (year, order, season_name, months_label), grp in work.groupby(
            ["year", "season_order", "season", "months_label"], sort=True
        ):
            m = self._metrics_from_series(grp["rainfall_mm"])
            rows.append(
                {
                    "year": int(year),
                    "season": season_name,
                    "months": months_label,
                    "total_rainfall_mm": m["total_rainfall_mm"],
                    "mean_daily_rainfall_mm": m["mean_daily_rainfall_mm"],
                    "wet_days": m["wet_days"],
                    "heavy_rainfall_days": m["heavy_rainfall_days"],
                    "observation_count": m["observation_count"],
                    "missing_count": m["missing_count"],
                }
            )
        return {
            "district": canonical,
            "date_start": sub["date_str"].min(),
            "date_end": sub["date_str"].max(),
            "spatial_quality": meta,
            "source": self.source_metadata(),
            "seasons": rows,
        }

    def get_annual(
        self,
        district: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        canonical, sub, meta = self._filter_district(district, start_date, end_date)
        work = sub.copy()
        work["year"] = work["date_dt"].dt.year
        rows: list[dict[str, Any]] = []
        prev_total: Optional[float] = None
        for year, grp in work.groupby("year", sort=True):
            m = self._metrics_from_series(grp["rainfall_mm"])
            curr_total = m["total_rainfall_mm"]
            yoy_abs: Optional[float] = None
            yoy_pct: Optional[float] = None
            yoy_note: Optional[str] = None

            if prev_total is None:
                yoy_note = "First available year; no prior year for comparison."
            elif curr_total is None:
                yoy_note = "Current year has no valid observations."
            else:
                yoy_abs = round(curr_total - prev_total, 3)
                if prev_total == 0.0:
                    yoy_pct = None
                    yoy_note = "Previous year total rainfall is 0.0 mm; percentage change is undefined."
                else:
                    yoy_pct = round(((curr_total - prev_total) / prev_total) * 100.0, 2)

            rows.append(
                {
                    "year": int(year),
                    "total_rainfall_mm": curr_total,
                    "mean_daily_rainfall_mm": m["mean_daily_rainfall_mm"],
                    "wet_days": m["wet_days"],
                    "max_daily_rainfall_mm": m["max_daily_rainfall_mm"],
                    "observation_count": m["observation_count"],
                    "missing_count": m["missing_count"],
                    "yoy_absolute_change_mm": yoy_abs,
                    "yoy_pct_change": yoy_pct,
                    "yoy_note": yoy_note,
                }
            )
            prev_total = curr_total

        return {
            "district": canonical,
            "date_start": sub["date_str"].min(),
            "date_end": sub["date_str"].max(),
            "comparison_note": (
                "Inter-annual comparison across available RF25 years only; "
                "does not represent a 30-year climatological trend."
            ),
            "spatial_quality": meta,
            "source": self.source_metadata(),
            "years": rows,
        }

    def compare_districts(
        self,
        districts: list[str],
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict[str, Any]:
        cleaned = [item.strip() for item in districts if item and item.strip()]
        if not cleaned:
            raise HistoricalRainfallInputError("At least one district must be provided for comparison.")
        canonical_list: list[str] = []
        seen: set[str] = set()
        for name in cleaned:
            canonical = self.resolve_district(name)
            if canonical not in seen:
                seen.add(canonical)
                canonical_list.append(canonical)

        df, _, district_meta = self._ensure_loaded()
        start_ts, end_ts = self._validate_date_range(start_date, end_date)
        sub = df[df["district"].isin(canonical_list)]
        if start_ts is not None:
            sub = sub[sub["date_dt"] >= start_ts]
        if end_ts is not None:
            sub = sub[sub["date_dt"] <= end_ts]
        if sub.empty:
            raise HistoricalRainfallNotFoundError(
                "No historical RF25 observations found for the requested districts and date range."
            )

        common_start = sub["date_str"].min()
        common_end = sub["date_str"].max()
        items: list[dict[str, Any]] = []
        for canonical in canonical_list:
            d_sub = sub[sub["district"] == canonical]
            m = self._metrics_from_series(d_sub["rainfall_mm"])
            meta = district_meta[canonical]
            items.append(
                {
                    "district": canonical,
                    "total_rainfall_mm": m["total_rainfall_mm"],
                    "mean_daily_rainfall_mm": m["mean_daily_rainfall_mm"],
                    "wet_days": m["wet_days"],
                    "heavy_rainfall_days": m["heavy_rainfall_days"],
                    "observation_count": m["observation_count"],
                    "missing_count": m["missing_count"],
                    "spatial_coverage_pct": meta["spatial_coverage_pct"],
                    "spatial_quality_flag": meta["spatial_quality_flag"],
                    "aggregation_method": meta["aggregation_method"],
                    "spatial_note": meta["spatial_note"],
                }
            )

        return {
            "date_start": common_start,
            "date_end": common_end,
            "district_count": len(items),
            "source": self.source_metadata(),
            "districts": items,
        }


historical_rainfall_service = HistoricalRainfallService()

