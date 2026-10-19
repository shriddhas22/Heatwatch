"""Load and serve the trained next-day rainfall baseline."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from scripts.train_rainfall_forecaster import build_features


PROJECT_ROOT = Path(__file__).resolve().parents[4]
ARTIFACT_DIR = PROJECT_ROOT / "backend" / "data" / "ml" / "rainfall-forecast"


class RainfallForecast:
    def __init__(self, artifact_dir: str | Path = ARTIFACT_DIR) -> None:
        self.artifact_dir = Path(artifact_dir)
        self.metadata = self._read_json("forecast_metadata.json")
        artifact = self.artifact_dir / "rainfall_forecaster.joblib"
        self.pipeline = joblib.load(artifact)["pipeline"] if artifact.exists() else None

    def _read_json(self, filename: str) -> dict[str, Any]:
        path = self.artifact_dir / filename
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    @property
    def available(self) -> bool:
        return self.pipeline is not None and bool(self.metadata)

    def predict(self, region_id: str | None = None) -> dict[str, Any]:
        if not self.available:
            return {"status": "not_trained", "forecasts": [], "metrics": {}}
        source = Path(self.metadata["input"])
        if not source.is_absolute():
            source = PROJECT_ROOT / source
        frame = build_features(pd.read_csv(source), include_target=False)
        if region_id:
            frame = frame[frame["region_id"].str.casefold() == region_id.casefold()]
        latest = frame.sort_values("observation_date").groupby("region_id", as_index=False).tail(1).copy()
        if latest.empty:
            return {"status": "no_region_data", "forecasts": [], "metrics": self.metadata.get("metrics", {})}
        predictions = self.pipeline.predict(latest[self.metadata["features"]])
        forecasts = [{"region_id": row.region_id, "as_of_date": row.observation_date.date().isoformat(), "forecast_date": (row.observation_date + pd.Timedelta(days=1)).date().isoformat(), "predicted_rainfall_mm": round(max(0.0, float(prediction)), 2), "recent_rainfall_mm": round(float(row.rainfall_mm), 2)} for row, prediction in zip(latest.itertuples(), predictions)]
        return {"status": "trained", "forecasts": forecasts, "metrics": self.metadata.get("metrics", {}), "task": self.metadata.get("task")}