import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.main import app


def test_model_comparison_endpoints_expose_saved_results():
    client = TestClient(app)

    overview = client.get("/api/drought/model-comparison/overview")
    assert overview.status_code == 200
    assert overview.json()["status"] == "trained"

    timeline = client.get("/api/drought/model-comparison/timeline")
    assert timeline.status_code == 200
    assert timeline.json()["timeline"]

    observations = client.get("/api/drought/model-comparison/observations?anomaly_only=true&limit=5")
    assert observations.status_code == 200
    assert len(observations.json()["observations"]) <= 5


def test_climate_assistant_returns_retrieved_sources():
    client = TestClient(app)
    response = client.post(
        "/api/drought/assistant",
        json={"assessment": {"region_id": "Pune"}, "question": "What is a climate anomaly?"},
    )

    assert response.status_code == 200
    assert response.json()["retrieved_documents"] >= 1
    assert response.json()["sources"]


def test_rainfall_forecast_returns_prediction_and_metrics():
    client = TestClient(app)
    response = client.get("/api/drought/forecast?region_id=Pune")

    assert response.status_code == 200
    assert response.json()["status"] == "trained"
    assert response.json()["forecasts"][0]["region_id"] == "Pune"
    assert "mae_mm" in response.json()["metrics"]