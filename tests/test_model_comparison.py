from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.anomaly.rainfall_features import FEATURE_COLUMNS  # noqa: E402
from scripts import generate_model_comparison as comparison_runner  # noqa: E402


def _predictions(*, include_split_support: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    dates = pd.to_datetime(
        [
            "2025-07-01",
            "2025-08-01",
            "2025-09-01",
            "2025-10-01",
            "2025-11-01",
            "2025-12-31",
        ]
    )
    values = {
        "grid_cell_id": ["18.00_74.00", "18.00_74.00", "18.25_74.00"] * 2,
        "observation_date": dates,
        "latitude": [18.0, 18.0, 18.25, 18.0, 18.0, 18.25],
        "longitude": [74.0] * 6,
        "rainfall_mm": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
        "rainfall_7d_mm": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        "rainfall_14d_mm": [2.0, 3.0, 4.0, 5.0, 6.0, 7.0],
        "rainfall_30d_mm": [3.0, 4.0, 5.0, 6.0, 7.0, 8.0],
        "consecutive_dry_days": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
        "rainfall_anomaly_365d_mm": [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0],
    }
    isolation_forest = pd.DataFrame(values)
    isolation_forest["anomaly_score"] = [-0.6, -0.5, -0.4, -0.3, -0.2, -0.7]
    isolation_forest["anomaly_flag"] = [True, True, False, False, False, True]
    autoencoder = pd.DataFrame(values)
    autoencoder["reconstruction_error"] = [0.3, 0.2, 0.4, 0.1, 0.12, 0.5]
    autoencoder["anomaly_flag"] = [True, False, True, False, False, True]
    if include_split_support:
        for date, cell in (
            ("2024-01-01", "18.50_74.00"),
            ("2025-01-01", "18.75_74.00"),
        ):
            for frame in (isolation_forest, autoencoder):
                support = frame.iloc[[0]].copy()
                support["grid_cell_id"] = cell
                support["observation_date"] = pd.Timestamp(date)
                frame.loc[len(frame)] = support.iloc[0]
    return isolation_forest, autoencoder


def _results() -> tuple[dict, dict]:
    return (
        {
            "dataset": {"sha256": "test-dataset-hash"},
            "splits": {
                "test": {
                    "start": "2025-07-01",
                    "end": "2025-12-31",
                    "observations": 6,
                }
            },
            "evaluation": {"test": {"isolation_forest": {"flagged": 3, "threshold": 0.5}}},
        },
        {
            "dataset": {"sha256": "test-dataset-hash"},
            "splits": {
                "test": {
                    "date_start": "2025-07-01",
                    "date_end": "2025-12-31",
                    "observations": 6,
                }
            },
            "model": {"threshold": {"value": 0.25}},
            "evaluation": {"test": {"flagged": 3}},
        },
    )


def test_row_comparison_rejects_key_misalignment_and_duplicates():
    isolation_forest, autoencoder = _predictions()
    bad_keys = autoencoder.copy()
    bad_keys.loc[0, "grid_cell_id"] = "18.50_74.00"
    with pytest.raises(ValueError, match="keys do not align"):
        comparison_runner.build_row_comparison(
            isolation_forest, bad_keys, expected_observations=6
        )

    duplicate = pd.concat([isolation_forest, isolation_forest.iloc[[0]]])
    with pytest.raises(ValueError, match="duplicate test"):
        comparison_runner.build_row_comparison(
            duplicate, autoencoder, expected_observations=6
        )


def test_aggregate_metrics_daily_output_and_saved_total_verification_are_reproducible():
    isolation_forest, autoencoder = _predictions()
    comparison = comparison_runner.build_row_comparison(
        isolation_forest, autoencoder, expected_observations=6
    )
    metrics, daily = comparison_runner.summarize_comparison(comparison)
    repeated_metrics, repeated_daily = comparison_runner.summarize_comparison(comparison)

    assert metrics == repeated_metrics
    pd.testing.assert_frame_equal(daily, repeated_daily)
    assert metrics["test_observations"] == 6
    assert metrics["isolation_forest"] == {
        "flagged": 3,
        "flagged_percentage": 50.0,
    }
    assert metrics["autoencoder"] == {"flagged": 3, "flagged_percentage": 50.0}
    assert metrics["flag_groups"] == {
        "both": 2,
        "isolation_forest_only": 1,
        "autoencoder_only": 1,
        "neither": 2,
    }
    assert metrics["jaccard_overlap"] == 0.5
    assert metrics["flag_agreement"]["matching"] == 4
    assert daily.loc[0, "mean_rainfall_mm"] == 0

    if_results, ae_results = _results()
    verification = comparison_runner.verify_saved_flag_totals(
        metrics, if_results, ae_results
    )
    assert verification["passed"]
    if_results["evaluation"]["test"]["isolation_forest"]["flagged"] = 2
    mismatch = comparison_runner.verify_saved_flag_totals(
        metrics, if_results, ae_results
    )
    assert not mismatch["passed"]
    assert mismatch["isolation_forest"]["difference"] == 1


def test_generator_uses_only_saved_inference_and_persists_aligned_outputs(
    tmp_path, monkeypatch
):
    isolation_forest, autoencoder = _predictions(include_split_support=True)
    results_if, results_ae = _results()
    dataset_path = tmp_path / "rainfall.csv.gz"
    dataset_path.write_bytes(b"fixture,not-used-by-mocked-loader")
    dataset_hash = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    results_if["dataset"]["sha256"] = dataset_hash
    results_ae["dataset"]["sha256"] = dataset_hash

    if_dir = tmp_path / "if-artifacts"
    ae_dir = tmp_path / "ae-artifacts"
    if_dir.mkdir()
    ae_dir.mkdir()
    (if_dir / "rainfall_anomaly_results.json").write_text(
        json.dumps(results_if), encoding="utf-8"
    )
    (ae_dir / "rainfall_autoencoder_results.json").write_text(
        json.dumps(results_ae), encoding="utf-8"
    )

    raw_frame = pd.DataFrame(
        {
            "grid_cell_id": ["18.00_74.00", "18.00_74.00"],
            "observation_date": pd.to_datetime(["2023-01-01", "2025-12-31"]),
            "latitude": [18.0, 18.0],
            "longitude": [74.0, 74.0],
            "rainfall_mm": [0.0, 1.0],
        }
    )
    manifest = {
        "output_sha256": dataset_hash,
        "rows_written_including_missing": 461416,
        "grid_cells_selected": 421,
    }
    called = []

    monkeypatch.setattr(
        comparison_runner,
        "load_and_validate_dataset",
        lambda _: (raw_frame, manifest),
    )
    monkeypatch.setattr(
        comparison_runner,
        "load_model_bundle",
        lambda _: {"score_threshold": 0.5},
    )
    monkeypatch.setattr(
        comparison_runner,
        "load_autoencoder_artifact",
        lambda _: (
            object(),
            object(),
            {
                "threshold": {
                    "value": 0.25,
                    "selection_data": "2024 training reconstruction errors only",
                }
            },
        ),
    )

    def infer_if(frame, _):
        called.append(("isolation_forest", frame))
        return isolation_forest.copy()

    def infer_ae(frame, _):
        called.append(("autoencoder", frame))
        return autoencoder.copy()

    monkeypatch.setattr(comparison_runner, "infer_rainfall_anomalies", infer_if)
    monkeypatch.setattr(comparison_runner, "infer_rainfall_autoencoder", infer_ae)
    output = tmp_path / "model_comparison"
    result = comparison_runner.generate_model_comparison(
        dataset_path=dataset_path,
        isolation_forest_dir=if_dir,
        autoencoder_dir=ae_dir,
        output_dir=output,
        expected_observations=6,
    )

    assert [name for name, _ in called] == ["isolation_forest", "autoencoder"]
    assert all(frame is raw_frame for _, frame in called)
    assert result["inference"]["model_fitting_performed"] is False
    assert result["saved_flag_total_verification"]["passed"]
    observations = pd.read_csv(output / "model_comparison_observations.csv.gz")
    assert len(observations) == 6
    assert set(observations["isolation_forest_flag"]) == {True, False}
    assert set(FEATURE_COLUMNS).issubset(observations.columns)
    daily = pd.read_csv(output / "model_comparison_daily.csv")
    assert {"mean_rainfall_mm", "isolation_forest_flagged", "autoencoder_flagged"} <= set(
        daily.columns
    )
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        comparison_runner.generate_model_comparison(
            dataset_path=dataset_path,
            isolation_forest_dir=if_dir,
            autoencoder_dir=ae_dir,
            output_dir=output,
            expected_observations=6,
        )
