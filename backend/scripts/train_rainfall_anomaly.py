"""Reproduce the grid-cell/day rainfall Isolation Forest experiment."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    add_rainfall_features,
    chronological_splits,
    eligible_feature_rows,
    validate_rainfall_frame,
)
from app.services.anomaly.rainfall_model import (  # noqa: E402
    DEFAULT_MODEL_PARAMETERS,
    fit_rainfall_model,
    save_model_bundle,
)

DEFAULT_DATASET = (
    PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_grid.csv.gz"
)
DEFAULT_ARTIFACT_DIR = PROJECT_ROOT / "data" / "drought" / "artifacts" / "rainfall_anomaly"


def load_and_validate_dataset(path: str | Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load the processed CSV and reject absent or inconsistent provenance."""
    dataset = Path(path)
    if not dataset.is_file():
        raise FileNotFoundError(f"Required processed rainfall dataset not found: {dataset}")
    manifest_path = Path(f"{dataset}.manifest.json")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Required rainfall manifest not found: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read rainfall manifest {manifest_path}: {error}") from error

    digest = hashlib.sha256(dataset.read_bytes()).hexdigest()
    if digest != manifest.get("output_sha256"):
        raise ValueError("Processed rainfall dataset hash does not match its manifest")
    frame = pd.read_csv(dataset, compression="gzip")
    required_provenance = {"source_file", "units"}
    if not required_provenance.issubset(frame.columns):
        raise ValueError(
            f"Processed rainfall dataset is missing provenance columns: "
            f"{sorted(required_provenance - set(frame.columns))}"
        )
    frame = validate_rainfall_frame(frame)
    if len(frame) != manifest.get("rows_written_including_missing"):
        raise ValueError("Processed rainfall row count does not match its manifest")
    if frame["grid_cell_id"].nunique() != manifest.get("grid_cells_selected"):
        raise ValueError("Processed rainfall grid-cell count does not match its manifest")
    if frame["rainfall_mm"].isna().sum() != manifest.get("missing_rainfall_rows"):
        raise ValueError("Processed rainfall missing-value count does not match its manifest")
    if set(frame["units"].dropna().astype(str)) != {"mm"}:
        raise ValueError("Rainfall units must be mm")
    if frame["units"].isna().any():
        raise ValueError("Rainfall units must be present for every observation")

    source_years = frame["source_file"].astype(str).str.extract(r"(\d{4})", expand=False)
    if source_years.isna().any() or not source_years.astype(int).eq(
        frame["observation_date"].dt.year
    ).all():
        raise ValueError("Rainfall source file years do not match observation dates")
    expected_start = min(item["start_date"] for item in manifest["input_files"])
    expected_end = max(item["end_date"] for item in manifest["input_files"])
    if frame["observation_date"].min().date().isoformat() != expected_start:
        raise ValueError("Rainfall start date does not match its manifest")
    if frame["observation_date"].max().date().isoformat() != expected_end:
        raise ValueError("Rainfall end date does not match its manifest")
    return frame, manifest


def _score_summary(scores: np.ndarray) -> dict[str, float | int]:
    values = np.asarray(scores, dtype=float)
    return {
        "count": int(len(values)),
        "min": float(np.min(values)),
        "p01": float(np.quantile(values, 0.01)),
        "p05": float(np.quantile(values, 0.05)),
        "median": float(np.median(values)),
        "p95": float(np.quantile(values, 0.95)),
        "p99": float(np.quantile(values, 0.99)),
        "max": float(np.max(values)),
        "mean": float(np.mean(values)),
        "std": float(np.std(values)),
    }


def _evaluate_split(
    frame: pd.DataFrame,
    bundle: dict[str, Any],
    baseline_thresholds: dict[str, float],
) -> dict[str, Any]:
    baseline = frame["grid_cell_id"].map(baseline_thresholds)
    if baseline.isna().any():
        raise ValueError("Evaluation contains a grid cell without a training baseline")
    baseline_flags = frame["rainfall_7d_mm"].to_numpy() <= baseline.to_numpy()
    scores = bundle["pipeline"].score_samples(
        frame.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    )
    flags = scores < bundle["score_threshold"]
    intersection = int(np.logical_and(baseline_flags, flags).sum())
    union = int(np.logical_or(baseline_flags, flags).sum())
    result: dict[str, Any] = {
        "date_start": frame["observation_date"].min().date().isoformat(),
        "date_end": frame["observation_date"].max().date().isoformat(),
        "observations": int(len(frame)),
        "baseline": {
            "rule": bundle["baseline_rule"],
            "flagged": int(baseline_flags.sum()),
            "proportion": float(baseline_flags.mean()),
        },
        "isolation_forest": {
            "threshold": float(bundle["score_threshold"]),
            "flagged": int(flags.sum()),
            "proportion": float(flags.mean()),
            "anomaly_score_distribution": _score_summary(scores),
        },
        "agreement": {
            "matching_flags": int(np.equal(baseline_flags, flags).sum()),
            "proportion": float(np.equal(baseline_flags, flags).mean()),
            "overlap": intersection,
            "jaccard": float(intersection / union) if union else None,
        },
    }
    return result


def _markdown_summary(results: dict[str, Any]) -> str:
    test = results["evaluation"]["test"]
    model = test["isolation_forest"]
    baseline = test["baseline"]
    agreement = test["agreement"]
    split = results["splits"]
    return "\n".join(
        [
            "# Rainfall anomaly experiment",
            "",
            "Grid-cell/day Isolation Forest; anomalous rainfall patterns are not confirmed drought events.",
            "",
            f"- Input: `{results['dataset']['path']}` ({results['dataset']['rows']:,} rows, "
            f"{results['dataset']['grid_cells']:,} cells, {results['dataset']['date_start']} to {results['dataset']['date_end']}).",
            f"- Features: {len(results['features']['columns'])}; {results['features']['eligible_observations']:,} eligible and "
            f"{results['features']['excluded_insufficient_history']:,} excluded for incomplete history.",
            f"- Train: {split['train']['start']} to {split['train']['end']} "
            f"({split['train']['observations']:,}); validation: {split['validation']['start']} to "
            f"{split['validation']['end']} ({split['validation']['observations']:,}); test: "
            f"{split['test']['start']} to {split['test']['end']} ({split['test']['observations']:,}).",
            f"- Test baseline: {baseline['flagged']:,}/{test['observations']:,} "
            f"({baseline['proportion']:.2%}) flagged.",
            f"- Test Isolation Forest: {model['flagged']:,}/{test['observations']:,} "
            f"({model['proportion']:.2%}) flagged; training-only score threshold "
            f"{model['threshold']:.8f}.",
            f"- Test baseline/model agreement: {agreement['proportion']:.2%}; "
            f"Jaccard overlap: {agreement['jaccard']!s}. Agreement is consistency, not accuracy.",
            f"- Model artifact: `{results['artifacts']['model']}`",
            f"- Results: `{results['artifacts']['results_json']}`",
            f"- Runtime: {results['reproducibility']['runtime_seconds']:.1f}s; "
            f"random seed: {results['model']['parameters']['random_state']}.",
            "",
            "No independent drought labels are available. Anomalous rainfall patterns are not equivalent to confirmed drought events and do not establish drought-detection accuracy.",
            "",
        ]
    )


def run_experiment(
    dataset_path: str | Path = DEFAULT_DATASET,
    artifact_dir: str | Path = DEFAULT_ARTIFACT_DIR,
    *,
    model_parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    frame, manifest = load_and_validate_dataset(dataset_path)
    features = add_rainfall_features(frame)
    eligible = eligible_feature_rows(features)
    splits = chronological_splits(features)
    parameters = {**DEFAULT_MODEL_PARAMETERS, **(model_parameters or {})}
    bundle = fit_rainfall_model(splits["train"], model_parameters=parameters)

    train_scores = bundle["pipeline"].score_samples(
        splits["train"].loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    )
    sensitivity = {}
    for proportion in (0.025, 0.05, 0.10):
        threshold = float(np.quantile(train_scores, proportion))
        test_scores = bundle["pipeline"].score_samples(
            splits["test"].loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
        )
        sensitivity[f"{proportion:.1%}"] = {
            "training_score_threshold": threshold,
            "test_flagged": int((test_scores < threshold).sum()),
            "test_proportion": float((test_scores < threshold).mean()),
        }

    model_path = Path(artifact_dir) / "rainfall_isolation_forest.joblib"
    results_path = Path(artifact_dir) / "rainfall_anomaly_results.json"
    summary_path = Path(artifact_dir) / "rainfall_anomaly_summary.md"
    bundle["split_dates"] = {
        name: {
            "start": split["observation_date"].min().date().isoformat(),
            "end": split["observation_date"].max().date().isoformat(),
            "observations": int(len(split)),
        }
        for name, split in splits.items()
    }
    bundle["versions"].update(
        {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        }
    )
    save_model_bundle(bundle, model_path)

    # Baseline thresholds are created from training observations and stored with the model.
    baseline_thresholds = bundle["baseline_thresholds_mm"]
    split_results = {
        name: _evaluate_split(split, bundle, baseline_thresholds)
        for name, split in splits.items()
    }
    elapsed = time.perf_counter() - started
    threshold_values = np.asarray(list(baseline_thresholds.values()), dtype=float)
    training_baseline_flags = splits["train"]["rainfall_7d_mm"].to_numpy() <= (
        splits["train"]["grid_cell_id"].map(baseline_thresholds).to_numpy()
    )
    date_differences = (
        frame.groupby("grid_cell_id", sort=False)["observation_date"]
        .diff()
        .dt.days.dropna()
    )
    rows_per_cell = frame.groupby("grid_cell_id", sort=False).size()
    results: dict[str, Any] = {
        "dataset": {
            "path": str(Path(dataset_path).resolve()),
            "manifest_path": str(Path(f"{dataset_path}.manifest.json").resolve()),
            "sha256": manifest["output_sha256"],
            "rows": int(len(frame)),
            "grid_cells": int(frame["grid_cell_id"].nunique()),
            "date_start": frame["observation_date"].min().date().isoformat(),
            "date_end": frame["observation_date"].max().date().isoformat(),
            "rainfall_units": "mm",
            "missing_rainfall": int(frame["rainfall_mm"].isna().sum()),
            "validation": {
                "manifest_hash_matches": True,
                "row_count_matches_manifest": True,
                "grid_cell_count_matches_manifest": True,
                "grid_cell_date_duplicates": int(
                    frame.duplicated(["grid_cell_id", "observation_date"]).sum()
                ),
                "rainfall_nonfinite": int(
                    (~np.isfinite(frame["rainfall_mm"].dropna().to_numpy(dtype=float))).sum()
                ),
                "rainfall_negative": int((frame["rainfall_mm"].dropna() < 0).sum()),
                "units": sorted(frame["units"].dropna().astype(str).unique().tolist()),
                "daily_date_gaps": int(date_differences.gt(1).sum()),
                "missing_calendar_dates": int(
                    (date_differences.sub(1).clip(lower=0)).sum()
                ),
                "rows_per_grid_cell_min": int(rows_per_cell.min()),
                "rows_per_grid_cell_max": int(rows_per_cell.max()),
                "column_dtypes": {
                    str(column): str(dtype) for column, dtype in frame.dtypes.items()
                },
            },
        },
        "features": {
            "columns": list(FEATURE_COLUMNS),
            "definitions": {
                "rainfall_mm": "Observed daily rainfall, unchanged.",
                "rainfall_7d_mm": "Current date and preceding 6 consecutive daily observations; complete window required.",
                "rainfall_14d_mm": "Current date and preceding 13 consecutive daily observations; complete window required.",
                "rainfall_30d_mm": "Current date and preceding 29 consecutive daily observations; complete window required.",
                "consecutive_dry_days": (
                    f"Consecutive observed dates with rainfall <= {1.0:.1f} mm; "
                    "operational heuristic, reset by wet/missing observations or date gaps."
                ),
                "rainfall_anomaly_365d_mm": (
                    "Current rainfall minus the mean over the preceding 365 consecutive, "
                    "observed days; no future data used."
                ),
            },
            "total_observations": int(len(features)),
            "eligible_observations": int(eligible.sum()),
            "excluded_insufficient_history": int((~eligible).sum()),
            "grid_cells": int(features["grid_cell_id"].nunique()),
        },
        "splits": bundle["split_dates"],
        "baseline": {
            "rule": bundle["baseline_rule"],
            "quantile": bundle["baseline_quantile"],
            "threshold_data": "2024 eligible training observations only, per grid cell",
            "training_flagged": int(training_baseline_flags.sum()),
            "training_proportion": float(training_baseline_flags.mean()),
            "cell_threshold_mm": {
                "min": float(threshold_values.min()),
                "median": float(np.median(threshold_values)),
                "max": float(threshold_values.max()),
                "cells": int(len(threshold_values)),
            },
            "limitations": [
                "Reference heuristic only; no independent drought labels are available.",
                "A 2024 training-period percentile is not a long-term climatology.",
                "Rainfall patterns can be seasonal and spatially dependent.",
                "Quantile ties, including zero-valued thresholds, can make the inclusive baseline flag much more than 5%.",
            ],
        },
        "model": {
            "name": "scikit-learn IsolationForest",
            "unit_of_analysis": "grid-cell/day",
            "parameters": parameters,
            "score_threshold": bundle["score_threshold"],
            "threshold_selection": bundle["threshold_rule"],
            "preprocessing": bundle["preprocessing"],
            "versions": bundle["versions"],
            "test_sensitivity": sensitivity,
        },
        "evaluation": {
            "validation_and_test_used_for_tuning": False,
            "interpretation": (
                "Baseline agreement measures consistency only, not real-world accuracy. "
                "Anomalous rainfall patterns are not equivalent to confirmed drought events."
            ),
            **split_results,
        },
        "artifacts": {
            "model": str(model_path.resolve()),
            "results_json": str(results_path.resolve()),
            "summary_markdown": str(summary_path.resolve()),
        },
        "reproducibility": {
            "random_seed": parameters["random_state"],
            "runtime_seconds": elapsed,
            "command": (
                " $env:PYTHONPATH='backend'; "
                ".\\.venv\\Scripts\\python.exe -m scripts.train_rainfall_anomaly"
            ).strip(),
        },
    }
    artifact_root = Path(artifact_dir)
    artifact_root.mkdir(parents=True, exist_ok=True)
    results_path.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    summary_path.write_text(_markdown_summary(results), encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    args = parser.parse_args()
    results = run_experiment(args.dataset, args.artifact_dir)
    print(_markdown_summary(results))


if __name__ == "__main__":
    main()
