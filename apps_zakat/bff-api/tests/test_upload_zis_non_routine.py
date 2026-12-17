"""BFF Upload ZIS Non Rutin — RBAC, identitas/cabang dari session, ekstensi, path proxy.

Tanpa Postgres / api-python: downstream di-mock pada modul `upload_zis_non_routine`.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _full_client

M = "app.modules.finance.upload_zis_non_routine"
BASE = "/api/finance/upload/zis-non-routine"
UP = "finance.upload.zis_non_routine"
LST = "finance.upload.zis_non_routine_list"

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}
_ALL_NOPRIMARY = {"user_id": "U3", "roles": ["R1"], "branch_access": "all", "primary_branch": ""}
_OK = httpx.Response(200, json={"data": {}, "meta": {}})

_XLS = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
_XLSX = b"PK\x03\x04" + b"\x00" * 64


def _menus(upload=("view", "tambah"), lst=("view", "detail", "hapus")):
    return [
        {"menu_key": UP, "actions": list(upload)},
        {"menu_key": LST, "actions": list(lst)},
    ]


def _client(session=_SINGLE, **kw):
    return _full_client(_menus(**kw), session)


def _patches():
    return (
        patch(f"{M}.get_api_python", new=AsyncMock(return_value=_OK)),
        patch(f"{M}.post_api_python", new=AsyncMock(return_value=_OK)),
        patch(f"{M}.post_multipart_api_python", new=AsyncMock(return_value=_OK)),
    )


# ── RBAC ─────────────────────────────────────────────────────────────────────

def test_no_menu_403_and_downstream_not_called():
    g, p, mp = _patches()
    with g as g, p as p, mp as mp:
        c = _full_client([], _SINGLE)
        files = {"file": ("a.xls", _XLS, "application/vnd.ms-excel")}
        assert c.get(f"{BASE}/banks").status_code == 403
        assert c.get(f"{BASE}/banks/123/defaults").status_code == 403
        assert c.post(f"{BASE}/parse", data={"account_no": "1"}, files=files).status_code == 403
        assert c.post(f"{BASE}/submit", json={}).status_code == 403
        assert c.get(f"{BASE}/batches").status_code == 403
        assert c.get(f"{BASE}/batches/1").status_code == 403
        assert c.delete(f"{BASE}/batches/1").status_code == 403
        g.assert_not_called()
        p.assert_not_called()
        mp.assert_not_called()


def test_unauthenticated_401():
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.shared.config import Settings
    from tests.conftest import CSRF_HEADERS
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    assert c.get(f"{BASE}/banks").status_code == 401


def test_delete_requires_hapus_action():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client(lst=("view", "detail"))  # tanpa hapus
        assert c.delete(f"{BASE}/batches/5").status_code == 403
        p.assert_not_called()
        c = _client(lst=("hapus",))
        assert c.delete(f"{BASE}/batches/5").status_code == 200
        p.assert_called_once()


def test_detail_requires_detail_action_view_not_enough():
    g, p, mp = _patches()
    with g as g, p, mp:
        c = _client(lst=("view",))
        assert c.get(f"{BASE}/batches").status_code == 200
        assert c.get(f"{BASE}/batches/5").status_code == 403
        c = _client(lst=("detail",))
        assert c.get(f"{BASE}/batches").status_code == 403
        assert c.get(f"{BASE}/batches/5").status_code == 200


def test_submit_requires_tambah_and_parse_only_view():
    g, p, mp = _patches()
    with g, p as p, mp as mp:
        c = _client(upload=("view",))
        assert c.post(f"{BASE}/submit", json={"rows": []}).status_code == 403
        p.assert_not_called()
        files = {"file": ("a.xls", _XLS, "application/vnd.ms-excel")}
        assert c.post(f"{BASE}/parse", data={"account_no": "1"}, files=files).status_code == 200
        mp.assert_called_once()
        c = _client(upload=("tambah",))
        assert c.post(f"{BASE}/parse", data={"account_no": "1"}, files=files).status_code == 403


def test_upload_menu_does_not_grant_list_and_vice_versa():
    g, p, mp = _patches()
    with g, p, mp:
        c = _full_client([{"menu_key": UP, "actions": ["view", "tambah", "hapus", "detail"]}], _SINGLE)
        assert c.get(f"{BASE}/batches").status_code == 403
        c = _full_client([{"menu_key": LST, "actions": ["view", "tambah", "hapus", "detail"]}], _SINGLE)
        assert c.get(f"{BASE}/banks").status_code == 403


# ── Identitas / cabang dari session ──────────────────────────────────────────

def test_submit_ignores_forged_identity_and_branch_in_body():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client(_SINGLE)
        body = {
            "filename": "a.xls", "description": "X", "account_no": "111",
            "rows": [{"row_no": 1, "amount": 10}],
            "user_id": "ATTACKER", "inputer_id": "ATTACKER", "branch_code": "999",
            "scope_branch": "999", "total_amount": 1,
        }
        assert c.post(f"{BASE}/submit", json=body).status_code == 200
        kw = p.call_args.kwargs
        assert p.call_args.args[0] == f"{BASE}/submit"
        sent = kw["json_body"]
        for k in ("user_id", "inputer_id", "branch_code", "scope_branch", "total_amount"):
            assert k not in sent
        assert sent["account_no"] == "111" and sent["rows"] == body["rows"]
        assert kw["params"] == {"scope_branch": "001", "user_id": "U1", "branch_code": "001"}


def test_submit_all_access_posts_to_primary_branch_not_empty():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client(_ALL)
        assert c.post(f"{BASE}/submit", json={"branch_code": "001", "rows": []}).status_code == 200
        params = p.call_args.kwargs["params"]
        assert params["branch_code"] == "007"  # A7: primary_branch, bukan '' / '001'
        assert params["user_id"] == "U2"
        assert "scope_branch" not in params


def test_submit_without_primary_branch_denied_no_fallback():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client(_ALL_NOPRIMARY)
        r = c.post(f"{BASE}/submit", json={"rows": []})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        p.assert_not_called()


def test_submit_bad_json_422():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client()
        r = c.post(f"{BASE}/submit", content=b"not-json", headers={"content-type": "application/json"})
        assert r.status_code == 422
        assert c.post(f"{BASE}/submit", json=[1]).status_code == 422
        p.assert_not_called()


def test_delete_uses_session_identity_and_scope_ignoring_query_spoof():
    g, p, mp = _patches()
    with g, p as p, mp:
        c = _client(_SINGLE)
        r = c.delete(f"{BASE}/batches/42?user_id=EVIL&branch_code=999&scope_branch=999")
        assert r.status_code == 200
        kw = p.call_args.kwargs
        assert p.call_args.args[0] == f"{BASE}/batches/42"
        assert kw["method"] == "DELETE"
        assert kw["params"] == {"scope_branch": "001", "user_id": "U1", "branch_code": "001"}


def test_list_and_detail_scope_single_vs_all_and_no_spoof():
    g, p, mp = _patches()
    with g as g, p, mp:
        c = _client(_SINGLE)
        assert c.get(f"{BASE}/batches?page=2&limit=10&search=abc&scope_branch=999&branch_code=999").status_code == 200
        path, = g.call_args.args
        params = g.call_args.kwargs["params"]
        assert path == f"{BASE}/batches"
        assert params == {"scope_branch": "001", "page": 2, "limit": 10, "search": "abc"}
        c.get(f"{BASE}/batches/9?scope_branch=999")
        assert g.call_args.args[0] == f"{BASE}/batches/9"
        assert g.call_args.kwargs["params"] == {"scope_branch": "001"}
        c = _client(_ALL)
        c.get(f"{BASE}/batches/9")
        assert g.call_args.kwargs["params"] == {}


def test_banks_and_defaults_scoped_and_path_quoted():
    g, p, mp = _patches()
    with g as g, p, mp:
        c = _client(_SINGLE)
        assert c.get(f"{BASE}/banks").status_code == 200
        assert g.call_args.args[0] == f"{BASE}/banks"
        assert g.call_args.kwargs["params"] == {"scope_branch": "001"}
        assert c.get(f"{BASE}/banks/1010101001/defaults").status_code == 200
        assert g.call_args.args[0] == f"{BASE}/banks/1010101001/defaults"
        # api-python mewajibkan branch_code (= primary_branch session) di defaults
        assert g.call_args.kwargs["params"] == {"scope_branch": "001", "branch_code": "001"}
        c = _client(_ALL)
        c.get(f"{BASE}/banks/1010101001/defaults?branch_code=999")
        assert g.call_args.kwargs["params"] == {"branch_code": "007"}
        c = _client(_SINGLE)
        g.reset_mock()
        c.get(f"{BASE}/banks/a%3Fb%23c/defaults")  # karakter khusus di-quote, tidak mengubah path
        assert g.call_args.args[0] == f"{BASE}/banks/a%3Fb%23c/defaults"


def test_downstream_error_status_relayed():
    err_resp = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x", "details": None}})
    with patch(f"{M}.get_api_python", new=AsyncMock(return_value=err_resp)):
        c = _client()
        r = c.get(f"{BASE}/batches/1")
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


# ── Parse: ekstensi & account_no ─────────────────────────────────────────────

def test_parse_forwards_account_no_file_and_session_scope():
    g, p, mp = _patches()
    with g, p, mp as mp:
        c = _client(_SINGLE)
        files = {"file": ("mutasi.xls", _XLS, "application/vnd.ms-excel")}
        r = c.post(f"{BASE}/parse", data={"account_no": "1010101001", "bank_code": "002",
                                          "branch_code": "999"}, files=files)
        assert r.status_code == 200
        kw = mp.call_args.kwargs
        assert mp.call_args.args[0] == f"{BASE}/parse"
        assert kw["data"] == {"account_no": "1010101001"}  # bank_code/branch dari client tak diteruskan
        assert kw["file_content"] == _XLS and kw["filename"] == "mutasi.xls"
        assert kw["params"] == {"scope_branch": "001", "user_id": "U1", "branch_code": "001"}


def test_parse_accepts_xls_xlsx_csv_and_rejects_others():
    g, p, mp = _patches()
    with g, p, mp as mp:
        c = _client()
        ok = [
            ("a.xls", _XLS, "application/vnd.ms-excel"),
            ("a.xlsx", _XLSX, "application/octet-stream"),
            ("a.CSV", b"a,b\n1,2\n", "text/csv"),
        ]
        for name, data, ct in ok:
            r = c.post(f"{BASE}/parse", data={"account_no": "1"}, files={"file": (name, data, ct)})
            assert r.status_code == 200, (name, r.text)
        n = mp.call_count
        bad = [
            ("a.exe", b"MZ\x90\x00", "application/octet-stream"),
            ("a.pdf", b"%PDF-1.4", "application/pdf"),
            ("noext", b"abc", "text/plain"),
            ("fake.xls", b"not-an-ole-file", "application/vnd.ms-excel"),  # signature salah
        ]
        for name, data, ct in bad:
            r = c.post(f"{BASE}/parse", data={"account_no": "1"}, files={"file": (name, data, ct)})
            assert r.status_code == 415, (name, r.status_code)
            assert r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
        assert mp.call_count == n  # tidak ada yang diteruskan


def test_parse_rejects_oversize_and_empty_and_missing_account():
    from app.services import upload as upload_mod
    g, p, mp = _patches()
    with g, p, mp as mp:
        c = _client()
        with patch.object(upload_mod.settings, "upload_max_bytes", 50):
            r = c.post(f"{BASE}/parse", data={"account_no": "1"},
                       files={"file": ("a.xls", _XLS, "application/vnd.ms-excel")})
            assert r.status_code == 413
        r = c.post(f"{BASE}/parse", data={"account_no": "1"},
                   files={"file": ("a.csv", b"", "text/csv")})
        assert r.status_code == 422
        r = c.post(f"{BASE}/parse", data={"account_no": "   "},
                   files={"file": ("a.xls", _XLS, "application/vnd.ms-excel")})
        assert r.status_code == 422
        r = c.post(f"{BASE}/parse", files={"file": ("a.xls", _XLS, "application/vnd.ms-excel")})
        assert r.status_code == 422
        mp.assert_not_called()
