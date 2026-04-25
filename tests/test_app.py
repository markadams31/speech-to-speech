import pytest
from fastapi.testclient import TestClient

from api.config import Settings, get_settings
from api.main import app
from api.voice_live_relay import build_voice_live_http_url, build_voice_live_session_update


def test_health() -> None:
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_not_configured() -> None:
    def _settings() -> Settings:
        return Settings.model_construct(
            voice_live_ws_endpoint=None,
            foundry_api_key=None,
        )

    app.dependency_overrides[get_settings] = _settings
    try:
        client = TestClient(app)
        r = client.get("/health/ready")
        assert r.status_code == 503
        assert r.json() == {
            "status": "not_ready",
            "missing": ["VOICE_LIVE_WS_ENDPOINT", "FOUNDRY_API_KEY"],
        }
    finally:
        app.dependency_overrides.clear()


def test_ready_configured() -> None:
    def _settings() -> Settings:
        return Settings.model_construct(
            voice_live_ws_endpoint="wss://example.invalid/voice-live/realtime?api-version=2025-10-01",
            foundry_api_key="test-key",
        )

    app.dependency_overrides[get_settings] = _settings
    try:
        client = TestClient(app)
        r = client.get("/health/ready")
        assert r.status_code == 200
        assert r.json() == {"status": "ready"}
    finally:
        app.dependency_overrides.clear()


def test_favicon_is_not_404() -> None:
    client = TestClient(app)
    r = client.get("/favicon.ico")
    assert r.status_code == 204


def test_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_RATE_LIMIT", "1/minute")

    client = TestClient(app)
    assert client.get("/config").status_code == 200
    assert client.get("/config").status_code == 429


def test_index_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_RATE_LIMIT", "1/minute")

    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/").status_code == 429


def test_allowed_websocket_origins_env_is_plain_url_not_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """App Service / Terraform set a single Origin URL; pydantic-settings must not json.loads it."""
    monkeypatch.setenv("ALLOWED_WEBSOCKET_ORIGINS", "https://app-example.azurewebsites.net")
    s = Settings()
    assert s.allowed_websocket_origins == ["https://app-example.azurewebsites.net"]
    s2 = Settings.model_construct(allowed_websocket_origins_csv="https://a.com, https://b.com ")
    assert s2.allowed_websocket_origins == ["https://a.com", "https://b.com"]


def test_voice_live_session_update_uses_custom_instructions() -> None:
    s = Settings.model_construct(voice_live_instructions="Talk like a pirate.")
    body = build_voice_live_session_update(s)
    assert body["type"] == "session.update"
    assert body["session"]["instructions"] == "Talk like a pirate."


def test_voice_live_url_strips_query_api_key() -> None:
    settings = Settings(
        voice_live_ws_endpoint=(
            "wss://example.invalid/voice-live/realtime?api-version=2025-10-01&api-key=SECRET"
        ),
        voice_live_model="gpt-realtime",
        foundry_api_key="LOCALKEY",
    )

    url = build_voice_live_http_url(settings)
    assert "api-key" not in url
    assert "SECRET" not in url
    assert "model=gpt-realtime" in url
