"""BFF hapus anggaran (branch `fix/budget-delete-hold`) → otorisasi `budget_delete`.

`DELETE /api/finance/budget/{id}` → api-python `POST /api/finance/budget/{id}/submit-delete`.
Tanpa body dari client; identitas dari session; single-branch → `scope_branch`. Tidak ada lagi
DELETE langsung ke api-python. 409 `BUDGET_ON_HOLD` diteruskan apa adanya.
"""

from __future__ import annotations

import json

from tests.test_budget_single import _ALL, _client, _mock_internal


def test_delete_submits_budget_delete_with_scope(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(actions=("view", "hapus")).request(
        "DELETE", "/api/finance/budget/5",
        json={"user_id": "EVIL", "branch_code": "009", "budget_id": 99},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "PENDING"
    (req,) = seen
    assert req.method == "POST"
    assert req.url.path == "/api/finance/budget/5/submit-delete"
    assert req.url.params["scope_branch"] == "001"
    assert req.url.params["user_id"] == "U1"
    assert "branch_code" not in req.url.params  # cabang submission = cabang budget (api-python)
    assert json.loads(req.content) == {}  # body client diabaikan


def test_delete_all_access_no_scope(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(actions=("view", "hapus"), session=_ALL).delete("/api/finance/budget/5")
    assert r.status_code == 200, r.text
    assert "scope_branch" not in seen[0].url.params
    assert seen[0].url.params["user_id"] == "U1"


def test_delete_requires_revise_hapus(monkeypatch):
    seen = _mock_internal(monkeypatch)
    r = _client(actions=("view", "tambah", "edit")).delete("/api/finance/budget/5")
    assert r.status_code == 403
    assert seen == []


def test_delete_never_forwards_direct_delete(monkeypatch):
    seen = _mock_internal(monkeypatch)
    _client(actions=("view", "hapus")).delete("/api/finance/budget/5")
    assert all(req.method != "DELETE" for req in seen)


def test_on_hold_409_passthrough(monkeypatch):
    body = {"error": {"code": "BUDGET_ON_HOLD", "message": "Anggaran B1 (id 5) masih memiliki ...",
                      "details": {"budget_ids": [5]}}, "meta": {}}
    _mock_internal(monkeypatch, status=409, body=body)
    r = _client(actions=("view", "hapus")).delete("/api/finance/budget/5")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "BUDGET_ON_HOLD"
    r = _client().put("/api/finance/budget/5", json={"budget_code": "B", "item_group": "G",
                                                     "item_name": "N", "amount": 1})
    assert r.status_code == 409
