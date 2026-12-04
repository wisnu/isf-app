"""Master parameter fundraising: Kantor Wilayah (`fund.workarea`) & Bidang Pekerjaan
(`fund.fieldofwork`). Fokus: ID MAX+1 di bawah advisory lock, tolak nama duplikat,
guard hapus bila dipakai donor, update tidak meng-NULL fnpwzcode, validasi panjang."""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from pydantic import ValidationError

from app.modules.fundraising.parameter import common
from app.modules.fundraising.parameter.common import ParameterError
from app.modules.fundraising.parameter.field_of_work import service as fow
from app.modules.fundraising.parameter.field_of_work.schema import FieldOfWorkBody
from app.modules.fundraising.parameter.work_area import service as wa
from app.modules.fundraising.parameter.work_area.schema import WorkAreaBody


class FakeConn:
    """Konn palsu: state per tabel + log perintah (urutan lock/insert diperiksa)."""

    def __init__(self, areas: dict[int, str], fields: dict[int, dict], donors: list[dict]):
        self.areas = areas
        self.fields = fields
        self.donors = donors
        self.log: list[str] = []

    async def execute(self, query, *args):
        q = ' '.join(query.split())
        self.log.append(q.split(' ')[0] + ':' + q)
        if q.startswith('INSERT INTO fund.workarea'):
            self.areas[args[0]] = args[1]
        elif q.startswith('UPDATE fund.workarea'):
            self.areas[args[1]] = args[0]
        elif q.startswith('DELETE FROM fund.workarea'):
            self.areas.pop(args[0], None)
        elif q.startswith('INSERT INTO fund.fieldofwork'):
            self.fields[args[0]] = {'name': args[1], 'npwz': args[2]}
        elif q.startswith('UPDATE fund.fieldofwork SET fworkname = $1, fnpwzcode'):
            self.fields[args[2]] = {'name': args[0], 'npwz': args[1]}
        elif q.startswith('UPDATE fund.fieldofwork SET fworkname = $1 WHERE'):
            self.fields[args[1]]['name'] = args[0]
        elif q.startswith('DELETE FROM fund.fieldofwork'):
            self.fields.pop(args[0], None)

    async def fetchval(self, query, *args):
        if 'fund.workarea' in query:
            return max(self.areas, default=0) + 1
        return max(self.fields, default=0) + 1

    async def fetchrow(self, query, *args):
        q = ' '.join(query.split())
        if q.startswith('SELECT workareaid FROM fund.workarea WHERE LOWER'):
            name, excl = args
            for i, n in self.areas.items():
                if n.strip().lower() == name.lower() and i != (excl if excl is not None else -1):
                    return {'workareaid': i}
            return None
        if q.startswith('SELECT workareaid FROM fund.workarea WHERE workareaid'):
            return {'workareaid': args[0]} if args[0] in self.areas else None
        if q.startswith('SELECT fworkid FROM fund.fieldofwork WHERE LOWER'):
            name, excl = args
            for i, f in self.fields.items():
                if f['name'].strip().lower() == name.lower() and i != (excl if excl is not None else -1):
                    return {'fworkid': i}
            return None
        if q.startswith('SELECT fworkid FROM fund.fieldofwork WHERE fworkid'):
            return {'fworkid': args[0]} if args[0] in self.fields else None
        if 'FROM fund.individualdonor' in q:
            wid = args[0]
            if 'workareaidinitial' in q:
                hit = any(d.get('workareaid') == wid or d.get('workareaidinitial') == wid for d in self.donors)
            else:
                hit = any(d.get('fworkid') == wid for d in self.donors)
            return {'x': 1} if hit else None
        raise AssertionError(f'query tak terduga: {q}')


@pytest.fixture
def conn(monkeypatch):
    c = FakeConn(
        areas={1: 'Wilayah A', 13: 'Wilayah M'},
        fields={1: {'name': 'PNS', 'npwz': '03'}, 15: {'name': 'Swasta', 'npwz': None}},
        donors=[{'workareaid': 1, 'workareaidinitial': 0, 'fworkid': 1}],
    )

    @asynccontextmanager
    async def fake_tx():
        yield c

    async def fake_fetch_one(query, *args, conn=None):
        return await (conn or c).fetchrow(query, *args)

    for mod in (wa, fow):
        monkeypatch.setattr(mod, 'transaction', fake_tx)
        monkeypatch.setattr(mod, 'fetch_one', fake_fetch_one)
    return c


# ── Kantor Wilayah ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_work_area_create_uses_max_plus_one_under_lock(conn):
    new_id = await wa.create_work_area(WorkAreaBody(name='  Wilayah Baru '))
    assert new_id == 14  # MAX(13)+1, bukan nextval sequence yang tidak sinkron
    assert conn.areas[14] == 'Wilayah Baru'  # trim
    assert 'pg_advisory_xact_lock' in conn.log[0]  # lock sebelum baca MAX
    assert conn.log[-1].startswith('INSERT:')
    assert 'workareacode' not in conn.log[-1]  # code dibiarkan NULL


@pytest.mark.asyncio
async def test_work_area_duplicate_name_rejected_case_insensitive(conn):
    with pytest.raises(ParameterError) as ei:
        await wa.create_work_area(WorkAreaBody(name='wilayah a'))
    assert ei.value.status == 409 and ei.value.code == 'DUPLICATE_NAME'
    assert len(conn.areas) == 2


@pytest.mark.asyncio
async def test_work_area_update_allows_same_name_for_itself_but_not_others(conn):
    await wa.update_work_area(1, WorkAreaBody(name='WILAYAH A'))  # dirinya sendiri → boleh
    assert conn.areas[1] == 'WILAYAH A'
    with pytest.raises(ParameterError) as ei:
        await wa.update_work_area(1, WorkAreaBody(name='Wilayah M'))
    assert ei.value.code == 'DUPLICATE_NAME'


@pytest.mark.asyncio
async def test_work_area_update_missing_is_404(conn):
    with pytest.raises(ParameterError) as ei:
        await wa.update_work_area(999, WorkAreaBody(name='X'))
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_work_area_delete_blocked_when_used_by_donor(conn):
    with pytest.raises(ParameterError) as ei:
        await wa.delete_work_area(1)
    assert ei.value.status == 409 and ei.value.code == 'IN_USE'
    assert 1 in conn.areas


@pytest.mark.asyncio
async def test_work_area_delete_blocked_when_used_as_initial_area(conn):
    conn.donors.append({'workareaid': 0, 'workareaidinitial': 13, 'fworkid': 0})
    with pytest.raises(ParameterError) as ei:
        await wa.delete_work_area(13)
    assert ei.value.code == 'IN_USE'


@pytest.mark.asyncio
async def test_work_area_delete_free_row(conn):
    conn.areas[20] = 'Bebas'
    await wa.delete_work_area(20)
    assert 20 not in conn.areas


# ── Bidang Pekerjaan ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_field_of_work_create_max_plus_one(conn):
    new_id = await fow.create_field_of_work(FieldOfWorkBody(name='Dokter', npwz_code='05'))
    assert new_id == 16
    assert conn.fields[16] == {'name': 'Dokter', 'npwz': '05'}


@pytest.mark.asyncio
async def test_field_of_work_update_without_npwz_keeps_existing(conn):
    body = FieldOfWorkBody(name='PNS/ASN')
    assert 'npwz_code' not in body.model_fields_set
    await fow.update_field_of_work(1, body)
    assert conn.fields[1] == {'name': 'PNS/ASN', 'npwz': '03'}  # tidak di-NULL


@pytest.mark.asyncio
async def test_field_of_work_update_sets_and_clears_npwz(conn):
    await fow.update_field_of_work(15, FieldOfWorkBody(name='Swasta', npwz_code='04'))
    assert conn.fields[15]['npwz'] == '04'
    await fow.update_field_of_work(15, FieldOfWorkBody(name='Swasta', npwz_code=''))
    assert conn.fields[15]['npwz'] is None


@pytest.mark.asyncio
async def test_field_of_work_duplicate_rejected(conn):
    with pytest.raises(ParameterError) as ei:
        await fow.create_field_of_work(FieldOfWorkBody(name=' pns '))
    assert ei.value.code == 'DUPLICATE_NAME'


@pytest.mark.asyncio
async def test_field_of_work_delete_blocked_when_used(conn):
    with pytest.raises(ParameterError) as ei:
        await fow.delete_field_of_work(1)
    assert ei.value.code == 'IN_USE'
    await fow.delete_field_of_work(15)  # tidak dipakai
    assert 15 not in conn.fields


# ── Validasi skema & helper ─────────────────────────────────────────────────

def test_name_length_limits():
    WorkAreaBody(name='x' * 100)
    FieldOfWorkBody(name='x' * 60)
    with pytest.raises(ValidationError):
        WorkAreaBody(name='x' * 101)
    with pytest.raises(ValidationError):
        FieldOfWorkBody(name='x' * 61)
    with pytest.raises(ValidationError):
        WorkAreaBody(name='   ')  # trim → kosong
    with pytest.raises(ValidationError):
        FieldOfWorkBody(name='   ')


@pytest.mark.parametrize('bad', ['abc', '1234', '1 2', '0x'])
def test_npwz_code_must_be_up_to_3_digits(bad):
    with pytest.raises(ValidationError):
        FieldOfWorkBody(name='X', npwz_code=bad)


def test_escape_like_literalises_wildcards():
    assert common.escape_like('50%_a\\b') == '50\\%\\_a\\\\b'
