"""BFF import anggaran (branch `fix/budget-import`): template → preview → submit.

Tanpa api-python: downstream di-mock. Auth DB palsu via `_full_client`.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import json

import httpx

from app.modules.finance import budget as budget_mod
from app.services import upload as upload_mod
from app.services.upload import XLSX_MIME
from tests.test_security_hardening import _OK, _SINGLE, _full_client

_XLSX = b"PK\x03\x04" + b"\x00" * 100
_IMPORT = "finance.budget.import"
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}
_ROWS = [{"row_number": 2, "owner_code": "0101", "item_group": "G", "item_name": "N",
          "budget_code": "B1", "amount": 10}]


def _client(actions=("view", "tambah"), session=_SINGLE):
    return _full_client([{"menu_key": _IMPORT, "actions": list(actions)}], session)


def _mock_internal(monkeypatch, status=200, body=None):
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(status, json=body or {"data": {"submission_id": 7, "status": "PENDING"}, "meta": {}})

    real = budget_mod.internal_client

    def factory(*, timeout: float = 10.0, **kw):
        return real(timeout=timeout, transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(budget_mod, "internal_client", factory)
    return seen


# ── preview ───────────────────────────────────────────────────────────────────


def test_preview_413_415_and_forward(monkeypatch):
    monkeypatch.setattr(upload_mod.settings, "upload_max_bytes", 1024)
    with patch.object(budget_mod, "post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client()
        url = "/api/finance/budget/import/preview"
        r = c.post(url, params={"period_id": 170}, files={"file": ("a.xlsx", _XLSX + b"\x00" * 2048, XLSX_MIME)})
        assert r.status_code == 413
        r = c.post(url, params={"period_id": 170}, files={"file": ("a.csv", b"a,b\n", "text/csv")})
        assert r.status_code == 415
        m.assert_not_called()

        r = c.post(url, params={"period_id": 170}, files={"file": ("a.xlsx", _XLSX, XLSX_MIME)})
        assert r.status_code == 200
        kw = m.call_args.kwargs
        assert m.call_args.args[0] == "/api/finance/budget/import/preview"
        assert kw["file_content"] == _XLSX
        assert kw["params"] == {"period_id": 170, "branch_code": "001"}

        # single-access tidak boleh mem-preview cabang lain
        r = c.post(url, params={"period_id": 170, "branch_code": "002"},
                   files={"file": ("a.xlsx", _XLSX, XLSX_MIME)})
        assert r.status_code == 403
        assert m.call_count == 1


def test_preview_all_access_branch(monkeypatch):
    with patch.object(budget_mod, "post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client(session=_ALL)
        r = c.post("/api/finance/budget/import/preview", params={"period_id": 1, "branch_code": "002"},
                   files={"file": ("a.xlsx", _XLSX, XLSX_MIME)})
        assert r.status_code == 200
        assert m.call_args.kwargs["params"]["branch_code"] == "002"


def test_preview_requires_menu():
    with patch.object(budget_mod, "post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "finance.budget.inquiry", "actions": ["view"]}], _SINGLE)
        r = c.post("/api/finance/budget/import/preview", params={"period_id": 1},
                   files={"file": ("a.xlsx", _XLSX, XLSX_MIME)})
        assert r.status_code == 403
        m.assert_not_called()


# ── submit ────────────────────────────────────────────────────────────────────


def test_submit_uses_session_identity_and_branch(monkeypatch):
    seen = _mock_internal(monkeypatch)
    c = _client()
    r = c.post("/api/finance/budget/import",
               json={"period_id": 170, "rows": _ROWS, "user_id": "EVIL", "branch_code": "001", "x": 1})
    assert r.status_code == 200, r.text
    (req,) = seen
    assert req.url.path == "/api/finance/budget/import/submit"
    assert req.url.params["user_id"] == "U1"
    assert req.url.params["branch_code"] == "001"
    assert json.loads(req.content) == {"period_id": 170, "rows": _ROWS}


def test_submit_single_access_other_branch_denied(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client().post("/api/finance/budget/import", json={"period_id": 1, "rows": _ROWS, "branch_code": "002"})
    assert r.status_code == 403
    assert seen == []


def test_submit_view_only_denied(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(actions=("view",)).post("/api/finance/budget/import", json={"period_id": 1, "rows": _ROWS})
    assert r.status_code == 403
    assert seen == []


def test_submit_passes_validation_error_through(monkeypatch):
    body = {"error": {"code": "VALIDATION_ERROR", "message": "1 baris tidak valid",
                      "details": [{"row": 2, "error": "x"}]}, "meta": {}}
    _mock_internal(monkeypatch, status=422, body=body)
    r = _client().post("/api/finance/budget/import", json={"period_id": 1, "rows": _ROWS})
    assert r.status_code == 422
    assert r.json()["error"]["details"] == [{"row": 2, "error": "x"}]


def test_preview_then_submit_flow(monkeypatch):
    preview = httpx.Response(200, json={"data": {"period_id": 170, "rows": [{**_ROWS[0], "errors": []}],
                                                 "error_rows": 0}, "meta": {}})
    seen = _mock_internal(monkeypatch)
    with patch.object(budget_mod, "post_multipart_api_python", new=AsyncMock(return_value=preview)):
        c = _client()
        p = c.post("/api/finance/budget/import/preview", params={"period_id": 170},
                   files={"file": ("a.xlsx", _XLSX, XLSX_MIME)}).json()["data"]
        rows = [{k: v for k, v in r.items() if k != "errors"} for r in p["rows"]]
        r = c.post("/api/finance/budget/import", json={"period_id": p["period_id"], "rows": rows})
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "PENDING"
    assert len(seen) == 1


# ── template ──────────────────────────────────────────────────────────────────


def test_template_download():
    down = httpx.Response(200, content=b"PK-template")
    with patch.object(budget_mod, "get_api_python", new=AsyncMock(return_value=down)) as m:
        r = _client(actions=("view",)).get("/api/finance/budget/import/template")
    assert r.status_code == 200
    assert r.content == b"PK-template"
    assert "template-import-anggaran.xlsx" in r.headers["content-disposition"]
    m.assert_awaited_once_with("/api/finance/budget/import/template")
