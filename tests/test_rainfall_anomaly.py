from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    add_rainfall_features,
    chronological_splits,
)
from app.services.anomaly.rainfall_model import (  # noqa: E402
    fit_rainfall_model,
    infer_rainfall_anomalies,
    load_model_bundle,
    save_model_bundle,
)
from scripts.train_rainfall_anomaly import (  # noqa: E402
    load_and_validate_dataset,
    run_experiment,
)


def _raw_frame(
    dates: pd.DatetimeIndex,
    *,
    cells: int = 1,
    rainfall: np.ndarray | None = None,
) -> pd.DataFrame:
    values = np.asarray(rainfall if rainfall is not None else np.arange(len(dates)) % 9)
    return pd.concat(
        [
            pd.DataFrame(
                {
                    "observation_date": dates,
                    "latitude": 18.0 + cell * 0.25,
                    "longitude": 74.0,
                    "rainfall_mm": values,
                }
            )
            for cell in range(cells)
        ],
        ignore_index=True,
    )


def _full_history() -> pd.DataFrame:
    dates = pd.date_range("2023-01-01", "2025-12-31", freq="D")
    frames = []
    for index, (latitude, longitude) in enumerate(((18.0, 74.0), (18.25, 74.0))):
        day = np.arange(len(dates))
        rain = ((day * (index + 3)) % 17).astype(float) / 2
        rain[(day % 73) == 0] += 25
        frames.append(
            pd.DataFrame(
                {
                    "observation_date": dates,
                    "latitude": latitude,
                    "longitude": longitude,
                    "rainfall_mm": rain,
                    "source_file": dates.year.astype(str),
                    "units": "mm",
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _write_dataset(tmp_path: Path) -> Path:
    frame = _full_history()
    dataset = tmp_path / "rainfall.csv.gz"
    frame.to_csv(dataset, index=False, compression="gzip")
    manifest = {
        "output_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "rows_written_including_missing": len(frame),
        "grid_cells_selected": 2,
        "missing_rainfall_rows": 0,
        "input_files": [
            {"start_date": "2023-01-01", "end_date": "2024-12-31"},
            {"start_date": "2023-01-01", "end_date": "2025-12-31"},
        ],
    }
    Path(f"{dataset}.manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return dataset


def test_rolling_totals_and_features_do_not_use_future_values():
    dates = pd.date_range("2024-01-01", periods=40, freq="D")
    frame = _raw_frame(dates, rainfall=np.arange(1, 41, dtype=float))
    features = add_rainfall_features(frame)
    assert features.loc[6, "rainfall_7d_mm"] == 28
    assert features.loc[13, "rainfall_14d_mm"] == 105
    assert features.loc[29, "rainfall_30d_mm"] == 465

    changed = frame.copy()
    changed.loc[30:, "rainfall_mm"] = 1000
    changed_features = add_rainfall_features(changed)
    pd.testing.assert_series_equal(
        features.loc[:29, list(FEATURE_COLUMNS)].stack(),
        changed_features.loc[:29, list(FEATURE_COLUMNS)].stack(),
        check_names=False,
    )


def test_grid_cells_gaps_missing_values_and_dry_day_runs_are_separate():
    dates = pd.date_range("2024-01-01", periods=30, freq="D")
    first = _raw_frame(dates, rainfall=np.zeros(len(dates)))
    second = _raw_frame(
        dates,
        cells=2,
        rainfall=np.full(len(dates), 20.0),
    ).iloc[len(dates) :].copy()
    frame = pd.concat([first, second], ignore_index=True)
    frame = frame.loc[
        ~(
            frame["latitude"].eq(18.0)
            & frame["observation_date"].eq(pd.Timestamp("2024-01-10"))
        )
    ].copy()
    frame.loc[
        frame["latitude"].eq(18.0)
        & frame["observation_date"].eq(pd.Timestamp("2024-01-15")),
        "rainfall_mm",
    ] = np.nan
    features = add_rainfall_features(frame)

    cell_a = features.loc[features["latitude"].eq(18.0)].set_index("observation_date")
    cell_b = features.loc[features["latitude"].eq(18.25)].set_index("observation_date")
    assert pd.isna(cell_a.loc[pd.Timestamp("2024-01-11"), "rainfall_7d_mm"])
    assert pd.isna(cell_a.loc[pd.Timestamp("2024-01-15"), "rainfall_7d_mm"])
    assert pd.isna(cell_a.loc[pd.Timestamp("2024-01-16"), "rainfall_7d_mm"])
    assert cell_a.loc[pd.Timestamp("2024-01-24"), "rainfall_7d_mm"] == 0
    assert cell_b.loc[pd.Timestamp("2024-01-10"), "rainfall_7d_mm"] == 140
    assert cell_a.loc[pd.Timestamp("2024-01-09"), "consecutive_dry_days"] == 9
    assert np.isnan(cell_a.loc[pd.Timestamp("2024-01-15"), "consecutive_dry_days"])
    assert cell_a.loc[pd.Timestamp("2024-01-16"), "consecutive_dry_days"] == 1


def test_dry_day_threshold_resets_on_wet_or_missing_values():
    dates = pd.date_range("2024-01-01", periods=8, freq="D")
    frame = _raw_frame(
        dates,
        rainfall=np.array([0.0, 1.0, 1.1, 0.0, 0.0, np.nan, 0.0, 0.0]),
    )
    result = add_rainfall_features(frame)["consecutive_dry_days"].tolist()
    assert result[:5] == [1, 2, 0, 1, 2]
    assert np.isnan(result[5])
    assert result[6:] == [1, 2]


def test_chronological_splits_and_preprocessing_fit_on_train_only():
    features = add_rainfall_features(_full_history())
    splits = chronological_splits(features)
    assert splits["train"]["observation_date"].max() == pd.Timestamp("2024-12-31")
    assert splits["validation"]["observation_date"].min() == pd.Timestamp("2025-01-01")
    assert splits["validation"]["observation_date"].max() == pd.Timestamp("2025-06-30")
    assert splits["test"]["observation_date"].min() == pd.Timestamp("2025-07-01")
    assert splits["train"]["observation_date"].max() < splits["validation"]["observation_date"].min()
    assert splits["validation"]["observation_date"].max() < splits["test"]["observation_date"].min()

    model = fit_rainfall_model(
        splits["train"],
        model_parameters={"n_estimators": 12, "n_jobs": 1, "random_state": 19},
    )
    training_matrix = splits["train"].loc[:, FEATURE_COLUMNS].to_numpy()
    scaler = model["pipeline"].named_steps["scaler"]
    np.testing.assert_allclose(scaler.mean_, training_matrix.mean(axis=0))
    assert not np.allclose(
        scaler.mean_, splits["test"].loc[:, FEATURE_COLUMNS].to_numpy().mean(axis=0)
    )
    expected_threshold = splits["train"].groupby("grid_cell_id")["rainfall_7d_mm"].quantile(0.05)
    assert model["baseline_thresholds_mm"] == pytest.approx(expected_threshold.to_dict())


def test_training_is_reproducible_and_model_round_trips_for_inference(tmp_path):
    splits = chronological_splits(add_rainfall_features(_full_history()))
    params = {"n_estimators": 15, "n_jobs": 1, "random_state": 23}
    first = fit_rainfall_model(splits["train"], model_parameters=params)
    second = fit_rainfall_model(splits["train"], model_parameters=params)
    test_matrix = splits["test"].loc[:, FEATURE_COLUMNS].to_numpy()
    np.testing.assert_array_equal(
        first["pipeline"].score_samples(test_matrix),
        second["pipeline"].score_samples(test_matrix),
    )
    path = save_model_bundle(first, tmp_path / "model.joblib")
    assert load_model_bundle(path)["feature_names"] == list(FEATURE_COLUMNS)

    inference = infer_rainfall_anomalies(_full_history(), path)
    assert inference["grid_cell_id"].nunique() == 2
    assert inference["anomaly_score"].notna().any()
    assert inference["anomaly_flag"].notna().any()
    insufficient = infer_rainfall_anomalies(
        _raw_frame(pd.date_range("2025-01-01", periods=2, freq="D")), path
    )
    assert insufficient["anomaly_score"].isna().all()
    assert insufficient["anomaly_flag"].isna().all()


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("observation_date", "not-a-date", "invalid"),
        ("latitude", np.inf, "finite"),
        ("rainfall_mm", -0.1, "negative"),
        ("rainfall_mm", np.inf, "non-finite"),
    ],
)
def test_invalid_input_fails_explicitly(column, value, message):
    frame = _raw_frame(pd.date_range("2024-01-01", periods=1, freq="D"))
    frame[column] = frame[column].astype(object)
    frame.loc[0, column] = value
    with pytest.raises(ValueError, match=message):
        add_rainfall_features(frame)


def test_duplicate_cell_date_is_rejected():
    frame = _raw_frame(pd.date_range("2024-01-01", periods=1, freq="D"))
    frame = pd.concat([frame, frame], ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate"):
        add_rainfall_features(frame)


def test_dataset_validation_and_results_files_are_generated(tmp_path):
    dataset = _write_dataset(tmp_path)
    loaded, _ = load_and_validate_dataset(dataset)
    assert len(loaded) == 2 * 1096
    result = run_experiment(
        dataset,
        tmp_path / "artifacts",
        model_parameters={"n_estimators": 10, "n_jobs": 1, "random_state": 42},
    )
    assert Path(result["artifacts"]["model"]).is_file()
    results_path = Path(result["artifacts"]["results_json"])
    summary_path = Path(result["artifacts"]["summary_markdown"])
    persisted = json.loads(results_path.read_text(encoding="utf-8"))
    assert persisted["evaluation"]["test"]["observations"] > 0
    assert persisted["evaluation"]["test"]["baseline"]["flagged"] > 0
    assert persisted["baseline"]["training_proportion"] > 0
    assert persisted["dataset"]["validation"]["grid_cell_date_duplicates"] == 0
    assert persisted["dataset"]["validation"]["daily_date_gaps"] == 0
    assert "not equivalent to confirmed drought events" in summary_path.read_text(
        encoding="utf-8"
    )
    assert result["features"]["excluded_insufficient_history"] == 2 * 365


def test_missing_dataset_reports_exact_required_path(tmp_path):
    missing = tmp_path / "missing.csv.gz"
    with pytest.raises(FileNotFoundError, match="Required processed rainfall dataset") as error:
        load_and_validate_dataset(missing)
    assert str(missing) in str(error.value)
