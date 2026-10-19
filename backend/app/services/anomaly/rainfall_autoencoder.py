"""Training, persistence, scoring, and inference for rainfall Autoencoders."""
from __future__ import annotations

import json
import platform
import random
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import torch
from sklearn.preprocessing import StandardScaler
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from app.services.anomaly.rainfall_features import (
    FEATURE_COLUMNS,
    add_rainfall_features,
)

DEFAULT_TRAINING_CONFIG: dict[str, Any] = {
    "hidden_dimensions": [4, 2],
    "activation": "ReLU",
    "epochs": 50,
    "batch_size": 1024,
    "learning_rate": 0.001,
    "threshold_percentile": 95.0,
    "random_seed": 42,
    "device": "cpu",
    "num_workers": 0,
}


class RainfallAutoencoder(nn.Module):
    """Compact 6 -> 4 -> 2 -> 4 -> 6 feed-forward Autoencoder."""

    def __init__(self, input_dimensions: int = len(FEATURE_COLUMNS)) -> None:
        super().__init__()
        if input_dimensions != len(FEATURE_COLUMNS):
            raise ValueError(
                f"Rainfall Autoencoder requires {len(FEATURE_COLUMNS)} input features"
            )
        self.encoder = nn.Sequential(
            nn.Linear(input_dimensions, 4),
            nn.ReLU(),
            nn.Linear(4, 2),
        )
        self.decoder = nn.Sequential(
            nn.Linear(2, 4),
            nn.ReLU(),
            nn.Linear(4, input_dimensions),
        )

    def forward(self, values: torch.Tensor) -> torch.Tensor:
        return self.decoder(self.encoder(values))


def _feature_matrix(frame: pd.DataFrame) -> np.ndarray:
    missing = set(FEATURE_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing Autoencoder feature columns: {sorted(missing)}")
    values = frame.loc[:, FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    if not np.isfinite(values).all():
        raise ValueError("Autoencoder features must be complete and finite")
    return values


def reconstruction_errors(
    model: RainfallAutoencoder,
    scaler: StandardScaler,
    features: pd.DataFrame,
    *,
    batch_size: int = 8192,
) -> np.ndarray:
    """Return mean squared reconstruction error per standardized observation."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    values = _feature_matrix(features)
    if len(values) == 0:
        raise ValueError("At least one eligible observation is required")
    scaled = scaler.transform(values).astype(np.float32, copy=False)
    model = model.to("cpu")
    model.eval()
    errors: list[np.ndarray] = []
    with torch.inference_mode():
        for start in range(0, len(scaled), batch_size):
            batch = torch.from_numpy(scaled[start : start + batch_size])
            reconstructed = model(batch)
            batch_errors = torch.mean((reconstructed - batch) ** 2, dim=1)
            errors.append(batch_errors.cpu().numpy())
    result = np.concatenate(errors)
    if result.shape != (len(values),) or not np.isfinite(result).all():
        raise ValueError("Autoencoder produced invalid reconstruction errors")
    return result


def select_reconstruction_threshold(
    training_errors: np.ndarray, percentile: float = 95.0
) -> float:
    """Select a high-error cutoff from training reconstruction errors only."""
    errors = np.asarray(training_errors, dtype=np.float64)
    if errors.ndim != 1 or errors.size == 0:
        raise ValueError("Training reconstruction errors must be a non-empty vector")
    if not np.isfinite(errors).all():
        raise ValueError("Training reconstruction errors must be finite")
    if not 0 < percentile < 100:
        raise ValueError("threshold percentile must be greater than 0 and less than 100")
    return float(np.percentile(errors, percentile))


def train_autoencoder(
    training: pd.DataFrame,
    *,
    training_config: dict[str, Any] | None = None,
) -> tuple[RainfallAutoencoder, StandardScaler, dict[str, Any]]:
    """Fit the scaler and fixed-epoch Autoencoder on training rows only."""
    config = {**DEFAULT_TRAINING_CONFIG, **(training_config or {})}
    values = _feature_matrix(training)
    if len(values) < 2:
        raise ValueError("At least two eligible training observations are required")
    if config["hidden_dimensions"] != [4, 2] or config["activation"] != "ReLU":
        raise ValueError("The Autoencoder architecture is fixed at 6 -> 4 -> 2 -> 4 -> 6 with ReLU")
    if config["device"] != "cpu":
        raise ValueError("This experiment is configured to run on CPU only")
    if int(config["epochs"]) < 1 or int(config["batch_size"]) < 1:
        raise ValueError("epochs and batch_size must be positive")
    if float(config["learning_rate"]) <= 0:
        raise ValueError("learning_rate must be positive")
    percentile = float(config["threshold_percentile"])

    seed = int(config["random_seed"])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    scaler = StandardScaler()
    scaled = scaler.fit_transform(values).astype(np.float32, copy=False)
    model = RainfallAutoencoder()
    optimizer = torch.optim.Adam(model.parameters(), lr=float(config["learning_rate"]))
    criterion = nn.MSELoss()
    generator = torch.Generator(device="cpu")
    generator.manual_seed(seed)
    loader = DataLoader(
        TensorDataset(torch.from_numpy(scaled)),
        batch_size=int(config["batch_size"]),
        shuffle=True,
        num_workers=int(config["num_workers"]),
        generator=generator,
        drop_last=False,
    )

    epoch_losses: list[float] = []
    model.train()
    for _ in range(int(config["epochs"])):
        total_loss = 0.0
        observation_count = 0
        for (batch,) in loader:
            optimizer.zero_grad(set_to_none=True)
            reconstructed = model(batch)
            loss = criterion(reconstructed, batch)
            loss.backward()
            optimizer.step()
            total_loss += float(loss.detach()) * len(batch)
            observation_count += len(batch)
        epoch_losses.append(total_loss / observation_count)

    errors = reconstruction_errors(
        model, scaler, training, batch_size=int(config["batch_size"])
    )
    threshold = select_reconstruction_threshold(errors, percentile)
    training_metadata = {
        "training_observations": int(len(training)),
        "training_error_threshold": threshold,
        "threshold_percentile": percentile,
        "training_error_mean": float(np.mean(errors)),
        "training_error_median": float(np.median(errors)),
        "training_flagged": int((errors > threshold).sum()),
        "final_epoch_mean_squared_error": float(epoch_losses[-1]),
        "epoch_mean_squared_errors": epoch_losses,
        "scaler_fit_scope": "2024 training observations only",
        "model_fit_scope": "2024 training observations only",
        "threshold_fit_scope": "2024 training reconstruction errors only",
    }
    return model.eval(), scaler, {
        "config": config,
        "training": training_metadata,
    }


def save_autoencoder_artifact(
    model: RainfallAutoencoder,
    scaler: StandardScaler,
    metadata: dict[str, Any],
    artifact_dir: str | Path,
) -> Path:
    """Save weights, fitted preprocessing, and JSON metadata separately."""
    destination = Path(artifact_dir).resolve()
    isolation_forest_dir = (
        Path(__file__).resolve().parents[4]
        / "data"
        / "drought"
        / "artifacts"
        / "rainfall_anomaly"
    ).resolve()
    if (
        destination == isolation_forest_dir
        or isolation_forest_dir in destination.parents
        or destination in isolation_forest_dir.parents
    ):
        raise ValueError(
            "Autoencoder artifacts must not share or contain the Isolation Forest artifact directory"
        )
    destination.mkdir(parents=True, exist_ok=True)
    model_path = destination / "rainfall_autoencoder.pt"
    scaler_path = destination / "rainfall_autoencoder_preprocessing.joblib"
    metadata_path = destination / "rainfall_autoencoder_metadata.json"

    torch.save(
        {key: value.detach().cpu() for key, value in model.state_dict().items()},
        model_path,
    )
    joblib.dump(scaler, scaler_path)
    versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "torch": str(torch.__version__),
    }
    bundle_metadata = {
        **metadata,
        "artifact_schema_version": 1,
        "feature_names": list(FEATURE_COLUMNS),
        "architecture": {
            "input_dimensions": len(FEATURE_COLUMNS),
            "hidden_dimensions": [4, 2],
            "activation": "ReLU",
            "output_activation": "linear",
            "reconstruction_error": "mean squared error over six standardized features",
        },
        "threshold": {
            "value": float(metadata["training"]["training_error_threshold"]),
            "percentile": float(metadata["training"]["threshold_percentile"]),
            "rule": "flag reconstruction_error strictly greater than training percentile threshold",
            "selection_data": "2024 training reconstruction errors only",
        },
        "artifacts": {
            "model_weights": str(model_path),
            "preprocessing": str(scaler_path),
            "metadata": str(metadata_path),
        },
        "versions": versions,
    }
    metadata_path.write_text(
        json.dumps(bundle_metadata, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return destination


def load_autoencoder_artifact(
    artifact_dir: str | Path,
) -> tuple[RainfallAutoencoder, StandardScaler, dict[str, Any]]:
    """Load and validate locally saved model weights, scaler, and metadata."""
    source = Path(artifact_dir)
    model_path = source / "rainfall_autoencoder.pt"
    scaler_path = source / "rainfall_autoencoder_preprocessing.joblib"
    metadata_path = source / "rainfall_autoencoder_metadata.json"
    for path in (model_path, scaler_path, metadata_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required rainfall Autoencoder artifact not found: {path}")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read Autoencoder metadata {metadata_path}: {error}") from error
    if metadata.get("feature_names") != list(FEATURE_COLUMNS):
        raise ValueError("Autoencoder artifact feature list does not match this implementation")
    weights = torch.load(model_path, map_location="cpu", weights_only=True)
    model = RainfallAutoencoder()
    model.load_state_dict(weights, strict=True)
    model.eval()
    scaler = joblib.load(scaler_path)
    if getattr(scaler, "n_features_in_", None) != len(FEATURE_COLUMNS):
        raise ValueError("Autoencoder preprocessing feature count is invalid")
    return model, scaler, metadata


def infer_rainfall_autoencoder(
    frame: pd.DataFrame,
    artifact_dir: str | Path,
) -> pd.DataFrame:
    """Feature and score rainfall history; incomplete feature rows remain unscored."""
    model, scaler, metadata = load_autoencoder_artifact(artifact_dir)
    features = add_rainfall_features(frame)
    matrix = features.loc[:, FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    eligible = np.isfinite(matrix).all(axis=1)
    scores = np.full(len(features), np.nan, dtype=np.float64)
    flags = pd.array([pd.NA] * len(features), dtype="boolean")
    if eligible.any():
        scores[eligible] = reconstruction_errors(model, scaler, features.loc[eligible])
        threshold = float(metadata["threshold"]["value"])
        flags[eligible] = scores[eligible] > threshold

    features["reconstruction_error"] = scores
    features["anomaly_flag"] = flags
    return features[
        [
            "grid_cell_id",
            "observation_date",
            "latitude",
            "longitude",
            *FEATURE_COLUMNS,
            "reconstruction_error",
            "anomaly_flag",
        ]
    ]
