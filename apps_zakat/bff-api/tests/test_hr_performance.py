"""BFF HR Kinerja & Pengembangan (Grup 8): gate menu, upload, session-derived param, download aman, audit."""

from __future__ import annotations

from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

PRM, UNW, TGT, PLN = (
    "hr.performance.parameters", "hr.performance.unit-weights", "hr.performance.targets", "hr.development.plans")
APR, REV, LEG = "hr.performance.appraisals", "hr.performance.appraisal-reviews", "hr.performance.legal-files"
_FULL = ("view", "detail", "tambah", "edit", "hapus")
_OK = httpx.Response(200, json={"data": {"x": 1}, "meta": {}})
_SESSION = {"user_id": "U1", "roles": ["STAFF"], "branch_access": "single", "primary_branch": "001"}
_ALLSESS = {"user_id": "U1", "roles": ["GA"], "branch_access": "all", "primary_branch": "001"}
PDF = b"%PDF-1.4 x"
ZIP = b"PK\x03\x04xxxx"
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1xx"
BODY_APPR = {
    "employee_id": "E1", "initial_period": "2026-01-01", "ending_period": "2026-12-31",
    "appraisal_date": "2026-12-31", "appraisal_annotation": "RAHASIA-CATATAN",
    "items": [{"parameter_id": "P1", "value": "4.5"}],
}


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _client(menus, session=_SESSION):
    c = _full_client(menus, session)
    c.app.state.audit = MagicMock(log=AsyncMock())
    return c


def _patch(get=_OK, post=_OK, multi=_OK, stream=None):
    st = ExitStack()
    g, p, m = AsyncMock(return_value=get), AsyncMock(return_value=post), AsyncMock(return_value=multi)
    s = AsyncMock(return_value=stream or httpx.Response(
        200, content=b"PK\x03\x04", headers={"content-type": "application/vnd.ms-excel"}))
    for mod in ("performance", "development"):
        if mod == "performance":
            st.enter_context(patch("app.modules.hr.performance.post_api_python", new=p))
            st.enter_context(patch("app.modules.hr.performance.post_multipart_api_python", new=m))
            st.enter_context(patch("app.modules.hr.performance.stream_api_python", new=s))
        st.enter_context(patch(f"app.modules.hr.{mod}.get_api_python", new=g))
    return st, g, p, m, s


def _files(content=PDF, name="a.pdf", ctype="application/pdf"):
    return {"file": (name, content, ctype)}


FD = {"document_date": "2026-12-01"}

# (method, path, any-of [(menu, action)], body/kwargs)
ROUTES = [
    ("get", "/api/hr/performance/parameters", [(PRM, "view")], {}),
    ("get", "/api/hr/performance/parameters/lookup", [(PRM, "view")], {}),
    ("get", "/api/hr/performance/parameters/P1", [(PRM, "detail")], {}),
    ("post", "/api/hr/performance/parameters", [(PRM, "tambah")], {"json": {"parameter_id": "P1", "parameter_name": "x"}}),
    ("put", "/api/hr/performance/parameters/P1", [(PRM, "edit")], {"json": {"parameter_name": "x"}}),
    ("patch", "/api/hr/performance/parameters/P1/status", [(PRM, "edit")], {"json": {"is_active": "F"}}),
    ("delete", "/api/hr/performance/parameters/P1", [(PRM, "hapus")], {}),
    ("get", "/api/hr/performance/unit-weights", [(UNW, "view")], {}),
    ("post", "/api/hr/performance/unit-weights", [(UNW, "tambah")],
     {"json": {"work_unit_id": "U", "parameter_id": "P1", "weight_percentage": 10}}),
    ("put", "/api/hr/performance/unit-weights/U/P1", [(UNW, "edit")], {"json": {"weight_percentage": 10}}),
    ("delete", "/api/hr/performance/unit-weights/U/P1", [(UNW, "hapus")], {}),
    ("get", "/api/hr/performance/targets", [(TGT, "view")], {}),
    ("get", "/api/hr/performance/targets/template?employee_id=E1&period_year=2026", [(TGT, "view")], {}),
    ("get", "/api/hr/performance/targets/5", [(TGT, "detail")], {}),
    ("get", "/api/hr/performance/targets/5/files/target", [(TGT, "detail")], {}),
    ("put", "/api/hr/performance/targets/E1/2026/files/target", [(TGT, "edit")],
     {"files": _files(ZIP, "a.docx", "application/octet-stream"), "data": FD}),
    ("get", "/api/hr/development/plans", [(PLN, "view")], {}),
    ("get", "/api/hr/development/plans/template?employee_id=E1&period_year=2026", [(PLN, "view")], {}),
    ("get", "/api/hr/development/plans/5/files/edp", [(PLN, "detail")], {}),
    ("put", "/api/hr/development/plans/E1/2026/files/edp", [(PLN, "edit")],
     {"files": _files(OLE, "a.xls", "application/octet-stream"), "data": FD}),
    ("get", "/api/hr/performance/appraisals", [(APR, "view"), (REV, "view")], {}),
    ("get", "/api/hr/performance/appraisals/form-items?employee_id=E1", [(APR, "view"), (REV, "view")], {}),
    ("get", "/api/hr/performance/appraisals/3", [(APR, "detail"), (REV, "detail")], {}),
    ("get", "/api/hr/performance/appraisals/3/export", [(APR, "detail"), (REV, "detail")], {}),
    ("post", "/api/hr/performance/appraisals", [(APR, "tambah")], {"json": BODY_APPR}),
    ("post", "/api/hr/performance/appraisals/3/review", [(REV, "edit")], {"json": {"employee_opinion": "ST"}}),
    ("put", "/api/hr/performance/appraisals/3/legal-file", [(LEG, "edit")], {"files": _files()}),
    ("get", "/api/hr/performance/appraisals/3/legal-file", [(LEG, "detail"), (REV, "detail")], {}),
]


def _call(c, method, path, kw):
    return getattr(c, method)(path, **kw)


@pytest.mark.parametrize("method,path,allowed,kw", ROUTES)
def test_gate_denies_without_permission(method, path, allowed, kw):
    wrong = {m: tuple(a for a in _FULL if (m, a) not in allowed) for m, _a in allowed}
    c = _client(_menus(**wrong, **{"hr.other": _FULL}))
    st, g, p, m, s = _patch()
    with st:
        r = _call(c, method, path, kw)
    assert r.status_code == 403, (path, r.text)
    assert r.json()["error"]["code"] == "MENU_DENIED"
    for mk in (g, p, m, s):
        mk.assert_not_called()


@pytest.mark.parametrize("method,path,allowed,kw", ROUTES)
def test_gate_allows_each_alternative(method, path, allowed, kw):
    for menu, action in allowed:
        c = _client(_menus(**{menu: (action,)}))
        st, *_ = _patch()
        with st:
            r = _call(c, method, path, kw)
        assert r.status_code in (200, 201), (path, menu, r.text)


@pytest.mark.parametrize("method,path,allowed,kw", ROUTES)
def test_unauthenticated_401(method, path, allowed, kw):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.shared.config import Settings
    from tests.test_security_hardening import CSRF_HEADERS, _FakeDB

    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    st, *_ = _patch()
    with st:
        assert _call(c, method, path, kw).status_code == 401


def test_hr_cannot_review_on_behalf_of_employee():
    # ADM/GA hanya view/detail pada appraisal-reviews -> review ditolak.
    c = _client(_menus(**{REV: ("view", "detail")}))
    st, g, p, *_ = _patch()
    with st:
        assert c.post("/api/hr/performance/appraisals/3/review", json={"employee_opinion": "ST"}).status_code == 403
    p.assert_not_called()


# ── Param dari session ───────────────────────────────────────────────────────

READS = [
    "/api/hr/performance/targets", "/api/hr/performance/targets/5", "/api/hr/performance/appraisals",
    "/api/hr/performance/appraisals/3", "/api/hr/performance/appraisals/form-items?employee_id=E1",
    "/api/hr/development/plans",
]


@pytest.mark.parametrize("path", READS)
def test_client_cannot_override_tier_viewer_scope(path):
    c = _client(_menus(**{m: _FULL for m in (TGT, PLN, APR, REV)}))
    st, g, *_ = _patch()
    sep = "&" if "?" in path else "?"
    with st:
        r = c.get(f"{path}{sep}pii_tier=full&viewer_user_id=EVIL&scope_branch=999")
    assert r.status_code == 200
    params = g.call_args.kwargs["params"]
    assert params["pii_tier"] == "self" and params["viewer_user_id"] == "U1" and params["scope_branch"] == "001"


def test_all_access_hr_gets_full_without_scope():
    c = _client(_menus(**{TGT: _FULL}), _ALLSESS)
    st, g, *_ = _patch()
    with st:
        c.get("/api/hr/performance/targets?scope_branch=002")
    params = g.call_args.kwargs["params"]
    assert params["pii_tier"] == "full" and "scope_branch" not in params


def test_identity_overridden_in_writes():
    c = _client(_menus(**{APR: _FULL, REV: _FULL, PRM: _FULL}))
    st, g, p, *_ = _patch()
    with st:
        c.post("/api/hr/performance/appraisals", json={**BODY_APPR, "updated_by": "EVIL", "last_salary": 9})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        assert "last_salary" not in p.call_args.kwargs["json_body"]
        assert p.call_args.kwargs["params"]["pii_tier"] == "self"
        c.post("/api/hr/performance/appraisals/3/review", json={"employee_opinion": "SC", "updated_by": "EVIL"})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        c.put("/api/hr/performance/parameters/P1", json={"parameter_name": "x", "updated_by": "EVIL"})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        c.delete("/api/hr/performance/parameters/P1?updated_by=EVIL")
        assert p.call_args.kwargs["params"] == {"updated_by": "U1"}


def test_path_ids_validated():
    c = _client(_menus(**{m: _FULL for m in (TGT, PLN, APR, REV, PRM, LEG)}))
    st, g, p, m, s = _patch()
    with st:
        assert c.get("/api/hr/performance/targets/abc").status_code == 422
        assert c.get("/api/hr/performance/appraisals/0").status_code == 422
        assert c.get("/api/hr/performance/parameters/P1;x").status_code == 422
        assert c.get("/api/hr/performance/targets/5/files/evil").status_code == 422
        assert c.get("/api/hr/development/plans/5/files/target").status_code == 422
        assert c.put("/api/hr/performance/targets/E1/20xx/files/target", files=_files(ZIP, "a.docx"), data=FD
                     ).status_code == 422
    for mk in (g, p, m, s):
        mk.assert_not_called()


# ── Upload ───────────────────────────────────────────────────────────────────


def _put(c, url, content, name, data=FD):
    return c.put(url, files=_files(content, name, "application/octet-stream"), data=data)


@pytest.mark.parametrize("url,name,content", [
    ("/api/hr/performance/targets/E1/2026/files/target", "a.exe", ZIP),
    ("/api/hr/performance/targets/E1/2026/files/target", "a.pdf", PDF),  # slot doc tidak menerima pdf
    ("/api/hr/performance/targets/E1/2026/files/target_legal", "a.docx", ZIP),  # legal hanya pdf
    ("/api/hr/performance/targets/E1/2026/files/target", "a.docx", PDF),  # magic salah
    ("/api/hr/performance/targets/E1/2026/files/achievement", "a.xlsx", b"MZ\x90\x00"),
    ("/api/hr/development/plans/E1/2026/files/edp", "a.docx", ZIP),  # EDP hanya xls/xlsx
    ("/api/hr/development/plans/E1/2026/files/edp_legal", "a.xlsx", ZIP),
])
def test_upload_rejects_bad_ext_or_magic(url, name, content):
    c = _client(_menus(**{TGT: _FULL, PLN: _FULL}))
    st, g, p, m, s = _patch()
    with st:
        r = _put(c, url, content, name)
    assert r.status_code == 415, r.text
    m.assert_not_called()


def test_upload_rejects_oversize_and_empty():
    c = _client(_menus(**{TGT: _FULL, LEG: _FULL}))
    st, g, p, m, s = _patch()
    with st:
        r = _put(c, "/api/hr/performance/targets/E1/2026/files/target", ZIP + b"0" * (10 * 1024 * 1024), "a.docx")
        assert r.status_code == 413
        r2 = c.put("/api/hr/performance/appraisals/3/legal-file", files=_files(b"", "a.pdf"))
        assert r2.status_code == 422
    m.assert_not_called()


def test_upload_requires_document_date():
    c = _client(_menus(**{TGT: _FULL}))
    st, g, p, m, s = _patch()
    with st:
        r = c.put("/api/hr/performance/targets/E1/2026/files/target", files=_files(ZIP, "a.docx"))
    assert r.status_code == 422
    m.assert_not_called()


def test_upload_forwards_session_identity_and_hides_client_filename():
    c = _client(_menus(**{TGT: _FULL, PLN: _FULL, LEG: _FULL}))
    st, g, p, m, s = _patch()
    with st:
        r = c.put("/api/hr/performance/targets/E1/2026/files/target",
                  files=_files(ZIP, "../../etc/passwd.docx", "application/octet-stream"),
                  data={**FD, "updated_by": "EVIL"})
        assert r.status_code == 200
        kw = m.call_args.kwargs
        assert kw["filename"] == "upload.docx" and "passwd" not in kw["filename"]
        assert kw["data"] == {"updated_by": "U1", "document_date": "2026-12-01"}
        assert kw["params"]["pii_tier"] == "self" and kw["params"]["viewer_user_id"] == "U1"
        assert m.call_args.args[0] == "/api/hr/performance/targets/E1/2026/files/target"
        assert kw["method"] == "PUT"  # api-python @router.put (POST → 405)
        r = _put(c, "/api/hr/development/plans/E1/2026/files/edp", OLE, "x.xls")
        assert r.status_code == 200 and m.call_args.kwargs["filename"] == "upload.xls"
        assert m.call_args.kwargs["method"] == "PUT"
        r = c.put("/api/hr/performance/appraisals/3/legal-file", files=_files(PDF, "z.pdf", "application/pdf"))
        assert r.status_code == 200
        assert m.call_args.kwargs["data"] == {"updated_by": "U1"}
        assert m.call_args.kwargs["filename"] == "upload.pdf"
        assert m.call_args.kwargs["method"] == "PUT"


# ── Download ─────────────────────────────────────────────────────────────────


def test_download_headers_safe_and_media_whitelisted():
    c = _client(_menus(**{TGT: _FULL}))
    evil = httpx.Response(200, content=b"<html>", headers={
        "content-type": "text/html", "content-disposition": "inline; filename=x.html"})
    st, *_ = _patch(stream=evil)
    with st:
        r = c.get("/api/hr/performance/targets/5/files/target")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment")
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("media", [
    "application/pdf", "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"])
def test_download_allows_pdf_xls_xlsx(media):
    c = _client(_menus(**{TGT: _FULL}))
    ok = httpx.Response(200, content=b"x", headers={
        "content-type": media, "content-disposition": 'attachment; filename="t.bin"'})
    st, *_ = _patch(stream=ok)
    with st:
        r = c.get("/api/hr/performance/targets/5/files/target")
    assert r.headers["content-type"] == media
    assert r.headers["content-disposition"] == 'attachment; filename="t.bin"'


def test_download_upstream_error_relayed():
    c = _client(_menus(**{TGT: _FULL}))
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}})
    st, *_ = _patch(stream=nf)
    with st:
        assert c.get("/api/hr/performance/targets/5/files/target").status_code == 404


# ── Audit tanpa PII ──────────────────────────────────────────────────────────


def test_audit_metadata_only():
    c = _client(_menus(**{APR: _FULL, REV: _FULL, TGT: _FULL}))
    st, *_ = _patch()
    with st:
        c.post("/api/hr/performance/appraisals", json=BODY_APPR)
        c.post("/api/hr/performance/appraisals/3/review",
               json={"employee_opinion": "TS", "opinion_annotation": "RAHASIA-OPINI"})
        c.put("/api/hr/performance/targets/E1/2026/files/target", files=_files(ZIP, "gaji.docx", "application/octet-stream"), data=FD)
    calls = c.app.state.audit.log.await_args_list
    assert len(calls) == 3
    dump = repr(calls)
    for secret in ("RAHASIA-CATATAN", "RAHASIA-OPINI", "4.5", "TS", "gaji", "last_salary"):
        assert secret not in dump.replace("hr_performance", "")
    for c_ in calls:
        assert c_.kwargs["user_id"] == "U1"
