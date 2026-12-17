"""S5 (batas upload + validasi tipe) & streaming export report-api di BFF zakat.

Tanpa Postgres / api-python / report-api: httpx downstream di-mock (MockTransport).
"""

from __future__ import annotations

import asyncio
import io
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import FastAPI, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

from app.services import proxy as proxy_mod
from app.services import upload as upload_mod
from app.services.auth import AppHTTPError, register_exception_handlers
from app.services.upload import EXCEL_EXT, XLSX_MIME, read_upload
from tests.test_security_hardening import _OK, _SINGLE, _full_client

_XLSX_BYTES = b"PK\x03\x04" + b"\x00" * 100
_XLS_BYTES = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100


def _upload(data: bytes, filename: str = "a.xlsx", content_type: str | None = XLSX_MIME,
            size: int | None = None) -> UploadFile:
    headers = Headers({"content-type": content_type}) if content_type is not None else None
    return UploadFile(io.BytesIO(data), filename=filename, headers=headers, size=size)


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# read_upload — unit
# ---------------------------------------------------------------------------

def test_read_upload_ok_xlsx_and_xls():
    assert _run(read_upload(_upload(_XLSX_BYTES))) == _XLSX_BYTES
    assert _run(read_upload(_upload(_XLS_BYTES, "b.XLS", "application/vnd.ms-excel"))) == _XLS_BYTES
    # Browser sering mengirim octet-stream / tanpa content-type
    assert _run(read_upload(_upload(_XLSX_BYTES, content_type="application/octet-stream"))) == _XLSX_BYTES
    assert _run(read_upload(_upload(_XLSX_BYTES, content_type=None))) == _XLSX_BYTES


def test_read_upload_too_large_reads_incrementally():
    data = _XLSX_BYTES + b"\x00" * 1000
    up = _upload(data)
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(up, max_bytes=200))
    assert ei.value.status_code == 413
    assert ei.value.content["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert ei.value.content["error"]["details"] == {"max_bytes": 200}
    # berhenti membaca begitu melewati batas (chunk 64 KiB → di sini sekali baca)
    assert up.file.tell() <= 200 + upload_mod._CHUNK


def test_read_upload_too_large_by_declared_size_without_reading():
    up = _upload(_XLSX_BYTES, size=10_000)
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(up, max_bytes=500))
    assert ei.value.status_code == 413
    assert up.file.tell() == 0


def test_read_upload_default_limit_from_settings(monkeypatch):
    monkeypatch.setattr(upload_mod.settings, "upload_max_bytes", 50)
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(_XLSX_BYTES)))
    assert ei.value.status_code == 413


def test_default_limit_is_10mb():
    from app.shared.config import Settings
    assert Settings().upload_max_bytes == 10 * 1024 * 1024


@pytest.mark.parametrize(
    "filename,content_type,data",
    [
        ("a.csv", "text/csv", b"a,b\n1,2\n"),          # ekstensi tidak diizinkan
        ("a.exe", "application/octet-stream", _XLSX_BYTES),
        ("tanpa-ekstensi", XLSX_MIME, _XLSX_BYTES),
        ("a.xlsx", "text/html", _XLSX_BYTES),           # MIME tidak cocok
        ("a.xlsx", XLSX_MIME, b"<html>bukan excel</html>"),  # signature salah
        ("a.xls", "application/vnd.ms-excel", _XLSX_BYTES),  # xlsx disamarkan .xls
    ],
)
def test_read_upload_rejects_wrong_type(filename, content_type, data):
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(data, filename, content_type), allowed_ext=EXCEL_EXT))
    assert ei.value.status_code == 415
    assert ei.value.content["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


@pytest.mark.parametrize("filename", ["a.xls", "a.xlsx"])
@pytest.mark.parametrize("data", [_XLSX_BYTES, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest"])
def test_read_upload_excel_any_format_accepts_both_signatures(filename, data):
    """Endpoint parse ZIS: isi xlsx bernama .xls (dan sebaliknya) diterima."""
    out = _run(read_upload(_upload(data, filename, "application/octet-stream"),
                           allowed_ext=EXCEL_EXT, excel_any_format=True))
    assert out == data


def test_read_upload_excel_any_format_still_rejects_non_excel():
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(b"<html>bukan excel</html>", "a.xls", "application/octet-stream"),
                         allowed_ext=EXCEL_EXT, excel_any_format=True))
    assert ei.value.status_code == 415


def test_read_upload_empty_file():
    with pytest.raises(AppHTTPError) as ei:
        _run(read_upload(_upload(b"")))
    assert ei.value.status_code == 422


# ---------------------------------------------------------------------------
# Route upload BFF — limit diterapkan sebelum proxy ke api-python
# ---------------------------------------------------------------------------

_UPLOAD_ROUTES = [
    ("/api/finance/upload/fund-collection/parse", {}, "finance.upload.collection"),
    ("/api/finance/upload/fund-collection/draft", {}, "finance.upload.collection"),
    ("/api/finance/upload/hc-zis/parse", {"tanggal_transaksi": "2026-01-01"}, "finance.upload.zis_routine"),
    ("/api/finance/upload/zis-multi-bank/parse", {}, "finance.upload.zis_multi_bank"),
]


@pytest.mark.parametrize("path,params,menu", _UPLOAD_ROUTES)
def test_upload_routes_enforce_limit_and_type(monkeypatch, path, params, menu):
    monkeypatch.setattr(upload_mod.settings, "upload_max_bytes", 1024)
    with patch("app.modules.finance.upload.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": menu, "actions": ["view", "tambah"]}], _SINGLE)

        r = c.post(path, params=params, files={"file": ("a.xlsx", _XLSX_BYTES + b"\x00" * 2048, XLSX_MIME)})
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

        r = c.post(path, params=params, files={"file": ("a.csv", b"a,b\n", "text/csv")})
        assert r.status_code == 415
        m.assert_not_called()

        r = c.post(path, params=params, files={"file": ("a.xlsx", _XLSX_BYTES, XLSX_MIME)})
        assert r.status_code == 200
        assert m.call_args.kwargs["file_content"] == _XLSX_BYTES


def test_budget_import_enforces_limit(monkeypatch):
    monkeypatch.setattr(upload_mod.settings, "upload_max_bytes", 1024)
    with patch("app.modules.finance.budget.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "finance.budget.import", "actions": ["view", "tambah"]}], _SINGLE)
        r = c.post("/api/finance/budget/import/preview", params={"period_id": 1},
                   files={"file": ("a.xlsx", _XLSX_BYTES + b"\x00" * 2048, XLSX_MIME)})
        assert r.status_code == 413
        m.assert_not_called()


# ---------------------------------------------------------------------------
# proxy: params= di post_api_python & streaming export report-api
# ---------------------------------------------------------------------------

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

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"ok": True})

    _mock_httpx(monkeypatch, handler)
    _run(proxy_mod.post_api_python("/api/x", json_body={"a": 1}, params={"scope_branch": "001&x=1"}))
    assert seen[0].url.params["scope_branch"] == "001&x=1"
    assert seen[0].url.path == "/api/x"
    # backward compatible: tanpa params
    _run(proxy_mod.post_api_python("/api/y", json_body={}, method="PUT"))
    assert seen[1].method == "PUT" and str(seen[1].url.query, "ascii") == ""


def test_post_multipart_api_python_params(monkeypatch):
    seen: list[httpx.Request] = []
    _mock_httpx(monkeypatch, lambda req: seen.append(req) or httpx.Response(200, json={}))
    _run(proxy_mod.post_multipart_api_python("/api/u", data={}, file_content=b"x", params={"b": "1"}))
    assert seen[0].url.params["b"] == "1"


def _export_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/x")
    async def _x():
        return await proxy_mod.stream_report_export(
            "/api/r/export.xlsx", params={"branch": "001"},
            default_disposition='attachment; filename="fallback.xlsx"',
        )

    return app


def test_stream_report_export_streams_body(monkeypatch):
    payload = b"PK\x03\x04" + bytes(range(256)) * 400
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(
            200, content=payload,
            headers={"content-disposition": 'attachment; filename="jurnal.xlsx"'},
        )

    created = _mock_httpx(monkeypatch, handler)
    r = TestClient(_export_app()).get("/x")
    assert r.status_code == 200
    assert r.content == payload
    assert r.headers["content-type"] == proxy_mod.XLSX_MIME
    assert r.headers["content-disposition"] == 'attachment; filename="jurnal.xlsx"'
    assert seen[0].url.params["branch"] == "001"
    assert all(c.is_closed for c in created)


def test_stream_report_export_returns_streaming_response(monkeypatch):
    _mock_httpx(monkeypatch, lambda req: httpx.Response(200, content=b"abc"))

    async def go():
        resp = await proxy_mod.stream_report_export("/api/r/export.xlsx")
        assert isinstance(resp, StreamingResponse)
        assert resp.headers["content-disposition"] == 'attachment; filename="export.xlsx"'
        chunks = [c async for c in resp.body_iterator]
        assert b"".join(chunks) == b"abc"

    _run(go())


def test_stream_report_export_forwards_error_json(monkeypatch):
    body = {"error": {"code": "REPORT_TOO_LARGE", "message": "x", "details": None}, "meta": {}}
    created = _mock_httpx(monkeypatch, lambda req: httpx.Response(422, json=body))
    r = TestClient(_export_app()).get("/x")
    assert r.status_code == 422
    assert r.json() == body
    assert all(c.is_closed for c in created)


def test_stream_report_export_non_json_error(monkeypatch):
    _mock_httpx(monkeypatch, lambda req: httpx.Response(502, text="Bad Gateway"))
    r = TestClient(_export_app()).get("/x")
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "UPSTREAM_ERROR"


def test_report_export_route_uses_streaming(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, content=_XLSX_BYTES)

    _mock_httpx(monkeypatch, handler)
    c = _full_client([{"menu_key": "finance.reports.daily_journal", "actions": ["view"]}], _SINGLE)
    r = c.get("/api/finance/report/journal-daily/export.xlsx", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.status_code == 200
    assert r.content == _XLSX_BYTES
    assert r.headers["content-disposition"] == 'attachment; filename="jurnal-harian.xlsx"'
    assert seen[0].url.path == "/api/finance/report/journal-daily/export.xlsx"
    assert seen[0].url.params["branch"] == "001"  # single-branch → primary_branch
