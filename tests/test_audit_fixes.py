"""Regression tests for the HeatWatch dashboard consistency & provenance audit fixes."""
from __future__ import annotations

import json
from datetime import datetime
from urllib.error import URLError

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.base import Base
from app.db import get_db
from app.main import app
from app.models import SocialPost
from app.services import weather_service
from app.services.rag import assistant


class _FakeResponse:
    def __init__(self, payload) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_maharashtra_district_weather_uses_single_batch_request_and_maps_coordinates(monkeypatch):
    weather_service._DISTRICTS_CACHE["timestamp"] = 0
    weather_service._DISTRICTS_CACHE["data"] = None
    calls = {"urls": []}

    def fake_urlopen(url, timeout=10):
        calls["urls"].append(url)
        return _FakeResponse(
            [
                {
                    "current": {
                        "time": "2026-12-24T21:00",
                        "temperature_2m": 25.0 + idx * 0.2,
                        "apparent_temperature": 26.0 + idx * 0.2,
                        "relative_humidity_2m": 50,
                        "wind_speed_10m": 8.0,
                        "surface_pressure": 1012.0,
                    }
                }
                for idx in range(len(weather_service.MAHARASHTRA_DISTRICTS))
            ]
        )

    monkeypatch.setattr(weather_service, "urlopen", fake_urlopen)
    first = weather_service.get_maharashtra_district_weather()
    second = weather_service.get_maharashtra_district_weather()

    assert len(calls["urls"]) == 1
    assert first["source"] == "open_meteo_live"
    assert first["is_fallback"] is False
    assert first["has_fallback"] is False
    assert len(first["districts"]) == len(weather_service.MAHARASHTRA_DISTRICTS)
    for idx, district_meta in enumerate(weather_service.MAHARASHTRA_DISTRICTS):
        assert first["districts"][idx]["district"] == district_meta["district"]
        assert first["districts"][idx]["temperature"] == round(25.0 + idx * 0.2, 1)
    assert second is first
    weather_service._DISTRICTS_CACHE["timestamp"] = 0
    weather_service._DISTRICTS_CACHE["data"] = None


def test_groq_401_uses_env_key_and_reports_auth_error(monkeypatch):
    assistant._VALIDATION_STATE.update({"tested": False, "connected": False, "last_error_type": None, "last_error_message": None})
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env_key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeClient:
        is_closed = False

        def __init__(self, status_code: int):
            self._status = status_code

        def get(self, *args, **kwargs):
            return _FakeResp(self._status, {"data": [{"id": "openai/gpt-oss-120b"}]} if self._status == 200 else {})

        def post(self, *args, **kwargs):
            return _FakeResp(200, {"choices": [{"message": {"content": "Online"}}]})

    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient(401))
    res = assistant.test_groq_connection()
    assert res["status"] == "error"
    assert res["error_type"] == "authentication"
    assert "gsk_env_key" not in res["message"]

    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient(200))
    ok = assistant.test_groq_connection()
    assert ok["status"] == "connected"
    assert ok["model"] == "openai/gpt-oss-120b"


def test_social_overview_distinguishes_synthetic_demo_from_archive(tmp_path):
    db_path = tmp_path / "social_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSession()
    session.add(
        SocialPost(
            timestamp=datetime(2026, 5, 12, 14, 30),
            platform="Twitter",
            account_handle="@demo",
            text="Demo heatwave post in Maharashtra",
            region="Nagpur",
            language="en",
            sentiment="negative",
            source_id="seed-001",
            source_dataset="synthetic-social-demo",
            source_version="local-seed",
            sentiment_score=-0.5,
        )
    )
    session.commit()
    session.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        res = client.get("/social/overview")
        assert res.status_code == 200
        payload = res.json()
        assert payload["dataset"]["id"] == "synthetic-social-demo"
        assert "Synthetic demonstration social posts" in payload["dataset"]["name"]
        assert payload["total"] == 1
    finally:
        app.dependency_overrides.clear()

