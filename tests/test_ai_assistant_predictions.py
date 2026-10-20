"""Tests for the Unified AI Assistant, Groq connectivity, and ML Prediction endpoints."""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_prediction_districts_endpoint():
    response = client.get("/api/drought/predictions/districts")
    assert response.status_code == 200
    data = response.json()
    assert "districts" in data
    assert len(data["districts"]) >= 30
    assert "Pune" in data["districts"]
    assert "Solapur" in data["districts"]


def test_comprehensive_prediction_endpoint():
    response = client.post("/api/drought/predictions/comprehensive", json={"district": "Pune"})
    assert response.status_code == 200
    data = response.json()
    assert data["district"] == "Pune"
    assert "composite_risk_score" in data
    assert 0 <= data["composite_risk_score"] <= 100
    assert "risk_band" in data
    assert "rainfall_forecast" in data
    assert "predicted_rainfall_mm" in data["rainfall_forecast"]
    assert "anomaly_diagnostics" in data
    assert "consensus" in data["anomaly_diagnostics"]
    assert "drought_assessment" in data
    assert "live_weather" in data


def test_climate_shock_simulation_endpoint():
    response = client.post(
        "/api/drought/predictions/simulate",
        json={
            "district": "Solapur",
            "dry_days_delta": 14,
            "rainfall_delta_pct": -40.0,
            "temp_delta_c": 3.0,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["district"] == "Solapur"
    assert "simulation_parameters" in data
    assert data["simulation_parameters"]["dry_days_delta"] == 14
    assert "baseline_state" in data
    assert "simulated_state" in data
    assert "impact_summary" in data


def test_assistant_chat_query_and_legacy_routes():
    # Test /api/drought/assistant/chat
    response = client.post(
        "/api/drought/assistant/chat",
        json={"question": "What is the next-day rainfall forecast for Pune?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "text" in data
    assert "sources" in data
    assert "predictions" in data

    # Test /api/drought/assistant/query (dashboard client path)
    query_res = client.post(
        "/api/drought/assistant/query",
        json={"question": "Explain the Isolation Forest anomaly score for Solapur"},
    )
    assert query_res.status_code == 200
    assert "text" in query_res.json()


def test_assistant_config_and_status():
    status_res = client.get("/api/drought/assistant/status")
    assert status_res.status_code == 200
    data = status_res.json()
    assert "provider" in data
    assert "active_model" in data
    assert "ml_models_active" in data
    assert len(data["ml_models_active"]) >= 4

    config_res = client.post(
        "/api/drought/assistant/config",
        json={"model": "llama-3.1-8b-instant"},
    )
    assert config_res.status_code == 200
    assert config_res.json()["active_model"] == "llama-3.1-8b-instant"


def test_assistant_test_connection_without_key():
    res = client.post("/api/drought/assistant/test-connection", json={"groq_api_key": ""})
    assert res.status_code == 200
    assert res.json()["status"] == "error"
    assert "No Groq API key" in res.json()["message"]
