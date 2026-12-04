"""Otorisasi Donatur Individu/Korporat (grup FUND-011, K2 hybrid) — tanpa Postgres.

Tambah/ubah donatur = submission `donor_individual` / `donor_corporate`; data ditulis hanya
oleh dispatcher setelah disetujui. Yang diuji:
- registry (dispatcher, hold guard, tanpa limit-bypass);
- dispatcher: input_user = maker, cabang dari submission (bukan body), validasi ulang
  (NIP unik), update menegakkan cabang + tidak menimpa status aktif/nonaktif;
- submit guard: pre-validasi 422, hold 409 satu perubahan tertunda per donatur;
- jalur tulis langsung di router dihapus; toggle status tetap langsung + jejak.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import repo as auth_repo
from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.fundraising.donors import authorization as donor_auth
from app.modules.fundraising.donors import router as donor_router
from app.modules.fundraising.donors import service as donor_svc

IND = "donor_individual"
COR = "donor_corporate"


def _ind_payload(**over) -> dict:
    p = {"action": "create", "donor_name": "budi", "branch_code": "999"}
    p.update(over)
    return p


@pytest.fixture
def writes(monkeypatch):
    """Ganti penulis DB donor dengan mock; kembalikan mock-nya."""
    m = {
        "create_individual": AsyncMock(return_value=501),
        "update_individual": AsyncMock(return_value=None),
        "create_corporate": AsyncMock(return_value=601),
        "update_corporate": AsyncMock(return_value=None),
    }
    for name, mock in m.items():
        monkeypatch.setattr(donor_svc, name, mock)
    return m


def _donor_row(monkeypatch, row):
    """`fund.donor` lookup (fetch_one di modul authorization) → row / None."""
    calls: list[tuple] = []

    async def fake_fetch_one(sql, *args, **kw):
        calls.append((sql, args))
        if "FROM fund.donor" in sql:
            return row
        if "otorisasi.submission" in sql:
            return None
        raise AssertionError(sql)

    monkeypatch.setattr(donor_auth, "fetch_one", fake_fetch_one)
    return calls


# ── Registry ──────────────────────────────────────────────────────────────────


def test_dispatchers_registered_and_never_bypass_limit():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS[IND] is donor_auth.create_individual_from_payload
    assert auth_svc._DISPATCHERS[COR] is donor_auth.create_corporate_from_payload
    # tanpa kode transaksi → limit 0 → selalu PENDING
    assert IND not in auth_svc.ENTITY_TRANSACTION_CODE
    assert COR not in auth_svc.ENTITY_TRANSACTION_CODE
    assert {IND, COR} <= auth_svc.HOLD_GUARDED_ENTITIES
    assert {"budget_update", "budget_delete"} <= auth_svc.HOLD_GUARDED_ENTITIES  # tak berubah


@pytest.mark.asyncio
async def test_donor_entity_never_auto_authorized_even_with_huge_limit(monkeypatch):
    """Defense-in-depth: walau user punya limit besar, entity ber-hold tetap PENDING."""
    dispatcher = AsyncMock()
    monkeypatch.setitem(auth_svc._DISPATCHERS, IND, dispatcher)
    monkeypatch.setattr(auth_repo, "submit_submission", AsyncMock(return_value=True))
    res = await auth_svc._decide_and_finalize(
        7, IND, {"action": "create", "items": [{"amount": 1}]}, "MAKER", "001", nilai_limit=10**12,
    )
    assert res["status"] == "PENDING" and res["bypassed_auth"] is False
    dispatcher.assert_not_called()


def test_submit_guard_resolves_per_entity(monkeypatch):
    called: list[str] = []

    @asynccontextmanager
    async def fake_guard(entity_type, payload, branch, exclude):
        called.append(entity_type)
        yield

    monkeypatch.setattr(donor_auth, "_submit_guard", fake_guard)
    assert auth_svc._submit_guard(IND, {}, "001", None) is not None
    assert auth_svc._submit_guard(COR, {}, "001", None) is not None
    # entity finance non-hold tetap nullcontext (perilaku sama)
    import contextlib
    assert isinstance(auth_svc._submit_guard("penghimpunan", {}, "001"), contextlib.nullcontext)


# ── Dispatcher: create ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_individual_sets_input_user_to_maker_and_branch_from_submission(writes):
    donor_id = await donor_auth.create_individual_from_payload(
        _ind_payload(donor_name="budi", branch_code="999"), user_id="MAKER1", branch_code="002",
    )
    assert donor_id == 501
    args, kwargs = writes["create_individual"].call_args
    body = args[0]
    assert kwargs == {"input_user": "MAKER1"}          # maker, bukan approver
    assert body.branch_code == "002"                    # cabang submission, bukan body ('999')
    writes["update_individual"].assert_not_called()


@pytest.mark.asyncio
async def test_create_corporate_sets_input_user_and_branch(writes):
    donor_id = await donor_auth.create_corporate_from_payload(
        {"action": "create", "donor_name": "pt maju", "branch_code": "777"},
        user_id="MAKER2", branch_code="001",
    )
    assert donor_id == 601
    args, kwargs = writes["create_corporate"].call_args
    assert kwargs == {"input_user": "MAKER2"} and args[0].branch_code == "001"


@pytest.mark.asyncio
async def test_default_action_is_create(writes):
    await donor_auth.create_individual_from_payload({"donor_name": "x"}, "M", "001")
    writes["create_individual"].assert_awaited_once()


@pytest.mark.asyncio
async def test_unknown_action_rejected(writes):
    with pytest.raises(ValueError, match="action"):
        await donor_auth.create_individual_from_payload({"action": "delete", "donor_name": "x"}, "M", "001")
    writes["create_individual"].assert_not_called()


@pytest.mark.asyncio
async def test_dispatch_revalidates_duplicate_nip(monkeypatch, writes):
    """Celah legacy: NIP unik hanya dicek saat simpan. Dispatcher mengulang cek."""
    async def fake_fetch_one(sql, *args, **kw):
        return {"donorid": 9}  # NIP sudah dipakai donatur lain

    monkeypatch.setattr(donor_svc, "fetch_one", fake_fetch_one)
    payload = _ind_payload(is_internal_employee="T", work_identity_number="12345")
    with pytest.raises(ValueError, match="NIP 12345 sudah terdaftar"):
        await donor_auth.create_individual_from_payload(payload, "M", "001")
    writes["create_individual"].assert_not_called()


@pytest.mark.asyncio
async def test_dispatch_internal_employee_requires_nip(writes):
    with pytest.raises(ValueError, match="NIP wajib"):
        await donor_auth.create_individual_from_payload(
            _ind_payload(is_internal_employee="T"), "M", "001",
        )
    writes["create_individual"].assert_not_called()


# ── Dispatcher: update ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_update_other_branch_rejected(monkeypatch, writes):
    calls = _donor_row(monkeypatch, None)  # donor tidak ada di cabang submission
    with pytest.raises(ValueError, match="tidak ditemukan di cabang submission"):
        await donor_auth.create_individual_from_payload(
            {"action": "update", "donor_id": 42, "donor_name": "x"}, "M", "002",
        )
    writes["update_individual"].assert_not_called()
    sql, args = calls[0]
    assert "branchcode = $3" in sql and "donortype = $2" in sql
    assert args == (42, "P", "002")


@pytest.mark.asyncio
async def test_update_requires_donor_id(writes):
    with pytest.raises(ValueError, match="donor_id"):
        await donor_auth.create_individual_from_payload({"action": "update", "donor_name": "x"}, "M", "001")


@pytest.mark.asyncio
async def test_update_keeps_current_status_and_uses_submission_branch(monkeypatch, writes):
    _donor_row(monkeypatch, {"donorid": 42, "status": "N"})
    out = await donor_auth.create_corporate_from_payload(
        {"action": "update", "donor_id": 42, "donor_name": "pt", "status": "A", "branch_code": "999",
         "before": {"donor_name": "lama"}},
        "MAKER", "002",
    )
    assert out == 42
    args, _ = writes["update_corporate"].call_args
    assert args[0] == 42
    body = args[1]
    assert body.status == "N"           # status hanya lewat toggle langsung
    assert body.branch_code == "002"
    writes["create_corporate"].assert_not_called()


@pytest.mark.asyncio
async def test_update_individual_revalidates_nip_excluding_self(monkeypatch, writes):
    _donor_row(monkeypatch, {"donorid": 42, "status": "A"})
    seen: dict = {}

    async def fake_service_fetch_one(sql, *args, **kw):
        seen["sql"], seen["args"] = sql, args
        return {"donorid": 99}

    monkeypatch.setattr(donor_svc, "fetch_one", fake_service_fetch_one)
    with pytest.raises(ValueError, match="donatur lain"):
        await donor_auth.create_individual_from_payload(
            {"action": "update", "donor_id": 42, "donor_name": "x",
             "is_internal_employee": "T", "work_identity_number": "777"},
            "M", "001",
        )
    assert "donorid<>$2" in seen["sql"] and seen["args"] == ("777", 42)
    writes["update_individual"].assert_not_called()


# ── Submit guard ──────────────────────────────────────────────────────────────


class _Tx:
    def __init__(self):
        self.entered = 0


def _install_tx(monkeypatch):
    state = _Tx()

    @asynccontextmanager
    async def fake_transaction():
        state.entered += 1
        yield object()

    monkeypatch.setattr(donor_auth, "transaction", fake_transaction)
    return state


@pytest.mark.asyncio
async def test_guard_create_validates_and_touches_no_db(monkeypatch):
    state = _install_tx(monkeypatch)
    async with donor_auth.individual_submit_guard({"action": "create", "donor_name": "ok"}, "001"):
        pass
    assert state.entered == 0  # create: tak ada objek untuk dikunci


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,needle", [
    ({"action": "create", "donor_name": "  "}, "Nama donatur"),
    ({"action": "create"}, ""),                                   # donor_name hilang (pydantic)
    ({"action": "hapus", "donor_name": "x"}, "action"),
    ({"action": "update", "donor_name": "x"}, "donor_id"),
    ({"action": "update", "donor_id": "abc", "donor_name": "x"}, "donor_id"),
])
async def test_guard_prevalidation_returns_422(monkeypatch, payload, needle):
    _install_tx(monkeypatch)
    with pytest.raises(HTTPException) as ei:
        async with donor_auth.individual_submit_guard(payload, "001"):
            pytest.fail("tidak boleh lolos")
    assert ei.value.status_code == 422
    assert needle in str(ei.value.detail)


@pytest.mark.asyncio
async def test_guard_update_donor_not_in_branch_422(monkeypatch):
    _install_tx(monkeypatch)
    _donor_row(monkeypatch, None)
    with pytest.raises(HTTPException) as ei:
        async with donor_auth.corporate_submit_guard(
            {"action": "update", "donor_id": 5, "donor_name": "x"}, "001",
        ):
            pytest.fail("tidak boleh lolos")
    assert ei.value.status_code == 422


@pytest.mark.asyncio
async def test_guard_update_with_pending_submission_409(monkeypatch):
    _install_tx(monkeypatch)
    seen: list[tuple] = []

    async def fake_fetch_one(sql, *args, **kw):
        seen.append((sql, args))
        if "FROM fund.donor" in sql:
            assert "FOR UPDATE" in sql  # baris donor dikunci sebelum cek hold
            return {"donorid": 5, "status": "A"}
        return {"id": 11}  # ada submission PENDING/PROCESSING

    monkeypatch.setattr(donor_auth, "fetch_one", fake_fetch_one)
    with pytest.raises(HTTPException) as ei:
        async with donor_auth.corporate_submit_guard(
            {"action": "update", "donor_id": 5, "donor_name": "x"}, "001",
        ):
            pytest.fail("tidak boleh lolos")
    assert ei.value.status_code == 409 and "menunggu otorisasi" in ei.value.detail
    hold_sql, hold_args = seen[-1]
    assert hold_args[0] == COR and hold_args[2] == "5" and "PENDING" in hold_args[1]


@pytest.mark.asyncio
async def test_guard_update_excludes_own_submission_on_resubmit(monkeypatch):
    """Revisi submission REJECTED milik sendiri tidak dianggap hold."""
    _install_tx(monkeypatch)
    seen: list[tuple] = []

    async def fake_fetch_one(sql, *args, **kw):
        seen.append((sql, args))
        return {"donorid": 5, "status": "A"} if "FROM fund.donor" in sql else None

    monkeypatch.setattr(donor_auth, "fetch_one", fake_fetch_one)
    async with donor_auth.individual_submit_guard(
        {"action": "update", "donor_id": 5, "donor_name": "x"}, "001", exclude_submission_id=33,
    ):
        pass
    sql, args = seen[-1]
    assert "s.id <> $4" in sql and args[-1] == 33


# ── Daftar pending ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_pending_scopes_branch_and_parses_donor_id(monkeypatch):
    seen: dict = {}

    async def fake_fetch_all(sql, *args, **kw):
        seen["sql"], seen["args"] = sql, args
        return [
            {"submission_id": 3, "status": "PENDING", "action": "update", "donor_id": "42", "submitted_at": "t"},
            {"submission_id": 2, "status": "PENDING", "action": None, "donor_id": None, "submitted_at": None},
        ]

    monkeypatch.setattr(donor_auth, "fetch_all", fake_fetch_all)
    rows = await donor_auth.list_pending(IND, scope_branch="002")
    assert "s.branch_code = $3" in seen["sql"] and seen["args"][2] == "002"
    assert rows[0]["donor_id"] == 42 and rows[1]["donor_id"] is None and rows[1]["action"] == "create"


@pytest.mark.asyncio
async def test_list_pending_rejects_other_entity():
    with pytest.raises(ValueError):
        await donor_auth.list_pending("penghimpunan")


# ── Router: tidak ada tulis langsung; toggle tetap langsung ──────────────────


def test_no_direct_create_or_update_routes():
    routes = {(m, r.path) for r in donor_router.router.routes for m in getattr(r, "methods", ())}
    for kind in ("individual", "corporate"):
        assert ("POST", f"/fundraising/donors/{kind}") not in routes
        assert ("PUT", f"/fundraising/donors/{kind}/{{donor_id}}") not in routes
        assert ("PATCH", f"/fundraising/donors/{kind}/{{donor_id}}/status") in routes
        assert ("GET", f"/fundraising/donors/{kind}/pending") in routes


def test_pending_route_declared_before_donor_id_route():
    paths = [r.path for r in donor_router.router.routes]
    assert paths.index("/fundraising/donors/individual/pending") < paths.index("/fundraising/donors/individual/{donor_id}")
    assert paths.index("/fundraising/donors/corporate/pending") < paths.index("/fundraising/donors/corporate/{donor_id}")


@pytest.mark.asyncio
async def test_toggle_status_records_actor_on_deactivate(monkeypatch):
    seen: dict = {}

    async def fake_fetch_one(sql, *args, **kw):
        seen["sql"], seen["args"] = sql, args
        return {"donorid": 1}

    monkeypatch.setattr(donor_svc, "fetch_one", fake_fetch_one)
    await donor_svc.toggle_status(1, "N", "SPV1")
    assert seen["args"] == ("N", 1, "SPV1") and "nonactiveuser" in seen["sql"]
    with pytest.raises(ValueError):
        await donor_svc.toggle_status(1, "X", "SPV1")


@pytest.mark.asyncio
async def test_create_individual_passes_input_user_to_insert(monkeypatch):
    """INSERT fund.donor membawa input_user (maker) — bukan NULL."""
    class Conn:
        def __init__(self):
            self.stmts: list[tuple[str, tuple]] = []

        def transaction(self):
            @asynccontextmanager
            async def tx():
                yield

            return tx()

        async def execute(self, sql, *args):
            self.stmts.append((sql, args))
            return "OK 1"

        async def fetch(self, *a):
            return []

        async def fetchrow(self, *a):
            return {"last_id": 1}

        async def fetchval(self, *a):
            return 10

    conn = Conn()

    class Acquire:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *a):
            return False

    class Pool:
        def acquire(self):
            return Acquire()

    monkeypatch.setattr(donor_svc, "get_pool", lambda: Pool())
    monkeypatch.setattr(donor_svc, "fetch_one", AsyncMock(return_value=None))
    from app.modules.fundraising.donors.schema import CreateUpdateIndividualBody

    await donor_svc.create_individual(CreateUpdateIndividualBody(donor_name="a"), input_user="MAKER9")
    insert = next(s for s in conn.stmts if "INSERT INTO fund.donor\n" in s[0] or "INSERT INTO fund.donor " in s[0])
    assert "input_user" in insert[0] and "input_date" in insert[0]
    assert insert[1][-1] == "MAKER9"


@pytest.mark.asyncio
async def test_guard_canonicalizes_donor_id_in_payload(monkeypatch):
    _install_tx(monkeypatch)

    async def fake_fetch_one(sql, *args, **kw):
        return {"donorid": 5, "status": "A"} if "FROM fund.donor" in sql else None

    monkeypatch.setattr(donor_auth, "fetch_one", fake_fetch_one)
    payload = {"action": "update", "donor_id": "05", "donor_name": "x"}
    async with donor_auth.individual_submit_guard(payload, "001"):
        pass
    assert payload["donor_id"] == 5


@pytest.mark.asyncio
async def test_update_individual_writes_donorgroup_and_lowercases_email(monkeypatch):
    class Conn:
        def __init__(self):
            self.stmts = []

        def transaction(self):
            @asynccontextmanager
            async def tx():
                yield

            return tx()

        async def execute(self, sql, *a):
            self.stmts.append((sql, a))
            return "OK 1"

        async def fetch(self, *a):
            return []

    conn = Conn()

    class Acq:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *a):
            return False

    class Pool:
        def acquire(self):
            return Acq()

    monkeypatch.setattr(donor_svc, "get_pool", lambda: Pool())
    async def fo(sql, *a, **k):
        return None if "workidentitynumber" in sql else {"donorid": 3}

    monkeypatch.setattr(donor_svc, "fetch_one", fo)
    from app.modules.fundraising.donors.schema import CreateUpdateIndividualBody

    body = CreateUpdateIndividualBody(
        donor_name="a", email="Budi@X.COM", is_internal_employee="T", work_identity_number="9",
    )
    await donor_svc.update_individual(3, body)
    sql, args = next(s for s in conn.stmts if "UPDATE fund.individualdonor" in s[0])
    assert "donorgroup" in sql and "WHERE donorid = $30" in sql
    assert args[6] == "budi@x.com" and args[28] == "R" and args[29] == 3
