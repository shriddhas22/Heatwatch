"""Training and reusable inference for the rainfall Isolation Forest."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.services.anomaly.rainfall_features import (
    FEATURE_COLUMNS,
    add_rainfall_features,
)

DEFAULT_MODEL_PARAMETERS: dict[str, Any] = {
    "n_estimators": 200,
    "max_samples": "auto",
    "contamination": 0.05,
    "random_state": 42,
    "n_jobs": -1,
}
BASELINE_QUANTILE = 0.05


def _feature_matrix(frame: pd.DataFrame) -> np.ndarray:
    matrix = frame.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError("Model features must be finite for fitting and scoring")
    return matrix


def fit_rainfall_model(
    training: pd.DataFrame,
    *,
    model_parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fit imputation, scaling, and Isolation Forest on training rows only."""
    parameters = {**DEFAULT_MODEL_PARAMETERS, **(model_parameters or {})}
    matrix = _feature_matrix(training)
    if len(matrix) < 2:
        raise ValueError("At least two eligible training observations are required")
    contamination = parameters["contamination"]
    if not 0 < float(contamination) <= 0.5:
        raise ValueError("contamination must be greater than 0 and at most 0.5")

    pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("isolation_forest", IsolationForest(**parameters)),
        ]
    )
    pipeline.fit(matrix)
    estimator = pipeline.named_steps["isolation_forest"]

    baseline_thresholds = (
        training.groupby("grid_cell_id")["rainfall_7d_mm"]
        .quantile(BASELINE_QUANTILE)
        .astype(float)
        .to_dict()
    )
    return {
        "artifact_schema_version": 1,
        "pipeline": pipeline,
        "feature_names": list(FEATURE_COLUMNS),
        "score_threshold": float(estimator.offset_),
        "threshold_rule": "IsolationForest contamination quantile fitted on training scores",
        "baseline_thresholds_mm": baseline_thresholds,
        "baseline_quantile": BASELINE_QUANTILE,
        "baseline_rule": "flag rainfall_7d_mm at or below the cell-specific training 5th percentile",
        "preprocessing": {
            "steps": ["median imputation", "standard scaling", "Isolation Forest"],
            "fit_scope": "2024 training observations only",
        },
        "model_parameters": parameters,
        "versions": {"scikit_learn": sklearn.__version__},
    }


def save_model_bundle(bundle: dict[str, Any], path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, destination)
    return destination


def load_model_bundle(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Rainfall anomaly model artifact not found: {source}")
    bundle = joblib.load(source)
    required = {
        "pipeline",
        "feature_names",
        "score_threshold",
        "preprocessing",
        "model_parameters",
    }
    if not isinstance(bundle, dict) or not required.issubset(bundle):
        raise ValueError(f"Invalid rainfall anomaly artifact: {source}")
    if bundle["feature_names"] != list(FEATURE_COLUMNS):
        raise ValueError("Model artifact feature list does not match this implementation")
    return bundle


def infer_rainfall_anomalies(
    frame: pd.DataFrame, model_path: str | Path
) -> pd.DataFrame:
    """Feature and score raw cell/day history; insufficient rows remain unscored."""
    bundle = load_model_bundle(model_path)
    features = add_rainfall_features(frame)
    values = features.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    eligible = np.isfinite(values).all(axis=1)
    scores = np.full(len(features), np.nan, dtype=float)
    flags = pd.array([pd.NA] * len(features), dtype="boolean")
    if eligible.any():
        scores[eligible] = bundle["pipeline"].score_samples(values[eligible])
        flags[eligible] = scores[eligible] < float(bundle["score_threshold"])

    features["anomaly_score"] = scores
    features["anomaly_flag"] = flags
    return features[
        [
            "grid_cell_id",
            "observation_date",
            "latitude",
            "longitude",
            *FEATURE_COLUMNS,
            "anomaly_score",
            "anomaly_flag",
        ]
    ]
