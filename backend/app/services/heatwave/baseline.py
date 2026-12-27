"""Historical temperature baseline validation and departure calculations."""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Iterable

from app.services.heatwave.schemas import BaselineRecord, RegionType

DEFAULT_BASELINE_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "heatwave"
    / "provisional_tmax_baseline_1991_2020.csv"
)

# Coastal Konkan districts of Maharashtra subject to IMD coastal (>= 37 C) thresholds.
COASTAL_DISTRICTS: frozenset[str] = frozenset(
    {
        "mumbai",
        "mumbai city",
        "mumbai suburban",
        "thane",
        "palghar",
        "raigarh",
        "raigad",
        "ratnagiri",
        "sindhudurg",
    }
)


def get_region_type(district: str) -> RegionType:
    """Return IMD region classification ('coastal' or 'plains') for a Maharashtra district."""
    normalized = district.strip().casefold()
    if normalized in COASTAL_DISTRICTS:
        return "coastal"
    return "plains"


def calculate_departure(tmax_c: float | None, normal_tmax_c: float | None) -> float | None:
    """Compute temperature departure from normal (Tmax - normal_Tmax) in Celsius."""
    if tmax_c is None or normal_tmax_c is None:
        return None
    if not (math.isfinite(tmax_c) and math.isfinite(normal_tmax_c)):
        return None
    return round(float(tmax_c) - float(normal_tmax_c), 2)


def validate_baseline_records(records: Iterable[BaselineRecord]) -> dict[tuple[str, int, int], BaselineRecord]:
    """Validate and index baseline records by (casefolded district, month, day)."""
    indexed: dict[tuple[str, int, int], BaselineRecord] = {}
    for record in records:
        if not math.isfinite(record.normal_tmax_c):
            raise ValueError(f"Non-finite normal_tmax_c for {record.district}")
        if record.normal_tmax_c < -10.0 or record.normal_tmax_c > 55.0:
            raise ValueError(f"Implausible normal_tmax_c ({record.normal_tmax_c}) for {record.district}")
        if record.baseline_source == "open_meteo_archive_provisional" and not record.is_provisional:
            raise ValueError("Open-Meteo Archive baselines must be marked is_provisional=True")
        key = (record.district.strip().casefold(), record.month, record.day)
        if key in indexed:
            raise ValueError(f"Duplicate baseline entry for {record.district} {record.month:02d}-{record.day:02d}")
        indexed[key] = record
    if not indexed:
        raise ValueError("At least one valid baseline record is required")
    return indexed


def load_baseline_csv(path: str | Path = DEFAULT_BASELINE_PATH) -> dict[tuple[str, int, int], BaselineRecord]:
    """Load and validate a persisted district daily Tmax baseline CSV."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Heatwave baseline file not found: {source}")
    records: list[BaselineRecord] = []
    with source.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            records.append(
                BaselineRecord(
                    district=row["district"],
                    month=int(row["month"]),
                    day=int(row["day"]),
                    normal_tmax_c=float(row["normal_tmax_c"]),
                    baseline_source=row["baseline_source"],  # type: ignore[arg-type]
                    years_covered=int(row["years_covered"]) if row.get("years_covered") else None,
                    is_provisional=str(row.get("is_provisional", "true")).strip().lower() == "true",
                )
            )
    return validate_baseline_records(records)

