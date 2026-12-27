"""Train the unsupervised rainfall anomaly models.

This script does not assign drought labels. It builds rainfall-history features,
trains Isolation Forest and the existing autoencoder, and writes artifacts that
can be consumed by the model-comparison API later.

Note on ``annual_rainfall_anomaly_mm``:
    The feature name is preserved for API and artifact compatibility, but it
    represents a short-history, strictly past-only rainfall deviation
    (``rainfall_mm - previous_observations_expanding_mean``) computed
    independently per region/district—not a 30-year climatological annual normal.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from app.services.anomaly.autoencoder import EnvironmentalAutoencoder


FEATURE_COLUMNS = [
    "rainfall_mm",
    "rainfall_7d_mm",
    "rainfall_14d_mm",
    "rainfall_30d_mm",
    "consecutive_dry_days",
    "annual_rainfall_anomaly_mm",
]
COMPLETENESS_WINDOWS = (7, 14, 30)
COMPLETENESS_COLUMNS = [
    "has_complete_7d_window",
    "has_complete_14d_window",
    "has_complete_30d_window",
]


def _region_key(frame: pd.DataFrame) -> pd.Series:
    if "region_id" in frame:
        return frame["region_id"].astype(str)
    if "grid_cell_id" in frame:
        return frame["grid_cell_id"].astype(str)
    if {"latitude", "longitude"}.issubset(frame.columns):
        return frame["latitude"].astype(str) + ":" + frame["longitude"].astype(str)
    raise ValueError("Input requires region_id, grid_cell_id, or latitude and longitude")


def _consecutive_dry_days(values: pd.Series, threshold_mm: float) -> pd.Series:
    dry = values.le(threshold_mm).to_numpy(dtype=bool)
    streak = np.zeros(len(values), dtype=np.int64)
    for index in range(len(values)):
        streak[index] = streak[index - 1] + 1 if dry[index] and index else int(dry[index])
    return pd.Series(streak, index=values.index)


def _consecutive_valid_days(dates: pd.Series) -> pd.Series:
    """Count consecutive calendar days with valid observations within a sorted region."""
    diffs = dates.diff().dt.days
    counts = np.ones(len(dates), dtype=np.int64)
    for index in range(1, len(dates)):
        if diffs.iloc[index] == 1:
            counts[index] = counts[index - 1] + 1
        else:
            counts[index] = 1
    return pd.Series(counts, index=dates.index)


def build_features(frame: pd.DataFrame, dry_threshold_mm: float = 1.0) -> pd.DataFrame:
    """Create the six numeric features and window-completeness flags per region.

    Rolling totals use ``min_periods=1`` so short-history (e.g. 27-day) district
    datasets remain usable, while ``has_complete_{7,14,30}d_window`` explicitly
    record whether each window contains the full required count of consecutive
    daily observations.

    ``annual_rainfall_anomaly_mm`` is computed as ``rainfall_mm`` minus the
    strictly past-only expanding mean (``shift(1)``) within each region. The
    first observation per region has ``NaN`` for this feature and is not filled
    with zero.
    """
    required = {"observation_date", "rainfall_mm"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    result = frame.copy()
    result["observation_date"] = pd.to_datetime(result["observation_date"], errors="coerce")
    result["rainfall_mm"] = pd.to_numeric(result["rainfall_mm"], errors="coerce")
    result["_region_key"] = _region_key(result)
    result = result.dropna(subset=["observation_date", "rainfall_mm"]).sort_values(
        ["_region_key", "observation_date"], kind="stable"
    )
    if result.empty:
        raise ValueError("No valid rainfall observations are available for training")

    grouped_rainfall = result.groupby("_region_key", sort=False)["rainfall_mm"]
    for window in COMPLETENESS_WINDOWS:
        result[f"rainfall_{window}d_mm"] = grouped_rainfall.transform(
            lambda values, window=window: values.rolling(window, min_periods=1).sum()
        )

    consecutive_days = result.groupby("_region_key", sort=False)["observation_date"].transform(
        _consecutive_valid_days
    )
    for window in COMPLETENESS_WINDOWS:
        result[f"has_complete_{window}d_window"] = (consecutive_days >= window).astype(bool)

    result["consecutive_dry_days"] = result.groupby("_region_key", sort=False)["rainfall_mm"].transform(
        lambda values: _consecutive_dry_days(values, dry_threshold_mm)
    )

    prior_expanding_mean = grouped_rainfall.transform(
        lambda values: values.expanding(min_periods=1).mean().shift(1)
    )
    result["annual_rainfall_anomaly_mm"] = result["rainfall_mm"] - prior_expanding_mean
    return result.reset_index(drop=True)


def eligible_feature_rows(features: pd.DataFrame) -> pd.DataFrame:
    """Return rows with all six finite model features (excludes Day-1 NaN baselines)."""
    matrix = features.loc[:, FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    mask = np.isfinite(matrix).all(axis=1)
    return features.loc[mask].reset_index(drop=True)


def train_models(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    contamination: float = 0.05,
    dry_threshold_mm: float = 1.0,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train and save both models, returning the written artifact metadata."""
    if not 0 < contamination <= 0.5:
        raise ValueError("contamination must be greater than 0 and at most 0.5")

    source = Path(input_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    all_features = build_features(pd.read_csv(source), dry_threshold_mm=dry_threshold_mm)
    features = eligible_feature_rows(all_features)
    if len(features) < 2:
        raise ValueError("At least two eligible observations with prior history are required")
    values = features[FEATURE_COLUMNS].to_numpy(dtype=np.float64)

    isolation_forest = IsolationForest(
        contamination=contamination,
        random_state=random_state,
        n_estimators=200,
        n_jobs=-1,
    )
    isolation_forest.fit(values)
    joblib.dump(isolation_forest, output / "isolation_forest.joblib")

    autoencoder = EnvironmentalAutoencoder()
    autoencoder.fit(values)
    autoencoder.save(output / "autoencoder.joblib")

    scored = features.copy()
    scored["isolation_forest_score"] = -isolation_forest.decision_function(values)
    scored["isolation_forest_is_anomaly"] = isolation_forest.predict(values) == -1
    autoencoder_scores = autoencoder.score(values)
    scored["autoencoder_score"] = [item["anomaly_score"] for item in autoencoder_scores]
    scored["autoencoder_is_anomaly"] = [item["is_anomaly"] for item in autoencoder_scores]
    scored.drop(columns=["_region_key"]).to_csv(output / "training_scores.csv", index=False)

    metadata = {
        "input": str(source),
        "rows_total_after_feature_build": int(len(all_features)),
        "rows_used": int(len(features)),
        "rows_excluded_missing_baseline": int(len(all_features) - len(features)),
        "feature_columns": FEATURE_COLUMNS,
        "completeness_columns": COMPLETENESS_COLUMNS,
        "feature_notes": {
            "annual_rainfall_anomaly_mm": (
                "Short-history, strictly past-only rainfall deviation "
                "(rainfall_mm - previous_observations_expanding_mean via shift(1)); "
                "first observation per region has NaN and is excluded from model fitting."
            ),
            "rolling_windows": (
                "Rolling 7d/14d/30d sums use min_periods=1 for short-history usability; "
                "has_complete_{7,14,30}d_window indicate full consecutive-day windows."
            ),
        },
        "dry_threshold_mm": dry_threshold_mm,
        "contamination": contamination,
        "random_state": random_state,
        "artifacts": {
            "isolation_forest": "isolation_forest.joblib",
            "autoencoder": "autoencoder.joblib",
            "training_scores": "training_scores.csv",
        },
    }
    (output / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Rainfall CSV to use for training")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory for model artifacts")
    parser.add_argument("--contamination", type=float, default=0.05)
    parser.add_argument("--dry-threshold-mm", type=float, default=1.0)
    parser.add_argument("--random-state", type=int, default=42)
    args = parser.parse_args()
    print(
        json.dumps(
            train_models(
                input_path=args.input,
                output_dir=args.output_dir,
                contamination=args.contamination,
                dry_threshold_mm=args.dry_threshold_mm,
                random_state=args.random_state,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()