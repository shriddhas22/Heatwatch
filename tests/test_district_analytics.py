"""Tests for DistrictAnalytics service, /api/drought/analytics/* routes, and Copilot integration."""
from __future__ import annotations

import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.drought.district_analytics import DistrictAnalytics, RANKING_METRICS, district_analytics
from app.services.rag import assistant

client = TestClient(app)


def test_overview_covers_all_36_districts_and_partial_30d_note():
    res = client.get("/api/drought/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["total_districts"] == 36
    assert data["total_scored_rows"] == 936
    assert data["date_aligned"] is True
    assert data["latest_observation_date"] == "2026-10-13"
    assert data["completeness_on_latest"]["has_complete_7d_window"] == 36
    assert data["completeness_on_latest"]["has_complete_14d_window"] == 36
    assert data["completeness_on_latest"]["has_complete_30d_window"] == 0


def test_dry_spell_rankings_and_tied_positions():
    res = client.get("/api/drought/analytics/rankings?metric=consecutive_dry_days&order=desc&limit=10")
    assert res.status_code == 200
    data = res.json()
    assert data["eligible_districts"] == 36
    assert data["observation_date"] == "2026-10-13"
    rankings = data["rankings"]
    assert len(rankings) == 10
    # Dhule and Amaravati tie at #1 with 21 dry days; next tier starts at #3 (20 days)
    assert rankings[0]["rank"] == 1
    assert rankings[1]["rank"] == 1
    assert {rankings[0]["district"], rankings[1]["district"]} == {"Amaravati", "Dhule"}
    assert rankings[0]["value"] == 21.0
    assert rankings[2]["rank"] == 3
    assert rankings[2]["value"] == 20.0


def test_all_supported_ranking_metrics_and_partial_30d_note():
    for metric in RANKING_METRICS:
        res = client.get(f"/api/drought/analytics/rankings?metric={metric}&order=desc&limit=5")
        assert res.status_code == 200
        payload = res.json()
        assert payload["eligible_districts"] == 36
        assert len(payload["rankings"]) == 5
        if metric == "rainfall_30d_mm":
            assert "partial" in (payload.get("note") or "").lower()
            assert payload["rankings"][0]["completeness"]["has_complete_30d_window"] is False

    bad = client.get("/api/drought/analytics/rankings?metric=invalid_metric")
    assert bad.status_code == 400


def test_district_aliases_and_mumbai_ambiguity():
    assert DistrictAnalytics.resolve_district_name("Aurangabad")["canonical"] == "Chhatrapati Sambhajinagar"
    assert DistrictAnalytics.resolve_district_name("Osmanabad")["canonical"] == "Dharashiv"
    assert DistrictAnalytics.resolve_district_name("Raigarh")["canonical"] == "Raigad"
    assert DistrictAnalytics.resolve_district_name("Raigiri")["canonical"] == "Raigad"
    assert DistrictAnalytics.resolve_district_name("Amravati")["canonical"] == "Amaravati"
    assert DistrictAnalytics.resolve_district_name("Gondia")["canonical"] == "Gondiya"
    assert DistrictAnalytics.resolve_district_name("Bid")["canonical"] == "Beed"
    assert DistrictAnalytics.resolve_district_name("Buldana")["canonical"] == "Buldhana"
    assert DistrictAnalytics.resolve_district_name("Ahmadnagar")["canonical"] == "Ahmednagar"

    mumbai_res = DistrictAnalytics.resolve_district_name("Mumbai")
    assert mumbai_res["status"] == "ambiguous"
    assert mumbai_res["candidates"] == ["Mumbai City", "Mumbai Suburban"]

    extracted = DistrictAnalytics.extract_districts_from_query("Compare Pune, Nagpur, Mumbai and Mumbai City")
    assert extracted["districts"] == ["Pune", "Nagpur", "Mumbai City", "Mumbai Suburban"]


def test_compare_districts_with_missing_and_ambiguous_entries():
    res = client.get("/api/drought/analytics/compare?districts=Pune,Nagpur,Mumbai,UnknownDistrict")
    assert res.status_code == 200
    data = res.json()
    assert data["dates_aligned"] is True
    by_input = {item.get("district") or item.get("input"): item for item in data["districts"]}
    assert by_input["Pune"]["status"] == "ok"
    assert by_input["Nagpur"]["status"] == "ok"
    assert by_input["Mumbai"]["status"] == "ambiguous"
    assert by_input["UnknownDistrict"]["status"] == "not_found"


def test_inconsistent_observation_dates_exclude_stale_district():
    synthetic = pd.DataFrame(
        [
            {
                "region_id": "Pune",
                "observation_date": "2026-10-13",
                "rainfall_mm": 0.0,
                "rainfall_7d_mm": 5.0,
                "rainfall_14d_mm": 10.0,
                "rainfall_30d_mm": 20.0,
                "consecutive_dry_days": 4,
                "annual_rainfall_anomaly_mm": -1.0,
                "isolation_forest_score": -0.1,
                "isolation_forest_is_anomaly": False,
                "autoencoder_score": 0.02,
                "autoencoder_is_anomaly": False,
            },
            {
                "region_id": "Nagpur",
                "observation_date": "2026-10-11",  # stale date
                "rainfall_mm": 0.0,
                "rainfall_7d_mm": 0.0,
                "rainfall_14d_mm": 0.0,
                "rainfall_30d_mm": 0.0,
                "consecutive_dry_days": 15,
                "annual_rainfall_anomaly_mm": -2.0,
                "isolation_forest_score": -0.1,
                "isolation_forest_is_anomaly": False,
                "autoencoder_score": 0.02,
                "autoencoder_is_anomaly": False,
            },
        ]
    )
    svc = DistrictAnalytics(scores_frame=synthetic)
    rk = svc.get_rankings(metric="consecutive_dry_days", order="desc", limit=10)
    assert rk["eligible_districts"] == 1
    assert rk["rankings"][0]["district"] == "Pune"
    assert rk["excluded_districts"][0]["district"] == "Nagpur"
    assert "stale_observation_date" in rk["excluded_districts"][0]["reason"]


def test_anomaly_summary_separates_latest_and_full_period():
    res = client.get("/api/drought/analytics/anomalies")
    assert res.status_code == 200
    data = res.json()
    assert data["eligible_districts"] == 36
    assert data["latest_observation"]["date"] == "2026-10-13"
    assert data["full_period"]["total_observations"] == 936
    assert data["full_period"]["isolation_forest_flagged"] == 47
    assert data["full_period"]["autoencoder_flagged"] == 47
    assert data["full_period"]["both_flagged"] == 14
    assert data["full_period"]["agreement_percentage"] == 92.95


def test_copilot_statewide_and_regional_questions_do_not_default_to_pune(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    dry_q = assistant.ask_assistant("Which Maharashtra districts have the longest observed dry spells?", district="Pune")
    assert "Dhule" in dry_q["text"]
    assert "Amaravati" in dry_q["text"]
    assert "36/36 districts" in dry_q["text"]

    rain_q = assistant.ask_assistant("Which districts received the least rainfall?", district="Pune", response_mode="detailed")
    assert rain_q["response_mode"] == "detailed"
    assert "36/36 districts" in rain_q["text"]
    assert "rainfall_7d_mm" in rain_q["text"]

    reg_q = assistant.ask_assistant("Compare Vidarbha and Marathwada", district="Pune")
    assert "Vidarbha (11/11 districts" in reg_q["text"]
    assert "Marathwada (8/8 districts" in reg_q["text"]
    assert "Gadchiroli" in reg_q["text"]
    assert "<= 1.0 mm/day" in reg_q["text"]


def test_regional_analytics_matches_statewide_and_handles_zero_flags():
    vidarbha = district_analytics.get_region_summary("Vidarbha")
    marathwada = district_analytics.get_region_summary("Marathwada")
    statewide_latest = district_analytics.get_anomaly_summary()["latest_observation"]

    assert vidarbha["status"] == "ok"
    assert vidarbha["district_count"] == 11
    assert vidarbha["dry_day_threshold_mm"] == 1.0
    assert vidarbha["if_flagged_districts"] == ["Gadchiroli"]
    assert vidarbha["ae_flagged_districts"] == ["Gadchiroli"]
    assert vidarbha["both_flagged_districts"] == ["Gadchiroli"]
    assert set(vidarbha["both_flagged_districts"]).issubset(set(statewide_latest["flagged_districts"]["both"]))

    assert marathwada["status"] == "ok"
    assert marathwada["district_count"] == 8
    assert marathwada["if_flagged_count"] == 0
    assert marathwada["ae_flagged_count"] == 0
    assert marathwada["both_flagged_count"] == 0
    assert "Chhatrapati Sambhajinagar" in marathwada["max_dry_days_districts"]
    assert "Nanded" in marathwada["max_dry_days_districts"]


def test_full_period_anomaly_fallback_and_groq_429_handling(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy-test-key")

    def fake_429(*args, **kwargs):
        raise assistant.GroqServiceError("rate_limit", "Groq rate limit exceeded (429). Serving deterministic ML/RAG fallback.")

    monkeypatch.setattr(assistant, "generate_groq_response", fake_429)

    res = assistant.ask_assistant(
        "Why does Gadchiroli have the highest full-period anomaly flag count? Explain what the Isolation Forest and Autoencoder results actually indicate.",
        response_mode="detailed",
    )
    assert res["status"] == "fallback"
    assert res["error_type"] == "rate_limit"
    assert "Full-Period Anomaly Flag Summary" in res["text"]
    assert "Gadchiroli**: IF=19, AE=10, Both=9, Either=20" in res["text"]
    assert "936 scored observations" in res["text"]
    assert "Top ranked on" not in res["text"]
    assert "Confirmed Dual-Model Anomaly" not in res["text"]


def test_latest_anomaly_and_score_ranking_fallback(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    latest_res = assistant.ask_assistant("Which districts are flagged on the latest observation date?")
    assert "Latest-Date Anomaly Summary (2026-10-13" in latest_res["text"]
    assert "Gadchiroli" in latest_res["text"]

    score_res = assistant.ask_assistant("Rank districts by Isolation Forest score")
    assert "isolation_forest_score" in score_res["text"]
    assert "Gadchiroli" in score_res["text"]


def test_model_terminology_and_partial_30d_grounding(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    diag = assistant.prediction_service.detect_anomalies("Gadchiroli")
    assert "Confirmed Dual-Model Anomaly" not in diag["consensus"]["verdict"]
    assert "Climatological Envelope" not in assistant.prediction_service.detect_anomalies("Pune")["consensus"]["verdict"]

    res = assistant.ask_assistant(
        "Compare Pune, Nagpur, Gadchiroli and Dhule",
        response_mode="detailed",
    )
    for dist in ("Pune", "Nagpur", "Gadchiroli", "Dhule"):
        assert f"Detailed Rainfall & Anomaly Analysis — {dist}" in res["text"]
    assert "past-only expanding deviation" in res["text"]
    assert "only increase or preserve" in res["text"]
    assert "not directly comparable" in res["text"]


def test_detailed_mode_uses_expanded_token_budget(monkeypatch):
    captured = {}

    def fake_groq(messages, api_key, model=assistant.DEFAULT_GROQ_MODEL, max_tokens=1200):
        captured["max_tokens"] = max_tokens
        captured["system"] = messages[0]["content"]
        return "Detailed response"

    monkeypatch.setenv("GROQ_API_KEY", "dummy-test-key")
    monkeypatch.setattr(assistant, "generate_groq_response", fake_groq)

    assistant.ask_assistant("Compare Pune, Nagpur, Gadchiroli and Dhule", response_mode="detailed")
    assert captured["max_tokens"] == 2200
    assert "rainfall_mm <= 1.0 mm/day" in captured["system"]
    assert "typical monsoon rainfall" in captured["system"]


def test_autoencoder_threshold_consistency_and_partial_30d_fallback(monkeypatch):
    # Verify RAG knowledge base and PredictionService both reflect deployed 0.1063 threshold, not 0.138
    docs = assistant.RETRIEVER.search("Autoencoder reconstruction error threshold", limit=3)
    combined_rag = " ".join(d["text"] for d in docs)
    assert "0.138" not in combined_rag
    assert "0.1063" in combined_rag

    diag = assistant.prediction_service.detect_anomalies("Gadchiroli")
    assert diag["autoencoder"]["threshold"] == 0.1063

    # Verify deterministic fallback for partial 30-day rainfall ranking
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")
    res = assistant.ask_assistant(
        "Which districts have the lowest partial 30-day rainfall accumulation? Explain why this ranking cannot be treated as a complete 30-day rainfall ranking.",
        response_mode="detailed",
    )
    assert "Partial 30-Day Rainfall Accumulation Ranking" in res["text"]
    assert "Chhatrapati Sambhajinagar" in res["text"]
    assert "3 days short" in res["text"]
    assert "only increase or preserve" in res["text"]

