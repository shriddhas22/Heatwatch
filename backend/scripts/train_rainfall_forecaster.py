"""Train a short-horizon next-day rainfall forecasting model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


NUMERIC_FEATURES = ["rainfall_lag_1d", "rainfall_lag_2d", "rainfall_lag_3d", "rainfall_lag_7d", "rainfall_7d_mean", "rainfall_14d_mean", "day_sin", "day_cos"]
FEATURE_COLUMNS = ["region_id", *NUMERIC_FEATURES]


def build_features(frame: pd.DataFrame, include_target: bool = True) -> pd.DataFrame:
    required = {"region_id", "observation_date", "rainfall_mm"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    result = frame.copy()
    result["region_id"] = result["region_id"].astype(str).str.strip()
    result["observation_date"] = pd.to_datetime(result["observation_date"], errors="coerce")
    result["rainfall_mm"] = pd.to_numeric(result["rainfall_mm"], errors="coerce")
    result = result.dropna(subset=["region_id", "observation_date", "rainfall_mm"]).sort_values(["region_id", "observation_date"])
    grouped = result.groupby("region_id", sort=False)["rainfall_mm"]
    for lag in (1, 2, 3, 7):
        result[f"rainfall_lag_{lag}d"] = grouped.shift(lag)
    result["rainfall_7d_mean"] = grouped.transform(lambda values: values.shift(1).rolling(7, min_periods=7).mean())
    result["rainfall_14d_mean"] = grouped.transform(lambda values: values.shift(1).rolling(14, min_periods=14).mean())
    day_of_year = result["observation_date"].dt.dayofyear
    result["day_sin"] = np.sin(2 * np.pi * day_of_year / 365.25)
    result["day_cos"] = np.cos(2 * np.pi * day_of_year / 365.25)
    if include_target:
        result["target_next_day_rainfall_mm"] = grouped.shift(-1)
        result = result.dropna(subset=[*NUMERIC_FEATURES, "target_next_day_rainfall_mm"])
    else:
        result = result.dropna(subset=NUMERIC_FEATURES)
    return result.reset_index(drop=True)


def train_forecaster(input_path: str | Path, output_dir: str | Path, random_state: int = 42) -> dict[str, Any]:
    source = Path(input_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    training = build_features(pd.read_csv(source))
    if training.empty or training["observation_date"].nunique() < 2:
        raise ValueError("At least two dates with sufficient rainfall history are required")
    unique_dates = sorted(training["observation_date"].unique())
    cutoff = unique_dates[min(max(int(len(unique_dates) * 0.8), 1), len(unique_dates) - 1)]
    train = training[training["observation_date"] < cutoff]
    test = training[training["observation_date"] >= cutoff]
    if train.empty or test.empty:
        raise ValueError("Temporal split produced an empty train or test set")

    preprocessor = ColumnTransformer([("region", OneHotEncoder(handle_unknown="ignore"), ["region_id"]), ("numeric", "passthrough", NUMERIC_FEATURES)])
    pipeline = Pipeline([("preprocessor", preprocessor), ("model", RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=random_state, n_jobs=-1))])
    pipeline.fit(train[FEATURE_COLUMNS], train["target_next_day_rainfall_mm"])
    predictions = np.maximum(0, pipeline.predict(test[FEATURE_COLUMNS]))
    metrics = {"mae_mm": float(mean_absolute_error(test["target_next_day_rainfall_mm"], predictions)), "rmse_mm": float(np.sqrt(mean_squared_error(test["target_next_day_rainfall_mm"], predictions))), "r2": float(r2_score(test["target_next_day_rainfall_mm"], predictions))}
    joblib.dump({"pipeline": pipeline, "feature_columns": FEATURE_COLUMNS}, output / "rainfall_forecaster.joblib")
    scored = test[["region_id", "observation_date", "rainfall_mm", "target_next_day_rainfall_mm"]].copy()
    scored["predicted_next_day_rainfall_mm"] = predictions
    scored.to_csv(output / "forecast_test_predictions.csv", index=False)
    metadata = {"task": "next_day_rainfall_forecast", "input": str(source), "train_rows": int(len(train)), "test_rows": int(len(test)), "features": FEATURE_COLUMNS, "split_date": cutoff.date().isoformat(), "metrics": metrics, "artifact": "rainfall_forecaster.joblib", "random_state": random_state}
    (output / "forecast_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--random-state", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(train_forecaster(args.input, args.output_dir, args.random_state), indent=2))


if __name__ == "__main__":
    main()