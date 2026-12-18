"""Master COA lewat maker-checker — validasi, hold guard & dispatcher (`entity_type='coa'`).

Port `authorize()` legacy (`fAccount_New_data` / `fAccount_Edit_data` / `fAccount_Delete_data`,
lihat docs/todos/2026-12-18-002-coa-kas-dispatcher/MIGRATION_ANALYSIS.md §4.1).

Payload (`action` ∈ create | edit | delete), JSON English snake_case:
  create: account_code, account_name, account_type (A|L|E|I|X), parent_account_code (wajib),
          is_detail (bool), cpa_account_code (wajib bila type ∈ {I,X} dan is_detail)
  edit  : account_code, account_name           (hanya nama — tipe/induk/detail/CPA tak boleh berubah)
  delete: account_code

Integritas: DB TANPA FK/unique (hanya PK) → seluruh cek unik/induk/referensi ditegakkan di sini,
di bawah satu advisory lock global `coa:tree` (operasi master jarang, serialisasi aman & bebas deadlock)
+ `FOR UPDATE` pada baris target. Validasi yang sama dijalankan saat submit (guard → 422 cepat bagi
maker, + 409 bila objek sama masih punya pengajuan PENDING/PROCESSING) dan ulang saat dispatch.

CATATAN: entity ini ada di `_HOLD_GUARD_PROVIDERS` → tidak pernah bypass limit; guard memegang lock
`coa:tree` selama submit, jadi dispatcher TIDAK boleh berjalan di dalam konteks guard.
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_TYPE = 'coa'
HOLD_STATUSES = ('PENDING', 'PROCESSING')
ACTIONS = ('create', 'edit', 'delete')

# Tipe akun legacy (`fAccount_New.dfr`): A Harta, L Hutang, E Modal, I Pendapatan, X Biaya.
# 'M' (Administratif/off-balance) sengaja tidak didukung (keputusan pemilik; 0 baris di data).
ACCOUNT_TYPES = ('A', 'L', 'E', 'I', 'X')
CPA_TYPES = ('I', 'X')      # akun yang wajib punya keterhubungan CPA bila detail
CPA_TARGET_TYPES = ('L', 'E')

_MAX_CODE = 20
_MAX_NAME = 100
_MAX_USER = 20              # account.userid_create / userid_last_modified = varchar(20)
_CODE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
_LOCK_KEY = 'coa:tree'


# ── Kanonisasi payload (murni) ────────────────────────────────────────────────

def _text(raw: Any, field: str, max_len: int, *, required: bool = True) -> str | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError(f'{field} wajib diisi')
        return None
    if not isinstance(raw, str):
        raise ValueError(f'{field} harus berupa teks')
    text = raw.strip()
    if len(text) > max_len:
        raise ValueError(f'{field} maksimal {max_len} karakter')
    return text


def _code(raw: Any, field: str) -> str:
    text = _text(raw, field, _MAX_CODE)
    assert text is not None
    if not _CODE_RE.match(text):
        raise ValueError(f'{field} hanya boleh huruf/angka/titik/strip dan tidak diawali simbol')
    return text


def canonical_payload(payload: dict) -> dict:
    """Kanonkan payload `coa` in-place & return-nya. Kunci asing/turunan dari klien dibuang;
    `_display` (di-stamp server) dipertahankan. Raise ValueError bila tidak valid."""
    src = dict(payload or {})
    action = src.get('action')
    if action not in ACTIONS:
        raise ValueError("action harus 'create', 'edit', atau 'delete'")

    out: dict[str, Any] = {'action': action}
    out['account_code'] = _code(src.get('account_code'), 'Kode rekening')

    if action == 'create':
        out['account_name'] = _text(src.get('account_name'), 'Nama rekening', _MAX_NAME)
        account_type = src.get('account_type')
        if account_type not in ACCOUNT_TYPES:
            raise ValueError('Tipe rekening tidak valid (A, L, E, I, X)')
        out['account_type'] = account_type
        out['parent_account_code'] = _code(src.get('parent_account_code'), 'Rekening induk')
        is_detail = src.get('is_detail', False)
        if not isinstance(is_detail, bool):
            raise ValueError('is_detail harus true/false')
        out['is_detail'] = is_detail
        cpa = src.get('cpa_account_code')
        cpa = None if cpa is None or (isinstance(cpa, str) and not cpa.strip()) else _code(cpa, 'Rekening CPA')
        needs_cpa = account_type in CPA_TYPES and is_detail
        if needs_cpa and not cpa:
            raise ValueError('Keterhubungan CPA wajib untuk akun detail tipe Pendapatan/Biaya')
        if cpa and not needs_cpa:
            raise ValueError('Keterhubungan CPA hanya untuk akun detail tipe Pendapatan/Biaya')
        out['cpa_account_code'] = cpa
        if out['parent_account_code'] == out['account_code']:
            raise ValueError('Rekening induk tidak boleh sama dengan kode rekening')
    elif action == 'edit':
        out['account_name'] = _text(src.get('account_name'), 'Nama rekening', _MAX_NAME)

    if isinstance(src.get('_display'), dict):
        out['_display'] = src['_display']
    payload.clear()
    payload.update(out)
    return payload


# ── Validasi terhadap DB (guard + dispatcher; panggil di bawah advisory lock) ──

async def _lock_tree(conn: Any) -> None:
    await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', _LOCK_KEY)


async def _get_account(conn: Any, code: str, *, for_update: bool = False) -> dict | None:
    return await fetch_one(
        'SELECT account_code, account_name, account_level, is_detail, account_type, is_system, '
        'fl_parent_account, fl_cpa_accountcode '
        'FROM transaction.account WHERE account_code = $1' + (' FOR UPDATE' if for_update else ''),
        code, conn=conn,
    )


async def _validate_create(conn: Any, p: dict) -> dict:
    """Return baris induk. Raise ValueError bila tak lolos."""
    if await _get_account(conn, p['account_code']):
        raise ValueError(f"Rekening dengan kode '{p['account_code']}' sudah ada")
    parent = await _get_account(conn, p['parent_account_code'], for_update=True)
    if not parent:
        raise ValueError(f"Rekening induk '{p['parent_account_code']}' tidak ditemukan")
    if (parent['is_detail'] or '').upper() == 'T':
        raise ValueError('Rekening induk tidak boleh akun detail')
    if (parent['account_type'] or '').strip() != p['account_type']:
        raise ValueError('Tipe rekening induk harus sama dengan tipe rekening baru')
    cpa_code = p.get('cpa_account_code')
    if cpa_code:
        cpa = await _get_account(conn, cpa_code, for_update=True)
        if not cpa:
            raise ValueError(f"Rekening CPA '{cpa_code}' tidak ditemukan")
        if (cpa['account_type'] or '').strip() not in CPA_TARGET_TYPES or (cpa['is_detail'] or '').upper() != 'T':
            raise ValueError('Rekening CPA harus akun detail bertipe Hutang atau Saldo Dana')
    return parent


async def _validate_edit(conn: Any, p: dict, *, for_update: bool) -> dict:
    row = await _get_account(conn, p['account_code'], for_update=for_update)
    if not row:
        raise ValueError(f"Rekening '{p['account_code']}' tidak ditemukan")
    if (row['is_system'] or '').upper() == 'T':
        raise ValueError('Rekening sistem tidak dapat diubah')
    return row


# Cek referensi hapus (legacy `CheckForDelete` a–e + tabel pemakai tambahan). Semua `EXISTS`
# independen; (label, SQL berparameter tunggal $1 = account_code).
_DELETE_REFERENCE_CHECKS: tuple[tuple[str, str], ...] = (
    ('masih menjadi induk rekening lain',
     'SELECT 1 FROM transaction.account WHERE fl_parent_account = $1'),
    ('masih menjadi rekening CPA/LPA rekening lain',
     'SELECT 1 FROM transaction.account WHERE fl_cpa_accountcode = $1 OR fl_lpa_accountcode = $1'),
    ('masih menjadi acuan pemetaan CPA/LPA',
     'SELECT 1 FROM transaction.cpalpamapping WHERE fl_cpa_accountcode = $1 OR fl_lpa_accountcode = $1'),
    ('sudah dipakai di jurnal',
     'SELECT 1 FROM transaction.journalitem WHERE fl_account = $1'),
    ('sudah dipakai di jurnal (instance)',
     'SELECT 1 FROM transaction.journalitem ji JOIN transaction.accountinstance ai '
     'ON ai.accountinstance_id = ji.accountinstance_id WHERE ai.account_code = $1'),
    ('masih dipakai di parameter GL Interface',
     'SELECT 1 FROM transaction.glinterface WHERE accountcode = $1'),
    ('masih dipakai di anggota GL Interface',
     'SELECT 1 FROM transaction.glinterfacemember WHERE accountcode = $1'),
    ('masih dipakai di GL Interface global',
     'SELECT 1 FROM transaction.globalglinterface WHERE accountcode = $1'),
    ('masih dipakai di parameter jurnal',
     'SELECT 1 FROM transaction.parameterjournalitem WHERE accountcode = $1'),
    ('masih dipakai di item transaksi',
     'SELECT 1 FROM transaction.transactionitem WHERE accountcode = $1'),
    ('masih menjadi GL Interface rekening kas/bank',
     'SELECT 1 FROM transaction.cashaccount WHERE accountinterface = $1'),
    ('masih memiliki saldo (instance rekening tidak nol)',
     'SELECT 1 FROM transaction.accountinstance WHERE account_code = $1 AND COALESCE(balance, 0) <> 0'),
)


async def _validate_delete(conn: Any, p: dict, *, for_update: bool) -> dict:
    row = await _validate_edit(conn, p, for_update=for_update)
    code = p['account_code']
    for label, sql in _DELETE_REFERENCE_CHECKS:
        if await fetch_one(sql + ' LIMIT 1', code, conn=conn):
            raise ValueError(f"Rekening '{code}' tidak dapat dihapus: {label}")
    return row


# ── Hold guard ────────────────────────────────────────────────────────────────

async def _hold_exists(conn: Any, account_code: str, exclude_submission_id: int | None) -> bool:
    params: list[Any] = [ENTITY_TYPE, list(HOLD_STATUSES), account_code]
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) '
        "AND s.payload->>'account_code' = $3"
    )
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn) is not None


@asynccontextmanager
async def submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Pre-validasi (422) + satu pengajuan tertunda per kode rekening (409), di bawah lock `coa:tree`."""
    del branch_code  # COA global; maker tercatat di otorisasi.submission
    try:
        p = canonical_payload(payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e

    async with transaction() as conn:
        await _lock_tree(conn)
        if await _hold_exists(conn, p['account_code'], exclude_submission_id):
            raise HTTPException(
                409,
                f"Rekening '{p['account_code']}' masih memiliki pengajuan yang menunggu otorisasi. "
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        try:
            if p['action'] == 'create':
                await _validate_create(conn, p)
            elif p['action'] == 'edit':
                row = await _validate_edit(conn, p, for_update=True)
                if (row['account_name'] or '').strip() == p['account_name']:
                    raise ValueError('Tidak ada perubahan nama rekening')
            else:
                await _validate_delete(conn, p, for_update=True)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, safe_error(e)) from e
        yield


# ── Dispatcher ────────────────────────────────────────────────────────────────

async def _create(conn: Any, p: dict, user_id: str) -> None:
    parent = await _validate_create(conn, p)
    code = p['account_code']
    is_detail = bool(p['is_detail'])
    level = int(parent['account_level'] or 0) + 1
    actor = (user_id or '')[:_MAX_USER]

    await execute(
        'INSERT INTO transaction.account '
        '(account_code, account_name, account_type, is_detail, account_level, fl_parent_account, '
        ' fl_cpa_accountcode, isactivaoffbalancesheet, userid_create, time_create) '
        "VALUES ($1, $2, $3, $4, $5, $6, $7, 'F', $8, NOW())",
        code, p['account_name'], p['account_type'], 'T' if is_detail else 'F', level,
        p['parent_account_code'], p.get('cpa_account_code'), actor, conn=conn,
    )

    # accounthierarchy: satu baris per leluhur (rantai induk) + baris self. id dari sequence (tanpa default).
    ancestors = await fetch_all(
        'SELECT fl_parentaccountcode AS ancestor FROM transaction.accounthierarchy '
        'WHERE fl_childaccountcode = $1',
        p['parent_account_code'], conn=conn,
    )
    ancestor_codes = sorted({a['ancestor'] for a in ancestors if a['ancestor']} | {p['parent_account_code']})
    for ancestor in [*ancestor_codes, code]:
        await execute(
            "INSERT INTO transaction.accounthierarchy "
            "(accounthierarchy_id, fl_parentaccountcode, fl_childaccountcode) "
            "VALUES (nextval('transaction.seq_accounthierarchy'), $1, $2)",
            ancestor, code, conn=conn,
        )

    if not is_detail:
        return

    # accountinstance: semua enterprise.cabang × valuta (balance 0). Tanpa instance, posting jurnal ditolak.
    branches = [r['kode_cabang'] for r in await fetch_all(
        'SELECT kode_cabang FROM enterprise.cabang WHERE kode_cabang IS NOT NULL ORDER BY kode_cabang',
        conn=conn,
    )]
    currencies = [r['currency_code'] for r in await fetch_all(
        'SELECT currency_code FROM transaction.currency WHERE currency_code IS NOT NULL ORDER BY currency_code',
        conn=conn,
    )]
    if not branches or not currencies:
        raise ValueError('Daftar cabang/valuta kosong; instance rekening tidak dapat dibuat')
    for branch in branches:
        for currency in currencies:
            await execute(
                "INSERT INTO transaction.accountinstance "
                "(accountinstance_id, account_code, branch_code, currency_code, balance, isbolehinput) "
                "VALUES (nextval('transaction.seq_accountinstance'), $1, $2, $3, 0, 'T')",
                code, branch, currency, conn=conn,
            )
    if p.get('cpa_account_code'):
        await execute(
            'UPDATE transaction.accountinstance AS ai SET fl_cpa_accountinstance = cpa.accountinstance_id '
            'FROM transaction.accountinstance AS cpa '
            'WHERE ai.account_code = $1 AND cpa.account_code = $2 '
            'AND cpa.branch_code = ai.branch_code AND cpa.currency_code = ai.currency_code',
            code, p['cpa_account_code'], conn=conn,
        )


async def _edit(conn: Any, p: dict, user_id: str) -> None:
    await _validate_edit(conn, p, for_update=True)
    await execute(
        'UPDATE transaction.account SET account_name = $1, userid_last_modified = $2, '
        'time_last_modified = NOW() WHERE account_code = $3',
        p['account_name'], (user_id or '')[:_MAX_USER], p['account_code'], conn=conn,
    )


async def _delete(conn: Any, p: dict) -> None:
    await _validate_delete(conn, p, for_update=True)
    code = p['account_code']
    await execute(
        'DELETE FROM transaction.accounthierarchy WHERE fl_childaccountcode = $1 OR fl_parentaccountcode = $1',
        code, conn=conn,
    )
    # Legacy membiarkan accountinstance yatim; versi baru menghapusnya (saldo nol sudah dipastikan).
    await execute('DELETE FROM transaction.accountinstance WHERE account_code = $1', code, conn=conn)
    await execute('DELETE FROM transaction.account WHERE account_code = $1', code, conn=conn)


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> None:
    """Dispatcher `coa` (create/edit/delete) — satu transaksi, validasi ulang penuh di bawah lock."""
    del branch_code
    p = canonical_payload(dict(payload or {}))
    async with transaction() as conn:
        await _lock_tree(conn)
        if p['action'] == 'create':
            await _create(conn, p, user_id)
        elif p['action'] == 'edit':
            await _edit(conn, p, user_id)
        else:
            await _delete(conn, p)
    return None  # PK varchar → tanpa result_entity_id
