"""S7 — autentikasi antar-service: middleware X-Internal-Token.

File ini identik di api-python & report-api (zakat + wakaf)."""

from __future__ import annotations

import logging

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app.shared.internal_auth import (
    INTERNAL_TOKEN_HEADER,
    InternalTokenMiddleware,
    install_internal_auth,
    validate_internal_token,
)

TOKEN = "unit-test-internal-token-0123456789"


def _app(token: str | None = TOKEN, app_env: str = "development") -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/ready")
    def ready() -> dict:
        return {"ok": True}

    @app.get("/api/thing")
    def thing() -> dict:
        return {"data": "secret"}

    @app.post("/api/thing")
    def create_thing() -> dict:
        return {"data": "created"}

    @app.get("/api/stream")
    def stream() -> StreamingResponse:
        return StreamingResponse(iter([b"a", b"b"]), media_type="text/plain")

    install_internal_auth(app, app_env, token)
    return app


def test_request_without_token_is_401():
    r = TestClient(_app()).get("/api/thing")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"
    assert "secret" not in r.text


def test_request_with_wrong_token_is_401():
    c = TestClient(_app())
    assert c.get("/api/thing", headers={INTERNAL_TOKEN_HEADER: "wrong"}).status_code == 401
    assert c.post("/api/thing", headers={INTERNAL_TOKEN_HEADER: TOKEN + "x"}).status_code == 401
    assert c.get("/api/thing", headers={INTERNAL_TOKEN_HEADER: ""}).status_code == 401


def test_request_with_token_passes():
    c = TestClient(_app())
    h = {INTERNAL_TOKEN_HEADER: TOKEN}
    assert c.get("/api/thing", headers=h).json() == {"data": "secret"}
    assert c.post("/api/thing", headers=h).json() == {"data": "created"}
    r = c.get("/api/stream", headers=h)
    assert r.status_code == 200 and r.text == "ab"


def test_health_and_ready_without_token_are_200():
    c = TestClient(_app())
    assert c.get("/health").status_code == 200
    assert c.get("/ready").status_code == 200


def test_health_prefix_is_not_public():
    """Hanya path persis /health & /ready yang bebas token."""
    c = TestClient(_app())
    assert c.get("/health/../api/thing").status_code in (401, 404)
    assert c.get("/healthz").status_code == 401


def test_dev_without_token_disables_middleware_with_warning(caplog):
    with caplog.at_level(logging.WARNING):
        c = TestClient(_app(token=""))
    assert c.get("/api/thing").status_code == 200
    assert any("INTERNAL_API_TOKEN" in rec.getMessage() for rec in caplog.records)


@pytest.mark.parametrize("token", [None, "", "   ", "short-token"])
def test_production_without_strong_token_fails_startup(token):
    with pytest.raises(RuntimeError, match="INTERNAL_API_TOKEN"):
        validate_internal_token("production", token)
    with pytest.raises(RuntimeError):
        _app(token=token, app_env="production")


def test_production_with_token_enforces():
    c = TestClient(_app(app_env="production"))
    assert c.get("/api/thing").status_code == 401
    assert c.get("/api/thing", headers={INTERNAL_TOKEN_HEADER: TOKEN}).status_code == 200


def test_real_app_is_guarded():
    """Middleware di depan app service sebenarnya: /health bebas, /api/* butuh token."""
    from app.main import app as real_app

    c = TestClient(InternalTokenMiddleware(real_app, token=TOKEN), raise_server_exceptions=False)
    assert c.get("/health").status_code == 200
    assert c.get("/api/__nope__").status_code == 401
    assert c.get("/api/__nope__", headers={INTERNAL_TOKEN_HEADER: TOKEN}).status_code == 404
