"""S8/S9 BFF — handler global (422/500), request_id diteruskan ke downstream, sslmode DSN.

Tanpa DB: memakai app FastAPI kecil dengan wiring yang sama dengan `create_app()`.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.services import proxy
from app.shared import db as shared_db
from app.shared.errors import (
    GENERIC_ERROR_MESSAGE,
    install_error_handling,
    unhandled_error_handler,
    validation_error_handler,
)
from app.shared.request_id import RequestIDMiddleware, forward_headers

SECRET = "postgresql://user:hunter2@db/isf_auth"


class Body(BaseModel):
    username: str
    age: int


def _app(seen: dict) -> FastAPI:
    app = FastAPI()
    install_error_handling(app, request_id_middleware=False)
    app.add_middleware(RequestIDMiddleware)

    @app.post("/login")
    async def login(body: Body):
        return {"ok": True}

    @app.get("/boom")
    async def boom():
        raise RuntimeError(SECRET)

    @app.get("/proxy")
    async def via_proxy():
        seen["forward"] = forward_headers()
        resp = await proxy.get_api_python("/api/x")
        return resp.json()

    return app


@pytest.fixture
def seen() -> dict:
    return {}


@pytest.fixture
def client(seen) -> TestClient:
    return TestClient(_app(seen), raise_server_exceptions=False)


def test_validation_error_envelope(client):
    r = client.post("/login", json={"username": "x", "age": "hunter2"}, headers={"X-Request-ID": "req_v1"})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["meta"]["request_id"] == "req_v1"
    assert [d["field"] for d in body["error"]["details"]] == ["age"]
    assert "hunter2" not in r.text


def test_unhandled_exception_is_generic(client):
    r = client.get("/boom", headers={"X-Request-ID": "req_b1"})
    assert r.status_code == 500
    assert r.json()["error"] == {"code": "INTERNAL_ERROR", "message": GENERIC_ERROR_MESSAGE, "details": None}
    assert r.json()["meta"]["request_id"] == "req_b1"
    assert r.headers["X-Request-ID"] == "req_b1"
    assert "hunter2" not in r.text


def test_request_id_forwarded_to_downstream(client, seen, monkeypatch):
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"data": {}, "meta": {"request_id": request.headers.get("X-Request-ID")}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        proxy.httpx, "AsyncClient",
        lambda *a, **kw: real_client(*a, transport=httpx.MockTransport(handler), **kw),
    )
    r = client.get("/proxy", headers={"X-Request-ID": "req_fwd1"})
    assert r.status_code == 200
    assert seen["forward"] == {"X-Request-ID": "req_fwd1"}
    assert captured and captured[0].headers["X-Request-ID"] == "req_fwd1"
    assert r.json()["meta"]["request_id"] == "req_fwd1"


def test_forward_headers_empty_outside_request():
    assert forward_headers() == {}


def test_create_app_registers_global_handlers():
    from app.main import app

    assert app.exception_handlers[RequestValidationError] is validation_error_handler
    assert app.exception_handlers[Exception] is unhandled_error_handler


def test_sslmode_default_prefer_and_override(monkeypatch):
    monkeypatch.delenv("DB_SSLMODE", raising=False)
    assert shared_db.with_sslmode("postgresql://u@h/db").endswith("?sslmode=prefer")
    monkeypatch.setenv("DB_SSLMODE", "verify-full")
    assert shared_db.with_sslmode("postgresql://u@h/db?x=1").endswith("&sslmode=verify-full")
    assert shared_db.with_sslmode("postgresql://u@h/db?sslmode=disable").endswith("?sslmode=disable")
