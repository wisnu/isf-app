"""Unit & integration tests for GA Fixed Assets, Asset Types, Depreciation & GL Posting."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.generalaffair.assets import authorization as ga_auth
from app.modules.generalaffair.assets import gl_posting, repo, service
from app.modules.generalaffair.assets.schema import AssetTypeBody, FixedAssetCreate, FixedAssetUpdate


@asynccontextmanager
async def _fake_tx(conn=None):
    yield conn or MagicMock()


def _client() -> TestClient:
    return TestClient(app)


# ── 1. Schema & O4 Fixes ──────────────────────────────────────────────────────


def test_asset_type_rejects_depreciable_with_zero_months():
    with pytest.raises(ValueError, match="Masa manfaat"):
        AssetTypeBody(
            name="MODEM",
            parent_type_id=6,
            depreciation_months=0,
            is_depreciable="T",
        )


def test_asset_type_allows_non_depreciable_zero_months_and_partial_gl_o6():
    body = AssetTypeBody(
        name="TANAH KANTOR",
        parent_type_id=1,
        depreciation_months=0,
        gl_interfaces=[],
    )
    assert body.is_depreciable == "F"
    assert body.depreciation_months == 0


def test_set_initial_value_day_gt_15_o4_fix():
    state, monthly, next_dt = service.compute_initial_schedule(
        date(2026, 3, 20), Decimal("12000000"), 12, "T"
    )
    assert state == "A"
    assert monthly == Decimal("1000000.00")
    assert next_dt == date(2026, 4, 15)


def test_set_initial_value_day_lte_15():
    state, monthly, next_dt = service.compute_initial_schedule(
        date(2026, 3, 15), Decimal("12000000"), 12, "T"
    )
    assert state == "A"
    assert monthly == Decimal("1000000.00")
    assert next_dt == date(2026, 3, 15)


def test_set_initial_value_non_depreciable_state_n():
    state, monthly, next_dt = service.compute_initial_schedule(
        date(2026, 3, 10), Decimal("500000000"), 0, "F"
    )
    assert state == "N"
    assert monthly == Decimal("0.00")
    assert next_dt is None


def test_fixed_asset_category_k_requires_fund_entity_and_t_clears_it():
    with pytest.raises(ValueError, match="Jenis dana"):
        FixedAssetCreate(
            register_number="REG-001",
            asset_type_id=2,
            name="AMBULANS",
            category="K",
            fund_entity=None,
            register_date=date(2026, 1, 10),
            init_value=Decimal("100000000"),
        )
    t_body = FixedAssetCreate(
        register_number="REG-002",
        asset_type_id=2,
        name="LAPTOP",
        category="T",
        fund_entity=2,
        register_date=date(2026, 1, 10),
        init_value=Decimal("10000000"),
    )
    assert t_body.fund_entity is None


def test_final_month_depreciation_rounding_adjustment():
    # 10,000,000 / 3 = 3,333,333.33 -> month 1 & 2 = 3,333,333.33; month 3 = 3,333,333.34
    m1 = service.compute_depreciation_amount(Decimal("10000000"), Decimal("3333333.33"), 3, 1)
    m3 = service.compute_depreciation_amount(Decimal("10000000"), Decimal("3333333.33"), 3, 3)
    assert m1 == Decimal("3333333.33")
    assert m3 == Decimal("3333333.34")
    assert (m1 * 2 + m3) == Decimal("10000000.00")


# ── 2. Asset Types & Fixed Assets Router / Scope ──────────────────────────────


def test_create_asset_type_allows_land_without_full_gl_and_rejects_na():
    with patch("app.modules.generalaffair.assets.router.ping", AsyncMock(return_value=True)), \
         patch("app.modules.generalaffair.assets.service.transaction", _fake_tx), \
         patch.object(repo, "get_parent_asset_type", AsyncMock(return_value={"asset_type_id": 1, "code": "01"})), \
         patch.object(repo, "get_asset_type_by_name", AsyncMock(return_value=None)), \
         patch.object(repo, "get_valid_coa_map", AsyncMock(return_value={})), \
         patch.object(repo, "insert_asset_type", AsyncMock(return_value=(99, 55))), \
         patch.object(repo, "upsert_gli_members", AsyncMock()) as upsert_m:
        c = _client()
        r = c.post("/api/generalaffair/asset-types", json={
            "name": "Tanah Wakaf",
            "parent_type_id": 1,
            "depreciation_months": 0,
            "gl_interfaces": [],
        })
        assert r.status_code == 201, r.text
        assert r.json()["data"]["asset_type_id"] == 99
        assert len(upsert_m.await_args.args[2]) == 9

        # 'NA' rejected
        r2 = c.post("/api/generalaffair/asset-types", json={
            "name": "Tanah Wakaf 2",
            "parent_type_id": 1,
            "depreciation_months": 0,
            "gl_interfaces": [{"code": "COST_K_WA", "account_code": "NA"}],
        })
        assert r2.status_code == 400


def test_get_asset_cross_branch_returns_404():
    with patch("app.modules.generalaffair.assets.router.ping", AsyncMock(return_value=True)), \
         patch("app.modules.generalaffair.assets.router.in_scope", AsyncMock(return_value=False)):
        r = _client().get("/api/generalaffair/assets/42?scope_branch=001")
    assert r.status_code == 404


def test_put_asset_o2_hybrid_direct_vs_otorisasi():
    existing = {
        "asset_id": 10,
        "branch_code": "001",
        "init_value": 12000000.0,
        "book_value": 10000000.0,
        "depreciation_value": 1000000.0,
        "depreciation_sequence": 2,
        "depreciation_state": "A",
        "asset_type_id": 5,
        "register_date": "2026-01-10",
        "last_depr_date": "2026-02-15",
        "next_depr_date": "2026-03-15",
        "status": "1",
        "retire_date": None,
        "retire_reason": None,
        "retire_description": None,
    }
    base_payload = {
        "register_number": "INV-010",
        "asset_type_id": 5,
        "name": "LAPTOP DELL",
        "category": "T",
        "register_date": "2026-01-10",
        "init_value": 12000000,
        "is_insured": "F",
        "status": "1",
        "user_id": "GA1",
    }

    with patch("app.modules.generalaffair.assets.router.ping", AsyncMock(return_value=True)), \
         patch("app.modules.generalaffair.assets.router.in_scope", AsyncMock(return_value=True)), \
         patch("app.modules.generalaffair.assets.service.get_asset_detail", AsyncMock(return_value=existing)), \
         patch("app.modules.generalaffair.assets.service.update_asset_direct", AsyncMock(return_value={"asset_id": 10})) as direct_m, \
         patch.object(auth_svc, "save_and_submit", AsyncMock(return_value={"submission_id": 88, "status": "PENDING"})) as submit_m:
        c = _client()
        # 1) Non-financial edit -> direct 200
        r1 = c.put("/api/generalaffair/assets/10?scope_branch=001", json=base_payload)
        assert r1.status_code == 200
        assert r1.json()["data"]["requires_approval"] is False
        direct_m.assert_awaited_once()
        submit_m.assert_not_called()

        # 2) Change init_value -> 202 via otorisasi ga_asset_mutation
        submit_m.reset_mock()
        r2 = c.put("/api/generalaffair/assets/10?scope_branch=001", json={**base_payload, "init_value": 15000000})
        assert r2.status_code == 202
        assert r2.json()["data"]["requires_approval"] is True
        assert submit_m.await_args.kwargs["entity_type"] == "ga_asset_mutation"

        # 3) Retire asset (status='2') -> 202 via otorisasi ga_asset_mutation
        submit_m.reset_mock()
        r3 = c.put("/api/generalaffair/assets/10?scope_branch=001", json={
            **base_payload,
            "status": "2",
            "retire_date": "2026-03-01",
            "retire_reason": "3",
        })
        assert r3.status_code == 202
        assert submit_m.await_args.kwargs["payload"]["action"] == "retire"


# ── 3. Depreciation Calculation, O6/O7 Guards & B12 Server Recalculation ──────


@pytest.mark.asyncio
async def test_depreciation_calculation_rejects_na_gl_and_closed_period():
    asset = {
        "asset_id": 7,
        "register_number": "A-007",
        "asset_name": "MOBIL WAKAF",
        "branch_code": "001",
        "depreciation_sequence": 0,
        "depreciation_accum_value": Decimal("0"),
        "depreciation_state": "A",
        "asset_type_id": 10,
        "category": "K",
        "fund_entity": 4,
        "model": "AVANZA",
        "init_value": Decimal("12000000"),
        "book_value": Decimal("12000000"),
        "depreciation_value": Decimal("1000000"),
        "next_depr_date": date(2026, 1, 15),
        "last_depr_date": None,
        "status": "1",
        "retire_date": None,
        "asset_type_name": "KENDARAAN",
        "depreciation_months": 12,
        "is_depreciable": "T",
        "gli_container_id": 5,
    }
    gli_na = {
        5: {
            "DEPR_K": {"accountcode": "120402", "accountname": "AKUM"},
            "COST_K_WA": {"accountcode": "NA", "accountname": "NA"},
        }
    }
    with patch.object(repo, "get_active_accounting_day", AsyncMock(return_value={
             "datevalue": date(2026, 1, 1), "periode_code": 1, "fl_accountingperiode": 1, "fl_accountingyear": "2026"
         })), \
         patch.object(repo, "get_accounting_year", AsyncMock(return_value={"periode_code": "2026", "periode_status": "A"})), \
         patch.object(repo, "list_depreciable_assets", AsyncMock(return_value=[asset])), \
         patch.object(repo, "get_gli_members_by_containers", AsyncMock(return_value=gli_na)), \
         patch.object(repo, "get_existing_depr_periods", AsyncMock(return_value=set())), \
         patch.object(repo, "get_valid_coa_map", AsyncMock(return_value={})), \
         patch.object(repo, "get_account_instances", AsyncMock(return_value={})):
        with pytest.raises(ValueError, match="NA"):
            await service.calculate_depreciation_schedule(
                "001", 2026, today=date(2026, 2, 20), strict=True
            )

    # Closed accounting period (tx_date 2026-01-15 <= active 2026-02-01 - 1 day) -> rejected
    gli_ok = {
        5: {
            "DEPR_K": {"accountcode": "120402", "accountname": "AKUM"},
            "COST_K_WA": {"accountcode": "530701", "accountname": "BIAYA WAKAF"},
        }
    }
    with patch.object(repo, "get_active_accounting_day", AsyncMock(return_value={
             "datevalue": date(2026, 2, 1), "periode_code": 2, "fl_accountingperiode": 2, "fl_accountingyear": "2026"
         })), \
         patch.object(repo, "get_accounting_year", AsyncMock(return_value={"periode_code": "2026", "periode_status": "A"})), \
         patch.object(repo, "list_depreciable_assets", AsyncMock(return_value=[asset])), \
         patch.object(repo, "get_gli_members_by_containers", AsyncMock(return_value=gli_ok)), \
         patch.object(repo, "get_existing_depr_periods", AsyncMock(return_value=set())):
        with pytest.raises(ValueError, match="tutup buku"):
            await service.calculate_depreciation_schedule(
                "001", 2026, today=date(2026, 2, 20), strict=True
            )


def test_submit_depreciation_ignores_client_amounts_b12():
    with patch("app.modules.generalaffair.assets.router.ping", AsyncMock(return_value=True)), \
         patch.object(auth_svc, "save_and_submit", AsyncMock(return_value={"submission_id": 55, "status": "PENDING"})) as m:
        r = _client().post("/api/generalaffair/assets/depreciation", json={
            "year": 2026,
            "branch_code": "001",
            "user_id": "GA1",
            "rows": [{"amount": 1}],
            "total_amount": 1,
        })
    assert r.status_code == 202
    assert m.await_args.kwargs["payload"] == {"year": 2026, "branch_code": "001"}


# ── 4. GL Posting GT + accountinstance_id + isposted='T' ─────────────────────


@pytest.mark.asyncio
async def test_post_depreciation_gl_writes_balanced_gt_with_accountinstance():
    from tests.accounting_fakes import (
        JI_CREDIT, JI_DEBIT, JI_GL, JI_INSTANCE, JI_NILAI_KURS, JI_SOURCE_CLASS, standard_ledger,
    )
    conn = standard_ledger(
        active=date(2026, 1, 2),
        rules=[('fetchrow', 'FROM transaction.transactionbatch', {"batchid": 777})],
        nextvals=[1001, 500, 501, 2001, 3001, 4001, 9001, 9002],
    )

    core_tx_id, tx_no = await gl_posting.post_depreciation_gl(
        conn,
        branch_code="001",
        tx_date=date(2026, 1, 15),
        process_date=date(2026, 1, 20),
        amount=Decimal("250000.00"),
        description="Penyusutan LAPTOP",
        reference_no="20261.001.0000001",
        depr_cost_account="510121",
        depr_cost_name="BIAYA PENYUSUTAN",
        depr_account="120203",
        depr_account_name="AKUM PENYUSUTAN",
        maker_user_id="GA1",
        approver_user_id="SPVGA1",
    )
    assert core_tx_id == 1001
    assert tx_no == "GT-2026-001-0000500"

    sqls = [sql for kind, sql, _ in conn.calls if kind == "execute"]
    assert any("INSERT INTO transaction.transaction " in s and "'GT'" in s and "'T'" in s for s in sqls)
    assert any("INSERT INTO transaction.externaltransaction" in s and "'ADM'" in s for s in sqls)
    assert any("INSERT INTO transaction.transhistoryofchanges" in s for s in sqls)
    assert any("INSERT INTO transaction.journalblock" in s for s in sqls)

    hdr = conn.executes("INSERT INTO transaction.journal\n")
    assert len(hdr) == 1 and hdr[0][1] == "GT"
    # periode jurnal dari tanggal transaksi (15-01-2026), bukan hari aktif
    assert hdr[0][-3:] == (15, 1, "2026")

    ji = conn.journal_items()
    assert len(ji) == 2
    assert (ji[0][JI_GL], ji[0][JI_DEBIT], ji[0][JI_CREDIT]) == ("510121", Decimal("250000.00"), Decimal("0"))
    assert (ji[1][JI_GL], ji[1][JI_DEBIT], ji[1][JI_CREDIT]) == ("120203", Decimal("0"), Decimal("250000.00"))
    assert ji[0][JI_INSTANCE] == conn.instances[("510121", "001", "IDR")]
    assert ji[1][JI_INSTANCE] == conn.instances[("120203", "001", "IDR")]
    assert all(r[JI_NILAI_KURS] == 1 and r[JI_SOURCE_CLASS] == "GLTransactionItem" for r in ji)


@pytest.mark.asyncio
async def test_post_depreciation_gl_closed_date_rejected_before_write():
    from app.shared.accounting import PeriodClosedError
    from tests.accounting_fakes import standard_ledger
    conn = standard_ledger(active=date(2026, 2, 1))
    with pytest.raises(PeriodClosedError, match="15-01-2026 sudah ditutup"):
        await gl_posting.post_depreciation_gl(
            conn, branch_code="001", tx_date=date(2026, 1, 15), process_date=date(2026, 2, 1),
            amount=Decimal("1"), description="x", reference_no="r",
            depr_cost_account="510121", depr_cost_name="B", depr_account="120203",
            depr_account_name="A", maker_user_id="GA1", approver_user_id="SPVGA1",
        )
    assert not conn.wrote_anything()


# ── 5. Hold Guard, Canonicalization & Zero Bypass Limit ───────────────────────


def test_ga_entities_registered_in_hold_guards_and_not_in_limit_bypass():
    assert "ga_asset_depreciation" in auth_svc.HOLD_GUARDED_ENTITIES
    assert "ga_asset_mutation" in auth_svc.HOLD_GUARDED_ENTITIES
    assert "ga_asset_depreciation" not in auth_svc.ENTITY_TRANSACTION_CODE
    assert "ga_asset_mutation" not in auth_svc.ENTITY_TRANSACTION_CODE


@pytest.mark.asyncio
async def test_hold_guard_canonicalizes_and_rejects_409():
    payload = {"asset_id": "05", "before": {"init_value": 1}, "register_number": "R-5",
               "asset_type_id": 2, "name": "AC", "category": "T",
               "register_date": "2026-01-01", "init_value": 5000000, "status": "2",
               "retire_date": "2026-02-01", "retire_reason": "3"}
    existing_asset = {
        "asset_id": 5, "branch_code": "001", "init_value": 3000000.0, "status": "1"
    }
    with patch("app.modules.generalaffair.assets.authorization.transaction", _fake_tx), \
         patch.object(repo, "get_asset_by_id", AsyncMock(return_value=existing_asset)), \
         patch.object(repo, "exists_register_number", AsyncMock(return_value=False)), \
         patch.object(ga_auth, "_pending_mutation", AsyncMock(return_value={"id": 99})) as pend_m:
        with pytest.raises(Exception) as ei:
            async with ga_auth.mutation_submit_guard(payload, "001"):
                pass
    assert ei.value.status_code == 409
    assert payload["asset_id"] == 5
    assert "before" not in payload
    assert pend_m.await_args.args[1] == 5

    # Depreciation hold guard 409
    conn = MagicMock()
    conn.execute = AsyncMock()
    with patch("app.modules.generalaffair.assets.authorization.transaction", lambda: _fake_tx(conn)), \
         patch.object(ga_auth, "_pending_depreciation", AsyncMock(return_value={"id": 100})):
        with pytest.raises(Exception) as ei2:
            async with ga_auth.depreciation_submit_guard({"year": "2026"}, " 001 "):
                pass
    assert ei2.value.status_code == 409


# ── 6. SQLi / LIKE Escaping ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_like_wildcards_escaped_and_parameterized():
    with patch.object(repo, "_fetch_one", AsyncMock(return_value={"cnt": 0})) as one_m, \
         patch.object(repo, "_fetch_all", AsyncMock(return_value=[])) as all_m:
        await repo.list_assets(search="100%_'; DROP TABLE--", branch_code="001")
    sql = all_m.await_args.args[0]
    params = all_m.await_args.args[1:]
    assert "DROP TABLE" not in sql
    assert "ESCAPE '\\'" in sql
    assert params[1] == "%100\\%\\_'; drop table--%"
    assert one_m.await_args.args[2] == "%100\\%\\_'; drop table--%"


# ── 7. Approver Gate (SPVGA allowed, SPVACC denied, maker != checker) ─────────


@pytest.mark.asyncio
async def test_ga_entity_approver_gate_spvga_vs_spvacc_and_self_approve():
    sub = {
        "id": 12,
        "entity_type": "ga_asset_depreciation",
        "status": "PENDING",
        "submitted_by": "GA1",
        "branch_code": "001",
        "payload": {"year": 2026, "branch_code": "001"},
        "level_current": 1,
        "level_required": 1,
        "dispatched_at": None,
    }
    svc_mod = "app.modules.finance.monitoring.authorization.service"
    with patch(f"{svc_mod}.repo.transaction", _fake_tx), \
         patch(f"{svc_mod}.repo.lock_submission", AsyncMock(return_value=sub)), \
         patch(f"{svc_mod}.repo.has_approved_in_current_round_tx", AsyncMock(return_value=False)), \
         patch(f"{svc_mod}.repo.insert_approval_log_tx", AsyncMock(return_value=1)), \
         patch(f"{svc_mod}.repo.transition_status", AsyncMock(return_value=True)), \
         patch.dict(f"{svc_mod}._DISPATCHERS", {"ga_asset_depreciation": AsyncMock()}):
        # SPVACC with deny list containing ga_asset_depreciation -> 403
        with pytest.raises(Exception) as ei1:
            await auth_svc.start_approve(
                12, "SPVACC", "single", None, deny_entity_types=["ga_asset_depreciation"]
            )
        assert ei1.value.status_code == 403

        # Maker == checker -> 403
        with pytest.raises(Exception) as ei2:
            await auth_svc.start_approve(
                12, "ga1", "single", None, allow_entity_types=["ga_asset_depreciation"]
            )
        assert ei2.value.status_code == 403

        # SPVGA with allow_entity_types -> PROCESSING
        res = await auth_svc.start_approve(
            12, "SPVGA1", "single", None, allow_entity_types=["ga_asset_depreciation", "ga_asset_mutation"]
        )
        assert res["status"] == "PROCESSING" and res["needs_dispatch"] is True


@pytest.mark.asyncio
async def test_submit_for_auth_persists_guard_recomputed_depreciation_payload():
    spoofed_sub = {
        "id": 99,
        "entity_type": "ga_asset_depreciation",
        "status": "DRAFT",
        "submitted_by": "GA1",
        "branch_code": "001",
        "payload": {
            "year": 2026,
            "summary": {"total_assets": 1, "total_transactions": 1, "total_amount": 1000},
            "preview_rows": [{"asset_id": 1, "amount": 1000}],
        },
    }
    server_calc = {
        "summary": {"total_assets": 2, "total_transactions": 4, "total_amount": 5000000},
        "rows": [{"asset_id": 10, "amount": 2500000}],
    }
    conn = MagicMock()
    conn.execute = AsyncMock()
    svc_mod = "app.modules.finance.monitoring.authorization.service"
    auth_mod = "app.modules.generalaffair.assets.authorization"
    submit_m = AsyncMock(return_value=True)
    with patch(f"{svc_mod}.repo.get_submission", AsyncMock(return_value=spoofed_sub)), \
         patch(f"{svc_mod}.repo.submit_submission", submit_m), \
         patch.dict(auth_svc._DISPATCHERS, {"ga_asset_depreciation": AsyncMock()}), \
         patch(f"{auth_mod}.transaction", lambda: _fake_tx(conn)), \
         patch(f"{auth_mod}._pending_depreciation", AsyncMock(return_value=None)), \
         patch(f"{auth_mod}.service.calculate_depreciation_schedule", AsyncMock(return_value=server_calc)):
        res = await auth_svc.submit_for_auth(99, "GA1")
        assert res == {"id": 99, "status": "PENDING"}
        persisted = submit_m.await_args.kwargs["payload"]
        assert persisted["summary"] == server_calc["summary"]
        assert persisted["preview_rows"] == server_calc["rows"]
