"""BFF anggaran tunggal (branch `fix/budget-single`): tambah & edit → otorisasi.

- `POST /api/finance/budget/`        → api-python `POST /api/finance/budget/submit` (entity `budget`)
- `PUT  /api/finance/budget/{id}`    → api-python `POST /api/finance/budget/{id}/submit-edit`
                                        (entity `budget_update`; BUKAN `save-and-submit/{budget_id}`)
Identitas & cabang dari session; body hanya field yang dikenal. Tanpa api-python (mock).
"""

from __future__ import annotations

import json

import httpx

from app.modules.finance import budget as budget_mod
from tests.test_security_hardening import _SINGLE, _full_client

_REVISE = "finance.budget.revise"
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}
_NEW = {"owner_id": 3, "period_id": 170, "budget_code": "B1", "item_group": "G", "item_name": "N",
        "amount": 1500}
_EDIT = {"budget_code": "B2", "item_group": "G2", "item_name": "N2", "amount": 250}


def _client(actions=("view", "tambah", "edit"), session=_SINGLE, menu=_REVISE):
    return _full_client([{"menu_key": menu, "actions": list(actions)}], session)


def _mock_internal(monkeypatch, status=200, body=None):
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(
            status, json=body or {"data": {"submission_id": 9, "status": "PENDING"}, "meta": {}}
        )

    real = budget_mod.internal_client

    def factory(*, timeout: float = 10.0, **kw):
        return real(timeout=timeout, transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(budget_mod, "internal_client", factory)
    return seen


# ── Create ────────────────────────────────────────────────────────────────────


def test_create_submits_budget_entity_with_session_identity(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client().post("/api/finance/budget/", json={**_NEW, "user_id": "EVIL", "inputer_id": "EVIL",
                                                     "entity_type": "bank", "branch_code": "001"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "PENDING"
    (req,) = seen
    assert req.method == "POST"
    assert req.url.path == "/api/finance/budget/submit"
    assert "save-and-submit" not in str(req.url)
    assert req.url.params["user_id"] == "U1"
    assert req.url.params["branch_code"] == "001"
    assert "scope_branch" not in req.url.params
    assert json.loads(req.content) == _NEW  # hanya field yang dikenal


def test_create_single_access_other_branch_denied(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client().post("/api/finance/budget/", json={**_NEW, "branch_code": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert seen == []


def test_create_all_access_chooses_branch(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(session=_ALL).post("/api/finance/budget/", json={**_NEW, "branch_code": "002"})
    assert r.status_code == 200, r.text
    assert seen[0].url.params["branch_code"] == "002"


def test_create_requires_revise_tambah(monkeypatch):
    seen = _mock_internal(monkeypatch)
    assert _client(actions=("view", "edit")).post("/api/finance/budget/", json=_NEW).status_code == 403
    # menu import saja tidak cukup: form Tambah Anggaran ada di halaman Revisi Anggaran
    r = _client(menu="finance.budget.import", actions=("view", "tambah")).post("/api/finance/budget/", json=_NEW)
    assert r.status_code == 403
    assert seen == []


def test_create_passes_validation_error_through(monkeypatch):
    body = {"error": {"code": "VALIDATION_ERROR", "message": "Kode Budget 'B1' sudah ada"}, "meta": {}}
    _mock_internal(monkeypatch, status=422, body=body)
    r = _client().post("/api/finance/budget/", json=_NEW)
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Kode Budget 'B1' sudah ada"


# ── Edit ──────────────────────────────────────────────────────────────────────


def test_edit_submits_budget_update_with_scope(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client().put("/api/finance/budget/5", json={**_EDIT, "owner_id": 1, "period_id": 2,
                                                     "branch_code": "009", "user_id": "EVIL",
                                                     "budget_id": 99})
    assert r.status_code == 200, r.text
    (req,) = seen
    assert req.method == "POST"
    assert req.url.path == "/api/finance/budget/5/submit-edit"
    assert "save-and-submit" not in str(req.url)
    assert req.url.params["scope_branch"] == "001"
    assert req.url.params["user_id"] == "U1"
    assert "branch_code" not in req.url.params  # cabang submission = cabang budget (api-python)
    assert json.loads(req.content) == _EDIT  # budget_id dari path, bukan body


def test_edit_all_access_no_scope(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(session=_ALL).put("/api/finance/budget/5", json=_EDIT)
    assert r.status_code == 200, r.text
    assert "scope_branch" not in seen[0].url.params
    assert seen[0].url.params["user_id"] == "U1"


def test_edit_requires_revise_edit(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(actions=("view", "tambah")).put("/api/finance/budget/5", json=_EDIT)
    assert r.status_code == 403
    assert seen == []


def test_edit_other_branch_404_passthrough(monkeypatch):
    body = {"error": {"code": "NOT_FOUND", "message": "Budget tidak ditemukan"}, "meta": {}}
    _mock_internal(monkeypatch, status=404, body=body)
    r = _client().put("/api/finance/budget/5", json=_EDIT)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
