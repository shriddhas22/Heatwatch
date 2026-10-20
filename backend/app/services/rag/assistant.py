"""Unified AI Climate & Prediction Assistant with Groq LLM inference, RAG retrieval, and ML model grounding."""
from __future__ import annotations

import os
import re
import time
from typing import Any, Optional

import httpx
from app.services.rag.retriever import LocalRetriever, AUTHORITATIVE_KNOWLEDGE_BASE
from app.services.prediction_service import prediction_service


RETRIEVER = LocalRetriever()

# Runtime configuration store
CONFIG = {
    "groq_api_key": os.getenv("GROQ_API_KEY", ""),
    "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
}

SUPPORTED_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
]


def configure_assistant(api_key: Optional[str] = None, model: Optional[str] = None) -> dict[str, Any]:
    """Update runtime assistant configuration."""
    if api_key is not None:
        CONFIG["groq_api_key"] = api_key.strip()
        os.environ["GROQ_API_KEY"] = CONFIG["groq_api_key"]
    if model is not None and model in SUPPORTED_MODELS:
        CONFIG["model"] = model
        os.environ["GROQ_MODEL"] = model
    return provider_status()


def test_groq_connection(api_key: Optional[str] = None) -> dict[str, Any]:
    """Test connectivity and latency with Groq API."""
    key = api_key.strip() if api_key else CONFIG["groq_api_key"]
    if not key:
        return {"status": "error", "message": "No Groq API key provided."}

    start_time = time.time()
    try:
        response = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "llama-3.1-8b-instant",
                "messages": [{"role": "user", "content": "Respond with 'Rainfall Anomaly Detection and Pattern Analysis Online'"}],
                "max_tokens": 10,
                "temperature": 0.1,
            },
            timeout=10.0,
        )
        latency_ms = round((time.time() - start_time) * 1000, 1)
        if response.status_code == 200:
            return {
                "status": "connected",
                "message": "Groq API connection verified successfully.",
                "latency_ms": latency_ms,
                "model": "llama-3.1-8b-instant",
            }
        error_msg = response.json().get("error", {}).get("message", response.text)
        return {"status": "error", "message": f"Groq Error ({response.status_code}): {error_msg}"}
    except Exception as e:
        return {"status": "error", "message": f"Connection failed: {str(e)}"}


def _extract_district_mention(query: str, default: Optional[str] = None) -> Optional[str]:
    """Extract Maharashtra district name if mentioned in query."""
    districts = prediction_service.get_districts()
    query_lower = query.lower()
    for d in districts:
        if re.search(rf"\b{re.escape(d.lower())}\b", query_lower):
            return d
    return default


def generate_groq_response(
    messages: list[dict[str, str]],
    api_key: str,
    model: str = "llama-3.3-70b-versatile",
) -> str:
    """Call Groq API using HTTP client."""
    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 1200,
        },
        timeout=35.0,
    )
    if response.status_code != 200:
        error_info = response.json().get("error", {}).get("message", response.text)
        raise RuntimeError(f"Groq API error ({response.status_code}): {error_info}")
    data = response.json()
    return data["choices"][0]["message"]["content"]


def ask_assistant(
    question: str,
    district: Optional[str] = None,
    assessment_context: Optional[dict[str, Any]] = None,
    api_key_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> dict[str, Any]:
    """Unified AI Assistant query handler combining ML predictions, RAG, and Groq LLM."""
    target_district = _extract_district_mention(question, default=district) or "Pune"
    
    # 1. Fetch live ML predictions and anomaly scores for the target district
    ml_intel = prediction_service.comprehensive_district_intelligence(target_district)
    
    # 2. RAG passage retrieval
    passages = RETRIEVER.search(question, limit=3)
    
    # Determine API key & model
    api_key = (api_key_override or CONFIG["groq_api_key"] or os.getenv("GROQ_API_KEY", "")).strip()
    model = model_override or CONFIG["model"] or "llama-3.3-70b-versatile"

    # Format authoritative context
    sources_text = "\n\n".join(
        f"[{i+1}] {item['title']} ({item['category']}): {item['text']}"
        for i, item in enumerate(passages)
    )

    # Format ML prediction telemetry context
    rf = ml_intel["rainfall_forecast"]
    ad = ml_intel["anomaly_diagnostics"]
    da = ml_intel["drought_assessment"]
    lw = ml_intel["live_weather"]
    hb = ml_intel["historical_baseline"]

    ml_context = f"""
TARGET DISTRICT: {target_district}
COMPOSITE RISK INDEX: {ml_intel['composite_risk_score']}/100 ({ml_intel['risk_band']})

1. ML RAINFALL FORECAST (Next-Day Model):
- Predicted Tomorrow Rainfall: {rf.get('predicted_rainfall_mm', 0.0)} mm ({rf.get('category')})
- Recent Observation: {rf.get('recent_rainfall_mm', 0.0)} mm
- Model Architecture: RandomForest Regressor with Lag Autoregression + Seasonality Encodings (MAE: ~2.64 mm)

2. DUAL-MODEL ANOMALY DETECTION:
- Isolation Forest Outlier Score: {ad.get('isolation_forest', {}).get('score')} | Flag: {ad.get('isolation_forest', {}).get('is_anomaly')}
- Autoencoder Reconstruction Error (MSE): {ad.get('autoencoder', {}).get('reconstruction_error')} vs Threshold {ad.get('autoencoder', {}).get('threshold')} | Flag: {ad.get('autoencoder', {}).get('is_anomaly')}
- Consensus Diagnostic: {ad.get('consensus', {}).get('verdict')} (Severity: {ad.get('consensus', {}).get('level')})

3. DROUGHT RISK ASSESSMENT:
- IMD Category: {da.get('category')}
- Consecutive Dry Days: {hb.get('consecutive_dry_days')} days
- 7-Day Rainfall Accumulation: {hb.get('rainfall_7d_mm')} mm
- 30-Day Rainfall Accumulation: {hb.get('rainfall_30d_mm')} mm
- Annual Deficit: {hb.get('annual_rainfall_anomaly_mm')} mm

4. CURRENT WEATHER TELEMETRY:
- Ambient Temperature: {lw.get('temperature')}°C | Heat Index: {lw.get('apparent_temperature')}°C
- Relative Humidity: {lw.get('humidity')}% | Wind Speed: {lw.get('wind_speed')} km/h
- Heat Alert Category: {lw.get('category')}
"""

    system_prompt = (
        "You are the Senior Rainfall Anomaly Detection and Pattern Analysis Officer. "
        "Your task is to provide rigorous, highly analytical, and actionable responses grounded in "
        "the provided real-time ML model predictions, anomaly scores, and official IMD/NDMA guidelines.\n\n"
        "Guidelines:\n"
        "- Reference specific numbers from the ML forecast, autoencoder reconstruction error, isolation forest score, and dry streaks.\n"
        "- Clearly distinguish between observed anomaly scores and official drought/heatwave declaration criteria.\n"
        "- Provide concrete stakeholder recommendations (e.g. for Farmers/Agriculture, Water Authorities, or Public Health).\n"
        "- Maintain an authoritative, executive, yet accessible tone. Use structured bullet points and bold highlights.\n"
        "- Cite relevant official sources (IMD, NDMA, ICAR) from the knowledge base where appropriate."
    )

    user_prompt = f"User Question: {question}\n\nLIVE METEOROLOGICAL & ML PREDICTION DATA:\n{ml_context}\n\nAUTHORITATIVE RAG REFERENCES:\n{sources_text}"

    # Try Groq if key is present
    if api_key:
        try:
            generated_text = generate_groq_response(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                api_key=api_key,
                model=model,
            )
            return {
                "text": generated_text,
                "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
                "predictions": ml_intel,
                "generator": f"groq-{model}",
                "model": model,
                "status": "success",
                "retrieved_documents": len(passages),
            }
        except Exception as exc:
            # Fall back gracefully if Groq errors out (e.g. rate limit or bad key)
            fallback_text = (
                f"**Notice: Groq inference encountered an issue ({str(exc)}). Serving deterministic ML prediction intelligence:**\n\n"
                f"### Executive Summary for {target_district}\n"
                f"**Composite Risk Level:** {ml_intel['composite_risk_score']}/100 ({ml_intel['risk_band']})\n\n"
                f"- **Next-Day Rainfall Prediction:** {rf.get('predicted_rainfall_mm')} mm ({rf.get('category')}). Baseline MAE is ~2.64 mm.\n"
                f"- **Dual Anomaly Consensus:** {ad.get('consensus', {}).get('verdict')}. Isolation Forest score is `{ad.get('isolation_forest', {}).get('score')}`, and Autoencoder reconstruction error is `{ad.get('autoencoder', {}).get('reconstruction_error')}` (threshold `{ad.get('autoencoder', {}).get('threshold')}`).\n"
                f"- **Drought Assessment:** Classified as **{da.get('category')}** with {hb.get('consecutive_dry_days')} consecutive dry days and 30-day accumulation of {hb.get('rainfall_30d_mm')} mm.\n"
                f"- **Current Weather:** {lw.get('temperature')}°C with Heat Index of {lw.get('apparent_temperature')}°C ({lw.get('category')}).\n\n"
                f"*(Tip: Please check your Groq API key configuration in settings to reactivate live LLM synthesis.)*"
            )
            return {
                "text": fallback_text,
                "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
                "predictions": ml_intel,
                "generator": "deterministic-ml-fallback",
                "model": "rule-grounded",
                "status": "fallback",
                "retrieved_documents": len(passages),
            }

    # Deterministic fallback when no Groq key is configured yet
    fallback_text = (
        f"### Predictive Intelligence Report for {target_district}\n\n"
        f"**Composite Risk Index:** {ml_intel['composite_risk_score']}/100 — **{ml_intel['risk_band']}**\n\n"
        f"#### 1. ML Rainfall Outlook (Next 24 Hours)\n"
        f"- **Predicted Precipitation:** **{rf.get('predicted_rainfall_mm')} mm** ({rf.get('category')})\n"
        f"- **Recent Observed Rain:** {rf.get('recent_rainfall_mm')} mm\n"
        f"- **Model:** Random Forest Regressor with lag autoregression and seasonality features (test MAE: ~2.64 mm).\n\n"
        f"#### 2. Dual-Model Anomaly Diagnostic\n"
        f"- **Consensus Verdict:** **{ad.get('consensus', {}).get('verdict')}** ({ad.get('consensus', {}).get('level')})\n"
        f"- **Autoencoder MSE Error:** `{ad.get('autoencoder', {}).get('reconstruction_error')}` (Decision threshold: `{ad.get('autoencoder', {}).get('threshold')}`) -> Flagged: `{ad.get('autoencoder', {}).get('is_anomaly')}`\n"
        f"- **Isolation Forest Outlier Score:** `{ad.get('isolation_forest', {}).get('score')}` -> Flagged: `{ad.get('isolation_forest', {}).get('is_anomaly')}`\n\n"
        f"#### 3. IMD Drought & Soil Deficit State\n"
        f"- **IMD Risk Category:** **{da.get('category')}**\n"
        f"- **Consecutive Dry Spell:** {hb.get('consecutive_dry_days')} days\n"
        f"- **30-Day Rainfall:** {hb.get('rainfall_30d_mm')} mm (Annual Anomaly: {hb.get('annual_rainfall_anomaly_mm')} mm)\n\n"
        f"#### 4. Grounded Action Protocol\n"
        f"- For dry streaks >= 10 days in {target_district}, initiate organic residue mulching and schedule micro-drip irrigation at dusk.\n"
        f"- Refer to official NDMA heatwave action guidelines if ambient temperature reaches >= 40°C.\n\n"
        f"> **Groq API Key Required for Live Reasoning:** To unlock real-time generative analysis powered by Groq LLaMA 3.3 70B, paste your Groq API key into the Settings modal or chat input."
    )

    return {
        "text": fallback_text,
        "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
        "predictions": ml_intel,
        "generator": "deterministic-ml-fallback",
        "model": "offline-rag",
        "status": "key_required",
        "retrieved_documents": len(passages),
    }


def answer(question: str, assessment: dict[str, Any]) -> dict[str, Any]:
    """Compatibility interface for legacy callers."""
    region_id = assessment.get("region_id") or "Pune"
    return ask_assistant(question, district=region_id, assessment_context=assessment)


def provider_status() -> dict[str, Any]:
    """Return status of assistant providers."""
    key = CONFIG["groq_api_key"] or os.getenv("GROQ_API_KEY", "")
    return {
        "provider": "groq" if bool(key) else "deterministic-ml-rag",
        "groq_configured": bool(key),
        "active_model": CONFIG["model"],
        "supported_models": SUPPORTED_MODELS,
        "documents_indexed": len(RETRIEVER.documents),
        "ml_models_active": [
            "Next-Day Rainfall Forecaster (RandomForest)",
            "Isolation Forest Anomaly Model",
            "Autoencoder Neural Reconstruction Network",
            "Transparent IMD Rule-Based Drought Baseline",
        ],
    }