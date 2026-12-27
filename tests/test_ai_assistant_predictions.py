"""Tests for the Unified AI Assistant, backend-only Groq config, and ML Prediction endpoints."""
from __future__ import annotations

from pathlib import Path
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.services.rag import assistant

client = TestClient(app)


def _reset_validation_state() -> None:
    assistant._VALIDATION_STATE.update(
        {
            "tested": False,
            "connected": False,
            "last_error_type": None,
            "last_error_message": None,
            "last_checked_at": None,
        }
    )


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
    assert "rainfall_forecast" in data
    assert "anomaly_diagnostics" in data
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
    assert data["simulation_parameters"]["dry_days_delta"] == 14


def test_assistant_chat_query_and_missing_key_fallback(monkeypatch):
    _reset_validation_state()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    response = client.post(
        "/api/drought/assistant/chat",
        json={"question": "What is the rainfall pattern for Pune?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "fallback"
    assert data["generator"] == "deterministic-ml-fallback"
    assert "sources" in data
    assert "predictions" in data

    query_res = client.post(
        "/api/drought/assistant/query",
        json={"question": "Explain the Isolation Forest anomaly score for Solapur"},
    )
    assert query_res.status_code == 200
    assert "text" in query_res.json()


def test_assistant_status_and_config_lockdown(monkeypatch):
    _reset_validation_state()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")
    monkeypatch.setattr(assistant.settings, "groq_model", "openai/gpt-oss-120b")

    status_res = client.get("/api/drought/assistant/status")
    assert status_res.status_code == 200
    data = status_res.json()
    assert data["groq_configured"] is False
    assert data["fallback_active"] is True
    assert data["status_label"] == "Local Fallback Active"
    assert data["active_model"] == "openai/gpt-oss-120b"

    # Client-side config mutation is rejected
    config_res = client.post("/api/drought/assistant/config", json={"model": "llama-3.1-8b-instant"})
    assert config_res.status_code == 403


def test_assistant_test_connection_without_key(monkeypatch):
    _reset_validation_state()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(assistant.settings, "groq_api_key", "")

    res = client.post("/api/drought/assistant/test-connection")
    assert res.status_code == 200
    assert res.json()["status"] == "unconfigured"
    assert res.json()["error_type"] == "missing_key"


def test_groq_valid_env_invalid_key_unsupported_model_rate_limit_network_and_no_secret_leak(monkeypatch):
    secret = "gsk_super_secret_test_value_12345"
    monkeypatch.setenv("GROQ_API_KEY", secret)
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeClient:
        is_closed = False

        def __init__(self, get_resp, post_resp=None, raise_net=False):
            self._get = get_resp
            self._post = post_resp
            self._raise = raise_net

        def get(self, *args, **kwargs):
            if self._raise:
                raise httpx.ConnectError("network down")
            return self._get

        def post(self, *args, **kwargs):
            if self._raise:
                raise httpx.ConnectError("network down")
            return self._post

    # 1. Valid backend env configuration
    _reset_validation_state()
    monkeypatch.setattr(
        assistant,
        "_get_http_client",
        lambda: _FakeClient(
            _FakeResp(200, {"data": [{"id": "openai/gpt-oss-120b"}]}),
            _FakeResp(200, {"choices": [{"message": {"content": "Analytical summary"}}]}),
        ),
    )
    ok = client.post("/api/drought/assistant/test-connection").json()
    assert ok["status"] == "connected"
    assert secret not in str(ok)
    st_ok = client.get("/api/drought/assistant/status").json()
    assert st_ok["status_label"] == "AI Connected"
    assert st_ok["fallback_active"] is False
    assert secret not in str(st_ok)

    # 2. Invalid API key (401)
    _reset_validation_state()
    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient(_FakeResp(401, {})))
    bad_key = client.post("/api/drought/assistant/test-connection").json()
    assert bad_key["error_type"] == "authentication"
    assert secret not in str(bad_key)
    assert client.get("/api/drought/assistant/status").json()["status_label"] == "AI Service Unavailable"

    # 3. Unsupported model
    _reset_validation_state()
    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient(_FakeResp(200, {"data": [{"id": "other-model"}]})))
    bad_model = client.post("/api/drought/assistant/test-connection").json()
    assert bad_model["error_type"] == "model_unavailable"

    # 4. Rate limit (429) during chat -> deterministic fallback
    _reset_validation_state()
    monkeypatch.setattr(
        assistant,
        "_get_http_client",
        lambda: _FakeClient(
            _FakeResp(200, {"data": [{"id": "openai/gpt-oss-120b"}]}),
            _FakeResp(429, {"error": {"message": "rate limit"}}),
        ),
    )
    rl_chat = client.post("/api/drought/assistant/chat", json={"question": "Explain Pune anomaly"}).json()
    assert rl_chat["status"] == "fallback"
    assert rl_chat["error_type"] == "rate_limit"
    assert secret not in str(rl_chat)

    # 5. Network failure during chat -> deterministic fallback
    _reset_validation_state()
    monkeypatch.setattr(assistant, "_get_http_client", lambda: _FakeClient(None, raise_net=True))
    net_chat = client.post("/api/drought/assistant/chat", json={"question": "Explain Pune anomaly"}).json()
    assert net_chat["status"] == "fallback"
    assert net_chat["error_type"] == "network"
    assert secret not in str(net_chat)


def test_frontend_has_no_groq_key_configuration_or_localstorage():
    studio_src = Path("frontend/components/AIPredictionStudio.tsx").read_text(encoding="utf-8")
    page_src = Path("frontend/app/page.tsx").read_text(encoding="utf-8")
    for forbidden in ("heatwatch_groq_key", "groq_api_key", "Setup Groq API Key", "Save Configuration", "Key Settings"):
        assert forbidden not in studio_src
        assert forbidden not in page_src
