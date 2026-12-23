"""#52 Buku Besar — route BFF summary/detail/export: RBAC menu + cabang, parameter
diteruskan ke report-api, export GL memakai timeout panjang & CSV text/csv."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.responses import Response

from app.services import proxy as proxy_mod
from tests.test_security_hardening import _full_client

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}
_MOD = "app.modules.finance.reports"
B = "/api/finance/report/general-ledger"
_GL_MENU = [{"menu_key": "finance.reports.general_ledger", "actions": ["view"]}]
_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_D = {"begin": "2026-01-01", "end": "2026-12-23"}


def _get(session, path, params, menus=None):
    get = AsyncMock(return_value=_OK)
    stream = AsyncMock(return_value=Response(content=b"x", media_type="text/csv"))
    with patch(f"{_MOD}.get_report_api", new=get), patch(f"{_MOD}.stream_report_export", new=stream):
        r = _full_client(_GL_MENU if menus is None else menus, session).get(f"{B}{path}", params=params)
    return r, get, stream


# ── summary / detail ─────────────────────────────────────────────────────────
def test_summary_all_access_konsolidasi_tanpa_branch():
    r, get, _ = _get(_ALL, "/summary", {**_D, "include_idle": "false"})
    assert r.status_code == 200, r.text
    path, = get.await_args.args
    assert path == "/api/finance/report/general-ledger/summary"
    assert get.await_args.kwargs["params"] == {**_D, "include_idle": "false"}


def test_summary_single_dikunci_ke_primary_branch():
    r, get, _ = _get(_SINGLE, "/summary", _D)
    assert r.status_code == 200
    assert get.await_args.kwargs["params"] == {**_D, "branch": "001"}


@pytest.mark.parametrize("path", ["/summary", "/detail", "/export.xlsx", "/export.csv"])
def test_single_branch_lain_403_tanpa_downstream(path):
    r, get, stream = _get(_SINGLE, path, {**_D, "branch": "009", "account": "420102"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    get.assert_not_called()
    stream.assert_not_called()


@pytest.mark.parametrize("path", ["/summary", "/detail", "/export.xlsx", "/export.csv"])
def test_tanpa_menu_gl_403(path):
    r, get, stream = _get(_ALL, path, {**_D, "account": "1"},
                          menus=[{"menu_key": "finance.coa", "actions": ["view"]}])
    assert r.status_code == 403
    get.assert_not_called()
    stream.assert_not_called()


def test_detail_meneruskan_paging_filter():
    params = {**_D, "branch": "001", "account": "420102", "page": "3", "page_size": "50",
              "q": "infaq", "month": "2026-03"}
    r, get, _ = _get(_ALL, "/detail", params)
    assert r.status_code == 200
    assert get.await_args.args == ("/api/finance/report/general-ledger/detail",)
    assert get.await_args.kwargs["params"] == params


def test_detail_tanpa_account_diteruskan_kosong_agar_422_dari_report_api():
    r, get, _ = _get(_ALL, "/detail", _D)
    assert get.await_args.kwargs["params"] == {**_D, "account": ""}


def test_detail_status_downstream_diteruskan():
    body = {"error": {"code": "INVALID_PARAM", "message": "x", "details": None}, "meta": {}}
    get = AsyncMock(return_value=httpx.Response(422, json=body))
    with patch(f"{_MOD}.get_report_api", new=get):
        r = _full_client(_GL_MENU, _ALL).get(f"{B}/detail", params={**_D, "page_size": "10"})
    assert r.status_code == 422 and r.json() == body


# ── export ───────────────────────────────────────────────────────────────────
def test_export_xlsx_scope_dan_timeout_panjang():
    r, _, stream = _get(_SINGLE, "/export.xlsx", {**_D, "scope": "summary"})
    assert r.status_code == 200
    assert stream.await_args.args == ("/api/finance/report/general-ledger/export.xlsx",)
    kw = stream.await_args.kwargs
    assert kw["params"] == {**_D, "branch": "001", "scope": "summary"}
    assert kw["timeout"] >= 300


def test_export_csv_media_type_dan_akun():
    r, _, stream = _get(_ALL, "/export.csv", {**_D, "branch": "001", "account": "420102"})
    assert r.status_code == 200
    kw = stream.await_args.kwargs
    assert stream.await_args.args == ("/api/finance/report/general-ledger/export.csv",)
    assert kw["params"] == {**_D, "branch": "001", "account": "420102"}
    assert kw["media_type"].startswith("text/csv") and kw["timeout"] >= 300


def test_stream_report_export_timeout_opsional(monkeypatch):
    """Default 60 dtk tetap; parameter timeout hanya menggantikan bila diberikan."""
    seen: list[float] = []
    real = proxy_mod.internal_client

    def spy(*, timeout: float = 10.0, **kw):
        seen.append(timeout)
        return real(timeout=timeout, transport=httpx.MockTransport(
            lambda req: httpx.Response(200, content=b"a;b\r\n",
                                       headers={"content-disposition": 'attachment; filename="g.csv"'})), **kw)

    monkeypatch.setattr(proxy_mod, "internal_client", spy)
    import asyncio

    async def go():
        r1 = await proxy_mod.stream_report_export("/x")
        r2 = await proxy_mod.stream_report_export("/x", timeout=300.0, media_type="text/csv; charset=utf-8")
        body = b"".join([c async for c in r2.body_iterator])
        async for _ in r1.body_iterator:
            pass
        return r2, body

    r2, body = asyncio.run(go())
    assert seen == [60.0, 300.0]
    assert body == b"a;b\r\n"
    assert r2.media_type.startswith("text/csv")
    assert r2.headers["content-disposition"] == 'attachment; filename="g.csv"'
