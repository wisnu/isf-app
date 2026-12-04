"""Celah terbuka putaran 5 (branch `fix/open-gaps`) — tanpa Postgres / api-python.

1. Lookup donatur penghimpunan: FE `q` → api-python `search` + `scope_branch` dari session;
   `branch`/`branch_code` client tidak diteruskan.
2. `POST /api/fundraising/bsz` meneruskan `scope_branch` (single-branch) ke api-python.
3. Histori transaksi: `is_spv` & `user_id` SELALU dari session (SPV = role `SPVKEU` atau `SPVACC`);
   nilai client diabaikan. Export memakai path api-python yang benar.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_branch_scoping_distribution import ALL, SINGLE, _client, calls  # noqa: F401
from tests.test_branch_scoping_finance import _ALL, _SINGLE, _run
from tests.test_security_hardening import _full_client

# ── 1. lookup donatur penghimpunan ───────────────────────────────────────────

_FC_DONOR = "/api/finance/transaction/fund-collection/lookup/donor"


@pytest.mark.parametrize("qs", ["?q=ab", "?q=ab&branch=009&branch_code=009&scope_branch=009"])
def test_fund_collection_lookup_donor_single_branch_scoped(qs):
    r, cs = _run(_SINGLE, "GET", _FC_DONOR + qs, None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["url"] == "/api/finance/transaction/fund-collection/lookup/donor"
    assert call["params"] == {"scope_branch": "001", "search": "ab"}


def test_fund_collection_lookup_donor_all_access_unscoped():
    # FE memanggil `?q=` (kosong) saat form dibuka.
    r, cs = _run(_ALL, "GET", _FC_DONOR + "?q=&branch=009", None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["params"] == {"search": ""}


# ── 2. BSZ create ────────────────────────────────────────────────────────────

_BSZ_BODY = {
    "donor_id": 2, "period_begin": "2026-01-01", "period_end": "2026-12-31",
    "items": [], "transactions": [{"transaction_item_id": 11, "zakah_object": "X"}],
}


def test_bsz_create_single_branch_sends_scope(calls):
    r = _client(SINGLE).post("/api/fundraising/bsz", json=_BSZ_BODY)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == "/api/fundraising/bsz"
    assert got["params"]["scope_branch"] == "001"
    assert got["body"]["donor_id"] == 2


def test_bsz_create_all_access_no_scope(calls):
    r = _client(ALL).post("/api/fundraising/bsz", json=_BSZ_BODY)
    assert r.status_code == 200, r.text
    assert "scope_branch" not in calls[-1]["params"]


# ── 3. histori transaksi: identitas & SPV dari session ───────────────────────

_TH = "/api/finance/inquiry/transaction-history"
_SPOOF = "&is_spv=true&user_id=HADI&branch=009"
_SPV = {**_SINGLE, "user_id": "S1", "roles": ["SPVKEU"]}
_SPV_ALL = {**_ALL, "user_id": "S2", "roles": ["ACC", "SPVKEU"]}


@pytest.mark.parametrize("session,is_spv,branch", [
    (_SINGLE, "false", "001"),
    (_ALL, "false", None),
    (_SPV, "true", "001"),
    (_SPV_ALL, "true", None),
], ids=["single", "all", "spv-single", "spv-all"])
def test_search_identity_from_session_ignores_client(session, is_spv, branch):
    r, cs = _run(session, "GET", f"{_TH}/search?begin=2026-01-01&end=2026-01-31{_SPOOF}", None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["url"] == f"{_TH}/search"
    p = call["params"]
    assert p["is_spv"] == is_spv
    assert p["user_id"] == session["user_id"]
    assert p.get("branch") == branch


def test_export_identity_from_session_and_correct_path():
    r, cs = _run(_SINGLE, "GET", f"{_TH}/search/export.xlsx?begin=2026-01-01&end=2026-01-31{_SPOOF}", None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["url"].endswith(f"{_TH}/search/export.xlsx")
    assert call["params"]["is_spv"] == "false"
    assert call["params"]["user_id"] == "U1"
    assert call["params"]["branch"] == "001"


def _run_body(session, path, body):
    """Tangkap body JSON yang dikirim ke api-python (route mutasi lewat forward_scoped)."""
    rec: list[dict] = []

    async def _req(method, url, **kw):
        rec.append({"url": url, "json": kw.get("json"), "params": kw.get("params") or {}})
        return httpx.Response(200, json={"data": {}, "meta": {}})

    with patch("httpx.AsyncClient.request", new=AsyncMock(side_effect=_req)), \
            patch("app.services.auth.menus_allow", return_value=True):
        r = _full_client([], session).post(path, json=body)
    return r, rec


@pytest.mark.parametrize("action", ["delete", "repost"])
@pytest.mark.parametrize("session,is_spv", [(_SINGLE, False), (_SPV, True)], ids=["user", "spv"])
def test_mutation_identity_from_session_ignores_client(action, session, is_spv):
    spoof = {"user_id": "HADI", "is_spv": True, "branch_code": "009"}
    r, rec = _run_body(session, f"{_TH}/transactions/5/{action}", spoof)
    assert r.status_code == 200, r.text
    (call,) = rec
    assert call["url"].endswith(f"{_TH}/transactions/5/{action}")
    assert call["json"] == {"user_id": session["user_id"], "branch_code": "001", "is_spv": is_spv}
    assert call["params"] == {"scope_branch": "001"}


def test_spv_role_definition():
    from starlette.requests import Request

    from app.modules.finance.inquiry import FINANCE_SPV_ROLES, is_finance_spv

    assert FINANCE_SPV_ROLES == frozenset({"SPVKEU", "SPVACC"})

    def req(roles):
        scope = {"type": "http", "session": {"roles": roles}}
        return Request(scope)

    assert is_finance_spv(req(["SPVKEU"]))
    assert is_finance_spv(req(["acc", "spvkeu"]))
    assert is_finance_spv(req(["spvacc"]))
    assert not is_finance_spv(req(["SPVADM", "ACC"]))
    assert not is_finance_spv(req([]))
