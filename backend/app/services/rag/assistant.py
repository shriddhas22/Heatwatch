"""Unified AI Climate & Prediction Assistant with Groq LLM inference, RAG retrieval, and ML model grounding."""
from __future__ import annotations

import os
import re
import time
from typing import Any, Optional

import httpx
from app.config import settings
from app.services.drought.district_analytics import REGION_GROUPS, district_analytics
from app.services.rag.retriever import LocalRetriever, AUTHORITATIVE_KNOWLEDGE_BASE
from app.services.prediction_service import prediction_service


RETRIEVER = LocalRetriever()
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"

SUPPORTED_MODELS = [
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
]

_HTTP_CLIENT: Optional[httpx.Client] = None
_VALIDATION_STATE: dict[str, Any] = {
    "tested": False,
    "connected": False,
    "last_error_type": None,
    "last_error_message": None,
    "last_checked_at": None,
}


def _get_http_client() -> httpx.Client:
    """Reuse a single HTTPX client for backend Groq requests."""
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed:
        _HTTP_CLIENT = httpx.Client(timeout=35.0)
    return _HTTP_CLIENT


def _get_groq_config() -> tuple[str, str]:
    """Read Groq credentials and model exclusively from backend environment/settings."""
    api_key = (os.getenv("GROQ_API_KEY") or settings.groq_api_key or "").strip()
    model = (os.getenv("GROQ_MODEL") or settings.groq_model or DEFAULT_GROQ_MODEL).strip()
    return api_key, model or DEFAULT_GROQ_MODEL


def _classify_http_error(status_code: int, message: str = "") -> tuple[str, str]:
    """Classify Groq HTTP errors without exposing secrets."""
    if status_code == 401:
        return "authentication", "Groq authentication failed (401). Check GROQ_API_KEY in backend .env."
    if status_code == 429:
        return "rate_limit", "Groq rate limit exceeded (429). Serving deterministic ML/RAG fallback."
    if status_code in {400, 404} or "model" in message.lower():
        return "model_unavailable", f"Configured Groq model is unavailable or unsupported ({status_code})."
    return "api_error", f"Groq API error ({status_code})."


def _record_validation(connected: bool, error_type: Optional[str] = None, error_message: Optional[str] = None) -> None:
    _VALIDATION_STATE["tested"] = True
    _VALIDATION_STATE["connected"] = connected
    _VALIDATION_STATE["last_error_type"] = error_type
    _VALIDATION_STATE["last_error_message"] = error_message
    _VALIDATION_STATE["last_checked_at"] = time.time()


def test_groq_connection() -> dict[str, Any]:
    """Validate backend-configured Groq credentials and model availability."""
    key, configured_model = _get_groq_config()
    if not key:
        _VALIDATION_STATE["tested"] = False
        _VALIDATION_STATE["connected"] = False
        _VALIDATION_STATE["last_error_type"] = "missing_key"
        _VALIDATION_STATE["last_error_message"] = "GROQ_API_KEY is not configured in backend environment."
        return {
            "status": "unconfigured",
            "error_type": "missing_key",
            "message": "GROQ_API_KEY is not configured in backend environment. Using deterministic ML/RAG fallback.",
            "model": configured_model,
        }

    client = _get_http_client()
    start_time = time.time()
    try:
        models_resp = client.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=8.0,
        )
        if models_resp.status_code != 200:
            err_type, err_msg = _classify_http_error(models_resp.status_code)
            _record_validation(False, err_type, err_msg)
            return {"status": "error", "error_type": err_type, "message": err_msg, "model": configured_model}

        available_models = [m["id"] for m in models_resp.json().get("data", []) if "id" in m]
        if available_models and configured_model not in available_models:
            err_msg = f"Configured GROQ_MODEL '{configured_model}' is not available on this Groq account."
            _record_validation(False, "model_unavailable", err_msg)
            return {"status": "error", "error_type": "model_unavailable", "message": err_msg, "model": configured_model}

        response = client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": configured_model,
                "messages": [{"role": "user", "content": "Reply with 'OK'."}],
                "max_tokens": 5,
                "temperature": 0.0,
            },
            timeout=10.0,
        )
        latency_ms = round((time.time() - start_time) * 1000, 1)
        if response.status_code == 200:
            _record_validation(True, None, None)
            return {
                "status": "connected",
                "message": f"Groq API connection verified with {configured_model}.",
                "latency_ms": latency_ms,
                "model": configured_model,
            }
        err_msg_raw = ""
        try:
            err_msg_raw = response.json().get("error", {}).get("message", "")
        except Exception:
            pass
        err_type, err_msg = _classify_http_error(response.status_code, err_msg_raw)
        _record_validation(False, err_type, err_msg)
        return {"status": "error", "error_type": err_type, "message": err_msg, "model": configured_model}
    except httpx.RequestError:
        err_msg = "Unable to reach Groq API due to a network or timeout error."
        _record_validation(False, "network", err_msg)
        return {"status": "error", "error_type": "network", "message": err_msg, "model": configured_model}


def _extract_districts_mentioned(query: str, default: Optional[str] = None) -> tuple[list[str], list[dict[str, Any]]]:
    """Extract all Maharashtra districts mentioned in query using DistrictAnalytics."""
    extracted = district_analytics.extract_districts_from_query(query)
    if extracted["districts"]:
        return extracted["districts"], extracted["ambiguous"]
    if _is_ranking_or_coverage_request(query) or _extract_region_groups(query):
        return [], []
    if default:
        resolved = district_analytics.resolve_district_name(default)
        if resolved["status"] == "resolved":
            return [resolved["canonical"]], []
        if resolved["status"] == "ambiguous":
            return list(resolved["candidates"]), [{"term": default, "candidates": resolved["candidates"]}]
        return [default], []
    return ["Pune"], []


def _extract_region_groups(query: str) -> list[str]:
    q = query.lower()
    return [name for name in REGION_GROUPS if re.search(rf"\b{re.escape(name)}\b", q)]


def _is_ranking_or_coverage_request(query: str) -> bool:
    return bool(
        re.search(
            r"\b(which\s+.*districts?|longest|shortest|dry\s+spells?|least|most|lowest|highest|"
            r"driest|wettest|rank|ranking|top\s+\d+|all\s+districts|coverage|"
            r"full[- ]?period.*(?:anomaly|flag)|anomaly\s+flag\s+count|"
            r"overview\s+of\s+maharashtra|maharashtra\s+(?:rainfall\s+)?(?:overview|conditions))\b",
            query.lower(),
        )
    )


def _detect_analytics_scope(query: str) -> str:
    """Distinguish full-period anomaly counts, latest-date anomaly summary, and metric score rankings."""
    q = query.lower()
    if re.search(
        r"\b(full[- ]?period|most\s+(?:anomaly\s+)?flags?|highest.*flag\s+count|"
        r"anomaly\s+flag\s+count|flag\s+count|how\s+many\s+times.*flagged)\b",
        q,
    ):
        return "full_period_anomaly_counts"
    if re.search(
        r"\b(latest.*(?:anomaly|flagged)|flagged.*latest|which\s+districts?.*flagged)\b",
        q,
    ):
        return "latest_anomaly_summary"
    return "score_ranking"


def _select_ranking_params(query: str) -> tuple[str, str]:
    q = query.lower()
    if re.search(r"\b(dry\s+spells?|dry\s+days?|consecutive\s+dry|driest)\b", q):
        order = "asc" if re.search(r"\b(shortest|lowest|least|fewest)\b", q) else "desc"
        return "consecutive_dry_days", order
    if re.search(r"\b(30[- ]?day)\b", q):
        metric = "rainfall_30d_mm"
    elif re.search(r"\b(14[- ]?day)\b", q):
        metric = "rainfall_14d_mm"
    elif re.search(r"\b(7[- ]?day)\b", q):
        metric = "rainfall_7d_mm"
    elif re.search(r"\b(daily|today)\b", q):
        metric = "rainfall_mm"
    elif re.search(r"\b(isolation\s+forest)\b", q):
        return "isolation_forest_score", "desc"
    elif re.search(r"\b(autoencoder)\b", q):
        return "autoencoder_score", "desc"
    else:
        metric = "rainfall_7d_mm"

    order = "asc" if re.search(r"\b(least|lowest|driest|minimum|min)\b", q) else "desc"
    return metric, order


def _is_single_model_question(query: str) -> bool:
    q = query.lower()
    return bool(
        re.search(r"\b(isolation forest|autoencoder|reconstruction error|mse|anomaly score)\b", q)
        and not re.search(r"\b(detailed|full report|comprehensive|compare|rank)\b", q)
    )


def _build_district_context_block(district_name: str) -> tuple[str, dict[str, Any]]:
    """Build structured, provenance-separated context for a single district."""
    ml_intel = prediction_service.comprehensive_district_intelligence(district_name)
    latest_obs = prediction_service.get_latest_observation(district_name)
    rf = ml_intel["rainfall_forecast"]
    ad = ml_intel["anomaly_diagnostics"]
    da = ml_intel["drought_assessment"]
    lw = ml_intel["live_weather"]
    hb = ml_intel["historical_baseline"]

    has_obs = latest_obs is not None and ad.get("status") == "success"
    obs_date = latest_obs.get("observation_date") if latest_obs else None
    is_fallback_weather = bool(lw.get("is_fallback", False))

    if has_obs:
        observed_block = (
            f"  - Observation Date: {obs_date}\n"
            f"  - Daily Rainfall: {latest_obs.get('rainfall_mm')} mm"
        )
        features_block = (
            f"  - 7-Day Rolling Rainfall: {hb.get('rainfall_7d_mm')} mm\n"
            f"  - Partial 30-Day Accumulation (rainfall_30d_mm): {hb.get('rainfall_30d_mm')} mm (partial window: 27 of 30 days available from 2026-09-17 to 2026-10-13, 3 days short of a full 30-day window; rainfall is non-negative so missing days can only increase or preserve this total)\n"
            f"  - Consecutive Dry Days (rainfall_mm <= 1.0 mm/day): {hb.get('consecutive_dry_days')} days\n"
            f"  - Past-only rainfall deviation (mm) [field: annual_rainfall_anomaly_mm]: {hb.get('annual_rainfall_anomaly_mm')} mm "
            "(computed as daily rainfall minus previous observations' expanding mean via shift(1); NOT a rolling mean, NOT a 30-year climatological normal, and NOT SPI)"
        )
        if_block = (
            f"  - Outlier Score (-decision_function): {ad.get('isolation_forest', {}).get('score')} "
            "(higher/positive values indicate more isolated/anomalous observations; raw score is NOT directly comparable to Autoencoder MSE)\n"
            f"  - Flagged: {ad.get('isolation_forest', {}).get('is_anomaly')}"
        )
        ae_block = (
            f"  - Reconstruction Error (MSE): {ad.get('autoencoder', {}).get('reconstruction_error')} "
            "(flagged when MSE > threshold; NOT directly comparable to Isolation Forest score)\n"
            f"  - Threshold (95th pct): {ad.get('autoencoder', {}).get('threshold')}\n"
            f"  - Flagged: {ad.get('autoencoder', {}).get('is_anomaly')}\n"
            f"  - Model Signal Summary: {ad.get('consensus', {}).get('verdict')} (statistical signal only; NOT confirmed drought)"
        )
        drought_block = (
            f"  - Internal Rule Category: {da.get('category')} (internal rule baseline ONLY; NOT an official IMD/NDMA drought declaration)"
        )
    else:
        observed_block = f"  - Unavailable: No verified rainfall observations are loaded for '{district_name}'."
        features_block = "  - Unavailable (missing district rainfall history)."
        if_block = "  - Unavailable (no district observation row)."
        ae_block = "  - Unavailable (no district observation row)."
        drought_block = "  - Insufficient Data (cannot classify without verified district observations)."

    if is_fallback_weather:
        weather_block = (
            "  - Status: SYNTHETIC FALLBACK (Open-Meteo unavailable) — DO NOT treat as real environmental observations."
        )
    else:
        weather_block = (
            f"  - Temperature (2m): {lw.get('temperature')} C | Apparent: {lw.get('apparent_temperature')} C\n"
            f"  - Humidity: {lw.get('humidity')}% | Wind: {lw.get('wind_speed')} km/h\n"
            f"  - Source: Open-Meteo NWP model (live)"
        )

    block = (
        f"DISTRICT: {district_name}\n"
        f"1. OBSERVED RAINFALL:\n{observed_block}\n"
        f"2. RAINFALL-DERIVED FEATURES:\n{features_block}\n"
        f"3. ISOLATION FOREST DIAGNOSTICS:\n{if_block}\n"
        f"4. AUTOENCODER DIAGNOSTICS:\n{ae_block}\n"
        f"5. RULE-BASED DROUGHT ASSESSMENT:\n{drought_block}\n"
        f"6. WEATHER TELEMETRY:\n{weather_block}\n"
        f"7. DATA PROVENANCE:\n"
        f"  - Dataset: maharashtra_rainfall.csv (27 days/district, 2026-09-17 to 2026-10-13; SPI is NOT computed).\n"
        f"  - Anomaly flags are unsupervised statistical outliers, not confirmed drought events."
    )
    return block, ml_intel


def _build_statewide_analytics_context(question: str) -> tuple[str, dict[str, Any]]:
    """Build structured statewide ranking, anomaly, and coverage context via DistrictAnalytics."""
    overview = district_analytics.get_overview()
    anomaly_summary = district_analytics.get_anomaly_summary()
    analytics_scope = _detect_analytics_scope(question)
    metric, order = _select_ranking_params(question)
    rankings = district_analytics.get_rankings(metric=metric, order=order, limit=10)

    lines = [
        f"STATEWIDE OVERVIEW: {overview.get('total_districts', 0)}/36 districts, "
        f"{overview.get('total_scored_rows', 0)} scored rows, "
        f"date range {overview.get('date_range', {}).get('start')} to {overview.get('date_range', {}).get('end')} "
        f"(latest aligned date: {overview.get('latest_observation_date')}; dry-day threshold: rainfall_mm <= 1.0 mm/day).",
        f"RANKING ({metric}, order={order}, eligible={rankings.get('eligible_districts', 0)} on {rankings.get('observation_date')}):",
    ]
    for item in rankings.get("rankings", []):
        lines.append(
            f"  #{item['rank']} {item['district']}: {item['value']} "
            f"(dry_days={item['consecutive_dry_days']}, 7d={item['rainfall_7d_mm']} mm, 30d_partial={item['rainfall_30d_mm']} mm)"
        )
    if rankings.get("note"):
        lines.append(f"  Note: {rankings['note']}")

    latest_anom = anomaly_summary.get("latest_observation", {})
    latest_flagged = latest_anom.get("flagged_districts", {})
    full_anom = anomaly_summary.get("full_period", {})
    lines.append(
        f"ANOMALY SUMMARY (Latest {latest_anom.get('date')}): "
        f"IF={latest_anom.get('isolation_forest_flagged')} ({', '.join(latest_flagged.get('isolation_forest', [])) or 'none'}), "
        f"AE={latest_anom.get('autoencoder_flagged')} ({', '.join(latest_flagged.get('autoencoder', [])) or 'none'}), "
        f"Both={latest_anom.get('both_flagged')} ({', '.join(latest_flagged.get('both', [])) or 'none'}), "
        f"Agreement={latest_anom.get('agreement_percentage')}%. "
        f"Full period ({full_anom.get('date_start')} to {full_anom.get('date_end')}, {full_anom.get('total_observations')} obs): "
        f"IF={full_anom.get('isolation_forest_flagged')}, AE={full_anom.get('autoencoder_flagged')}, "
        f"Both={full_anom.get('both_flagged')}, Agreement={full_anom.get('agreement_percentage')}%."
    )
    top_flagged = full_anom.get("top_flagged_districts", [])[:10]
    if top_flagged:
        lines.append(
            "TOP ANOMALY-FLAGGED DISTRICTS (Full Period): "
            + ", ".join(
                f"{r['region_id']} (IF={r['if_flag']}, AE={r['ae_flag']}, either={r['either_flag']}, both={r['both_flag']})"
                for r in top_flagged
            )
        )
    lines.append(
        "DEPLOYED MODEL THRESHOLDS: Isolation Forest uses -decision_function (higher/positive = more anomalous; flagged when predict == -1). "
        "Autoencoder uses MSE reconstruction error (deployed 95th-percentile threshold = 0.1063; flagged when MSE > 0.1063). "
        "LIMITATIONS: 27 raw days (2026-09-17 to 2026-10-13), 26 scored days (2026-09-18 to 2026-10-13, 936 scored rows); "
        "30d totals are partial (27 of 30 days, 3 days short; non-negative rainfall means missing days can only increase or preserve totals and may change rankings); "
        "SPI is NOT computed; anomaly flags are unsupervised statistical associations, not causal explanations or confirmed drought events."
    )
    return "\n".join(lines), {
        "analytics_scope": analytics_scope,
        "overview": overview,
        "rankings": rankings,
        "anomaly_summary": anomaly_summary,
    }


def _build_region_group_context(region_names: list[str]) -> tuple[str, dict[str, Any]]:
    """Build structured regional comparison context using canonical DistrictAnalytics.get_region_summary."""
    sections: list[str] = []
    bundle: dict[str, Any] = {}
    for region_key in region_names:
        summary = district_analytics.get_region_summary(region_key)
        if summary.get("status") != "ok":
            continue
        ok_items = summary["districts"]
        sections.append(
            f"REGION {summary['region']} ({summary['district_count']}/{summary['expected_district_count']} districts on {summary['observation_date']}, "
            f"dry-day threshold: rainfall_mm <= {summary['dry_day_threshold_mm']} mm/day, deployed AE MSE threshold: 0.1063): "
            f"mean_7d_rain={summary['mean_7d_rainfall_mm']} mm, "
            f"max_dry_days={summary['max_consecutive_dry_days']} ({', '.join(summary['max_dry_days_districts'])}), "
            f"districts_ge_14_dry_days={summary['districts_ge_14_dry_days']}/{summary['district_count']}, "
            f"IF_flagged={summary['if_flagged_count']} ({', '.join(summary['if_flagged_districts']) or 'none'}), "
            f"AE_flagged={summary['ae_flagged_count']} ({', '.join(summary['ae_flagged_districts']) or 'none'}), "
            f"Both_flagged={summary['both_flagged_count']} ({', '.join(summary['both_flagged_districts']) or 'none'}). "
            f"Districts: {', '.join(d['district'] + ' (' + str(d['consecutive_dry_days']) + 'd dry, ' + str(d['rainfall_7d_mm']) + 'mm 7d, ' + str(d['rainfall_30d_mm']) + 'mm 30d_partial)' for d in ok_items)}"
        )
        bundle[region_key] = summary
    return "\n".join(sections), bundle


class GroqServiceError(RuntimeError):
    """Structured Groq error without secret leakage."""

    def __init__(self, error_type: str, message: str) -> None:
        super().__init__(message)
        self.error_type = error_type


def generate_groq_response(
    messages: list[dict[str, str]],
    api_key: str,
    model: str = DEFAULT_GROQ_MODEL,
    max_tokens: int = 1200,
) -> str:
    """Call Groq API using the shared HTTPX client."""
    client = _get_http_client()
    try:
        response = client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": 0.15,
                "max_tokens": max_tokens,
            },
            timeout=35.0,
        )
    except httpx.RequestError as exc:
        raise GroqServiceError("network", "Unable to reach Groq API due to a network or timeout error.") from exc

    if response.status_code != 200:
        raw_msg = ""
        try:
            raw_msg = response.json().get("error", {}).get("message", "")
        except Exception:
            pass
        err_type, err_msg = _classify_http_error(response.status_code, raw_msg)
        raise GroqServiceError(err_type, err_msg)
    data = response.json()
    return data["choices"][0]["message"]["content"]


def _is_prediction_request(query: str) -> bool:
    """Detect whether the user is asking for future rainfall/drought predictions."""
    return bool(
        re.search(
            r"\b(predict|prediction|predictions|forecast|forecasting|tomorrow|next[- ]day|will it rain|future rainfall)\b",
            query.lower(),
        )
    )


def ask_assistant(
    question: str,
    district: Optional[str] = None,
    assessment_context: Optional[dict[str, Any]] = None,
    response_mode: str = "quick",
) -> dict[str, Any]:
    """Unified AI Assistant query handler combining ML diagnostics, RAG, and backend Groq LLM."""
    mode = "detailed" if str(response_mode).strip().lower() == "detailed" else "quick"
    is_statewide = _is_ranking_or_coverage_request(question)
    region_groups = _extract_region_groups(question)
    mentioned_districts, ambiguous_terms = _extract_districts_mentioned(question, default=district)

    district_blocks: list[str] = []
    primary_ml_intel: dict[str, Any] = {}
    for idx, dist_name in enumerate(mentioned_districts):
        block, intel = _build_district_context_block(dist_name)
        district_blocks.append(block)
        if idx == 0:
            primary_ml_intel = intel

    statewide_block = ""
    statewide_data: dict[str, Any] = {}
    if is_statewide or (not mentioned_districts and not region_groups):
        statewide_block, statewide_data = _build_statewide_analytics_context(question)

    region_block = ""
    region_data: dict[str, Any] = {}
    if region_groups:
        region_block, region_data = _build_region_group_context(region_groups)

    ambiguity_note = (
        "AMBIGUITY NOTE: "
        + "; ".join(f"'{a['term']}' refers to {', '.join(a['candidates'])}" for a in ambiguous_terms)
        if ambiguous_terms
        else ""
    )

    # 2. RAG passage retrieval
    passages = RETRIEVER.search(question, limit=3)

    # 3. Backend-only Groq credentials & model
    api_key, model = _get_groq_config()

    sources_text = "\n\n".join(
        f"[{i+1}] {item['title']} ({item['category']}): {item['text']}"
        for i, item in enumerate(passages)
    )
    context_parts = [p for p in [statewide_block, region_block, *district_blocks, ambiguity_note] if p]
    ml_context = "\n\n".join(context_parts)

    is_prediction_query = _is_prediction_request(question)
    prediction_scope_note = (
        "Scope Note: This copilot analyzes available observations, anomaly diagnostics, and model outputs "
        "rather than providing verified future rainfall or drought predictions.\n\n"
        if is_prediction_query
        else ""
    )

    grounding_rules = (
        "STRICT SCIENTIFIC GROUNDING RULES (MUST OBEY):\n"
        "1. Never invent missing observations, scores, dates, or climatological normals for any district.\n"
        "2. Never substitute general climate knowledge or estimate percentages of 'typical monsoon rainfall' or 'typical monthly rainfall'—the dataset has no monthly climatological normals.\n"
        "3. Never estimate or state SPI (Standardized Precipitation Index) values—SPI is not computed in this system.\n"
        "4. Consecutive dry days use the exact HeatWatch threshold: rainfall_mm <= 1.0 mm/day (never <= 0.1 mm).\n"
        "5. annual_rainfall_anomaly_mm is a short-history, strictly past-only expanding deviation (daily rainfall minus prior observations' expanding mean via shift(1)); NEVER call it a rolling mean, 30-year normal, or SPI.\n"
        "6. Isolation Forest scores are -decision_function (higher/positive = more anomalous) and Autoencoder scores are MSE reconstruction errors (deployed 95th-percentile threshold = 0.1063; flagged when MSE > 0.1063). They are on different scales—do NOT compare raw scores directly, do NOT claim individual features caused an anomaly without causal evidence (state only statistical association in the 6-feature space), and NEVER describe model agreement as 'confirmed drought' or 'confirmed anomaly'.\n"
        "7. Clearly distinguish internal rule-based categories (e.g., 'Watch') from official IMD/NDMA drought declarations.\n"
        "8. 30-day totals (rainfall_30d_mm) are partial accumulations over 27 days (2026-09-17 to 2026-10-13; 3 days short of a full 30-day window). Because rainfall is non-negative, adding the missing 3 days can only increase or preserve the total (never decrease it), though partial rankings may differ from complete 30-day rankings.\n"
        "9. For district comparisons, regional summaries, or rankings, cite only actual available records and exact flagged district names from the provided context.\n"
        "10. Never treat synthetic fallback weather telemetry as real environmental observations.\n"
        "11. If asked for rainfall predictions, state clearly that this copilot analyzes available observations and model outputs rather than providing verified future predictions.\n"
    )

    if mode == "quick":
        mode_instructions = (
            "RESPONSE MODE: QUICK ANALYSIS (target 100-180 words).\n"
            "- If the user asks about a single model score, answer that directly without a full district report.\n"
            "- Otherwise use concise bullets: (1) Key observations, (2) Model/rule result, (3) Short interpretation, (4) Important limitation if relevant.\n"
            "- Avoid tables, repeated numbers, and lengthy background prose."
        )
        max_tokens = 320
    else:
        mode_instructions = (
            "RESPONSE MODE: DETAILED ANALYSIS.\n"
            "- Complete EVERY requested district, metric, and model table first; never truncate or silently omit requested districts or model fields.\n"
            "- Organize into only the sections relevant to the question (e.g., Observed conditions, Rainfall pattern analysis, "
            "Anomaly model diagnostics, Rule-based drought assessment, Data limitations).\n"
            "- Stay strictly grounded in the provided numbers and RAG passages."
        )
        max_tokens = 2200

    system_prompt = (
        "You are the Rainfall & Climate Analysis Copilot for HeatWatch (Maharashtra, India).\n\n"
        f"{grounding_rules}\n{mode_instructions}"
    )

    user_prompt = (
        f"User Question: {question}\n\n"
        f"8. VERIFIED RAG REFERENCES:\n{sources_text}\n\n"
        f"STRUCTURED DISTRICT CONTEXT:\n{ml_context}"
    )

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
                max_tokens=max_tokens,
            )
            _record_validation(True, None, None)
            return {
                "text": generated_text,
                "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
                "predictions": primary_ml_intel,
                "generator": f"groq-{model}",
                "model": model,
                "response_mode": mode,
                "status": "success",
                "retrieved_documents": len(passages),
            }
        except GroqServiceError as exc:
            _record_validation(False, exc.error_type, str(exc))
            fallback_text = _build_deterministic_fallback(
                question=question,
                districts=mentioned_districts,
                mode=mode,
                prediction_scope_note=prediction_scope_note,
                statewide_data=statewide_data,
                region_data=region_data,
                ambiguity_note=ambiguity_note,
                notice=f"**Notice: {str(exc)} Serving deterministic analysis:**\n\n",
            )
            return {
                "text": fallback_text,
                "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
                "predictions": primary_ml_intel,
                "generator": "deterministic-ml-fallback",
                "model": "rule-grounded",
                "response_mode": mode,
                "status": "fallback",
                "error_type": exc.error_type,
                "retrieved_documents": len(passages),
            }

    fallback_text = _build_deterministic_fallback(
        question=question,
        districts=mentioned_districts,
        mode=mode,
        prediction_scope_note=prediction_scope_note,
        statewide_data=statewide_data,
        region_data=region_data,
        ambiguity_note=ambiguity_note,
        notice="",
    )

    return {
        "text": fallback_text,
        "sources": [{"title": p["title"], "source_url": p["source_url"], "category": p["category"]} for p in passages],
        "predictions": primary_ml_intel,
        "generator": "deterministic-ml-fallback",
        "model": "offline-rag",
        "response_mode": mode,
        "status": "fallback",
        "retrieved_documents": len(passages),
    }


def _build_deterministic_fallback(
    *,
    question: str,
    districts: list[str],
    mode: str,
    prediction_scope_note: str,
    statewide_data: dict[str, Any],
    region_data: dict[str, Any],
    ambiguity_note: str,
    notice: str,
) -> str:
    """Construct grounded quick or detailed deterministic analysis without inventing data."""
    parts: list[str] = []
    if notice:
        parts.append(notice.rstrip())
    if prediction_scope_note:
        parts.append(prediction_scope_note.rstrip())
    if ambiguity_note:
        parts.append(ambiguity_note)

    if statewide_data:
        ov = statewide_data.get("overview", {})
        rk = statewide_data.get("rankings", {})
        anom = statewide_data.get("anomaly_summary", {})
        scope = statewide_data.get("analytics_scope", "score_ranking")
        latest_anom = anom.get("latest_observation", {})
        full_anom = anom.get("full_period", {})
        date_start = full_anom.get("date_start") or ov.get("date_range", {}).get("start")
        date_end = full_anom.get("date_end") or ov.get("date_range", {}).get("end")

        if scope == "full_period_anomaly_counts":
            top_flagged = full_anom.get("top_flagged_districts", [])[: (5 if mode == "quick" else 10)]
            flag_lines = "\n".join(
                f"- **{r['region_id']}**: IF={r['if_flag']}, AE={r['ae_flag']}, Both={r['both_flag']}, Either={r['either_flag']}"
                for r in top_flagged
            )
            parts.append(
                f"**Full-Period Anomaly Flag Summary ({ov.get('total_districts', 0)}/36 districts, {date_start} to {date_end}, "
                f"{full_anom.get('total_observations')} scored observations):**\n"
                f"- **Statewide totals:** Isolation Forest={full_anom.get('isolation_forest_flagged')}, "
                f"Autoencoder={full_anom.get('autoencoder_flagged')}, Both={full_anom.get('both_flagged')}, "
                f"Agreement={full_anom.get('agreement_percentage')}%.\n"
                f"- **Top flagged districts (full period):**\n{flag_lines}\n"
                f"- **What the models indicate:** Isolation Forest measures multi-feature isolation (`-decision_function`; higher/positive = more unusual) "
                f"and the Autoencoder measures reconstruction error (`MSE > 0.1063` threshold) across the 6 rainfall-history features. "
                f"These counts show how often a district's feature combination deviated from the training baseline; flag counts alone do not identify "
                f"the underlying physical cause or confirm drought conditions."
            )
        elif scope == "latest_anomaly_summary":
            latest_flagged = latest_anom.get("flagged_districts", {})
            parts.append(
                f"**Latest-Date Anomaly Summary ({latest_anom.get('date')}, {anom.get('eligible_districts', 0)}/36 districts):**\n"
                f"- **Isolation Forest flagged ({latest_anom.get('isolation_forest_flagged')}):** {', '.join(latest_flagged.get('isolation_forest', [])) or 'None'}\n"
                f"- **Autoencoder flagged ({latest_anom.get('autoencoder_flagged')}):** {', '.join(latest_flagged.get('autoencoder', [])) or 'None'}\n"
                f"- **Both flagged ({latest_anom.get('both_flagged')}):** {', '.join(latest_flagged.get('both', [])) or 'None'} "
                f"(Agreement: {latest_anom.get('agreement_percentage')}%)\n"
                f"*Limitation:* Unsupervised anomaly flags are statistical signals, not confirmed drought events."
            )
        else:
            top_items = rk.get("rankings", [])[: (5 if mode == "quick" else 10)]
            metric = rk.get("metric", "consecutive_dry_days")
            obs_date = rk.get("observation_date")
            ranking_lines = "\n".join(
                f"- **#{item['rank']} {item['district']}**: `{item['value']}` ({metric}) · 7d={item['rainfall_7d_mm']} mm · dry={item['consecutive_dry_days']}d"
                for item in top_items
            )
            if metric == "rainfall_30d_mm":
                parts.append(
                    f"**Partial 30-Day Rainfall Accumulation Ranking ({ov.get('total_districts', 0)}/36 districts, 27 raw days: 2026-09-17 to 2026-10-13; 26 scored rows/district):**\n"
                    f"Lowest partial accumulations on **{obs_date}** (`rainfall_30d_mm`, `{rk.get('order')}`, all districts `has_complete_30d_window=False`):\n"
                    f"{ranking_lines}\n"
                    f"- **Why this is not a complete 30-day ranking:** Only 27 of 30 days are available (3 days short of a full 30-day window). "
                    f"Because rainfall is non-negative (`>= 0 mm`), adding the missing 3 days can only increase or preserve each district's accumulated total (never decrease it), "
                    f"which could change the relative district rankings.\n"
                    f"- **Anomaly summary:** Latest date IF={latest_anom.get('isolation_forest_flagged')}, AE={latest_anom.get('autoencoder_flagged')}, Both={latest_anom.get('both_flagged')}; "
                    f"Full period ({full_anom.get('total_observations')} obs) IF={full_anom.get('isolation_forest_flagged')}, AE={full_anom.get('autoencoder_flagged')}, Agreement={full_anom.get('agreement_percentage')}%."
                )
            else:
                parts.append(
                    f"**Maharashtra District Analytics ({ov.get('total_districts', 0)}/36 districts, {date_start} to {date_end}):**\n"
                    f"Top ranked on **{obs_date}** (`{metric}`, `{rk.get('order')}`):\n"
                    f"{ranking_lines}\n"
                    f"- **Anomaly summary:** Latest date IF={latest_anom.get('isolation_forest_flagged')}, AE={latest_anom.get('autoencoder_flagged')}, Both={latest_anom.get('both_flagged')}; "
                    f"Full period ({full_anom.get('total_observations')} obs) IF={full_anom.get('isolation_forest_flagged')}, AE={full_anom.get('autoencoder_flagged')}, Agreement={full_anom.get('agreement_percentage')}%.\n"
                    f"*Limitation:* 27 raw days (26 scored); 30-day totals are partial (3 days short; non-negative rainfall means missing days can only increase or preserve totals); anomaly flags are not confirmed drought events."
                )

    if region_data:
        for summary in region_data.values():
            if summary.get("status") != "ok":
                continue
            parts.append(
                f"**{summary['region']} ({summary['district_count']}/{summary['expected_district_count']} districts on {summary['observation_date']}, "
                f"dry-day threshold <= {summary['dry_day_threshold_mm']} mm/day):**\n"
                f"- Mean 7-day rainfall: `{summary['mean_7d_rainfall_mm']} mm` | Max consecutive dry days: `{summary['max_consecutive_dry_days']}` ({', '.join(summary['max_dry_days_districts'])})\n"
                f"- Districts with >= 14 dry days: `{summary['districts_ge_14_dry_days']}/{summary['district_count']}`\n"
                f"- Latest-date anomalies: IF=`{summary['if_flagged_count']}` ({', '.join(summary['if_flagged_districts']) or 'none'}), "
                f"AE=`{summary['ae_flagged_count']}` ({', '.join(summary['ae_flagged_districts']) or 'none'}), "
                f"Both=`{summary['both_flagged_count']}` ({', '.join(summary['both_flagged_districts']) or 'none'})"
            )

    for dist in districts:
        latest = prediction_service.get_latest_observation(dist)
        ad = prediction_service.detect_anomalies(district=dist)
        da = prediction_service.assess_drought(district=dist)

        if not latest or ad.get("status") != "success":
            parts.append(
                f"**{dist}:** Verified rainfall observations are currently unavailable for this district; "
                "no anomaly score or drought classification can be computed."
            )
            continue

        if_info = ad.get("isolation_forest", {})
        ae_info = ad.get("autoencoder", {})
        consensus = ad.get("consensus", {})

        if mode == "quick":
            if _is_single_model_question(question) and len(districts) == 1:
                parts.append(
                    f"**{dist} Anomaly Score ({latest.get('observation_date')}):** "
                    f"Isolation Forest = `{if_info.get('score')}` (flagged: `{if_info.get('is_anomaly')}`); "
                    f"Autoencoder MSE = `{ae_info.get('reconstruction_error')}` vs threshold `{ae_info.get('threshold')}` "
                    f"(flagged: `{ae_info.get('is_anomaly')}`). Consensus: **{consensus.get('verdict')}**.\n"
                    f"*Limitation:* Unsupervised anomaly scores measure statistical deviation in 6 rainfall features, not confirmed drought."
                )
            else:
                parts.append(
                    f"**{dist} ({latest.get('observation_date')}):**\n"
                    f"- **Key observations:** Daily rainfall `{latest.get('rainfall_mm')} mm`, 7-day `{latest.get('rainfall_7d_mm')} mm`, "
                    f"30-day partial `{latest.get('rainfall_30d_mm')} mm`, dry streak `{latest.get('consecutive_dry_days')} days`.\n"
                    f"- **Model & rule result:** {consensus.get('verdict')} (IF `{if_info.get('score')}`, AE `{ae_info.get('reconstruction_error')}`); "
                    f"internal rule baseline: **{da.get('category')}**.\n"
                    f"- **Limitation:** Internal rule categories and unsupervised anomaly flags are not official IMD/NDMA drought declarations."
                )
        else:
            parts.append(
                f"### Detailed Rainfall & Anomaly Analysis — {dist}\n"
                f"1. **Observed conditions ({latest.get('observation_date')}):** Daily rainfall `{latest.get('rainfall_mm')} mm`; "
                f"consecutive dry days (`<=1.0 mm/day`): `{latest.get('consecutive_dry_days')}`.\n"
                f"2. **Rainfall pattern analysis:** 7-day total `{latest.get('rainfall_7d_mm')} mm`, 14-day `{latest.get('rainfall_14d_mm')} mm`, "
                f"30-day partial accumulation `{latest.get('rainfall_30d_mm')} mm` (27-day dataset; non-negative rainfall means missing days can only increase or preserve this total), "
                f"past-only expanding deviation (daily rainfall minus prior days' expanding mean via `shift(1)`) `{latest.get('annual_rainfall_anomaly_mm')} mm`.\n"
                f"3. **Anomaly model diagnostics:** Isolation Forest score (`-decision_function`, higher = more anomalous) `{if_info.get('score')}` (flagged `{if_info.get('is_anomaly')}`); "
                f"Autoencoder MSE `{ae_info.get('reconstruction_error')}` vs threshold `{ae_info.get('threshold')}` (flagged `{ae_info.get('is_anomaly')}`). "
                f"Signal summary: **{consensus.get('verdict')}** (raw IF and AE scores are on different scales and not directly comparable).\n"
                f"4. **Rule-based drought assessment:** Internal rule category **{da.get('category')}** (distinct from official IMD/NDMA declarations).\n"
                f"5. **Data limitations:** Short 27-day district window (`2026-09-17` to `2026-10-13`); SPI is not computed; no monthly climatological normals; anomaly flags are statistical signals, not confirmed drought events."
            )

    if mode == "detailed":
        parts.append("> *Note: Local deterministic fallback active. Configure `GROQ_API_KEY` in backend `.env` and restart FastAPI for optional LLM synthesis.*")
    return "\n\n".join(parts)


def answer(question: str, assessment: dict[str, Any]) -> dict[str, Any]:
    """Compatibility interface for legacy callers."""
    region_id = assessment.get("region_id") or "Pune"
    return ask_assistant(question, district=region_id, assessment_context=assessment)


def provider_status() -> dict[str, Any]:
    """Return safe backend-only assistant status without exposing secrets."""
    key, configured_model = _get_groq_config()
    configured = bool(key)
    tested = bool(_VALIDATION_STATE["tested"])
    connected = bool(configured and tested and _VALIDATION_STATE["connected"])
    fallback_active = not connected

    if not configured:
        status_label = "Local Fallback Active"
    elif tested and connected:
        status_label = "AI Connected"
    elif tested and not connected:
        status_label = "AI Service Unavailable"
    else:
        # Configured in env, not yet validated with a live call
        status_label = "Local Fallback Active"

    return {
        "provider": "groq" if connected else "deterministic-ml-rag",
        "groq_configured": configured,
        "connection_tested": tested,
        "connected": connected,
        "fallback_active": fallback_active,
        "status_label": status_label,
        "active_model": configured_model,
        "error_type": _VALIDATION_STATE["last_error_type"] if configured else "missing_key",
        "supported_models": SUPPORTED_MODELS,
        "documents_indexed": len(RETRIEVER.documents),
        "ml_models_active": [
            "Next-Day Rainfall Forecaster (RandomForest)",
            "Isolation Forest Anomaly Model",
            "Autoencoder Neural Reconstruction Network",
            "Transparent IMD Rule-Based Drought Baseline",
        ],
    }