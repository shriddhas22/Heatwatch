"""Tests for Rainfall & Climate Analysis Copilot and grounded Advisory Studio."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.rag.assistant import ask_assistant


def test_copilot_handles_prediction_request_analytically(monkeypatch):
    monkeypatch.setattr("app.services.rag.assistant.settings.groq_api_key", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    res = ask_assistant("Will it rain tomorrow in Pune? Predict rainfall.", district="Pune")
    assert res["status"] == "fallback"
    assert res["response_mode"] == "quick"
    assert "Pune" in res["text"]
    assert "rather than providing verified future rainfall or drought predictions" in res["text"]
    assert "not official IMD/NDMA drought declarations" in res["text"]


def test_copilot_anomaly_explanation_and_climate_scenario(monkeypatch):
    monkeypatch.setattr("app.services.rag.assistant.settings.groq_api_key", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    anomaly_res = ask_assistant("Explain Solapur Isolation Forest and Autoencoder anomaly scores.", district="Solapur", response_mode="detailed")
    assert "Anomaly model diagnostics:" in anomaly_res["text"]
    assert "Isolation Forest score" in anomaly_res["text"]
    assert "Autoencoder MSE" in anomaly_res["text"]

    scenario_res = ask_assistant("Analyze a climate shock scenario with 14 extra dry days in Pune.", district="Pune", response_mode="detailed")
    assert "Observed conditions" in scenario_res["text"]
    assert "Data limitations:" in scenario_res["text"]


def test_advisory_studio_rainfall_and_heatwave_for_maharashtra_district(monkeypatch):
    client = TestClient(app)

    # 1. Rainfall advisory for Pune (uses real district rainfall observations & anomaly diagnostics)
    rain_res = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Farmers",
            "language": "en",
            "severity": "Moderate",
            "advisory_type": "rainfall",
        },
    )
    assert rain_res.status_code == 200
    rain_data = rain_res.json()
    report = rain_data["structured_report"]
    assert report["advisory_type"] == "rainfall"
    assert "Pune" in report["target_region_and_stakeholder"]
    assert "Farmers" in report["target_region_and_stakeholder"]
    assert "not confirmed drought events" in report["data_sources_and_limitations"]
    assert "Heatwave" not in report["title_and_reference"]

    # 2. Heatwave advisory with unavailable/fallback weather (must not invent temperature)
    monkeypatch.setattr(
        "app.services.weather_service.get_maharashtra_district_daily_tmax",
        lambda: {"districts": [{"district": "Pune", "is_fallback": True, "daily": [{"date": "2026-12-26", "tmax_c": None}]}]},
    )
    hw_res = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "Low",
            "advisory_type": "heatwave",
        },
    )
    assert hw_res.status_code == 200
    hw_report = hw_res.json()["structured_report"]
    assert hw_report["advisory_type"] == "heatwave"
    assert "unavailable or excluded (fallback)" in hw_report["supporting_observations"]
    assert "not an official IMD subdivision heatwave declaration" in hw_report["data_sources_and_limitations"]

    # 3. Approve and verify in archive
    adv_id = rain_data["id"]
    review_res = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Approved", "comment": "Verified", "reason": "Test approval"},
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "Approved"

    archive = client.get("/advisories").json()
    assert any(item["id"] == adv_id and item["status"] == "Approved" for item in archive)

