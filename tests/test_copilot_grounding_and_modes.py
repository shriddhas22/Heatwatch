"""Tests for Quick/Detailed response modes and strict scientific grounding."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.rag import assistant

client = TestClient(app)


def test_default_and_explicit_quick_vs_detailed_modes(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    default_res = client.post(
        "/api/drought/assistant/chat",
        json={"question": "Summarize Pune rainfall patterns", "district": "Pune"},
    )
    assert default_res.status_code == 200
    default_data = default_res.json()
    assert default_data["response_mode"] == "quick"
    assert default_data["status"] == "fallback"
    assert "Key observations:" in default_data["text"]
    assert len(default_data["text"].split()) <= 180

    detailed_res = client.post(
        "/api/drought/assistant/chat",
        json={"question": "Summarize Pune rainfall patterns", "district": "Pune", "response_mode": "detailed"},
    )
    assert detailed_res.status_code == 200
    detailed_data = detailed_res.json()
    assert detailed_data["response_mode"] == "detailed"
    assert "### Detailed Rainfall & Anomaly Analysis — Pune" in detailed_data["text"]
    assert "Rule-based drought assessment:" in detailed_data["text"]


def test_concise_answer_for_single_model_question(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    res = assistant.ask_assistant("What is the Isolation Forest anomaly score for Solapur?", response_mode="quick")
    assert res["response_mode"] == "quick"
    assert "Solapur Anomaly Score" in res["text"]
    assert "### Detailed Rainfall" not in res["text"]
    assert len(res["text"].split()) < 100


def test_missing_district_and_multidistrict_incomplete_comparison(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    missing_res = assistant.ask_assistant("Analyze rainfall in AtlantisDistrict", district="AtlantisDistrict")
    assert "unavailable" in missing_res["text"].lower()

    monkeypatch.setattr(
        assistant.prediction_service,
        "get_latest_observation",
        lambda d: None if d == "Nagpur" else {"observation_date": "2026-10-13", "rainfall_mm": 0.0, "rainfall_7d_mm": 0.0, "rainfall_30d_mm": 12.0, "consecutive_dry_days": 5, "annual_rainfall_anomaly_mm": -1.2},
    )
    multi = assistant.ask_assistant("Compare Pune and Nagpur rainfall records")
    assert "Pune" in multi["text"]
    assert "Nagpur" in multi["text"]
    assert "unavailable" in multi["text"].lower()


def test_structured_context_and_grounding_rules_sent_to_groq(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    captured: dict = {}

    class _FakeResp:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "Grounded concise reply."}}]}

    class _FakeClient:
        is_closed = False

        def post(self, url, headers=None, json=None, timeout=35.0):
            captured["payload"] = json
            return _FakeResp()

    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient())

    res = assistant.ask_assistant(
        "Compare Mumbai and Nagpur rainfall and estimate SPI and Watch category",
        response_mode="quick",
    )
    assert res["status"] == "success"
    assert res["response_mode"] == "quick"
    assert captured["payload"]["max_tokens"] == 320

    sys_msg = captured["payload"]["messages"][0]["content"]
    usr_msg = captured["payload"]["messages"][1]["content"]

    # Verify strict scientific grounding rules & separated context blocks
    assert "Never estimate or state SPI" in sys_msg
    assert "Never substitute general climate knowledge" in sys_msg
    assert "distinct" in sys_msg or "distinguish internal rule-based categories" in sys_msg
    assert "1. OBSERVED RAINFALL:" in usr_msg
    assert "2. RAINFALL-DERIVED FEATURES:" in usr_msg
    assert "3. ISOLATION FOREST DIAGNOSTICS:" in usr_msg
    assert "4. AUTOENCODER DIAGNOSTICS:" in usr_msg
    assert "5. RULE-BASED DROUGHT ASSESSMENT:" in usr_msg
    assert "6. WEATHER TELEMETRY:" in usr_msg
    assert "7. DATA PROVENANCE:" in usr_msg
    assert "SPI is NOT computed" in usr_msg
    assert "DISTRICT: Mumbai City" in usr_msg or "DISTRICT: Mumbai" in usr_msg
    assert "DISTRICT: Nagpur" in usr_msg
