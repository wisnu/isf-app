"""S5 (helper batas upload) & streaming export report-api di BFF wakaf — tanpa DB.

Wakaf belum punya endpoint `UploadFile`; helper `read_upload` disediakan agar endpoint
upload baru langsung memakai batas yang sama dengan zakat.
"""

from __future__ import annotations

import asyncio
import io

import httpx
import pytest
from fastapi import FastAPI, Request, UploadFile
from fastapi.testclient import TestClient
from starlette.datastructures import Headers
from starlette.middleware.sessions import SessionMiddleware

from app.modules.finance.reports import router as finance_reports_router
from app.services import auth as auth_mod
from app.services import proxy as proxy_mod
from app.services import upload as upload_mod
from app.services.auth import AppHTTPError, establish_session, register_exception_handlers
from app.services.upload import XLSX_MIME, read_upload

_XLSX_BYTES = b"PK\x03\x04" + b"\x00" * 100

# S10: client test = browser web-vue → kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def _upload(data: bytes, filename: str = "a.xlsx", content_type: str = XLSX_MIME) -> UploadFile:
    return UploadFile(io.BytesIO(data), filename=filename, headers=Headers({"content-type": content_type}))


def _run(coro):
    return asyncio.run(coro)


def test_read_upload_ok():
    assert _run(read_upload(_upload(_XLSX_BYTES))) == _XLSX_BYTES


def test_read_upload_too_large(monkeypatch):
    monkeypatch.setattr(upload_mod.settings, "upload_max_bytes", 50)
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(_XLSX_BYTES)))
    assert ei.value.status_code == 413
    assert ei.value.content["error"]["code"] == "PAYLOAD_TOO_LARGE"


@pytest.mark.parametrize("filename,ctype,data", [
    ("a.csv", "text/csv", b"a,b"),
    ("a.xlsx", "text/html", _XLSX_BYTES),
    ("a.xlsx", XLSX_MIME, b"<html></html>"),
])
def test_read_upload_wrong_type(filename, ctype, data):
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(data, filename, ctype)))
    assert ei.value.status_code == 415


def test_default_limit_is_10mb():
    from app.shared.config import Settings
    assert Settings().upload_max_bytes == 10 * 1024 * 1024


def _mock_httpx(monkeypatch, handler):
    real = httpx.AsyncClient
    created: list[httpx.AsyncClient] = []

    def factory(*args, **kwargs):
        client = real(*args, transport=httpx.MockTransport(handler), **kwargs)
        created.append(client)
        return client

    monkeypatch.setattr(proxy_mod.httpx, "AsyncClient", factory)
    return created


def test_post_api_python_params(monkeypatch):
    seen: list[httpx.Request] = []
    _mock_httpx(monkeypatch, lambda req: seen.append(req) or httpx.Response(200, json={}))
    _run(proxy_mod.post_api_python("/api/x", json_body={}, params={"scope_branch": "001"}))
    _run(proxy_mod.post_api_python("/api/y", json_body={}))
    assert seen[0].url.params["scope_branch"] == "001"
    assert str(seen[1].url.query, "ascii") == ""


def test_post_multipart_api_python_params(monkeypatch):
    seen: list[httpx.Request] = []
    _mock_httpx(monkeypatch, lambda req: seen.append(req) or httpx.Response(200, json={}))
    _run(proxy_mod.post_multipart_api_python("/api/u", data={}, file_content=b"x", params={"b": "1"}))
    assert seen[0].url.params["b"] == "1"


class _FakeDB:
    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return [{"menu_key": "finance.reports.daily_journal", "actions": ["view"]}]


class _FakeIdentity:
    async def fetch_profile(self, key):
        return _PROFILE


_PROFILE = {
    "roles": [{"id_peran": "R1"}],
    "branches": [{"kode_cabang": "001", "is_primary": True}],
    "branch_access": "single",
}


def _client() -> TestClient:
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB()
    app.state.identity_client = _FakeIdentity()
    app.include_router(finance_reports_router)

    @app.post("/_login")
    async def _login(request: Request):
        establish_session(request, user_id="U1", identity_key="U1", profile=_PROFILE,
                          session_version=0, active_tenant_id=None)
        return {}

    c = TestClient(app, headers=CSRF_HEADERS)
    c.post("/_login")
    return c


def test_report_export_route_streams(monkeypatch):
    payload = b"PK\x03\x04" + bytes(range(256)) * 300
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, content=payload, headers={"content-disposition": 'attachment; filename="j.xlsx"'})

    created = _mock_httpx(monkeypatch, handler)
    r = _client().get("/api/finance/report/journal-daily/export.xlsx", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.status_code == 200
    assert r.content == payload
    assert r.headers["content-type"] == XLSX_MIME
    assert r.headers["content-disposition"] == 'attachment; filename="j.xlsx"'
    assert seen[0].url.path == "/api/finance/report/journal-daily/export.xlsx"
    assert seen[0].url.params["branch"] == "001"
    assert all(c.is_closed for c in created)


def test_report_export_route_forwards_error(monkeypatch):
    body = {"error": {"code": "REPORT_TOO_LARGE", "message": "x", "details": None}, "meta": {}}
    _mock_httpx(monkeypatch, lambda req: httpx.Response(422, json=body))
    r = _client().get("/api/finance/report/journal-daily/export.xlsx", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.status_code == 422
    assert r.json() == body


def test_report_export_route_non_json_error(monkeypatch):
    _mock_httpx(monkeypatch, lambda req: httpx.Response(503, text="down"))
    r = _client().get("/api/finance/report/journal-daily/export.xlsx", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "UPSTREAM_ERROR"
