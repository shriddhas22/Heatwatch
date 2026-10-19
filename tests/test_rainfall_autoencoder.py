from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.anomaly.rainfall_autoencoder import (  # noqa: E402
    DEFAULT_TRAINING_CONFIG,
    RainfallAutoencoder,
    infer_rainfall_autoencoder,
    load_autoencoder_artifact,
    reconstruction_errors,
    save_autoencoder_artifact,
    select_reconstruction_threshold,
    train_autoencoder,
)
from app.services.anomaly.rainfall_features import (  # noqa: E402
    FEATURE_COLUMNS,
    add_rainfall_features,
    chronological_splits,
)


def _training_frame(rows_per_cell: int = 80) -> pd.DataFrame:
    rng = np.random.default_rng(9)
    values = rng.normal(size=(rows_per_cell * 3, len(FEATURE_COLUMNS)))
    values[:, :4] = np.abs(values[:, :4])
    return pd.DataFrame(
        {
            **{
                column: values[:, index]
                for index, column in enumerate(FEATURE_COLUMNS)
            },
            "grid_cell_id": np.repeat(
                ["18.00_74.00", "18.25_74.00", "18.50_74.00"], rows_per_cell
            ),
            "observation_date": np.tile(
                pd.date_range("2024-01-01", periods=rows_per_cell, freq="D"), 3
            ),
        }
    )


def _raw_history(days: int = 400) -> pd.DataFrame:
    dates = pd.date_range("2023-01-01", periods=days, freq="D")
    return pd.DataFrame(
        {
            "observation_date": dates,
            "latitude": 18.0,
            "longitude": 74.0,
            "rainfall_mm": np.where(np.arange(days) % 9 == 0, 12.0, 0.0),
        }
    )


def _small_config(**overrides):
    return {
        **DEFAULT_TRAINING_CONFIG,
        "epochs": 3,
        "batch_size": 32,
        "random_seed": 17,
        **overrides,
    }


def test_autoencoder_output_shape_and_reconstruction_errors_are_finite():
    frame = _training_frame()
    values = frame.loc[:, FEATURE_COLUMNS].to_numpy()
    scaler = StandardScaler().fit(values)
    model = RainfallAutoencoder()
    reconstructed = model(torch.tensor(scaler.transform(values[:11]), dtype=torch.float32))
    assert reconstructed.shape == (11, len(FEATURE_COLUMNS))
    errors = reconstruction_errors(model, scaler, frame.iloc[:11])
    assert errors.shape == (11,)
    assert np.isfinite(errors).all()
    assert (errors >= 0).all()


def test_training_reproducibility_and_training_only_scaler_threshold():
    training = _training_frame()
    first_model, first_scaler, first_metadata = train_autoencoder(
        training, training_config=_small_config()
    )
    second_model, second_scaler, second_metadata = train_autoencoder(
        training, training_config=_small_config()
    )
    for key, value in first_model.state_dict().items():
        torch.testing.assert_close(value, second_model.state_dict()[key], rtol=0, atol=0)
    np.testing.assert_array_equal(first_scaler.mean_, second_scaler.mean_)

    np.testing.assert_allclose(
        first_scaler.mean_, training.loc[:, FEATURE_COLUMNS].to_numpy().mean(axis=0)
    )
    train_errors = reconstruction_errors(first_model, first_scaler, training)
    expected = np.percentile(train_errors, 95)
    assert first_metadata["training"]["training_error_threshold"] == pytest.approx(expected)
    assert first_metadata == second_metadata

    unchanged_threshold = select_reconstruction_threshold(train_errors, percentile=95)
    assert unchanged_threshold == pytest.approx(expected)


def test_threshold_rejects_invalid_training_errors():
    with pytest.raises(ValueError, match="non-empty"):
        select_reconstruction_threshold(np.array([]))
    with pytest.raises(ValueError, match="finite"):
        select_reconstruction_threshold(np.array([1.0, np.inf]))
    with pytest.raises(ValueError, match="percentile"):
        select_reconstruction_threshold(np.array([1.0, 2.0]), 100.0)


def test_saved_artifact_loading_and_inference_leave_insufficient_history_unscored(
    tmp_path,
):
    training = _training_frame()
    model, scaler, metadata = train_autoencoder(
        training, training_config=_small_config()
    )
    artifact_dir = tmp_path / "rainfall_autoencoder"
    save_autoencoder_artifact(model, scaler, metadata, artifact_dir)
    loaded_model, loaded_scaler, loaded_metadata = load_autoencoder_artifact(
        artifact_dir
    )
    assert loaded_metadata["feature_names"] == list(FEATURE_COLUMNS)
    assert loaded_metadata["threshold"]["selection_data"] == (
        "2024 training reconstruction errors only"
    )
    np.testing.assert_array_equal(
        reconstruction_errors(model, scaler, training),
        reconstruction_errors(loaded_model, loaded_scaler, training),
    )

    raw = _raw_history()
    inferred = infer_rainfall_autoencoder(raw, artifact_dir)
    assert inferred["reconstruction_error"].notna().sum() > 0
    assert inferred["anomaly_flag"].notna().sum() > 0
    assert inferred["reconstruction_error"].isna().sum() == 365
    insufficient = infer_rainfall_autoencoder(_raw_history(days=20), artifact_dir)
    assert insufficient["reconstruction_error"].isna().all()
    assert insufficient["anomaly_flag"].isna().all()


def test_invalid_and_duplicate_inference_input_is_rejected(tmp_path):
    model, scaler, metadata = train_autoencoder(
        _training_frame(), training_config=_small_config()
    )
    artifact_dir = tmp_path / "rainfall_autoencoder"
    save_autoencoder_artifact(model, scaler, metadata, artifact_dir)
    invalid = _raw_history(days=2)
    invalid.loc[0, "rainfall_mm"] = -1
    with pytest.raises(ValueError, match="negative"):
        infer_rainfall_autoencoder(invalid, artifact_dir)
    duplicate = pd.concat([_raw_history(days=2)] * 2, ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate"):
        infer_rainfall_autoencoder(duplicate, artifact_dir)


def test_shared_chronological_split_dates_remain_unchanged():
    dates = pd.date_range("2023-01-01", "2025-12-31", freq="D")
    raw = pd.DataFrame(
        {
            "observation_date": dates,
            "latitude": 18.0,
            "longitude": 74.0,
            "rainfall_mm": np.arange(len(dates), dtype=float) % 13,
        }
    )
    splits = chronological_splits(add_rainfall_features(raw))
    assert splits["train"]["observation_date"].dt.year.eq(2024).all()
    assert splits["validation"]["observation_date"].min() == pd.Timestamp("2025-01-01")
    assert splits["validation"]["observation_date"].max() == pd.Timestamp("2025-06-30")
    assert splits["test"]["observation_date"].min() == pd.Timestamp("2025-07-01")
    assert splits["test"]["observation_date"].max() == pd.Timestamp("2025-12-31")


def test_artifact_writer_refuses_isolation_forest_directory():
    from app.services.anomaly.rainfall_autoencoder import (
        save_autoencoder_artifact,
    )
    from scripts.train_rainfall_autoencoder import ISOLATION_FOREST_ARTIFACT_DIR

    model, scaler, metadata = train_autoencoder(
        _training_frame(), training_config=_small_config(epochs=1)
    )
    with pytest.raises(ValueError, match="must not share"):
        save_autoencoder_artifact(
            model, scaler, metadata, ISOLATION_FOREST_ARTIFACT_DIR
        )
