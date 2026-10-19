"""Train and evaluate the separate CPU rainfall Autoencoder experiment."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import sklearn
import torch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.anomaly.rainfall_autoencoder import (  # noqa: E402
    DEFAULT_TRAINING_CONFIG,
    reconstruction_errors,
    save_autoencoder_artifact,
    train_autoencoder,
)
from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    add_rainfall_features,
    chronological_splits,
)
from app.services.anomaly.rainfall_model import load_model_bundle  # noqa: E402
from scripts.train_rainfall_anomaly import (  # noqa: E402
    DEFAULT_DATASET,
    load_and_validate_dataset,
)

DEFAULT_ARTIFACT_DIR = (
    PROJECT_ROOT / "data" / "drought" / "artifacts" / "rainfall_autoencoder"
)
ISOLATION_FOREST_ARTIFACT_DIR = (
    PROJECT_ROOT / "data" / "drought" / "artifacts" / "rainfall_anomaly"
)


def _distribution(values: np.ndarray) -> dict[str, float | int]:
    errors = np.asarray(values, dtype=np.float64)
    if errors.ndim != 1 or not errors.size or not np.isfinite(errors).all():
        raise ValueError("Reconstruction errors must be a non-empty finite vector")
    return {
        "count": int(errors.size),
        "min": float(errors.min()),
        "p01": float(np.quantile(errors, 0.01)),
        "p05": float(np.quantile(errors, 0.05)),
        "median": float(np.median(errors)),
        "p95": float(np.quantile(errors, 0.95)),
        "p99": float(np.quantile(errors, 0.99)),
        "max": float(errors.max()),
        "mean": float(errors.mean()),
        "std": float(errors.std()),
    }


def _evaluate(
    frame: pd.DataFrame,
    model: Any,
    scaler: Any,
    threshold: float,
    *,
    batch_size: int,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    errors = reconstruction_errors(
        model, scaler, frame, batch_size=batch_size
    )
    flags = errors > threshold
    return (
        {
            "date_start": frame["observation_date"].min().date().isoformat(),
            "date_end": frame["observation_date"].max().date().isoformat(),
            "observations": int(len(frame)),
            "flagged": int(flags.sum()),
            "flagged_proportion": float(flags.mean()),
            "reconstruction_error_distribution": _distribution(errors),
        },
        errors,
        flags,
    )


def _summary(results: dict[str, Any]) -> str:
    test = results["evaluation"]["test"]
    overlap = results["evaluation"]["isolation_forest_overlap"]
    lines = [
        "# Rainfall Autoencoder anomaly experiment",
        "",
        "Experimental unsupervised rainfall-anomaly results; anomaly flags are not confirmed drought events.",
        "",
        f"- Data: {results['dataset']['rows']:,} grid-cell/day rows across {results['dataset']['grid_cells']:,} cells; {results['features']['eligible_observations']:,} eligible with six features.",
        f"- Splits: train {results['splits']['train']['date_start']} to {results['splits']['train']['date_end']} ({results['splits']['train']['observations']:,}); validation {results['splits']['validation']['date_start']} to {results['splits']['validation']['date_end']} ({results['splits']['validation']['observations']:,}); test {results['splits']['test']['date_start']} to {results['splits']['test']['date_end']} ({results['splits']['test']['observations']:,}).",
        f"- Training-only threshold: {results['model']['threshold']['percentile']:.1f}th percentile = {results['model']['threshold']['value']:.8f} mean squared reconstruction error.",
        f"- Test: {test['flagged']:,}/{test['observations']:,} flagged ({test['flagged_proportion']:.2%}); error median {test['reconstruction_error_distribution']['median']:.6f}, p95 {test['reconstruction_error_distribution']['p95']:.6f}, p99 {test['reconstruction_error_distribution']['p99']:.6f}, max {test['reconstruction_error_distribution']['max']:.6f}.",
        f"- Isolation Forest overlap on identical test observations: {overlap['overlap']:,} shared flags; Jaccard {overlap['jaccard']!s}; agreement {overlap['agreement_proportion']:.2%}. This is descriptive consistency, not accuracy.",
        f"- Artifacts: `{results['artifacts']['directory']}`",
        "",
        "No independently labelled drought outcomes are available. Anomalous rainfall patterns are not equivalent to confirmed drought events; these results do not establish drought-detection accuracy.",
        "",
    ]
    return "\n".join(lines)


def run_experiment(
    dataset_path: str | Path = DEFAULT_DATASET,
    *,
    isolation_forest_artifact_dir: str | Path = ISOLATION_FOREST_ARTIFACT_DIR,
    training_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fit only on the established training split and save separate artifacts."""
    started = time.perf_counter()
    output_dir = DEFAULT_ARTIFACT_DIR.resolve()
    isolation_output_dir = Path(isolation_forest_artifact_dir).resolve()
    if (
        output_dir == isolation_output_dir
        or output_dir in isolation_output_dir.parents
        or isolation_output_dir in output_dir.parents
    ):
        raise ValueError("Autoencoder outputs must be separate from Isolation Forest artifacts")
    frame, manifest = load_and_validate_dataset(dataset_path)
    feature_frame = add_rainfall_features(frame)
    splits = chronological_splits(feature_frame)
    config = {**DEFAULT_TRAINING_CONFIG, **(training_config or {})}
    model, scaler, training_metadata = train_autoencoder(
        splits["train"], training_config=config
    )
    threshold = float(training_metadata["training"]["training_error_threshold"])

    validation_metrics, _, _ = _evaluate(
        splits["validation"], model, scaler, threshold, batch_size=int(config["batch_size"])
    )
    test_metrics, _, autoencoder_flags = _evaluate(
        splits["test"], model, scaler, threshold, batch_size=int(config["batch_size"])
    )

    isolation_forest_model_path = isolation_output_dir / "rainfall_isolation_forest.joblib"
    isolation_forest = load_model_bundle(isolation_forest_model_path)
    isolation_forest_scores = isolation_forest["pipeline"].score_samples(
        splits["test"].loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    )
    isolation_forest_flags = (
        isolation_forest_scores < float(isolation_forest["score_threshold"])
    )
    both = int(np.logical_and(autoencoder_flags, isolation_forest_flags).sum())
    union = int(np.logical_or(autoencoder_flags, isolation_forest_flags).sum())
    overlap = {
        "isolation_forest_artifact": str(isolation_forest_model_path.resolve()),
        "observations": int(len(splits["test"])),
        "autoencoder_flagged": int(autoencoder_flags.sum()),
        "isolation_forest_flagged": int(isolation_forest_flags.sum()),
        "overlap": both,
        "union": union,
        "jaccard": float(both / union) if union else None,
        "matching_flags": int(np.equal(autoencoder_flags, isolation_forest_flags).sum()),
        "agreement_proportion": float(
            np.equal(autoencoder_flags, isolation_forest_flags).mean()
        ),
        "interpretation": "flag consistency only; neither method supplies ground-truth labels",
    }

    split_metadata = {
        name: {
            "date_start": split["observation_date"].min().date().isoformat(),
            "date_end": split["observation_date"].max().date().isoformat(),
            "observations": int(len(split)),
        }
        for name, split in splits.items()
    }
    package_versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "torch": torch.__version__,
    }
    metadata = {
        **training_metadata,
        "split_dates": split_metadata,
        "dataset_sha256": manifest["output_sha256"],
        "versions": package_versions,
        "random_seeds": {
            "python": int(config["random_seed"]),
            "numpy": int(config["random_seed"]),
            "torch": int(config["random_seed"]),
        },
    }
    save_autoencoder_artifact(model, scaler, metadata, output_dir)

    eligible_count = int(sum(len(split) for split in splits.values()))
    results: dict[str, Any] = {
        "experiment": "rainfall_autoencoder",
        "interpretation": (
            "Unsupervised reconstruction-error anomalies; no independent drought labels. "
            "Anomalous rainfall patterns are not confirmed drought events."
        ),
        "dataset": {
            "path": str(Path(dataset_path).resolve()),
            "manifest_path": str(Path(f"{dataset_path}.manifest.json").resolve()),
            "sha256": manifest["output_sha256"],
            "rows": int(len(frame)),
            "grid_cells": int(frame["grid_cell_id"].nunique()),
            "date_start": frame["observation_date"].min().date().isoformat(),
            "date_end": frame["observation_date"].max().date().isoformat(),
        },
        "features": {
            "columns": list(FEATURE_COLUMNS),
            "eligible_observations": eligible_count,
            "excluded_insufficient_history": int(len(frame) - eligible_count),
            "grid_cells": int(frame["grid_cell_id"].nunique()),
        },
        "splits": split_metadata,
        "model": {
            "name": "PyTorch feed-forward Autoencoder",
            "architecture": "6 -> 4 -> 2 -> 4 -> 6",
            "device": "cpu",
            "config": config,
            "preprocessing": "StandardScaler fit on training observations only",
            "reconstruction_error": "mean squared error over six standardized features",
            "threshold": {
                "value": threshold,
                "percentile": float(config["threshold_percentile"]),
                "selection_data": "2024 training reconstruction errors only",
                "rule": "flag reconstruction error strictly greater than threshold",
            },
            "training": training_metadata["training"],
            "versions": package_versions,
            "random_seeds": metadata["random_seeds"],
        },
        "evaluation": {
            "validation_threshold_or_model_tuning": False,
            "validation": validation_metrics,
            "test": test_metrics,
            "isolation_forest_overlap": overlap,
        },
        "artifacts": {
            "directory": str(output_dir),
            "model_weights": str(output_dir / "rainfall_autoencoder.pt"),
            "preprocessing": str(output_dir / "rainfall_autoencoder_preprocessing.joblib"),
            "metadata": str(output_dir / "rainfall_autoencoder_metadata.json"),
            "results": str(output_dir / "rainfall_autoencoder_results.json"),
            "summary": str(output_dir / "rainfall_autoencoder_summary.md"),
        },
        "runtime_seconds": float(time.perf_counter() - started),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "rainfall_autoencoder_results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output_dir / "rainfall_autoencoder_summary.md").write_text(
        _summary(results), encoding="utf-8"
    )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    args = parser.parse_args()
    results = run_experiment(args.dataset)
    print(_summary(results))


if __name__ == "__main__":
    main()
