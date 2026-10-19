"""Gap-aware rainfall features for grid-cell/day anomaly experiments."""
from __future__ import annotations

import numpy as np
import pandas as pd

RAW_COLUMNS = ("observation_date", "latitude", "longitude", "rainfall_mm")
ROLLING_WINDOWS = (7, 14, 30)
DRY_DAY_THRESHOLD_MM = 1.0
ANOMALY_REFERENCE_DAYS = 365
FEATURE_COLUMNS = (
    "rainfall_mm",
    "rainfall_7d_mm",
    "rainfall_14d_mm",
    "rainfall_30d_mm",
    "consecutive_dry_days",
    "rainfall_anomaly_365d_mm",
)


def validate_rainfall_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate raw cell/day observations while allowing explicitly missing rain."""
    if frame.empty:
        raise ValueError("At least one rainfall observation is required")
    missing = set(RAW_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required rainfall columns: {sorted(missing)}")

    result = frame.copy()
    dates = pd.to_datetime(result["observation_date"], errors="coerce")
    if dates.isna().any():
        raise ValueError("observation_date contains invalid values")
    if dates.ne(dates.dt.normalize()).any():
        raise ValueError("observation_date must contain dates without a time component")
    result["observation_date"] = dates

    for column in ("latitude", "longitude"):
        original = result[column]
        numeric = pd.to_numeric(original, errors="coerce")
        if numeric.isna().any() or not np.isfinite(numeric.to_numpy(dtype=float)).all():
            raise ValueError(f"{column} must contain finite coordinates")
        result[column] = numeric.astype(float)

    original_rainfall = result["rainfall_mm"]
    rainfall = pd.to_numeric(original_rainfall, errors="coerce")
    invalid_strings = original_rainfall.notna() & rainfall.isna()
    if invalid_strings.any():
        raise ValueError("rainfall_mm contains non-numeric values")
    observed_rainfall = rainfall.dropna().to_numpy(dtype=float)
    if not np.isfinite(observed_rainfall).all():
        raise ValueError("rainfall_mm contains non-finite values")
    if (observed_rainfall < 0).any():
        raise ValueError("rainfall_mm cannot contain negative values")
    result["rainfall_mm"] = rainfall.astype(float)

    result["grid_cell_id"] = (
        result["latitude"].map(lambda value: f"{value:.2f}")
        + "_"
        + result["longitude"].map(lambda value: f"{value:.2f}")
    )
    if result.duplicated(["grid_cell_id", "observation_date"]).any():
        raise ValueError("Duplicate grid-cell/date observations are not allowed")
    return result.sort_values(
        ["grid_cell_id", "observation_date"], kind="stable"
    ).reset_index(drop=True)


def add_rainfall_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Add only past/current, consecutive-day rainfall features per grid cell.

    Rolling totals include the observation date and require every daily value
    in the window. The 365-day anomaly compares current rain with the mean of
    the preceding 365 consecutive, observed days. Missing dates split windows;
    missing rainfall is never interpreted as zero.
    """
    result = validate_rainfall_frame(frame)
    for column in (
        "rainfall_7d_mm",
        "rainfall_14d_mm",
        "rainfall_30d_mm",
        "consecutive_dry_days",
        "rainfall_anomaly_365d_mm",
    ):
        result[column] = np.nan

    for _, cell in result.groupby("grid_cell_id", sort=False):
        positions = cell.index.to_numpy()
        dates = cell["observation_date"]
        gaps = dates.diff().dt.days.ne(1).to_numpy()
        gaps[0] = False
        breaks = np.flatnonzero(gaps)
        bounds = np.concatenate(([0], breaks, [len(cell)]))
        rainfall = cell["rainfall_mm"].to_numpy(dtype=float)

        for left, right in zip(bounds[:-1], bounds[1:]):
            segment_positions = positions[left:right]
            segment = pd.Series(rainfall[left:right])
            for window in ROLLING_WINDOWS:
                totals = segment.rolling(window, min_periods=window).sum()
                result.loc[segment_positions, f"rainfall_{window}d_mm"] = totals.to_numpy()

            prior_mean = (
                segment.rolling(
                    ANOMALY_REFERENCE_DAYS,
                    min_periods=ANOMALY_REFERENCE_DAYS,
                )
                .mean()
                .shift(1)
            )
            result.loc[segment_positions, "rainfall_anomaly_365d_mm"] = (
                segment.to_numpy() - prior_mean.to_numpy()
            )

            dry_days = np.full(len(segment), np.nan, dtype=float)
            run_length = 0
            for offset, value in enumerate(segment.to_numpy()):
                if not np.isfinite(value):
                    run_length = 0
                elif value <= DRY_DAY_THRESHOLD_MM:
                    run_length += 1
                    dry_days[offset] = run_length
                else:
                    run_length = 0
                    dry_days[offset] = 0
            result.loc[segment_positions, "consecutive_dry_days"] = dry_days

    return result


def eligible_feature_rows(features: pd.DataFrame) -> pd.Series:
    """Return rows with all model features present and finite."""
    matrix = features.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    return pd.Series(np.isfinite(matrix).all(axis=1), index=features.index)


def chronological_splits(features: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Return fixed, disjoint chronological splits over eligible observations."""
    eligible = features.loc[eligible_feature_rows(features)].copy()
    dates = eligible["observation_date"]
    train = eligible.loc[dates.dt.year.eq(2024)]
    validation = eligible.loc[
        dates.between("2025-01-01", "2025-06-30", inclusive="both")
    ]
    test = eligible.loc[dates.ge("2025-07-01")]
    assigned = (
        dates.dt.year.eq(2024)
        | dates.between("2025-01-01", "2025-06-30", inclusive="both")
        | dates.ge("2025-07-01")
    )
    if train.empty or validation.empty or test.empty:
        raise ValueError(
            "Eligible rainfall features must cover train (2024), validation "
            "(2025-01-01 through 2025-06-30), and test (from 2025-07-01)"
        )
    if not assigned.all():
        raise ValueError("Eligible observations fall outside the configured temporal splits")
    return {"train": train, "validation": validation, "test": test}
