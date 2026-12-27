"""Tests for weather_service reliability, fallback metadata, and risk isolation."""
from __future__ import annotations

import json
from urllib.error import URLError

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import weather_service
from app.services.prediction_service import prediction_service


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _reset_caches() -> None:
    weather_service._LOCATIONS_CACHE["timestamp"] = 0
    weather_service._LOCATIONS_CACHE["data"] = None
    weather_service._DISTRICTS_CACHE["timestamp"] = 0
    weather_service._DISTRICTS_CACHE["data"] = None


def test_get_current_weather_marks_open_meteo_live(monkeypatch):
    def fake_urlopen(url, timeout=10):
        return _FakeResponse(
            {
                "current": {
                    "time": "2026-12-24T19:00",
                    "temperature_2m": 31.4,
                    "apparent_temperature": 33.1,
                    "relative_humidity_2m": 48,
                    "wind_speed_10m": 9.2,
                    "surface_pressure": 1011.5,
                }
            }
        )

    monkeypatch.setattr(weather_service, "urlopen", fake_urlopen)
    result = weather_service.get_current_weather(19.076, 72.8777)

    assert result["source"] == "open_meteo_live"
    assert result["is_fallback"] is False
    assert result["success"] is True
    assert result["temperature"] == 31.4


def test_get_historical_weather_marks_open_meteo_archive(monkeypatch):
    def fake_urlopen(url, timeout=10):
        return _FakeResponse(
            {
                "daily": {
                    "time": ["2026-12-20", "2026-12-21"],
                    "temperature_2m_max": [33.0, 34.2],
                    "temperature_2m_min": [21.0, 22.1],
                    "temperature_2m_mean": [27.0, 28.1],
                }
            }
        )

    monkeypatch.setattr(weather_service, "urlopen", fake_urlopen)
    result = weather_service.get_historical_weather(19.076, 72.8777, "2026-12-20", "2026-12-21")

    assert result["source"] == "open_meteo_archive"
    assert result["is_fallback"] is False
    assert len(result["daily"]) == 2


def test_weather_endpoints_return_502_on_timeout_or_network_error(monkeypatch):
    def failing_urlopen(url, timeout=10):
        raise TimeoutError("timed out")

    monkeypatch.setattr(weather_service, "urlopen", failing_urlopen)
    client = TestClient(app)

    current_res = client.get("/weather/current?latitude=19.076&longitude=72.8777")
    hist_res = client.get(
        "/weather/historical?latitude=19.076&longitude=72.8777&start_date=2026-12-20&end_date=2026-12-21"
    )
    assert current_res.status_code == 502
    assert hist_res.status_code == 502


def test_maharashtra_districts_fallback_metadata_and_ttl_cache(monkeypatch):
    _reset_caches()
    calls = {"count": 0}

    def failing_urlopen(url, timeout=10):
        calls["count"] += 1
        raise URLError("network unreachable")

    monkeypatch.setattr(weather_service, "urlopen", failing_urlopen)
    first = weather_service.get_maharashtra_district_weather()
    first_call_count = calls["count"]

    assert first["source"] == "synthetic_fallback"
    assert first["is_fallback"] is True
    assert first["has_fallback"] is True
    assert len(first["districts"]) == len(weather_service.MAHARASHTRA_DISTRICTS)
    assert len(first["failed_districts"]) == len(weather_service.MAHARASHTRA_DISTRICTS)
    assert all(item["source"] == "synthetic_fallback" for item in first["districts"])
    assert all(item["is_fallback"] is True for item in first["districts"])
    assert all(item["success"] is False for item in first["districts"])

    # Second call within 5-minute TTL must hit cache without calling urlopen again
    second = weather_service.get_maharashtra_district_weather()
    assert calls["count"] == first_call_count
    assert second is first
    _reset_caches()


def test_maharashtra_locations_partial_fallback_marks_mixed(monkeypatch):
    _reset_caches()

    def selective_urlopen(url, timeout=10):
        if "latitude=19.076" in url:
            return _FakeResponse(
                {
                    "current": {
                        "time": "2026-12-24T19:00",
                        "temperature_2m": 30.0,
                        "apparent_temperature": 31.5,
                        "relative_humidity_2m": 50,
                        "wind_speed_10m": 10.0,
                        "surface_pressure": 1012.0,
                    }
                }
            )
        raise URLError("partial outage")

    monkeypatch.setattr(weather_service, "urlopen", selective_urlopen)
    result = weather_service.get_maharashtra_weather()

    assert result["source"] == "mixed_with_fallback"
    assert result["is_fallback"] is False
    assert result["has_fallback"] is True
    assert len(result["locations"]) == 1
    assert result["locations"][0]["source"] == "open_meteo_live"
    assert result["locations"][0]["is_fallback"] is False
    assert len(result["failed_locations"]) == len(weather_service.MAHARASHTRA_LOCATIONS) - 1
    _reset_caches()


def test_fallback_weather_cannot_escalate_temperature_risk(monkeypatch):
    monkeypatch.setattr(
        prediction_service,
        "get_live_weather",
        lambda district: {
            "district": district,
            "temperature": 45.0,
            "apparent_temperature": 48.0,
            "humidity": 30,
            "wind_speed": 10.0,
            "pressure": 1008.0,
            "category": "Very Hot",
            "source": "synthetic_fallback",
            "is_fallback": True,
            "success": False,
        },
    )
    fallback_result = prediction_service.comprehensive_district_intelligence("Pune")

    monkeypatch.setattr(
        prediction_service,
        "get_live_weather",
        lambda district: {
            "district": district,
            "temperature": 45.0,
            "apparent_temperature": 48.0,
            "humidity": 30,
            "wind_speed": 10.0,
            "pressure": 1008.0,
            "category": "Very Hot",
            "source": "open_meteo_live",
            "is_fallback": False,
            "success": True,
        },
    )
    live_result = prediction_service.comprehensive_district_intelligence("Pune")

    assert fallback_result["live_weather"]["is_fallback"] is True
    assert live_result["composite_risk_score"] > fallback_result["composite_risk_score"]

