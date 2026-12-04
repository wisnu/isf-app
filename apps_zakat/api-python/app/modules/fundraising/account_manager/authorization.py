"""Otorisasi maker-checker ZIS Account Manager (grup FUND-008, keputusan K3).

Entity (`entity_type` FROZEN): `zisam_internal`, `zisam_external`; `payload.action` = `create` | `edit`.
Tambah/ubah TIDAK menulis `fund.marketer` langsung — BFF memakai `save-and-submit`; dispatcher di
sini menulis setelah supervisor (SPVPHP) menyetujui. Aktif/nonaktif langsung (`service.set_status`).

Isi modul:
  - dispatcher `create_internal_from_payload` / `create_external_from_payload`
    (signature registry `(payload, user_id, branch_code) -> marketerid`), 1 transaksi;
  - `internal_submit_guard` / `external_submit_guard` — pre-validasi (422) + hold (409);
  - `list_pending` — submission PENDING/PROCESSING (tanpa payload).

Catatan: `fund.marketer` tidak punya kolom pelaku (inputer); `user_id` (maker) diterima untuk
kontrak registry tetapi tidak ada kolom untuk menyimpannya — jejaknya ada di otorisasi.submission.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, time
from typing import Any, AsyncIterator

from fastapi import HTTPException
from pydantic import ValidationError

from app.modules.fundraising.account_manager.schema import (
    MAX_NAME,
    MAX_PHONE,
    ExternalPayload,
    InternalPayload,
    format_validation_error,
)
from app.modules.fundraising.account_manager.service import HOLD_STATUSES
from app.modules.fundraising.donors.service import _next_id_gen
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_INTERNAL = 'zisam_internal'
ENTITY_EXTERNAL = 'zisam_external'
ZISAM_ENTITIES = frozenset({ENTITY_INTERNAL, ENTITY_EXTERNAL})

_TYPE = {ENTITY_INTERNAL: 'I', ENTITY_EXTERNAL: 'E'}
_MODEL = {ENTITY_INTERNAL: InternalPayload, ENTITY_EXTERNAL: ExternalPayload}
_LABEL = {ENTITY_INTERNAL: 'ZIS Account Manager Internal', ENTITY_EXTERNAL: 'ZIS Account Manager Independen'}

_MAX_CHAIN = 1000


class ConflictError(ValueError):
    """Bentrok data (duplikat / hold) — 409 di guard."""


# ── Payload ───────────────────────────────────────────────────────────────────

def parse_payload(entity_type: str, payload: dict):
    try:
        return _MODEL[entity_type].model_validate(payload or {})
    except ValidationError as e:
        raise ValueError(format_validation_error(e)) from e


def _joindate(d: date | None) -> datetime | None:
    return datetime.combine(d, time.min) if d else None


# ── Validasi DB (dipakai guard DAN dispatcher) ────────────────────────────────

async def _lock_employee(conn: Any, employee_id: str) -> None:
    """Serialisasi per karyawan (create bersamaan) sampai akhir transaksi."""
    await fetch_one('SELECT pg_advisory_xact_lock(hashtext($1)) AS locked', f'zisam_internal:{employee_id}', conn=conn)


async def _employee_identity(conn: Any, employee_id: str) -> dict:
    """Nama/alamat/HP SELALU dari personalia (employee → individu); body klien tak dipercaya."""
    r = await fetch_one(
        'SELECT i.individuname AS name, i.addressstreet AS address, i.mobilenumberpersonal AS mobile_phone '
        'FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid '
        'WHERE e.employeeid = $1',
        employee_id, conn=conn,
    )
    if not r:
        raise ValueError('Karyawan tidak ditemukan')
    name = (r.get('name') or '').strip()
    phone = (r.get('mobile_phone') or '').strip()
    if not name:
        raise ValueError('Nama karyawan kosong di data individu')
    if len(name) > MAX_NAME:
        raise ValueError(f'Nama karyawan melebihi {MAX_NAME} karakter; koreksi di data individu')
    if not phone:
        raise ValueError('No HP/Telpn tidak boleh kosong; lengkapi di data individu karyawan')
    if len(phone) > MAX_PHONE:
        raise ValueError(f'No HP karyawan melebihi {MAX_PHONE} karakter; koreksi di data individu')
    return {'name': name, 'address': (r.get('address') or '').strip()[:200], 'mobile_phone': phone}


async def _check_supervisor(conn: Any, supervisor_id: int, self_id: int | None) -> None:
    """Supervisor: marketer aktif, bukan diri sendiri, tanpa siklus (telusuri rantai)."""
    row = await fetch_one(
        'SELECT marketerid, status, supervisiorid FROM fund.marketer WHERE marketerid = $1',
        supervisor_id, conn=conn,
    )
    if not row:
        raise ValueError('Supervisor tidak ditemukan')
    if row['status'] != 'A':
        raise ValueError('Supervisor harus berstatus aktif')
    if self_id is None:
        return
    if supervisor_id == self_id:
        raise ValueError('Supervisor tidak boleh diri sendiri')
    seen = {supervisor_id}
    cur = row.get('supervisiorid')
    while cur is not None and len(seen) <= _MAX_CHAIN:
        if cur == self_id:
            raise ValueError('Supervisor membentuk siklus (rantai supervisor kembali ke diri sendiri)')
        if cur in seen:
            break  # siklus lama yang tidak melibatkan objek ini
        seen.add(cur)
        nxt = await fetch_one('SELECT supervisiorid FROM fund.marketer WHERE marketerid = $1', cur, conn=conn)
        cur = nxt.get('supervisiorid') if nxt else None


async def _check_target_ids(conn: Any, marketer_id: int, model) -> set[int]:
    existing = await fetch_all(
        'SELECT targetid FROM fund.marketertarget WHERE marketerid = $1', marketer_id, conn=conn,
    )
    existing_ids = {r['targetid'] for r in existing}
    for t in model.targets:
        if t.target_id is not None and t.target_id not in existing_ids:
            raise ValueError(f'Target {t.target_id} bukan milik ZIS Account Manager ini')
    return existing_ids


async def _prepare(entity_type: str, model, conn: Any, *, self_id: int | None) -> dict:
    """Validasi bisnis berbasis DB + kolom final yang akan ditulis."""
    cols: dict[str, Any] = {'supervisiorid': model.supervisor_id, 'joindate': _joindate(model.join_date)}
    if model.supervisor_id is not None:
        await _check_supervisor(conn, model.supervisor_id, self_id)
    if entity_type == ENTITY_INTERNAL:
        await _lock_employee(conn, model.employee_id)
        ident = await _employee_identity(conn, model.employee_id)
        sql = "SELECT marketerid FROM fund.marketer WHERE marketertype = 'I' AND employeeid = $1"
        params: list[Any] = [model.employee_id]
        if self_id is not None:
            sql += ' AND marketerid <> $2'
            params.append(self_id)
        if await fetch_one(sql + ' LIMIT 1', *params, conn=conn):
            raise ConflictError('Karyawan ini sudah terdaftar sebagai ZIS Account Manager Internal')
        cols.update(
            employeeid=model.employee_id, marketername=ident['name'],
            marketeraddress=ident['address'], marketermobilephone=ident['mobile_phone'],
        )
    else:
        cols.update(
            marketername=model.name, marketeraddress=model.address, marketermobilephone=model.mobile_phone,
            jenismarketer=model.marketer_kind, cpname=model.cp_name, cpphonenumber=model.cp_phone,
        )
    if self_id is not None:
        await _check_target_ids(conn, self_id, model)
    return cols


async def _load_marketer(conn: Any, marketer_id: int, entity_type: str, branch_code: str, *, lock: bool):
    """Marketer milik cabang submission & bertipe sesuai entity; None bila tidak cocok."""
    sql = (
        'SELECT marketerid, status FROM fund.marketer '
        'WHERE marketerid = $1 AND marketertype = $2 AND branchcode = $3'
    )
    if lock:
        sql += ' FOR UPDATE'
    return await fetch_one(sql, marketer_id, _TYPE[entity_type], branch_code or '', conn=conn)


# ── Pembangkit kode ───────────────────────────────────────────────────────────

async def _next_marketer_code(conn: Any, prefix: str) -> str:
    """'I'|'E' + zfill(7) dari fund.custom_idgen (idname='MARKETER'); pola `_next_donor_no`."""
    row = await fetch_one(
        "SELECT last_id FROM fund.custom_idgen WHERE idname = 'MARKETER' AND idcode = $1 FOR UPDATE",
        prefix, conn=conn,
    )
    if row:
        new_id = row['last_id'] + 1
        await execute(
            "UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'MARKETER' AND idcode = $2",
            new_id, prefix, conn=conn,
        )
    else:
        cur = await fetch_one(
            "SELECT COALESCE(MAX(CASE WHEN SUBSTRING(marketercode, 2) ~ '^[0-9]+$' "
            'THEN CAST(SUBSTRING(marketercode, 2) AS INTEGER) ELSE 0 END), 0) AS mx '
            'FROM fund.marketer WHERE marketercode LIKE $1',
            prefix + '%', conn=conn,
        )
        new_id = (cur['mx'] if cur else 0) + 1
        await execute(
            "INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('MARKETER', $1, $2, 'F')",
            prefix, new_id, conn=conn,
        )
    return prefix + str(new_id).zfill(7)


# ── Dispatcher (dipanggil otorisasi setelah approve) ─────────────────────────

async def _replace_targets(conn: Any, marketer_id: int, model, existing_ids: set[int]) -> None:
    """Replace-set: update by target_id, insert tanpa id (realisasi 0), hapus yang tak ada di payload.
    `realizationamount` baris yang tetap TIDAK disentuh."""
    keep: set[int] = set()
    for t in model.targets:
        if t.target_id is not None:
            await execute(
                'UPDATE fund.marketertarget SET year = $1, targetamount = $2 '
                'WHERE targetid = $3 AND marketerid = $4',
                t.year, t.target_amount, t.target_id, marketer_id, conn=conn,
            )
            keep.add(t.target_id)
        else:
            tid = await _next_id_gen(conn, 'MARKETERTARGET', 'fund.marketertarget', 'targetid')
            await execute(
                'INSERT INTO fund.marketertarget(targetid, marketerid, year, targetamount, realizationamount) '
                'VALUES($1, $2, $3, $4, 0)',
                tid, marketer_id, t.year, t.target_amount, conn=conn,
            )
            keep.add(tid)
    for tid in existing_ids - keep:
        await execute(
            'DELETE FROM fund.marketertarget WHERE targetid = $1 AND marketerid = $2',
            tid, marketer_id, conn=conn,
        )


async def _dispatch(entity_type: str, payload: dict, user_id: str, branch_code: str) -> int:
    model = parse_payload(entity_type, payload)
    mtype = _TYPE[entity_type]
    async with transaction() as conn:
        if model.action == 'edit':
            mid = model.account_manager_id
            row = await _load_marketer(conn, mid, entity_type, branch_code, lock=True)
            if not row:
                raise ValueError(f'{_LABEL[entity_type]} {mid} tidak ditemukan di cabang submission')
            cols = await _prepare(entity_type, model, conn, self_id=mid)
            existing_ids = await _check_target_ids(conn, mid, model)
            # status / marketertype / marketercode TIDAK disentuh (status hanya via PATCH).
            if entity_type == ENTITY_INTERNAL:
                await execute(
                    'UPDATE fund.marketer SET marketername = $1, marketeraddress = $2, '
                    'marketermobilephone = $3, employeeid = $4, supervisiorid = $5, joindate = $6 '
                    'WHERE marketerid = $7 AND marketertype = $8 AND branchcode = $9',
                    cols['marketername'], cols['marketeraddress'], cols['marketermobilephone'],
                    cols['employeeid'], cols['supervisiorid'], cols['joindate'],
                    mid, mtype, branch_code, conn=conn,
                )
            else:
                await execute(
                    'UPDATE fund.marketer SET marketername = $1, marketeraddress = $2, '
                    'marketermobilephone = $3, supervisiorid = $4, jenismarketer = $5, '
                    'cpname = $6, cpphonenumber = $7, joindate = $8 '
                    'WHERE marketerid = $9 AND marketertype = $10 AND branchcode = $11',
                    cols['marketername'], cols['marketeraddress'], cols['marketermobilephone'],
                    cols['supervisiorid'], cols['jenismarketer'], cols['cpname'], cols['cpphonenumber'],
                    cols['joindate'], mid, mtype, branch_code, conn=conn,
                )
            await _replace_targets(conn, mid, model, existing_ids)
            return mid

        cols = await _prepare(entity_type, model, conn, self_id=None)
        mid = await _next_id_gen(conn, 'MARKETER', 'fund.marketer', 'marketerid')
        code = await _next_marketer_code(conn, mtype)
        await execute(
            'INSERT INTO fund.marketer(marketerid, marketertype, marketercode, marketername, '
            'marketeraddress, marketermobilephone, employeeid, supervisiorid, jenismarketer, '
            "cpname, cpphonenumber, joindate, status, branchcode) "
            "VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, 'A', $13)",
            mid, mtype, code, cols['marketername'], cols['marketeraddress'], cols['marketermobilephone'],
            cols.get('employeeid'), cols['supervisiorid'], cols.get('jenismarketer'),
            cols.get('cpname'), cols.get('cpphonenumber'), cols['joindate'],
            branch_code,  # cabang = submission (maker), bukan approver
            conn=conn,
        )
        await _replace_targets(conn, mid, model, set())
        return mid


async def create_internal_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    return await _dispatch(ENTITY_INTERNAL, payload, user_id, branch_code)


async def create_external_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    return await _dispatch(ENTITY_EXTERNAL, payload, user_id, branch_code)


# ── Submit guard: pre-validasi + hold ─────────────────────────────────────────

async def _pending_by_key(
    conn: Any, entity_type: str, key: str, value: str, exclude_submission_id: int | None,
):
    # `key` konstanta dari kode ('account_manager_id' | 'employee_id'), bukan input.
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) '
        f"AND s.payload->>'{key}' = $3"
    )
    params: list = [entity_type, list(HOLD_STATUSES), value]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn)


@asynccontextmanager
async def _submit_guard(
    entity_type: str, payload: dict, branch_code: str, exclude_submission_id: int | None,
) -> AsyncIterator[None]:
    try:
        model = parse_payload(entity_type, payload)
    except ValueError as e:
        raise HTTPException(422, safe_error(e)) from e
    # Kanonik agar hold tidak lolos via '05' / 5.0.
    mid = model.account_manager_id if model.action == 'edit' else None
    if mid is not None:
        payload['account_manager_id'] = mid
    if entity_type == ENTITY_INTERNAL:
        payload['employee_id'] = model.employee_id

    async with transaction() as conn:
        try:
            if mid is not None:
                row = await _load_marketer(conn, mid, entity_type, branch_code, lock=True)
                if not row:
                    raise HTTPException(
                        422, f'{_LABEL[entity_type]} {mid} tidak ditemukan di cabang submission',
                    )
                if await _pending_by_key(conn, entity_type, 'account_manager_id', str(mid), exclude_submission_id):
                    raise ConflictError(
                        f'{_LABEL[entity_type]} ini masih memiliki perubahan yang menunggu otorisasi. '
                        'Selesaikan (otorisasi/tolak) terlebih dahulu.'
                    )
            if entity_type == ENTITY_INTERNAL:
                await _lock_employee(conn, model.employee_id)
                if await _pending_by_key(conn, entity_type, 'employee_id', model.employee_id, exclude_submission_id):
                    raise ConflictError(
                        'Karyawan ini sudah memiliki pengajuan ZIS Account Manager Internal '
                        'yang menunggu otorisasi.'
                    )
            await _prepare(entity_type, model, conn, self_id=mid)
        except HTTPException:
            raise
        except ConflictError as e:
            raise HTTPException(409, str(e)) from e
        except ValueError as e:
            raise HTTPException(422, safe_error(e)) from e
        yield


def internal_submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return _submit_guard(ENTITY_INTERNAL, payload, branch_code, exclude_submission_id)


def external_submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return _submit_guard(ENTITY_EXTERNAL, payload, branch_code, exclude_submission_id)


# ── Daftar pending (badge "Menunggu otorisasi") ───────────────────────────────

async def list_pending(entity_type: str, scope_branch: str | None = None) -> list[dict]:
    if entity_type not in ZISAM_ENTITIES:
        raise ValueError('entity_type tidak dikenal')
    params: list = [entity_type, list(HOLD_STATUSES)]
    sql = (
        'SELECT s.id AS submission_id, s.status, '
        "s.payload->>'action' AS action, s.payload->>'account_manager_id' AS account_manager_id, "
        'CAST(s.submitted_at AS TEXT) AS submitted_at '
        'FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[]))'
    )
    if scope_branch:
        params.append(scope_branch)
        sql += f' AND s.branch_code = ${len(params)}'
    rows = await fetch_all(sql + ' ORDER BY s.id DESC LIMIT 500', *params)
    out: list[dict] = []
    for r in rows:
        mid = r.get('account_manager_id')
        out.append({
            'submission_id': r['submission_id'],
            'status': r['status'],
            'action': r.get('action') or 'create',
            'account_manager_id': int(mid) if mid and str(mid).isdigit() else None,
            'submitted_at': r.get('submitted_at'),
        })
    return out
