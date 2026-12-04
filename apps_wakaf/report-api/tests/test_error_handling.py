"""S8/S9 — error handler global, safe_error, request_id, sslmode DSN."""

from __future__ import annotations

import logging

import asyncpg
import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.shared import db as shared_db
from app.shared.errors import (
    GENERIC_ERROR_MESSAGE,
    install_error_handling,
    safe_error,
    unhandled_error_handler,
    validation_error_handler,
)
from app.shared.response import ok

SECRET = "password=hunter2 host=10.0.0.5"


class Body(BaseModel):
    name: str = Field(min_length=3)
    amount: int


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handling(app)

    @app.post("/items")
    async def create(body: Body):
        return ok(body.model_dump())

    @app.get("/boom")
    async def boom():
        raise RuntimeError(f"connection failed: {SECRET}")

    @app.get("/db-boom")
    async def db_boom():
        raise asyncpg.exceptions.UndefinedTableError(f'relation "enterprise.secret" does not exist {SECRET}')

    @app.get("/ok")
    async def fine():
        return ok({"x": 1})

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_app(), raise_server_exceptions=False)


# ── safe_error ────────────────────────────────────────────────────────────────

def test_safe_error_passes_business_value_error():
    assert safe_error(ValueError("Nominal harus lebih dari 0")) == "Nominal harus lebih dari 0"


def test_safe_error_passes_lookup_and_plain_permission_error():
    assert safe_error(LookupError("Transaksi tidak ditemukan")) == "Transaksi tidak ditemukan"
    assert safe_error(PermissionError("Akses ditolak")) == "Akses ditolak"


def test_safe_error_hides_asyncpg_error(caplog):
    exc = asyncpg.exceptions.UniqueViolationError(f"duplicate key value violates unique constraint {SECRET}")
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        msg = safe_error(exc)
    assert msg == GENERIC_ERROR_MESSAGE
    assert SECRET not in msg
    assert "UniqueViolationError" in caplog.text


def test_safe_error_hides_asyncpg_data_error_even_though_it_is_value_error():
    exc = asyncpg.exceptions._base.DataError(f"invalid input for query argument $1: {SECRET!r}")
    assert isinstance(exc, ValueError)
    assert safe_error(exc) == GENERIC_ERROR_MESSAGE


def test_safe_error_hides_generic_key_os_and_pydantic_errors():
    assert safe_error(RuntimeError(SECRET)) == GENERIC_ERROR_MESSAGE
    assert safe_error(KeyError("internal_column")) == GENERIC_ERROR_MESSAGE
    assert safe_error(PermissionError(13, "Permission denied", "/etc/secret")) == GENERIC_ERROR_MESSAGE
    try:
        Body(name="x", amount="nope")
    except Exception as exc:  # pydantic ValidationError (subclass ValueError) berisi input mentah
        assert safe_error(exc) == GENERIC_ERROR_MESSAGE


def test_safe_error_empty_value_error_falls_back_to_generic():
    assert safe_error(ValueError()) == GENERIC_ERROR_MESSAGE


# ── handler global ────────────────────────────────────────────────────────────

def test_validation_error_envelope_without_raw_input(client):
    r = client.post("/items", json={"name": SECRET[:2], "amount": "abc"}, headers={"X-Request-ID": "req_abc"})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["meta"]["request_id"] == "req_abc"
    fields = {d["field"] for d in body["error"]["details"]}
    assert fields == {"name", "amount"}
    for d in body["error"]["details"]:
        assert set(d) == {"field", "location", "message", "type"}
    assert "hunter2" not in r.text and '"abc"' not in r.text


def test_unhandled_exception_generic_500(client, caplog):
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        r = client.get("/boom", headers={"X-Request-ID": "req_trace1"})
    assert r.status_code == 500
    body = r.json()
    assert body["error"] == {"code": "INTERNAL_ERROR", "message": GENERIC_ERROR_MESSAGE, "details": None}
    assert body["meta"]["request_id"] == "req_trace1"
    assert r.headers["X-Request-ID"] == "req_trace1"
    assert "hunter2" not in r.text
    # detail tetap ada di log server, lengkap dengan request_id
    assert "req_trace1" in caplog.text and "hunter2" in caplog.text


def test_unhandled_asyncpg_error_generic_500(client):
    r = client.get("/db-boom")
    assert r.status_code == 500
    assert "enterprise.secret" not in r.text
    assert r.json()["meta"]["request_id"].startswith("req_")


def test_request_id_propagated_into_ok_envelope_and_header(client):
    r = client.get("/ok", headers={"X-Request-ID": "req_from_bff"})
    assert r.json()["meta"]["request_id"] == "req_from_bff"
    assert r.headers["X-Request-ID"] == "req_from_bff"


def test_request_id_generated_when_missing_or_unsafe(client):
    r = client.get("/ok")
    rid = r.json()["meta"]["request_id"]
    assert rid.startswith("req_") and r.headers["X-Request-ID"] == rid
    r = client.get("/ok", headers={"X-Request-ID": "bad id <script>"})
    assert r.json()["meta"]["request_id"].startswith("req_")
    assert "script" not in r.headers["X-Request-ID"]


def test_main_app_registers_global_handlers():
    from app.main import app

    assert app.exception_handlers[RequestValidationError] is validation_error_handler
    assert app.exception_handlers[Exception] is unhandled_error_handler


# ── S9 sslmode ────────────────────────────────────────────────────────────────

def test_sslmode_default_prefer(monkeypatch):
    monkeypatch.delenv("DB_SSLMODE", raising=False)
    assert shared_db.with_sslmode("postgresql://u@h:5432/db") == "postgresql://u@h:5432/db?sslmode=prefer"
    assert shared_db.with_sslmode("postgresql://u@h/db?application_name=x") == (
        "postgresql://u@h/db?application_name=x&sslmode=prefer"
    )


def test_sslmode_from_env(monkeypatch):
    monkeypatch.setenv("DB_SSLMODE", "require")
    assert shared_db.with_sslmode("postgresql://u@h/db").endswith("?sslmode=require")


def test_sslmode_existing_in_dsn_wins(monkeypatch):
    monkeypatch.setenv("DB_SSLMODE", "require")
    dsn = "postgresql://u@h/db?sslmode=disable"
    assert shared_db.with_sslmode(dsn) == dsn


def test_sslmode_invalid_env_rejected(monkeypatch):
    monkeypatch.setenv("DB_SSLMODE", "nope")
    with pytest.raises(RuntimeError):
        shared_db.with_sslmode("postgresql://u@h/db")
