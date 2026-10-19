"""Validation and normalization for environmental observation records."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

REQUIRED_COLUMNS = {"region_id", "observation_date"}
NUMERIC_COLUMNS = ["rainfall_mm", "rainfall_normal_mm", "soil_moisture", "ndvi"]


def load_observations(path: str | Path) -> pd.DataFrame:
    """Load CSV or Excel environmental observations without inventing values."""
    source = Path(path)
    if source.suffix.lower() == ".csv":
        frame = pd.read_csv(source)
    elif source.suffix.lower() in {".xlsx", ".xls"}:
        frame = pd.read_excel(source)
    else:
        raise ValueError("Supported observation formats are CSV and Excel")
    return validate_observations(frame)


def validate_observations(frame: pd.DataFrame) -> pd.DataFrame:
    columns = {str(column).strip().lower(): column for column in frame.columns}
    missing = REQUIRED_COLUMNS - set(columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    result = frame.rename(columns={value: key for key, value in columns.items()}).copy()
    result["region_id"] = result["region_id"].astype(str).str.strip()
    if result["region_id"].eq("").any():
        raise ValueError("region_id cannot be empty")
    result["observation_date"] = pd.to_datetime(result["observation_date"], errors="coerce")
    if result["observation_date"].isna().any():
        raise ValueError("observation_date contains invalid values")
    for column in NUMERIC_COLUMNS:
        if column in result:
            result[column] = pd.to_numeric(result[column], errors="coerce")
            if (result[column].dropna() < 0).any() and column in {"rainfall_mm", "rainfall_normal_mm", "soil_moisture"}:
                raise ValueError(f"{column} contains invalid negative values")
    result["observation_date"] = result["observation_date"].dt.date
    return result.sort_values(["region_id", "observation_date"]).reset_index(drop=True)


def record_from_row(row: pd.Series) -> dict[str, Any]:
    return {key: (None if pd.isna(value) else value) for key, value in row.to_dict().items()}
