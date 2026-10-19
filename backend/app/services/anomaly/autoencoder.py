"""Optional sklearn MLP autoencoder; no model is trained in the repository."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler


class EnvironmentalAutoencoder:
    def __init__(self) -> None:
        self.scaler = StandardScaler()
        self.model = MLPRegressor(hidden_layer_sizes=(8, 4, 8), max_iter=500, random_state=42)
        self.threshold: float | None = None
        self.trained = False

    def fit(self, values: np.ndarray) -> dict[str, Any]:
        scaled = self.scaler.fit_transform(values)
        self.model.fit(scaled, scaled)
        errors = np.mean((scaled - self.model.predict(scaled)) ** 2, axis=1)
        self.threshold = float(np.quantile(errors, 0.95))
        self.trained = True
        return {"threshold": self.threshold, "training_rows": int(len(values))}

    def score(self, values: np.ndarray) -> list[dict[str, Any]]:
        if not self.trained or self.threshold is None:
            raise RuntimeError("Autoencoder model is not trained")
        scaled = self.scaler.transform(values)
        errors = np.mean((scaled - self.model.predict(scaled)) ** 2, axis=1)
        return [{"anomaly_score": float(error), "is_anomaly": bool(error > self.threshold)} for error in errors]

    def save(self, path: str | Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "EnvironmentalAutoencoder":
        model = joblib.load(path)
        if not isinstance(model, EnvironmentalAutoencoder):
            raise ValueError("Invalid autoencoder artifact")
        return model
