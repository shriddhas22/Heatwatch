"""Read saved unsupervised rainfall-model results for the comparison API."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[4]
ARTIFACT_DIR = PROJECT_ROOT / "backend" / "data" / "ml" / "rainfall-anomaly"


class ModelComparison:
    def __init__(self, artifact_dir: str | Path = ARTIFACT_DIR) -> None:
        self.artifact_dir = Path(artifact_dir)
        self.frame = self._load_scores()
        self.metadata = self._load_metadata()

    def _load_scores(self) -> pd.DataFrame:
        path = self.artifact_dir / "training_scores.csv"
        if not path.exists():
            return pd.DataFrame()
        frame = pd.read_csv(path, parse_dates=["observation_date"])
        for column in ("isolation_forest_is_anomaly", "autoencoder_is_anomaly"):
            if column in frame:
                frame[column] = frame[column].astype(bool)
        return frame

    def _load_metadata(self) -> dict[str, Any]:
        path = self.artifact_dir / "metadata.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def available(self) -> bool:
        return not self.frame.empty

    def overview(self, region_id: str | None = None) -> dict[str, Any]:
        frame = self._filtered(region_id)
        if frame.empty:
            return {"status": "not_trained", "rows": 0, "regions": 0, "model_counts": {}, "overlap": {}}
        isolation = frame["isolation_forest_is_anomaly"]
        autoencoder = frame["autoencoder_is_anomaly"]
        return {
            "status": "trained",
            "rows": int(len(frame)),
            "regions": int(frame["region_id"].nunique()),
            "date_range": {
                "start": frame["observation_date"].min().date().isoformat(),
                "end": frame["observation_date"].max().date().isoformat(),
            },
            "model_counts": {
                "isolation_forest": int(isolation.sum()),
                "autoencoder": int(autoencoder.sum()),
                "either": int((isolation | autoencoder).sum()),
            },
            "overlap": {
                "both": int((isolation & autoencoder).sum()),
                "isolation_only": int((isolation & ~autoencoder).sum()),
                "autoencoder_only": int((autoencoder & ~isolation).sum()),
                "neither": int((~isolation & ~autoencoder).sum()),
            },
            "scope": region_id or "All Maharashtra",
            "metadata": self.metadata,
        }

    def timeline(self, region_id: str | None = None) -> list[dict[str, Any]]:
        frame = self._filtered(region_id)
        if frame.empty:
            return []
        grouped = frame.groupby("observation_date", as_index=False).agg(
            rainfall_mm=("rainfall_mm", "mean"),
            isolation_forest_anomalies=("isolation_forest_is_anomaly", "sum"),
            autoencoder_anomalies=("autoencoder_is_anomaly", "sum"),
            observations=("region_id", "size"),
        )
        return self._records(grouped)

    def observations(
        self,
        region_id: str | None = None,
        model: str = "either",
        anomaly_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        frame = self._filtered(region_id)
        if model not in {"either", "isolation_forest", "autoencoder", "both"}:
            raise ValueError("model must be either, isolation_forest, autoencoder, or both")
        if anomaly_only:
            isolation = frame["isolation_forest_is_anomaly"]
            autoencoder = frame["autoencoder_is_anomaly"]
            mask = {"either": isolation | autoencoder, "isolation_forest": isolation, "autoencoder": autoencoder, "both": isolation & autoencoder}[model]
            frame = frame.loc[mask]
        frame = frame.sort_values("observation_date", ascending=False)
        total = len(frame)
        selected = frame.iloc[offset : offset + limit]
        return {"total": int(total), "offset": offset, "limit": limit, "observations": self._records(selected)}

    def _filtered(self, region_id: str | None) -> pd.DataFrame:
        if not self.available:
            return self.frame
        if region_id:
            return self.frame[self.frame["region_id"].astype(str).str.casefold() == region_id.casefold()]
        return self.frame

    @staticmethod
    def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
        result = frame.copy()
        if "observation_date" in result:
            result["observation_date"] = result["observation_date"].dt.date.astype(str)
        return result.where(result.notna(), None).to_dict(orient="records")