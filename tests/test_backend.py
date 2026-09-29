import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.main import app


client = TestClient(app)


def test_health_and_seeded_summary():
    assert client.get("/health").json()["status"] == "ok"
    response = client.get("/analytics/summary")
    assert response.status_code == 200
    assert response.json()["station_count"] >= 1


def test_core_collections_and_login():
    assert len(client.get("/stations").json()) >= 1
    assert len(client.get("/forecasts").json()) >= 1
    assert len(client.get("/social/posts?limit=5").json()) == 5
    response = client.post("/auth/login", json={"email": "admin@heatwatch.demo", "password": "admin123"})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "Admin"


def test_advisory_generation_and_review():
    generated = client.post("/advisories/generate", json={"region": "Northwest India", "target_stakeholder": "Citizens", "language": "en", "severity": "High"})
    assert generated.status_code == 200
    advisory_id = generated.json()["id"]
    reviewed = client.post(f"/advisories/{advisory_id}/review", json={"action": "Approved", "comment": "Smoke test", "reason": "Validated"})
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "Approved"
