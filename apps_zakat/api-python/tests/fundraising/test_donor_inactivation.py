from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.modules.fundraising.donors import inactivation_service as svc
from app.modules.fundraising.donors.extras_common import ServiceError
from app.shared.actor import MissingIdentityError
from tests.fundraising.fakes import FakeConn, FakePool

PAST = (date.today() - timedelta(days=90)).isoformat()


def test_candidate_discriminators_preserved():
    cte, _ = svc._candidate_sql(None)
    for needle in ("fund.individualdonor", "COALESCE(d.status, 'A') = 'A'",
                   "COALESCE(di.isinternalemployee, 'F') = 'F'", "ti.mutationtype = 'C'",
                   "ati.donorid <> 1", "CAST(MAX(t.actualdate) AS date) <= $1"):
        assert needle in cte
    assert "branchcode" not in cte
    scoped, extra = svc._candidate_sql("001")
    assert "TRIM(d.branchcode) = $2" in scoped and extra == ["001"]


def test_future_cutoff_rejected_server_side():
    with pytest.raises(ServiceError) as e:
        svc.parse_cutoff((date.today() + timedelta(days=1)).isoformat())
    assert e.value.status == 422 and "hari ini" in e.value.message
    assert svc.parse_cutoff(date.today().isoformat()) == date.today()
    with pytest.raises(ServiceError):
        svc.parse_cutoff("bukan-tanggal")


def _status(ins: int, upd: int):
    def f(sql, *args):
        if sql.lstrip().startswith("INSERT INTO migration.tmp"):
            return f"INSERT 0 {ins}"
        if sql.lstrip().startswith("UPDATE fund.donor"):
            return f"UPDATE {upd}"
        return "INSERT 0 1"
    return f


def _install(monkeypatch, ins=3, upd=3):
    conn = FakeConn(fetchval=lambda sql, *a: 77, exec_status=_status(ins, upd))
    monkeypatch.setattr(svc, "get_pool", lambda: FakePool(conn))
    return conn


async def _process(**kw):
    args = dict(cutoff_date=PAST, expected_count=3, scope_branch=None, actor_id="spv")
    args.update(kw)
    return await svc.process_inactivation(**args)


@pytest.mark.asyncio
async def test_process_success_records_batch_and_marks_inactive(monkeypatch):
    conn = _install(monkeypatch)
    res = await _process()
    assert res == {"batch_id": 77, "affected": 3}
    assert conn.entered_tx
    assert conn.wrote("INSERT INTO migration.uploadbatch")
    assert conn.wrote("INSERT INTO migration.tmp_donorinactivated")
    upd = [(s, a) for s, a in zip(conn.sql, conn.args) if s.lstrip().startswith("UPDATE fund.donor")][0]
    assert "status = 'N'" in upd[0] and "nonactivedate" in upd[0] and upd[1][1] == "SPV"


@pytest.mark.asyncio
async def test_count_mismatch_409_and_no_donor_update(monkeypatch):
    conn = _install(monkeypatch, ins=5)
    with pytest.raises(ServiceError) as e:
        await _process(expected_count=3)
    assert e.value.status == 409 and e.value.code == "COUNT_MISMATCH"
    assert not any(s.lstrip().startswith("UPDATE fund.donor") for s in conn.sql)


@pytest.mark.asyncio
async def test_no_candidates_422(monkeypatch):
    _install(monkeypatch, ins=0)
    with pytest.raises(ServiceError) as e:
        await _process(expected_count=0)
    assert e.value.status == 422


@pytest.mark.asyncio
async def test_partial_update_aborts(monkeypatch):
    _install(monkeypatch, ins=3, upd=2)
    with pytest.raises(ServiceError) as e:
        await _process()
    assert e.value.code == "COUNT_MISMATCH"


@pytest.mark.asyncio
async def test_scope_branch_param_passed_and_future_cutoff(monkeypatch):
    conn = _install(monkeypatch)
    await _process(scope_branch="001")
    ins = [a for s, a in zip(conn.sql, conn.args) if s.lstrip().startswith("INSERT INTO migration.tmp")][0]
    assert ins[1] == "001"
    with pytest.raises(ServiceError):
        await _process(cutoff_date=(date.today() + timedelta(days=2)).isoformat())


@pytest.mark.asyncio
async def test_missing_actor(monkeypatch):
    _install(monkeypatch)
    with pytest.raises(MissingIdentityError):
        await _process(actor_id=None)


@pytest.mark.asyncio
async def test_list_returns_total_from_window(monkeypatch):
    async def fetch_all(sql, *args):
        return [{"donor_id": 1, "donor_no": "P1", "donor_name": "A",
                 "last_transaction_date": "2026-01-01", "total_count": 42}]

    monkeypatch.setattr(svc, "fetch_all", fetch_all)
    res = await svc.list_candidates(PAST, 1, 25, None)
    assert res["total_count"] == 42 and res["pagination"]["total_pages"] == 2
    assert "total_count" not in res["rows"][0]
