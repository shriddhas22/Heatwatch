"""Drought Intelligence API routes."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.drought.feature_engineering import add_features
from app.services.drought.risk_assessment import assess
from app.services.drought.preprocessing import validate_observations
from app.services.rag.generation import explain
from app.services.rag.retriever import LocalRetriever
from app.services.rag.assistant import (
    answer as answer_climate_question,
    ask_assistant,
    provider_status,
    test_groq_connection,
)
from app.services.drought.model_comparison import ModelComparison
from app.services.drought.district_analytics import district_analytics
from app.services.drought.rainfall_forecast import RainfallForecast
from app.services.prediction_service import prediction_service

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
    assessment: dict[str, Any] = Field(default_factory=dict)
    question: str = Field(min_length=1, max_length=1500)


class AssistantQueryInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    district: Optional[str] = None
    assessment: Optional[dict[str, Any]] = None
    response_mode: Literal["quick", "detailed"] = "quick"


class ComprehensivePredictionInput(BaseModel):
    district: str = Field(min_length=1)
    custom_features: Optional[dict[str, float]] = None


class SimulationInput(BaseModel):
    district: str = Field(min_length=1)
    dry_days_delta: int = Field(default=7, ge=0, le=90)
    rainfall_delta_pct: float = Field(default=-30.0, ge=-100.0, le=100.0)
    temp_delta_c: float = Field(default=2.0, ge=-5.0, le=15.0)


@router.get("/health")
def health() -> dict[str, Any]:
    obs = get_current_observations()
    rag_state = "available" if _retriever.documents else "available_empty_index"
    return {
        "status": "ok",
        "application": "Drought Intelligence",
        "dataset_loaded": bool(obs),
        "models": {
            "baseline": "available",
            "ml_classifier": "not_trained",
            "autoencoder": "trained" if _comparison.available else "not_trained",
            "isolation_forest": "trained" if _comparison.available else "not_trained",
            "rainfall_forecaster": "trained" if _forecast.available else "not_trained",
            "rag": rag_state,
        },
    }


@router.get("/regions")
def regions() -> dict[str, Any]:
    obs = get_current_observations()
    region_ids = {item["region_id"] for item in obs}
    return {"regions": sorted(region_ids), "count": len(region_ids)}


@router.get("/model-comparison/regions")
def model_comparison_regions() -> dict[str, Any]:
    """Compatibility route for frontend dashboard."""
    return regions()


@router.get("/overview")
def overview() -> dict[str, Any]:
    obs = get_current_observations()
    dates = [item["observation_date"] for item in obs]
    assessments = [assess(item) for item in obs]
    counts: dict[str, int] = {}
    for item in assessments:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    return {
        "regions": len({item["region_id"] for item in obs}),
        "observations": len(obs),
        "assessed": sum(item["category"] != "No assessment" for item in assessments),
        "category_counts": counts,
        "latest_observation_date": max(dates).isoformat() if dates else None,
        "data_status": "loaded" if obs else "no_verified_observations_loaded",
    }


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
    diag = prediction_service.detect_anomalies(district=region_id)
    return {
        "region_id": region_id,
        "status": "trained" if diag.get("status") == "success" else "not_trained",
        "anomalies": diag,
    }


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
def climate_assistant(request: AssistantQueryInput) -> dict[str, Any]:
    return ask_assistant(
        question=request.question,
        district=request.district or (request.assessment or {}).get("region_id"),
        assessment_context=request.assessment,
        response_mode=request.response_mode,
    )


@router.post("/assistant/query")
def climate_assistant_query(request: AssistantQueryInput) -> dict[str, Any]:
    """Dedicated endpoint matching dashboard client request path."""
    return climate_assistant(request)


@router.post("/assistant/chat")
def climate_assistant_chat(request: AssistantQueryInput) -> dict[str, Any]:
    """Agentic chat interaction endpoint with ML grounding and Groq LLM."""
    return climate_assistant(request)


@router.get("/assistant/status")
def climate_assistant_status() -> dict[str, Any]:
    return provider_status()


@router.post("/assistant/config")
def update_assistant_config() -> dict[str, Any]:
    raise HTTPException(
        status_code=403,
        detail="Groq credentials and model are managed exclusively via backend environment variables (.env).",
    )


@router.post("/assistant/test-connection")
def test_connection() -> dict[str, Any]:
    return test_groq_connection()


@router.get("/sources")
def sources() -> dict[str, Any]:
    return {
        "datasets": [
            {
                "id": "imd-daily-rainfall",
                "status": "loaded" if _observations else "not_loaded",
                "rows_loaded": len(_observations),
                "regions_loaded": len({item["region_id"] for item in _observations}),
                "url": "https://nwdp.nwic.gov.in/en/dataset/rainfall-daily-imd",
            },
            {
                "id": "nasa-usda-soil-moisture",
                "status": "documented_access_via_gee_not_imported",
                "url": "https://earth.gsfc.nasa.gov/hydro/data/nasa-usda-global-soil-moisture-data",
            },
            {
                "id": "modis-vegetation-index",
                "status": "documented_access_not_imported",
                "url": "https://modis.gsfc.nasa.gov/data/dataprod/mod13.php",
            },
        ],
        "documents_indexed": len(_retriever.documents),
    }


@router.get("/model-status")
def model_status() -> dict[str, Any]:
    comparison_status = "trained" if _comparison.available else "implemented_not_trained"
    forecaster_status = "trained" if _forecast.available else "implemented_not_trained"
    return {
        "baseline": {"status": "implemented", "method": "transparent-rule-baseline"},
        "classifier": {"status": "pending_reference_labels"},
        "isolation_forest": {"status": comparison_status},
        "autoencoder": {"status": comparison_status},
        "rainfall_forecaster": {"status": forecaster_status},
        "rag": {"status": "implemented_active_index"},
    }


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


@router.get("/predictions/districts")
def prediction_districts() -> dict[str, Any]:
    """Get list of all 36 Maharashtra districts available for prediction."""
    return {"districts": prediction_service.get_districts()}


@router.post("/predictions/comprehensive")
def comprehensive_prediction(request: ComprehensivePredictionInput) -> dict[str, Any]:
    """Run full ML suite on a district: next-day rainfall, dual anomaly detection, drought risk, and live weather."""
    return prediction_service.comprehensive_district_intelligence(request.district)


@router.post("/predictions/simulate")
def simulate_climate_shock(request: SimulationInput) -> dict[str, Any]:
    """Run 'what-if' environmental shock simulation on a district's features."""
    return prediction_service.simulate_climate_shock(
        district=request.district,
        dry_days_delta=request.dry_days_delta,
        rainfall_delta_pct=request.rainfall_delta_pct,
        temp_delta_c=request.temp_delta_c,
    )


@router.get("/analytics/overview")
def district_analytics_overview() -> dict[str, Any]:
    """Overview of all 36 Maharashtra districts' rainfall and model coverage."""
    return district_analytics.get_overview()


@router.get("/analytics/rankings")
def district_analytics_rankings(
    metric: str = Query("consecutive_dry_days"),
    order: str = Query("desc"),
    limit: int = Query(10, ge=1, le=36),
) -> dict[str, Any]:
    """Rank Maharashtra districts by a rainfall, dry-spell, or anomaly metric."""
    try:
        return district_analytics.get_rankings(metric=metric, order=order, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/analytics/compare")
def district_analytics_compare(
    districts: str = Query(..., min_length=1, description="Comma-separated district names or aliases"),
) -> dict[str, Any]:
    """Compare multiple Maharashtra districts on aligned latest observations."""
    names = [item.strip() for item in districts.split(",") if item.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="At least one district name is required")
    return district_analytics.compare_districts(names)


@router.get("/analytics/anomalies")
def district_analytics_anomalies() -> dict[str, Any]:
    """Return latest-date and full-period Isolation Forest and Autoencoder flag summaries."""
    return district_analytics.get_anomaly_summary()
