"""Drought Intelligence API routes."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.drought.feature_engineering import add_features
from app.services.drought.risk_assessment import assess
from app.services.drought.preprocessing import validate_observations
from app.services.rag.generation import explain
from app.services.rag.retriever import LocalRetriever
from app.services.rag.assistant import answer as answer_climate_question, provider_status
from app.services.drought.model_comparison import ModelComparison
from app.services.drought.rainfall_forecast import RainfallForecast

router = APIRouter(prefix="/api/drought", tags=["Drought Intelligence"])
PROCESSED_OBSERVATIONS = Path(__file__).resolve().parents[3] / "data" / "drought" / "processed" / "maharashtra_rainfall.csv"
FALLBACK_OBSERVATIONS = Path(__file__).resolve().parents[2] / "data" / "ml" / "rainfall-anomaly" / "training_scores.csv"


def _load_observations() -> list[dict[str, Any]]:
    path = PROCESSED_OBSERVATIONS if PROCESSED_OBSERVATIONS.exists() else FALLBACK_OBSERVATIONS
    if not path.exists():
        return []
    import pandas as pd

    frame = pd.read_csv(path)
    frame["observation_date"] = pd.to_datetime(frame["observation_date"], errors="raise").dt.date
    return frame.where(frame.notna(), None).to_dict(orient="records")


def get_current_observations() -> list[dict[str, Any]]:
    global _observations
    if _observations is None:
        _observations = _load_observations()
    return _observations


_observations: list[dict[str, Any]] = _load_observations()
_retriever = LocalRetriever()
_comparison = ModelComparison()
_forecast = RainfallForecast()


class ObservationInput(BaseModel):
    region_id: str = Field(min_length=1)
    observation_date: date
    rainfall_mm: float | None = Field(default=None, ge=0)
    rainfall_normal_mm: float | None = Field(default=None, ge=0)
    soil_moisture: float | None = Field(default=None, ge=0)
    soil_moisture_anomaly: float | None = None
    ndvi: float | None = None
    ndvi_anomaly: float | None = None


class ExplainInput(BaseModel):
    assessment: dict[str, Any]
    question: str = Field(min_length=1, max_length=500)


@router.get("/health")
def health() -> dict[str, Any]:
<<<<<<< Updated upstream
    return {"status": "ok", "application": "Drought Intelligence", "dataset_loaded": bool(_observations), "models": {"baseline": "available", "ml_classifier": "not_trained", "autoencoder": "not_trained", "rag": "available_empty_index"}}
=======
    obs = get_current_observations()
    rag_state = "available" if RETRIEVER.documents else "available_empty_index"
    return {"status": "ok", "application": "Drought Intelligence", "dataset_loaded": bool(obs), "models": {"baseline": "available", "ml_classifier": "not_trained", "autoencoder": "not_trained", "rag": rag_state}}
>>>>>>> Stashed changes


@router.get("/regions")
def regions() -> dict[str, Any]:
<<<<<<< Updated upstream
    return {"regions": sorted({item["region_id"] for item in _observations}), "count": len({item["region_id"] for item in _observations})}
=======
    obs = get_current_observations()
    region_ids = {item["region_id"] for item in obs}
    return {"regions": sorted(region_ids), "count": len(region_ids)}
>>>>>>> Stashed changes


@router.get("/overview")
def overview() -> dict[str, Any]:
    obs = get_current_observations()
    dates = [item["observation_date"] for item in obs]
    assessments = [assess(item) for item in obs]
    counts: dict[str, int] = {}
    for item in assessments:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    return {"regions": len({item["region_id"] for item in obs}), "observations": len(obs), "assessed": sum(item["category"] != "No assessment" for item in assessments), "category_counts": counts, "latest_observation_date": max(dates).isoformat() if dates else None, "data_status": "loaded" if obs else "no_verified_observations_loaded"}


@router.get("/regions/{region_id}")
def region(region_id: str) -> dict[str, Any]:
    obs = get_current_observations()
    records = [item for item in obs if item["region_id"].casefold() == region_id.casefold()]
    if not records:
        raise HTTPException(status_code=404, detail="No verified observations are available for this region")
    return {"region_id": region_id, "observations": records, "assessments": [assess(item) for item in records]}


@router.get("/regions/{region_id}/history")
def region_history(region_id: str) -> dict[str, Any]:
    return region(region_id)


@router.get("/regions/{region_id}/anomalies")
def region_anomalies(region_id: str) -> dict[str, Any]:
    records = region(region_id)["observations"]
    return {"region_id": region_id, "status": "not_trained", "anomalies": [], "observations_available": len(records)}


@router.post("/assess")
def assessment(input_record: ObservationInput) -> dict[str, Any]:
    frame = validate_observations(__import__("pandas").DataFrame([input_record.model_dump()]))
    enriched = add_features(frame).iloc[0].to_dict()
    record = {key: (None if __import__("pandas").isna(value) else value) for key, value in enriched.items()}
    return assess(record)


@router.post("/explain")
def explanation(request: ExplainInput) -> dict[str, Any]:
    passages = _retriever.search(request.question)
    return explain(request.assessment, passages)


@router.post("/assistant")
def climate_assistant(request: ExplainInput) -> dict[str, Any]:
    return answer_climate_question(request.question, request.assessment)


@router.get("/assistant/status")
def climate_assistant_status() -> dict[str, Any]:
    return provider_status()


@router.get("/sources")
def sources() -> dict[str, Any]:
    return {"datasets": [{"id": "imd-daily-rainfall", "status": "loaded" if _observations else "not_loaded", "rows_loaded": len(_observations), "regions_loaded": len({item["region_id"] for item in _observations}), "url": "https://nwdp.nwic.gov.in/en/dataset/rainfall-daily-imd"}, {"id": "nasa-usda-soil-moisture", "status": "documented_access_via_gee_not_imported", "url": "https://earth.gsfc.nasa.gov/hydro/data/nasa-usda-global-soil-moisture-data"}, {"id": "modis-vegetation-index", "status": "documented_access_not_imported", "url": "https://modis.gsfc.nasa.gov/data/dataprod/mod13.php"}], "documents_indexed": len(_retriever.documents)}


@router.get("/model-status")
def model_status() -> dict[str, Any]:
    comparison_status = "trained" if _comparison.available else "implemented_not_trained"
    return {"baseline": {"status": "implemented", "method": "transparent-rule-baseline"}, "classifier": {"status": "pending_reference_labels"}, "isolation_forest": {"status": comparison_status}, "autoencoder": {"status": comparison_status}, "rag": {"status": "implemented_empty_index"}}


@router.get("/model-comparison/overview")
def model_comparison_overview(region_id: str | None = None) -> dict[str, Any]:
    return _comparison.overview(region_id)


@router.get("/model-comparison/timeline")
def model_comparison_timeline(region_id: str | None = None) -> dict[str, Any]:
    return {"region_id": region_id, "timeline": _comparison.timeline(region_id)}


@router.get("/model-comparison/observations")
def model_comparison_observations(
    region_id: str | None = None,
    model: str = "either",
    anomaly_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    if not 1 <= limit <= 500 or offset < 0:
        raise HTTPException(status_code=400, detail="limit must be 1-500 and offset cannot be negative")
    try:
        return _comparison.observations(region_id, model, anomaly_only, limit, offset)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("/forecast")
def rainfall_forecast(region_id: str | None = None) -> dict[str, Any]:
    return _forecast.predict(region_id)
