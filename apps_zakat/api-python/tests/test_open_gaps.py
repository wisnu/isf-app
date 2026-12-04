"""Celah terbuka putaran 5 (branch `fix/open-gaps`) — tanpa Postgres.

1. Lookup donatur form penghimpunan (`fund-collection/lookup/donor`) dulu memanggil
   `service.lookup_donor` yang tidak ada (selalu 500). Kini: `search` + `scope_branch`
   (single-branch → `d.branchcode = $n`), respons list datar `DonorOption[]`.
   `branch_code`/`branch` dari client tidak dipakai sebagai filter.
2. `POST /fundraising/bsz`: `donor_id` & `transaction_item_id` di body dicek
   `in_scope(...)` → di luar scope 404 tanpa menyentuh service.
3. Histori transaksi: `user_id` wajib non-kosong (search/export/delete/repost) supaya
   filter inputer non-SPV tidak bisa dilewati dengan `user_id` kosong.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.inquiry.transaction_history import router as th_router
from app.modules.finance.transaction.fund_collection import repo as fc_repo
from app.modules.finance.transaction.fund_collection import router as fc_router
from app.modules.finance.upload.collection import router as upload_router
from app.modules.fundraising.bsz import router as bsz_router

BRANCH = "002"
_DONOR_ROW = {
    "donorid": 7, "donorno": "D-7", "donorname": "ABDUL", "phonenumber": "08", "donortype": "I",
}


def _branch_param(sql: str, args: tuple, column: str):
    m = re.search(re.escape(column) + r" = \$(\d+)", sql)
    return args[int(m.group(1)) - 1] if m else None


def _assert_placeholders(sql: str, args: tuple) -> None:
    assert max((int(n) for n in re.findall(r"\$(\d+)", sql)), default=0) == len(args)


# ── 1. lookup donatur penghimpunan ───────────────────────────────────────────

@pytest.fixture
def donor_db(monkeypatch):
    calls: list[tuple[str, tuple]] = []

    async def fake_fetch_all(sql, *args):
        calls.append((sql, args))
        return [_DONOR_ROW]

    monkeypatch.setattr(fc_repo, "fetch_all", fake_fetch_all)
    app = FastAPI()
    app.include_router(fc_router.router, prefix="/api")
    app.include_router(upload_router.router, prefix="/api")
    return SimpleNamespace(client=TestClient(app), calls=calls)


_FC = "/api/finance/transaction/fund-collection/lookup/donor"
_UP = "/api/finance/fund-collection/lookup/donor"


def test_fund_collection_lookup_donor_single_branch_filtered(donor_db):
    r = donor_db.client.get(_FC, params={"search": "ab", "scope_branch": BRANCH})
    assert r.status_code == 200, r.text
    assert r.json()["data"] == [{
        "donor_id": 7, "donor_no": "D-7", "donor_name": "ABDUL",
        "phone_number": "08", "donor_type": "I",
    }]
    ((sql, args),) = donor_db.calls
    assert "fund.donor" in sql
    assert _branch_param(sql, args, "d.branchcode") == BRANCH
    assert args[0] == "%AB%"
    _assert_placeholders(sql, args)


def test_fund_collection_lookup_donor_all_access_unfiltered(donor_db):
    # `branch_code` client (param lama) tidak dipakai sebagai filter.
    r = donor_db.client.get(_FC, params={"search": "", "branch_code": "009"})
    assert r.status_code == 200, r.text
    ((sql, args),) = donor_db.calls
    assert "branchcode" not in sql
    assert "009" not in args


def test_upload_lookup_donor_uses_scope_not_client_branch(donor_db):
    r = donor_db.client.get(_UP, params={"q": "ab", "branch": "009", "scope_branch": BRANCH})
    assert r.status_code == 200, r.text
    ((sql, args),) = donor_db.calls
    assert _branch_param(sql, args, "d.branchcode") == BRANCH
    assert "009" not in args


# ── 2. BSZ create ────────────────────────────────────────────────────────────

_BSZ_BODY = {
    "donor_id": 1, "period_begin": "2026-01-01", "period_end": "2026-12-31",
    "items": [{"item": 1, "year": 2026, "percentage": 2.5, "basic_value": 100, "zakah_value": 2.5}],
    "transactions": [{"transaction_item_id": 11, "zakah_object": "X"}],
}


@pytest.fixture
def bsz(monkeypatch):
    """`in_scope` palsu: donatur 1 & item transaksi 11 milik BRANCH."""
    checked: list = []
    created: list = []
    owned = {bsz_router.DONOR: {1}, bsz_router.TRANSACTION_ITEM: {11}}

    async def fake_in_scope(entity, entity_id, scope_branch):
        checked.append((entity, entity_id, scope_branch))
        return not scope_branch or (scope_branch == BRANCH and entity_id in owned[entity])

    async def fake_ping():
        return True

    async def fake_create(body):
        created.append(body)
        return SimpleNamespace(model_dump=lambda: {"bsz_id": 99})

    monkeypatch.setattr(bsz_router, "in_scope", fake_in_scope)
    monkeypatch.setattr(bsz_router, "ping", fake_ping)
    monkeypatch.setattr(bsz_router, "create_bsz", fake_create)
    app = FastAPI()
    app.include_router(bsz_router.router, prefix="/api")
    return SimpleNamespace(client=TestClient(app), checked=checked, created=created)


def test_bsz_create_donor_other_branch_404(bsz):
    body = {**_BSZ_BODY, "donor_id": 2}
    r = bsz.client.post("/api/fundraising/bsz", params={"scope_branch": BRANCH}, json=body)
    assert r.status_code == 404, r.text
    assert r.json()["error"]["code"] == "NOT_FOUND"
    assert bsz.checked[0] == (bsz_router.DONOR, 2, BRANCH)
    assert bsz.created == []


def test_bsz_create_transaction_other_branch_404(bsz):
    body = {**_BSZ_BODY, "transactions": [{"transaction_item_id": 12, "zakah_object": "X"}]}
    r = bsz.client.post("/api/fundraising/bsz", params={"scope_branch": BRANCH}, json=body)
    assert r.status_code == 404, r.text
    assert (bsz_router.TRANSACTION_ITEM, 12, BRANCH) in bsz.checked
    assert bsz.created == []


@pytest.mark.parametrize("params", [{"scope_branch": BRANCH}, {}], ids=["single", "all"])
def test_bsz_create_in_scope_ok(bsz, params):
    r = bsz.client.post("/api/fundraising/bsz", params=params, json=_BSZ_BODY)
    assert r.status_code == 200, r.text
    assert len(bsz.created) == 1


# ── 3. histori transaksi: user_id wajib ──────────────────────────────────────

@pytest.fixture
def th(monkeypatch):
    seen: list[dict] = []

    async def fake_search(**kw):
        seen.append(kw)
        return SimpleNamespace(model_dump=lambda: {"rows": []})

    async def fake_ping():
        return True

    monkeypatch.setattr(th_router.service, "search", fake_search)
    monkeypatch.setattr(th_router, "ping", fake_ping)
    app = FastAPI()
    app.include_router(th_router.router, prefix="/api")
    return SimpleNamespace(client=TestClient(app), seen=seen)


_TH = "/api/finance/inquiry/transaction-history"


@pytest.mark.parametrize("extra", [{}, {"user_id": ""}], ids=["missing", "empty"])
def test_transaction_history_search_requires_user_id(th, extra):
    r = th.client.get(f"{_TH}/search", params={"begin": "2026-01-01", "end": "2026-01-31", **extra})
    assert r.status_code == 422, r.text
    assert th.seen == []


def test_transaction_history_search_passes_identity(th):
    r = th.client.get(
        f"{_TH}/search", params={"begin": "2026-01-01", "end": "2026-01-31", "user_id": "RAIS"}
    )
    assert r.status_code == 200, r.text
    assert th.seen[0]["user_id"] == "RAIS"
    assert th.seen[0]["is_spv"] is False


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_transaction_history_mutation_requires_user_id(th, action):
    r = th.client.post(
        f"{_TH}/transactions/5/{action}", json={"user_id": "", "branch_code": "001"}
    )
    assert r.status_code == 422, r.text
