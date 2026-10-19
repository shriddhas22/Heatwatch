"""Generate row-level comparison outputs from the saved rainfall models."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.anomaly.rainfall_autoencoder import (  # noqa: E402
    infer_rainfall_autoencoder,
    load_autoencoder_artifact,
)
from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    chronological_splits,
)
from app.services.anomaly.rainfall_model import (  # noqa: E402
    infer_rainfall_anomalies,
    load_model_bundle,
)
from scripts.train_rainfall_anomaly import load_and_validate_dataset  # noqa: E402

DEFAULT_DATASET = (
    PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_grid.csv.gz"
)
DEFAULT_ISOLATION_FOREST_DIR = (
    PROJECT_ROOT / "data" / "drought" / "artifacts" / "rainfall_anomaly"
)
DEFAULT_AUTOENCODER_DIR = (
    PROJECT_ROOT / "data" / "drought" / "artifacts" / "rainfall_autoencoder"
)
DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT / "data" / "drought" / "artifacts" / "model_comparison"
)
TEST_START = pd.Timestamp("2025-07-01")
TEST_END = pd.Timestamp("2025-12-31")
EXPECTED_TEST_OBSERVATIONS = 77_464
KEY_COLUMNS = ("grid_cell_id", "observation_date")
OUTPUT_FILES = (
    "model_comparison_observations.csv.gz",
    "model_comparison_daily.csv",
    "model_comparison_results.json",
    "model_comparison_summary.md",
)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required saved experiment results not found: {path}")
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read saved experiment results {path}: {error}") from error
    if not isinstance(result, dict):
        raise ValueError(f"Saved experiment results must contain a JSON object: {path}")
    return result


def _split_matches(
    experiment: dict[str, Any],
    *,
    date_start: str,
    date_end: str,
    observations: int,
    autoencoder: bool,
) -> bool:
    split = experiment.get("splits", {}).get("test", {})
    start_key, end_key = (
        ("date_start", "date_end") if autoencoder else ("start", "end")
    )
    return (
        split.get(start_key) == date_start
        and split.get(end_key) == date_end
        and split.get("observations") == observations
    )


def _test_prediction_rows(
    predictions: pd.DataFrame,
    *,
    score_column: str,
    flag_column: str,
) -> pd.DataFrame:
    required = {
        *KEY_COLUMNS,
        "latitude",
        "longitude",
        *FEATURE_COLUMNS,
        score_column,
        flag_column,
    }
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Inference output is missing required columns: {sorted(missing)}")

    rows = predictions.copy()
    rows["observation_date"] = pd.to_datetime(
        rows["observation_date"], errors="coerce"
    )
    if rows["observation_date"].isna().any():
        raise ValueError("Inference output contains invalid observation dates")
    rows = rows.loc[rows["observation_date"].between(TEST_START, TEST_END)].copy()
    if rows.duplicated(list(KEY_COLUMNS)).any():
        raise ValueError("Inference output contains duplicate test grid-cell/date keys")
    if rows["grid_cell_id"].isna().any():
        raise ValueError("Inference output contains missing grid-cell identifiers")
    if rows[flag_column].isna().any():
        raise ValueError("Eligible test observations are missing model flags")
    scores = pd.to_numeric(rows[score_column], errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(scores).all():
        raise ValueError("Eligible test observations are missing finite model scores")
    feature_values = rows.loc[:, FEATURE_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(feature_values).all():
        raise ValueError("Eligible test observations contain missing or non-finite features")
    rows[flag_column] = rows[flag_column].astype(bool)
    return rows


def build_row_comparison(
    isolation_forest: pd.DataFrame,
    autoencoder: pd.DataFrame,
    *,
    expected_observations: int | None = EXPECTED_TEST_OBSERVATIONS,
) -> pd.DataFrame:
    """Join the models' test inference one-to-one, rejecting key or feature drift."""
    isolation_rows = _test_prediction_rows(
        isolation_forest,
        score_column="anomaly_score",
        flag_column="anomaly_flag",
    )
    autoencoder_rows = _test_prediction_rows(
        autoencoder,
        score_column="reconstruction_error",
        flag_column="anomaly_flag",
    )
    if len(isolation_rows) != len(autoencoder_rows):
        raise ValueError(
            "Model inference row counts differ: "
            f"Isolation Forest={len(isolation_rows)}, Autoencoder={len(autoencoder_rows)}"
        )
    if expected_observations is not None and (
        len(isolation_rows) != expected_observations
        or len(autoencoder_rows) != expected_observations
    ):
        raise ValueError(
            f"Expected {expected_observations} test observations; found "
            f"Isolation Forest={len(isolation_rows)}, Autoencoder={len(autoencoder_rows)}"
        )

    left_columns = [
        *KEY_COLUMNS,
        "latitude",
        "longitude",
        *FEATURE_COLUMNS,
        "anomaly_score",
        "anomaly_flag",
    ]
    right_columns = [
        *KEY_COLUMNS,
        "latitude",
        "longitude",
        *FEATURE_COLUMNS,
        "reconstruction_error",
        "anomaly_flag",
    ]
    joined = isolation_rows.loc[:, left_columns].merge(
        autoencoder_rows.loc[:, right_columns],
        on=list(KEY_COLUMNS),
        how="outer",
        suffixes=("_if", "_ae"),
        indicator=True,
        validate="one_to_one",
        sort=True,
    )
    if not joined["_merge"].eq("both").all():
        missing_if = int(joined["_merge"].eq("right_only").sum())
        missing_ae = int(joined["_merge"].eq("left_only").sum())
        raise ValueError(
            "Model test keys do not align: "
            f"missing Isolation Forest rows={missing_if}, missing Autoencoder rows={missing_ae}"
        )
    joined = joined.drop(columns="_merge")
    for column in ("latitude", "longitude", *FEATURE_COLUMNS):
        left = joined[f"{column}_if"].to_numpy(dtype=float)
        right = joined[f"{column}_ae"].to_numpy(dtype=float)
        if not np.array_equal(left, right, equal_nan=True):
            raise ValueError(f"Model inference feature values differ for {column}")

    result = joined.loc[
        :,
        [
            *KEY_COLUMNS,
            "latitude_if",
            "longitude_if",
            *[f"{column}_if" for column in FEATURE_COLUMNS],
            "anomaly_score",
            "anomaly_flag_if",
            "reconstruction_error",
            "anomaly_flag_ae",
        ],
    ].rename(
        columns={
            "latitude_if": "latitude",
            "longitude_if": "longitude",
            **{f"{column}_if": column for column in FEATURE_COLUMNS},
            "anomaly_flag_if": "isolation_forest_flag",
            "anomaly_flag_ae": "autoencoder_flag",
            "anomaly_score": "isolation_forest_score",
        }
    )
    if result.duplicated(list(KEY_COLUMNS)).any():
        raise ValueError("Joined model comparison contains duplicate grid-cell/date keys")
    return result.reset_index(drop=True)


def summarize_comparison(
    comparison: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Calculate flag agreement and daily test-period rainfall aggregates."""
    required = {
        *KEY_COLUMNS,
        "rainfall_mm",
        "isolation_forest_score",
        "isolation_forest_flag",
        "reconstruction_error",
        "autoencoder_flag",
    }
    missing = required - set(comparison.columns)
    if missing:
        raise ValueError(f"Comparison data is missing required columns: {sorted(missing)}")
    if comparison.empty or comparison.duplicated(list(KEY_COLUMNS)).any():
        raise ValueError("Comparison data must contain unique, non-empty grid-cell/date rows")

    if_flags = comparison["isolation_forest_flag"].to_numpy(dtype=bool)
    ae_flags = comparison["autoencoder_flag"].to_numpy(dtype=bool)
    both = int(np.logical_and(if_flags, ae_flags).sum())
    if_only = int(np.logical_and(if_flags, ~ae_flags).sum())
    ae_only = int(np.logical_and(~if_flags, ae_flags).sum())
    neither = int(np.logical_and(~if_flags, ~ae_flags).sum())
    union = both + if_only + ae_only
    observations = len(comparison)
    metrics = {
        "test_observations": int(observations),
        "isolation_forest": {
            "flagged": int(if_flags.sum()),
            "flagged_percentage": float(if_flags.mean() * 100),
        },
        "autoencoder": {
            "flagged": int(ae_flags.sum()),
            "flagged_percentage": float(ae_flags.mean() * 100),
        },
        "flag_groups": {
            "both": both,
            "isolation_forest_only": if_only,
            "autoencoder_only": ae_only,
            "neither": neither,
        },
        "jaccard_overlap": float(both / union) if union else None,
        "flag_agreement": {
            "matching": int((both + neither)),
            "proportion": float((both + neither) / observations),
            "percentage": float((both + neither) / observations * 100),
        },
    }

    daily = (
        comparison.assign(
            observation_date=pd.to_datetime(comparison["observation_date"]),
            isolation_forest_flag=if_flags,
            autoencoder_flag=ae_flags,
        )
        .groupby("observation_date", sort=True)
        .agg(
            observations=("rainfall_mm", "size"),
            mean_rainfall_mm=("rainfall_mm", "mean"),
            isolation_forest_flagged=("isolation_forest_flag", "sum"),
            autoencoder_flagged=("autoencoder_flag", "sum"),
        )
        .reset_index()
    )
    daily["observation_date"] = daily["observation_date"].dt.strftime("%Y-%m-%d")
    for column in (
        "observations",
        "isolation_forest_flagged",
        "autoencoder_flagged",
    ):
        daily[column] = daily[column].astype(int)
    return metrics, daily


def verify_saved_flag_totals(
    metrics: dict[str, Any],
    isolation_forest_results: dict[str, Any],
    autoencoder_results: dict[str, Any],
) -> dict[str, Any]:
    """Compare regenerated counts with saved experiment test metrics."""
    expected_if = int(
        isolation_forest_results["evaluation"]["test"]["isolation_forest"]["flagged"]
    )
    expected_ae = int(autoencoder_results["evaluation"]["test"]["flagged"])
    actual_if = int(metrics["isolation_forest"]["flagged"])
    actual_ae = int(metrics["autoencoder"]["flagged"])
    return {
        "passed": actual_if == expected_if and actual_ae == expected_ae,
        "isolation_forest": {
            "saved_flagged": expected_if,
            "regenerated_flagged": actual_if,
            "matches": actual_if == expected_if,
            "difference": actual_if - expected_if,
        },
        "autoencoder": {
            "saved_flagged": expected_ae,
            "regenerated_flagged": actual_ae,
            "matches": actual_ae == expected_ae,
            "difference": actual_ae - expected_ae,
        },
    }


def _validate_saved_metadata(
    manifest: dict[str, Any],
    isolation_forest_bundle: dict[str, Any],
    autoencoder_metadata: dict[str, Any],
    isolation_forest_results: dict[str, Any],
    autoencoder_results: dict[str, Any],
    expected_observations: int,
) -> tuple[float, float]:
    manifest_hash = manifest.get("output_sha256")
    for label, results in (
        ("Isolation Forest", isolation_forest_results),
        ("Autoencoder", autoencoder_results),
    ):
        dataset = results.get("dataset", {})
        if dataset.get("sha256") != manifest_hash:
            raise ValueError(
                f"{label} saved results refer to a different rainfall dataset hash"
            )
    if manifest.get("rows_written_including_missing") != 461_416:
        raise ValueError("Processed dataset row count differs from the validated experiment")
    if manifest.get("grid_cells_selected") != 421:
        raise ValueError("Processed dataset grid-cell count differs from the experiment")

    date_start, date_end = TEST_START.date().isoformat(), TEST_END.date().isoformat()
    if not _split_matches(
        isolation_forest_results,
        date_start=date_start,
        date_end=date_end,
        observations=expected_observations,
        autoencoder=False,
    ):
        raise ValueError("Isolation Forest saved test split differs from the required test period")
    if not _split_matches(
        autoencoder_results,
        date_start=date_start,
        date_end=date_end,
        observations=expected_observations,
        autoencoder=True,
    ):
        raise ValueError("Autoencoder saved test split differs from the required test period")

    if_threshold = float(isolation_forest_bundle["score_threshold"])
    saved_if_threshold = float(
        isolation_forest_results["evaluation"]["test"]["isolation_forest"]["threshold"]
    )
    if not np.isclose(if_threshold, saved_if_threshold, rtol=0, atol=1e-12):
        raise ValueError("Isolation Forest artifact threshold differs from saved results")
    ae_threshold = float(autoencoder_metadata["threshold"]["value"])
    saved_ae_threshold = float(
        autoencoder_results["model"]["threshold"]["value"]
    )
    if not np.isclose(ae_threshold, saved_ae_threshold, rtol=0, atol=1e-12):
        raise ValueError("Autoencoder artifact threshold differs from saved results")
    if autoencoder_metadata["threshold"].get("selection_data") != (
        "2024 training reconstruction errors only"
    ):
        raise ValueError("Autoencoder threshold metadata does not confirm training-only selection")
    return if_threshold, ae_threshold


def _summary_markdown(
    metrics: dict[str, Any],
    verification: dict[str, Any],
    *,
    dataset_hash: str,
    if_threshold: float,
    ae_threshold: float,
) -> str:
    checks = "passed" if verification["passed"] else "FAILED"
    return "\n".join(
        [
            "# Rainfall model comparison",
            "",
            "Inference-only comparison of the saved Isolation Forest and Autoencoder. "
            "Anomalies are not confirmed drought events; flag agreement is descriptive consistency, not accuracy.",
            "",
            f"- Test period: {TEST_START.date()} to {TEST_END.date()}",
            f"- Matched test observations: {metrics['test_observations']:,}",
            f"- Isolation Forest: {metrics['isolation_forest']['flagged']:,} flagged "
            f"({metrics['isolation_forest']['flagged_percentage']:.2f}%); frozen score threshold {if_threshold:.12g}.",
            f"- Autoencoder: {metrics['autoencoder']['flagged']:,} flagged "
            f"({metrics['autoencoder']['flagged_percentage']:.2f}%); training-only reconstruction-error threshold {ae_threshold:.12g}.",
            f"- Both: {metrics['flag_groups']['both']:,}; Isolation Forest only: "
            f"{metrics['flag_groups']['isolation_forest_only']:,}; Autoencoder only: "
            f"{metrics['flag_groups']['autoencoder_only']:,}; neither: "
            f"{metrics['flag_groups']['neither']:,}.",
            f"- Jaccard overlap: {metrics['jaccard_overlap']}; binary flag agreement: "
            f"{metrics['flag_agreement']['percentage']:.2f}%.",
            f"- Saved flag-total verification: {checks}.",
            f"- Validated dataset SHA-256: `{dataset_hash}`.",
            "",
        ]
    )


def generate_model_comparison(
    *,
    dataset_path: str | Path = DEFAULT_DATASET,
    isolation_forest_dir: str | Path = DEFAULT_ISOLATION_FOREST_DIR,
    autoencoder_dir: str | Path = DEFAULT_AUTOENCODER_DIR,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    expected_observations: int = EXPECTED_TEST_OBSERVATIONS,
) -> dict[str, Any]:
    """Validate source data, run saved-model inference, and persist comparison outputs."""
    output = Path(output_dir).resolve()
    if output == Path(isolation_forest_dir).resolve() or Path(
        isolation_forest_dir
    ).resolve() in output.parents:
        raise ValueError("Comparison output must not be inside the Isolation Forest artifact directory")
    if output == Path(autoencoder_dir).resolve() or Path(autoencoder_dir).resolve() in output.parents:
        raise ValueError("Comparison output must not be inside the Autoencoder artifact directory")
    existing = [output / name for name in OUTPUT_FILES if (output / name).exists()]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite existing model-comparison outputs: "
            + ", ".join(str(path) for path in existing)
        )

    frame, manifest = load_and_validate_dataset(dataset_path)
    if manifest.get("output_sha256") != hashlib.sha256(
        Path(dataset_path).read_bytes()
    ).hexdigest():
        raise ValueError("Validated rainfall dataset hash changed before inference")
    if not frame["observation_date"].min().date() <= TEST_START.date():
        raise ValueError("Validated dataset does not cover the required test period")
    if not frame["observation_date"].max().date() >= TEST_END.date():
        raise ValueError("Validated dataset does not cover the required test period")

    if_results_path = Path(isolation_forest_dir) / "rainfall_anomaly_results.json"
    ae_results_path = Path(autoencoder_dir) / "rainfall_autoencoder_results.json"
    if_results = _read_json(if_results_path)
    ae_results = _read_json(ae_results_path)
    bundle = load_model_bundle(Path(isolation_forest_dir) / "rainfall_isolation_forest.joblib")
    _, _, ae_metadata = load_autoencoder_artifact(autoencoder_dir)
    if_threshold, ae_threshold = _validate_saved_metadata(
        manifest,
        bundle,
        ae_metadata,
        if_results,
        ae_results,
        expected_observations,
    )

    if_predictions = infer_rainfall_anomalies(
        frame, Path(isolation_forest_dir) / "rainfall_isolation_forest.joblib"
    )
    ae_predictions = infer_rainfall_autoencoder(frame, autoencoder_dir)
    if_test = chronological_splits(if_predictions)["test"]
    ae_test = chronological_splits(ae_predictions)["test"]
    expected_start = if_test["observation_date"].min().date().isoformat()
    expected_end = if_test["observation_date"].max().date().isoformat()
    if (
        expected_start != TEST_START.date().isoformat()
        or expected_end != TEST_END.date().isoformat()
        or len(if_test) != expected_observations
        or len(ae_test) != expected_observations
    ):
        raise ValueError(
            "Chronological feature split does not match the expected test period/count: "
            f"Isolation Forest={len(if_test)} ({expected_start} to {expected_end}), "
            f"Autoencoder={len(ae_test)}"
        )
    comparison = build_row_comparison(
        if_test,
        ae_test,
        expected_observations=expected_observations,
    )
    metrics, daily = summarize_comparison(comparison)
    verification = verify_saved_flag_totals(metrics, if_results, ae_results)

    output.mkdir(parents=True, exist_ok=True)
    observation_path = output / OUTPUT_FILES[0]
    daily_path = output / OUTPUT_FILES[1]
    results_path = output / OUTPUT_FILES[2]
    summary_path = output / OUTPUT_FILES[3]
    comparison.to_csv(observation_path, index=False, compression="gzip")
    daily.to_csv(daily_path, index=False)
    results = {
        "experiment": "rainfall_model_comparison",
        "interpretation": (
            "Anomalous rainfall patterns are not confirmed drought events. "
            "Model agreement is descriptive consistency, not accuracy."
        ),
        "dataset": {
            "path": str(Path(dataset_path).resolve()),
            "sha256": manifest["output_sha256"],
            "rows": int(len(frame)),
            "grid_cells": int(frame["grid_cell_id"].nunique()),
        },
        "test_period": {
            "date_start": TEST_START.date().isoformat(),
            "date_end": TEST_END.date().isoformat(),
            "observations": metrics["test_observations"],
        },
        "features": list(FEATURE_COLUMNS),
        "thresholds": {
            "isolation_forest_score": if_threshold,
            "autoencoder_reconstruction_error": ae_threshold,
            "autoencoder_threshold_selection": "2024 training reconstruction errors only",
        },
        "metrics": metrics,
        "saved_flag_total_verification": verification,
        "inference": {
            "models_loaded_from_saved_artifacts": True,
            "model_fitting_performed": False,
            "threshold_tuning_performed": False,
        },
        "outputs": {
            "observations": str(observation_path.resolve()),
            "daily": str(daily_path.resolve()),
            "results": str(results_path.resolve()),
            "summary": str(summary_path.resolve()),
        },
    }
    results_path.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    summary_path.write_text(
        _summary_markdown(
            metrics,
            verification,
            dataset_hash=manifest["output_sha256"],
            if_threshold=if_threshold,
            ae_threshold=ae_threshold,
        ),
        encoding="utf-8",
    )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--isolation-forest-dir", type=Path, default=DEFAULT_ISOLATION_FOREST_DIR)
    parser.add_argument("--autoencoder-dir", type=Path, default=DEFAULT_AUTOENCODER_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    results = generate_model_comparison(
        dataset_path=args.dataset,
        isolation_forest_dir=args.isolation_forest_dir,
        autoencoder_dir=args.autoencoder_dir,
        output_dir=args.output_dir,
    )
    print(json.dumps(results, indent=2))
    if not results["saved_flag_total_verification"]["passed"]:
        print(
            "WARNING: regenerated model flag totals do not match saved experiment results; "
            f"see {results['outputs']['results']}",
            file=sys.stderr,
        )
        return 2
    print(f"Comparison outputs: {results['outputs']['observations']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
