"""Tests for the /api/heatwave/* screening endpoints, daily Tmax batching, and persistence."""
from __future__ import annotations

import json
from urllib.error import URLError

from fastapi.testclient import TestClient

from app.api import heatwave as heatwave_api
from app.main import app
from app.services import weather_service
from app.services.heatwave import BaselineRecord, load_baseline_csv, validate_baseline_records
from scripts.generate_heatwave_baseline import build_district_baseline_records


class _FakeResponse:
    def __init__(self, payload) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _reset_daily_cache() -> None:
    weather_service._DAILY_TMAX_CACHE["timestamp"] = 0
    weather_service._DAILY_TMAX_CACHE["data"] = None


def test_build_district_baseline_records_handles_leap_year():
    daily = [
        {"date": "1992-02-29", "temperature_max": 34.0},
        {"date": "1996-02-29", "temperature_max": 36.0},
        {"date": "2000-03-01", "temperature_max": 35.5},
    ]
    records = build_district_baseline_records("Pune", daily)
    by_day = {(r.month, r.day): r for r in records}
    assert by_day[(2, 29)].normal_tmax_c == 35.0
    assert by_day[(2, 29)].years_covered == 2
    assert by_day[(2, 29)].baseline_source == "open_meteo_archive_provisional"
    assert by_day[(2, 29)].is_provisional is True


def test_load_baseline_csv_round_trip(tmp_path):
    csv_path = tmp_path / "baseline.csv"
    csv_path.write_text(
        "district,month,day,normal_tmax_c,baseline_source,years_covered,is_provisional\n"
        "Nagpur,5,15,42.30,open_meteo_archive_provisional,30,true\n"
        "Mumbai,5,15,33.10,open_meteo_archive_provisional,30,true\n",
        encoding="utf-8",
    )
    loaded = load_baseline_csv(csv_path)
    assert loaded[("nagpur", 5, 15)].normal_tmax_c == 42.3
    assert loaded[("mumbai", 5, 15)].is_provisional is True


def test_daily_tmax_batch_fetch_cache_and_ist_params(monkeypatch):
    _reset_daily_cache()
    captured = {"urls": []}

    def fake_urlopen(url, timeout=10):
        captured["urls"].append(url)
        return _FakeResponse(
            [
                {
                    "daily": {
                        "time": ["2026-12-22", "2026-12-23", "2026-12-24"],
                        "temperature_2m_max": [39.5, 41.2, 42.0],
                    }
                }
                for _ in weather_service.MAHARASHTRA_DISTRICTS
            ]
        )

    monkeypatch.setattr(weather_service, "urlopen", fake_urlopen)
    first = weather_service.get_maharashtra_district_daily_tmax()
    second = weather_service.get_maharashtra_district_daily_tmax()

    assert len(captured["urls"]) == 1  # Second call served from 5-min TTL cache
    assert "daily=temperature_2m_max" in captured["urls"][0]
    assert "past_days=2" in captured["urls"][0]
    assert "forecast_days=1" in captured["urls"][0]
    assert "timezone=Asia%2FKolkata" in captured["urls"][0]
    assert first["source"] == "open_meteo_forecast_daily"
    assert first["is_fallback"] is False
    assert len(first["districts"]) == len(weather_service.MAHARASHTRA_DISTRICTS)
    assert first["districts"][0]["daily"][-1] == {"date": "2026-12-24", "tmax_c": 42.0}
    assert second is first
    _reset_daily_cache()


def test_daily_tmax_batch_fallback_on_error(monkeypatch):
    _reset_daily_cache()
    monkeypatch.setattr(weather_service, "urlopen", lambda url, timeout=10: (_ for _ in ()).throw(URLError("down")))
    res = weather_service.get_maharashtra_district_daily_tmax()
    assert res["source"] == "synthetic_fallback"
    assert res["is_fallback"] is True
    assert res["has_fallback"] is True
    assert all(d["is_fallback"] is True and d["daily"][0]["tmax_c"] is None for d in res["districts"])
    _reset_daily_cache()


def test_heatwave_api_multiday_persistence_gap_reset_and_fallback(monkeypatch):
    fake_baseline = validate_baseline_records(
        [
            BaselineRecord(district="Nagpur", month=12, day=22, normal_tmax_c=29.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
            BaselineRecord(district="Nagpur", month=12, day=23, normal_tmax_c=29.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
            BaselineRecord(district="Nagpur", month=12, day=24, normal_tmax_c=29.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
            BaselineRecord(district="Pune", month=12, day=22, normal_tmax_c=29.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
            BaselineRecord(district="Pune", month=12, day=24, normal_tmax_c=29.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
            BaselineRecord(district="Mumbai", month=12, day=24, normal_tmax_c=31.0, baseline_source="open_meteo_archive_provisional", years_covered=30, is_provisional=True),
        ]
    )
    monkeypatch.setattr(heatwave_api, "get_baseline_index", lambda: fake_baseline)
    monkeypatch.setattr(
        heatwave_api,
        "get_maharashtra_district_daily_tmax",
        lambda: {
            "source": "open_meteo_forecast_daily",
            "is_fallback": False,
            "has_fallback": True,
            "districts": [
                # Nagpur: 2 consecutive days >= 40 C and +4.5..+6.4 C -> Heatwave Screening (Day 2)
                {
                    "district": "Nagpur",
                    "latitude": 21.15,
                    "longitude": 79.09,
                    "daily": [
                        {"date": "2026-12-22", "tmax_c": 30.0},
                        {"date": "2026-12-23", "tmax_c": 40.5},
                        {"date": "2026-12-24", "tmax_c": 35.0},  # Wait: 35 < 40 -> let's test consecutive 23 & 24 >= 40!
                    ],
                    "source": "open_meteo_forecast_daily",
                    "is_fallback": False,
                },
                # Pune: missing Dec 23 resets streak -> Dec 24 is Day 1 Watch only
                {
                    "district": "Pune",
                    "latitude": 18.52,
                    "longitude": 73.86,
                    "daily": [
                        {"date": "2026-12-22", "tmax_c": 41.0},
                        {"date": "2026-12-24", "tmax_c": 41.0},
                    ],
                    "source": "open_meteo_forecast_daily",
                    "is_fallback": False,
                },
                # Mumbai: synthetic fallback -> Excluded
                {
                    "district": "Mumbai",
                    "latitude": 18.99,
                    "longitude": 72.83,
                    "daily": [{"date": "2026-12-24", "tmax_c": 46.0}],
                    "source": "synthetic_fallback",
                    "is_fallback": True,
                },
            ],
        },
    )
    # Fix Nagpur Dec 24 tmax_c to 40.8 so it's Day 2 Heatwave Screening
    monkeypatch.setattr(
        heatwave_api,
        "get_maharashtra_district_daily_tmax",
        lambda: {
            "source": "open_meteo_forecast_daily",
            "is_fallback": False,
            "has_fallback": True,
            "districts": [
                {
                    "district": "Nagpur",
                    "latitude": 21.15,
                    "longitude": 79.09,
                    "daily": [
                        {"date": "2026-12-22", "tmax_c": 30.0},
                        {"date": "2026-12-23", "tmax_c": 40.5},
                        {"date": "2026-12-24", "tmax_c": 40.8},
                    ],
                    "source": "open_meteo_forecast_daily",
                    "is_fallback": False,
                },
                {
                    "district": "Pune",
                    "latitude": 18.52,
                    "longitude": 73.86,
                    "daily": [
                        {"date": "2026-12-22", "tmax_c": 41.0},
                        {"date": "2026-12-24", "tmax_c": 41.0},
                    ],
                    "source": "open_meteo_forecast_daily",
                    "is_fallback": False,
                },
                {
                    "district": "Mumbai",
                    "latitude": 18.99,
                    "longitude": 72.83,
                    "daily": [{"date": "2026-12-24", "tmax_c": 46.0}],
                    "source": "synthetic_fallback",
                    "is_fallback": True,
                },
            ],
        },
    )
    monkeypatch.setattr(
        heatwave_api,
        "get_maharashtra_district_weather",
        lambda: {
            "districts": [
                {"district": "Nagpur", "temperature": 28.0, "apparent_temperature": 29.0, "humidity": 30, "wind_speed": 8.0, "is_fallback": False},
                {"district": "Pune", "temperature": 27.0, "apparent_temperature": 28.0, "humidity": 35, "wind_speed": 7.0, "is_fallback": False},
                {"district": "Mumbai", "temperature": 31.0, "apparent_temperature": 34.0, "humidity": 65, "wind_speed": 10.0, "is_fallback": True},
            ]
        },
    )

    client = TestClient(app)
    res = client.get("/api/heatwave/districts")
    assert res.status_code == 200
    payload = res.json()

    assert payload["observation_basis"] == "daily_temperature_2m_max_representative_coordinate"
    assert payload["indicator_name"] == "District Heatwave Screening Indicator (IMD-criteria-based)"
    assert payload["is_provisional"] is True
    assert payload["official_imd_normal"] is False

    by_district = {item["district"]: item for item in payload["districts"]}
    assert by_district["Nagpur"]["classification"] == "Severe Heatwave Screening"
    assert by_district["Nagpur"]["consecutive_days"] == 2
    assert by_district["Nagpur"]["tmax_c"] == 40.8
    assert by_district["Nagpur"]["current_temperature_c"] == 28.0
    assert by_district["Pune"]["classification"] == "Screening Watch (Day 1)"
    assert by_district["Pune"]["consecutive_days"] == 1
    assert by_district["Mumbai"]["classification"] == "Excluded (Fallback Data)"
    assert by_district["Mumbai"]["is_fallback"] is True


def test_heatwave_health_and_baseline_endpoints(monkeypatch):
    fake_baseline = validate_baseline_records(
        [
            BaselineRecord(
                district="Pune",
                month=5,
                day=1,
                normal_tmax_c=38.5,
                baseline_source="open_meteo_archive_provisional",
                years_covered=30,
                is_provisional=True,
            )
        ]
    )
    monkeypatch.setattr(heatwave_api, "get_baseline_index", lambda: fake_baseline)
    client = TestClient(app)

    health = client.get("/api/heatwave/health")
    assert health.status_code == 200
    assert health.json()["baseline_loaded"] is True
    assert health.json()["is_provisional"] is True
    assert health.json()["official_imd_normal"] is False

    pune = client.get("/api/heatwave/baseline/Pune")
    assert pune.status_code == 200
    assert pune.json()["days"][0]["normal_tmax_c"] == 38.5

    missing = client.get("/api/heatwave/baseline/UnknownDistrict")
    assert missing.status_code == 404
