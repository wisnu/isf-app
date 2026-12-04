from __future__ import annotations

import pytest

from app.modules.fundraising.donors import npwz_service as svc
from app.modules.fundraising.donors.extras_common import ServiceError
from app.shared.actor import MissingIdentityError
from tests.fundraising.fakes import FakeConn, FakePool


def test_build_npwz_spec_example():
    # fnpwzcode '04', seq 14, sektor 1, NPWP bertitik/strip → B4.000014.1.123.000
    prefix = svc.individual_prefix("04")
    assert prefix == "B4"
    assert svc.build_npwz(prefix, 14, "1", "01.234.567.8-123.000") == "B4.000014.1.123.000"


@pytest.mark.parametrize("code,exp", [("03", "B3"), ("", ""), (None, ""), ("10", "1B")])
def test_individual_prefix(code, exp):
    assert svc.individual_prefix(code) == exp


@pytest.mark.parametrize("corp,exp", [("C", "B2"), ("F", "B2"), ("X", "B1"), (None, "B1")])
def test_corporate_prefix(corp, exp):
    assert svc.corporate_prefix(corp) == exp


def _row(**kw):
    base = {"donorid": 5, "donorno": "P0000005", "npwp": "01.234.567.8-123.000", "npwz": None,
            "economicsector": "1", "corporation": None, "fnpwzcode": "04", "fworkid": 4}
    base.update(kw)
    return base


def _install(monkeypatch, rows, counter=None):
    conn = FakeConn(rows=[rows, counter] if counter is not None or rows else [rows])
    monkeypatch.setattr(svc, "get_pool", lambda: FakePool(conn))
    return conn


async def _gen(**kw):
    args = dict(donor_type="individual", force=False, scope_branch="001", actor_id="spv")
    args.update(kw)
    return await svc.generate_npwz(5, **args)


@pytest.mark.asyncio
async def test_generates_and_bumps_counter(monkeypatch):
    conn = _install(monkeypatch, _row(), counter={"last_id": 13})
    # dup-check fetchval → None (tak ada duplikat)
    conn._fetchval = lambda sql, *a: None
    res = await _gen()
    assert res["npwz"] == "B4.000014.1.123.000" and res["previous_npwz"] is None
    assert any("UPDATE fund.custom_idgen" in s for s in conn.sql)
    assert any(a[:1] == (14,) for s, a in zip(conn.sql, conn.args) if "UPDATE fund.custom_idgen" in s)
    assert conn.wrote("UPDATE fund.donor SET npwz")


@pytest.mark.asyncio
async def test_new_sector_inserts_counter_at_one(monkeypatch):
    conn = _install(monkeypatch, _row(economicsector="7"), counter=None)
    conn.rows = [_row(economicsector="7"), None]
    conn._fetchval = lambda sql, *a: None
    res = await _gen()
    assert res["npwz"].startswith("B4.000001.7.")
    assert conn.wrote("INSERT INTO fund.custom_idgen")


@pytest.mark.asyncio
@pytest.mark.parametrize("kw", [
    {"economicsector": None}, {"economicsector": ""}, {"npwp": None}, {"npwp": ""}, {"fworkid": None},
])
async def test_incomplete_data_422_counter_untouched(monkeypatch, kw):
    conn = _install(monkeypatch, _row(**kw))
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.status == 422 and "Bidang Pekerjaan" in e.value.message
    assert not conn.wrote("custom_idgen")


@pytest.mark.asyncio
async def test_empty_fnpwzcode_422(monkeypatch):
    conn = _install(monkeypatch, _row(fnpwzcode=None))
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.status == 422
    assert not conn.wrote("custom_idgen")


@pytest.mark.asyncio
async def test_short_npwp_422(monkeypatch):
    _install(monkeypatch, _row(npwp="12.34"))
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.status == 422


@pytest.mark.asyncio
async def test_existing_npwz_409_unless_force(monkeypatch):
    conn = _install(monkeypatch, _row(npwz="OLD"))
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.status == 409 and e.value.code == "NPWZ_EXISTS"
    assert not conn.wrote("custom_idgen")

    conn = _install(monkeypatch, _row(npwz="OLD"), counter={"last_id": 1})
    conn._fetchval = lambda sql, *a: None
    res = await _gen(force=True)
    assert res["previous_npwz"] == "OLD" and res["npwz"].startswith("B4.000002.")


@pytest.mark.asyncio
async def test_other_branch_404_and_branch_param(monkeypatch):
    conn = _install(monkeypatch, None)
    conn.rows = [None]
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.status == 404
    assert conn.args[0] == (5, "001")


@pytest.mark.asyncio
async def test_duplicate_npwz_aborts_transaction(monkeypatch):
    conn = _install(monkeypatch, _row(), counter={"last_id": 13})
    conn._fetchval = lambda sql, *a: 1  # NPWZ sudah dipakai donor lain
    with pytest.raises(ServiceError) as e:
        await _gen()
    assert e.value.code == "NPWZ_DUPLICATE"
    assert not conn.wrote("UPDATE fund.donor SET npwz")


@pytest.mark.asyncio
async def test_corporate_uses_b1_b2_and_skips_work_check(monkeypatch):
    conn = _install(monkeypatch, _row(corporation="C", fnpwzcode=None, fworkid=None), counter={"last_id": 2})
    conn._fetchval = lambda sql, *a: None
    res = await _gen(donor_type="corporate")
    assert res["npwz"] == "B2.000003.1.123.000"
    assert "corporatedonor" in conn.sql[0]


@pytest.mark.asyncio
async def test_missing_actor(monkeypatch):
    _install(monkeypatch, _row())
    with pytest.raises(MissingIdentityError):
        await _gen(actor_id=None)
