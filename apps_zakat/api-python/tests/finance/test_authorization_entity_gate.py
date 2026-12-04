"""Gate approver per-entity (grup FUND-011) di core otorisasi zakat — tanpa Postgres.

BFF mengirim `deny_entity_type` (entity yang TIDAK boleh diputuskan user itu). Ditegakkan
di dalam transaksi yang mengunci baris submission. Regresi: entity finance (tidak ada di
daftar deny) harus berperilaku persis seperti sebelumnya, dengan atau tanpa daftar deny.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.modules.finance.monitoring.authorization import router as auth_router
from app.modules.finance.monitoring.authorization import service

SVC = "app.modules.finance.monitoring.authorization.service"
DENY = ["donor_individual", "donor_corporate"]


@asynccontextmanager
async def _tx():
    yield object()


def _sub(entity_type: str, status: str = "PENDING") -> dict:
    return {
        "id": 1, "entity_type": entity_type, "status": status, "submitted_by": "MAKER",
        "branch_code": "001", "payload": {"x": 1}, "level_current": 1, "level_required": 1,
        "dispatched_at": None,
    }


def _repo_patches(sub: dict):
    return {
        "transaction": patch(f"{SVC}.repo.transaction", _tx),
        "lock": patch(f"{SVC}.repo.lock_submission", AsyncMock(return_value=sub)),
        "round": patch(f"{SVC}.repo.has_approved_in_current_round_tx", AsyncMock(return_value=False)),
        "log": patch(f"{SVC}.repo.insert_approval_log_tx", AsyncMock(return_value=1)),
        "transition": patch(f"{SVC}.repo.transition_status", AsyncMock(return_value=True)),
        "authorize": patch(f"{SVC}.repo.authorize_tx", AsyncMock(return_value=True)),
    }


async def _approve(entity_type, deny, approver="SPV"):
    ps = _repo_patches(_sub(entity_type))
    started = {k: p.start() for k, p in ps.items()}
    try:
        with patch.dict(f"{SVC}._DISPATCHERS", {entity_type: AsyncMock()}):
            try:
                return await service.start_approve(1, approver, "single", None, deny_entity_types=deny), started
            except HTTPException as e:
                return e, started
    finally:
        for p in reversed(list(ps.values())):
            p.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", DENY)
async def test_denied_entity_cannot_be_approved_and_leaves_no_trace(entity):
    res, m = await _approve(entity, DENY)
    assert isinstance(res, HTTPException) and res.status_code == 403
    m["log"].assert_not_called()          # tidak ada approval log
    m["transition"].assert_not_called()   # tidak pernah PROCESSING
    m["authorize"].assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", ["penghimpunan", "penyaluran", "bank", "budget_owner", "budget_update"])
@pytest.mark.parametrize("deny", [None, [], DENY])
async def test_finance_entities_unaffected_by_deny_list(entity, deny):
    """Regresi: entity finance tetap bisa di-approve (→ PROCESSING) walau ada daftar deny fund."""
    res, m = await _approve(entity, deny)
    assert not isinstance(res, HTTPException), res
    assert res["status"] == "PROCESSING" and res["needs_dispatch"] is True
    m["log"].assert_awaited_once()


@pytest.mark.asyncio
async def test_donor_approvable_without_deny_list_and_by_approver():
    """Approver sah (SPVPHP → BFF tidak mengirim deny) tetap lolos; maker≠checker tetap berlaku."""
    res, _ = await _approve("donor_individual", None, approver="SPVPHP")
    assert res["status"] == "PROCESSING"
    res, _ = await _approve("donor_individual", None, approver="maker")  # pembuat sendiri
    assert isinstance(res, HTTPException) and res.status_code == 403


@pytest.mark.asyncio
async def test_reject_gate_per_entity():
    ps = _repo_patches(_sub("donor_corporate"))
    started = {k: p.start() for k, p in ps.items()}
    try:
        with pytest.raises(HTTPException) as ei:
            await service.reject(1, "SPVACC", "alasan", deny_entity_types=DENY)
        assert ei.value.status_code == 403
        started["transition"].assert_not_called()
        # tanpa deny → tolak berjalan (perilaku lama)
        out = await service.reject(1, "SPVPHP", "alasan")
        assert out["status"] == "REJECTED"
    finally:
        for p in reversed(list(ps.values())):
            p.stop()


@pytest.mark.asyncio
async def test_reject_finance_entity_unaffected_by_deny_list():
    ps = _repo_patches(_sub("penghimpunan"))
    for p in ps.values():
        p.start()
    try:
        assert (await service.reject(1, "SPVACC", "alasan", deny_entity_types=DENY))["status"] == "REJECTED"
    finally:
        for p in reversed(list(ps.values())):
            p.stop()


@pytest.mark.asyncio
async def test_bulk_approve_reports_denied_per_item():
    subs = {1: _sub("donor_individual"), 2: _sub("penghimpunan")}
    subs[2]["id"] = 2

    async def lock(conn, sid):
        return subs[sid]

    ps = _repo_patches(subs[1])
    ps["lock"] = patch(f"{SVC}.repo.lock_submission", lock)
    for p in ps.values():
        p.start()
    try:
        with patch.dict(f"{SVC}._DISPATCHERS", {"penghimpunan": AsyncMock(), "donor_individual": AsyncMock()}):
            res = await service.bulk_approve([1, 2], "SPVACC", "single", deny_entity_types=DENY)
    finally:
        for p in reversed(list(ps.values())):
            p.stop()
    assert res[0]["id"] == 1 and "berwenang" in res[0]["error"] and res[0]["needs_dispatch"] is False
    assert res[1]["id"] == 2 and res[1]["status"] == "PROCESSING"


# ── Router meneruskan deny_entity_type (query berulang) ──────────────────────


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api")
    return TestClient(app)


def test_router_forwards_deny_entity_type_for_approve_and_reject():
    approve = AsyncMock(return_value={"id": 1, "status": "AUTHORIZED", "needs_dispatch": False})
    reject = AsyncMock(return_value={"id": 1, "status": "REJECTED"})
    base = "/api/finance/monitoring/authorization"
    with patch.object(auth_router.service, "start_approve", approve), \
         patch.object(auth_router.service, "reject", reject):
        c = _client()
        r = c.post(f"{base}/submission/1/approve?authorizer_id=SPV&deny_entity_type=donor_individual&deny_entity_type=donor_corporate", json={})
        assert r.status_code == 200
        assert approve.await_args.kwargs["deny_entity_types"] == DENY
        r = c.post(f"{base}/submission/1/reject?authorizer_id=SPV&deny_entity_type=donor_individual", json={"notes": "x"})
        assert r.status_code == 200
        assert reject.await_args.kwargs["deny_entity_types"] == ["donor_individual"]
        # tanpa param → None (perilaku lama)
        c.post(f"{base}/submission/1/approve?authorizer_id=SPV", json={})
        assert approve.await_args.kwargs["deny_entity_types"] is None


def test_router_denied_entity_returns_403_envelope():
    base = "/api/finance/monitoring/authorization"
    c = _client()
    ps = _repo_patches(_sub("donor_individual"))
    for p in ps.values():
        p.start()
    try:
        with patch.object(auth_router, "_out_of_scope", AsyncMock(return_value=False)):
            r = c.post(f"{base}/submission/1/approve?authorizer_id=SPVACC&deny_entity_type=donor_individual", json={})
    finally:
        for p in reversed(list(ps.values())):
            p.stop()
    assert r.status_code == 403


# ── Allow-list (approver fund tanpa hak approver finance, mis. SPVPHP) ───────

FINANCE = ["penghimpunan", "penyaluran", "bank", "budget_owner", "budget_update"]


async def _approve_allow(entity_type, allow):
    ps = _repo_patches(_sub(entity_type))
    started = {k: p.start() for k, p in ps.items()}
    try:
        with patch.dict(f"{SVC}._DISPATCHERS", {entity_type: AsyncMock()}):
            try:
                return await service.start_approve(1, "SPVPHP", "single", None, allow_entity_types=allow), started
            except HTTPException as e:
                return e, started
    finally:
        for p in reversed(list(ps.values())):
            p.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", FINANCE + ["entity_tak_dikenal"])
async def test_allow_list_rejects_finance_and_unknown_entities_fail_closed(entity):
    res, m = await _approve_allow(entity, DENY)
    assert isinstance(res, HTTPException) and res.status_code == 403
    m["log"].assert_not_called()
    m["transition"].assert_not_called()
    m["authorize"].assert_not_called()


@pytest.mark.asyncio
async def test_empty_allow_list_rejects_everything():
    res, _ = await _approve_allow("donor_individual", [])
    assert isinstance(res, HTTPException) and res.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", DENY)
async def test_allow_list_permits_listed_donor_entities(entity):
    res, m = await _approve_allow(entity, DENY)
    assert not isinstance(res, HTTPException)
    m["log"].assert_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", FINANCE)
async def test_reject_with_allow_list_blocks_finance_entities(entity):
    ps = _repo_patches(_sub(entity))
    started = {k: p.start() for k, p in ps.items()}
    try:
        with pytest.raises(HTTPException) as ei:
            await service.reject(1, "SPVPHP", "x", allow_entity_types=DENY)
        assert ei.value.status_code == 403
        started["transition"].assert_not_called()
    finally:
        for p in reversed(list(ps.values())):
            p.stop()


@pytest.mark.asyncio
async def test_spvacc_regression_finance_ok_donor_denied():
    """SPVACC/SPVKEU (deny list donor, tanpa allow): finance tetap jalan, donor ditolak."""
    for entity in FINANCE:
        res, _ = await _approve(entity, DENY, approver="SPVACC")
        assert not isinstance(res, HTTPException), entity
    for entity in DENY:
        res, _ = await _approve(entity, DENY, approver="SPVACC")
        assert isinstance(res, HTTPException) and res.status_code == 403


def test_router_forwards_allow_and_include_entity_type():
    approve = AsyncMock(return_value={"id": 1, "status": "AUTHORIZED", "needs_dispatch": False})
    base = "/api/finance/monitoring/authorization"
    with patch.object(auth_router.service, "start_approve", approve):
        c = _client()
        c.post(f"{base}/submission/1/approve?authorizer_id=SPV&allow_entity_type=donor_individual", json={})
        assert approve.await_args.kwargs["allow_entity_types"] == ["donor_individual"]
        c.post(f"{base}/submission/1/approve?authorizer_id=SPV", json={})
        assert approve.await_args.kwargs["allow_entity_types"] is None


# ── [FUND-MIGRATION 009] entity collection_target (approver SPVADM) ──────────

TARGET = "collection_target"


@pytest.mark.asyncio
async def test_collection_target_denied_for_finance_approver_without_target_menu():
    """SPVACC/SPVKEU (deny list memuat collection_target) tidak bisa approve; tak ada jejak."""
    res, m = await _approve(TARGET, DENY + [TARGET], approver="SPVACC")
    assert isinstance(res, HTTPException) and res.status_code == 403
    m["log"].assert_not_called()
    m["transition"].assert_not_called()
    m["authorize"].assert_not_called()


@pytest.mark.asyncio
async def test_collection_target_approvable_by_target_approver_but_not_maker():
    # SPVADM (BFF tidak mengirim deny untuk entity ini) → PROCESSING; maker sendiri tetap ditolak.
    res, _ = await _approve(TARGET, DENY, approver="SPVADM")
    assert not isinstance(res, HTTPException) and res["status"] == "PROCESSING"
    res, _ = await _approve(TARGET, None, approver="maker")
    assert isinstance(res, HTTPException) and res.status_code == 403


@pytest.mark.asyncio
async def test_collection_target_allow_list_permits_only_when_listed():
    res, m = await _approve_allow(TARGET, [TARGET])
    assert not isinstance(res, HTTPException)
    m["log"].assert_called()
    # approver fund lain (allow-list donor saja, mis. SPVPHP) tidak boleh memutuskan target
    res, m = await _approve_allow(TARGET, DENY)
    assert isinstance(res, HTTPException) and res.status_code == 403
    m["log"].assert_not_called()
    m["transition"].assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", FINANCE)
async def test_finance_entities_blocked_for_target_only_approver(entity):
    res, _ = await _approve_allow(entity, [TARGET])
    assert isinstance(res, HTTPException) and res.status_code == 403
