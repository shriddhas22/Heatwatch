import asyncio
import json
import os
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.main import app, station_weather_stream
from app.services.weather_service import WeatherServiceError


client = TestClient(app)


def test_station_stream_uses_weather_provider_reading(monkeypatch):
    def current_weather(latitude, longitude):
        assert (latitude, longitude) == (18.5, 73.8)
        return {"timestamp": "2026-10-20T14:00", "temperature": 31.26, "humidity": 60}

    monkeypatch.setattr("app.main.get_current_weather", current_weather)

    async def read_event():
        stream = station_weather_stream(SimpleNamespace(name="Pune", latitude=18.5, longitude=73.8))
        event = await stream.__anext__()
        await stream.aclose()
        return json.loads(event.split("data: ", 1)[1])

    payload = asyncio.run(read_event())
    assert payload["source"] == "Open-Meteo"
    assert payload["status"] == "available"
    assert payload["temperature"] == 31.3
    assert payload["timestamp"] == "2026-10-20T14:00"


def test_station_stream_does_not_invent_reading_when_weather_unavailable(monkeypatch):
    def unavailable_weather(latitude, longitude):
        raise WeatherServiceError("Unable to reach Open-Meteo.")

    monkeypatch.setattr("app.main.get_current_weather", unavailable_weather)

    async def read_event():
        stream = station_weather_stream(SimpleNamespace(name="Pune", latitude=18.5, longitude=73.8))
        event = await stream.__anext__()
        await stream.aclose()
        return json.loads(event.split("data: ", 1)[1])

    payload = asyncio.run(read_event())
    assert payload["status"] == "unavailable"
    assert "temperature" not in payload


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
