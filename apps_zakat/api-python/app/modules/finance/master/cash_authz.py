"""Otorisasi master Kas — logika bersama `cash_branch` (Kas Besar/Cabang) & `petty_cash` (Kas Kecil).

[COA-KAS] Port `authorize()` legacy (TRANS021-023 Kas Besar, TRANS026-028 Kas Kecil), maker-checker.

Entity (FROZEN, bukan istilah legacy): `cash_branch` → `cashaccounttype='R'`, `petty_cash` → `'P'`.
Setiap entity punya `create_from_payload` (dispatcher) dan `submit_guard` (hold + pra-validasi)
tipis di modulnya masing-masing yang memanggil fungsi di sini.

Payload (`action` ∈ create | edit | delete; semua key English snake_case):
  create: account_name, branch_code, currency_code, account_interface, cash_code?, opening_date?,
          [petty_cash] holder_username?, fund_category?
  edit  : account_no, account_name, account_interface, cash_code?, branch_code (= cabang rekening,
          dikunci), [cash_branch] currency_code? (dikunci), [petty_cash] holder_username?, fund_category?
  delete: account_no, branch_code

Integritas (DB tanpa FK/unique — semua ditegakkan di sini, dua kali: saat submit (guard) dan saat
dispatch, dengan advisory lock + FOR UPDATE):
  - Kas Besar: satu per cabang × valuta;  `cashcode` unik lintas semua `cashaccount`;
  - GL Interface = akun detail (`is_detail='T'`); cabang aktif; valuta ada; pemegang = user ada;
  - edit/delete: discriminator `cashaccounttype` + cabang rekening = cabang submission;
  - hapus: tolak bila ada `accounttransactionitem` atau saldo ≠ 0.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared.db import execute, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_CASH_BRANCH = 'cash_branch'
ENTITY_PETTY_CASH = 'petty_cash'
CASH_ENTITIES = frozenset({ENTITY_CASH_BRANCH, ENTITY_PETTY_CASH})
HOLD_STATUSES = ('PENDING', 'PROCESSING')

# entity_type → (cashaccounttype, label)
KIND_TYPE: dict[str, str] = {ENTITY_CASH_BRANCH: 'R', ENTITY_PETTY_CASH: 'P'}
KIND_LABEL: dict[str, str] = {ENTITY_CASH_BRANCH: 'Kas Besar', ENTITY_PETTY_CASH: 'Kas Kecil'}

# Jenis dana default Kas Kecil (keputusan pemilik): Z,I,W,A,N,T (label legacy di FE).
FUND_CATEGORIES = frozenset({'Z', 'I', 'W', 'A', 'N', 'T'})

ACTIONS = ('create', 'edit', 'delete')
_MAX_NAME = 50          # financialaccount.accountname
_MAX_CASH_CODE = 10     # cashaccount.cashcode
_MAX_ACCOUNT_NO = 30
_MAX_USERNAME = 30

# key payload yang dipertahankan per action (sisanya — termasuk klaim klien — dibuang), `_display` selalu lolos.
_KEYS_COMMON = ('action', 'account_name', 'branch_code', 'account_interface', 'cash_code')
_KEYS: dict[tuple[str, str], tuple[str, ...]] = {
    (ENTITY_CASH_BRANCH, 'create'): (*_KEYS_COMMON, 'currency_code', 'opening_date'),
    (ENTITY_CASH_BRANCH, 'edit'): (*_KEYS_COMMON, 'account_no', 'currency_code'),
    (ENTITY_PETTY_CASH, 'create'): (
        *_KEYS_COMMON, 'currency_code', 'opening_date', 'holder_username', 'fund_category',
    ),
    (ENTITY_PETTY_CASH, 'edit'): (
        *_KEYS_COMMON, 'account_no', 'currency_code', 'holder_username', 'fund_category',
    ),
    (ENTITY_CASH_BRANCH, 'delete'): ('action', 'account_no', 'branch_code'),
    (ENTITY_PETTY_CASH, 'delete'): ('action', 'account_no', 'branch_code'),
}


# ── Kanonisasi payload (murni, tanpa DB) ──────────────────────────────────────

def _text(raw: Any, field: str, *, max_len: int, required: bool) -> str | None:
    if raw is None:
        if required:
            raise ValueError(f'{field} wajib diisi')
        return None
    if not isinstance(raw, str):
        raise ValueError(f'{field} harus berupa teks')
    text = raw.strip()
    if not text:
        if required:
            raise ValueError(f'{field} wajib diisi')
        return None
    if len(text) > max_len:
        raise ValueError(f'{field} maksimal {max_len} karakter')
    return text


def _opening_date(raw: Any) -> date | None:
    if raw is None or raw == '':
        return None
    if isinstance(raw, datetime):
        raise ValueError('Tgl Buka harus berformat YYYY-MM-DD')
    if isinstance(raw, str) and len(raw.strip()) == 10:
        try:
            return date.fromisoformat(raw.strip())
        except ValueError:
            pass
    raise ValueError('Tgl Buka harus berformat YYYY-MM-DD')


def canonical_payload(entity_type: str, payload: dict) -> dict:
    """Kembalikan payload bersih (key whitelist, nilai ter-strip, tervalidasi bentuknya).

    Tidak menyentuh DB. `ValueError` berisi pesan untuk user."""
    if entity_type not in KIND_TYPE:
        raise ValueError('Jenis pengajuan kas tidak dikenal')
    src = payload if isinstance(payload, dict) else {}
    action = src.get('action', 'create')
    if action not in ACTIONS:
        raise ValueError(f"Aksi '{action}' tidak dikenal")
    out: dict[str, Any] = {'action': action}

    if action in ('edit', 'delete'):
        out['account_no'] = _text(src.get('account_no'), 'No. Rekening', max_len=_MAX_ACCOUNT_NO, required=True)
    if action in ('create', 'edit', 'delete'):
        out['branch_code'] = _text(src.get('branch_code'), 'Cabang', max_len=20, required=action == 'create')
    if action == 'delete':
        return {k: v for k, v in out.items() if v is not None or k == 'account_no'}

    out['account_name'] = _text(src.get('account_name'), 'Nama Rekening', max_len=_MAX_NAME, required=True)
    out['account_interface'] = _text(src.get('account_interface'), 'GL Interface', max_len=20, required=True)
    out['cash_code'] = _text(src.get('cash_code'), 'Kode Kas', max_len=_MAX_CASH_CODE, required=False)
    out['currency_code'] = _text(src.get('currency_code'), 'Valuta', max_len=5, required=action == 'create')
    if action == 'create':
        od = _opening_date(src.get('opening_date'))
        out['opening_date'] = od.isoformat() if od else None

    if entity_type == ENTITY_PETTY_CASH:
        holder = _text(src.get('holder_username'), 'Pemegang kas', max_len=_MAX_USERNAME, required=False)
        out['holder_username'] = holder.upper() if holder else None
        fund = _text(src.get('fund_category'), 'Jenis Dana', max_len=1, required=False)
        fund = fund.upper() if fund else None
        if fund is not None and fund not in FUND_CATEGORIES:
            raise ValueError(f"Jenis Dana '{fund}' tidak dikenal")
        out['fund_category'] = fund
    return out


def normalize_in_place(entity_type: str, payload: dict) -> dict:
    """Ganti isi `payload` dengan versi kanonik (B12: buang key asing); `_display` dipertahankan."""
    clean = canonical_payload(entity_type, payload)
    allowed = _KEYS[(entity_type, clean['action'])]
    display = payload.get('_display') if isinstance(payload, dict) else None
    payload.clear()
    payload.update({k: v for k, v in clean.items() if k in allowed})
    if display is not None:
        payload['_display'] = display
    return payload


# ── Kunci & pencarian ─────────────────────────────────────────────────────────

def lock_keys(entity_type: str, clean: dict) -> list[str]:
    """Kunci advisory yang dibutuhkan, terurut (urutan tetap → tanpa deadlock)."""
    keys: set[str] = set()
    action = clean['action']
    if action == 'create' and entity_type == ENTITY_CASH_BRANCH:
        keys.add(f"cash:branch:{clean['branch_code']}:{clean['currency_code']}")
    if action in ('edit', 'delete'):
        keys.add(f"cash:acct:{clean['account_no']}")
    if action in ('create', 'edit') and clean.get('cash_code'):
        keys.add(f"cash:code:{clean['cash_code']}")
    return sorted(keys)


async def _acquire_locks(conn: Any, keys: list[str]) -> None:
    for key in keys:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', key)


async def _lock_account(conn: Any, entity_type: str, account_no: str) -> dict:
    """Pastikan `account_no` bertipe kas yang benar & kunci barisnya (FOR UPDATE)."""
    row = await fetch_one(
        """
        SELECT ca.accountno, fa.branchcode, fa.currencycode, fa.balance
        FROM transaction.cashaccount ca
        JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
        WHERE ca.accountno = $1 AND ca.cashaccounttype = $2
        FOR UPDATE OF ca, fa
        """,
        account_no, KIND_TYPE[entity_type], conn=conn,
    )
    if not row:
        raise ValueError(f"Rekening {KIND_LABEL[entity_type]} '{account_no}' tidak ditemukan")
    return row


async def _hold_exists(
    conn: Any, clean: dict, entity_type: str, exclude_submission_id: int | None,
) -> str | None:
    """Pesan konflik bila ada pengajuan kas lain (kedua entity) PENDING/PROCESSING pada objek yang sama."""
    base = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[]))'
    )
    params: list[Any] = [sorted(CASH_ENTITIES), list(HOLD_STATUSES)]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        base += f' AND s.id <> ${len(params)}'

    async def exists(extra: str, *extra_params: Any) -> bool:
        ps = [*params, *extra_params]
        # placeholder $n pada `extra` dihitung relatif terhadap panjang params dasar
        sql = base + extra.format(*[len(params) + i + 1 for i in range(len(extra_params))])
        return await fetch_one(sql + ' LIMIT 1', *ps, conn=conn) is not None

    action = clean['action']
    if action in ('edit', 'delete'):
        if await exists(" AND s.payload->>'account_no' = ${0}", clean['account_no']):
            return 'Rekening ini masih memiliki pengajuan yang menunggu otorisasi. Selesaikan terlebih dahulu.'
    if action == 'create' and entity_type == ENTITY_CASH_BRANCH:
        if await exists(
            " AND s.entity_type = 'cash_branch' AND s.payload->>'action' = 'create'"
            " AND s.payload->>'branch_code' = ${0} AND s.payload->>'currency_code' = ${1}",
            clean['branch_code'], clean['currency_code'],
        ):
            return 'Sudah ada pengajuan Kas Besar untuk cabang dan valuta ini yang menunggu otorisasi.'
    if action in ('create', 'edit') and clean.get('cash_code'):
        if await exists(
            " AND s.payload->>'action' IN ('create', 'edit') AND s.payload->>'cash_code' = ${0}",
            clean['cash_code'],
        ):
            return 'Kode Kas ini sudah dipakai pengajuan lain yang menunggu otorisasi.'
    return None


# ── Validasi terhadap DB (dipanggil guard & dispatcher, setelah lock) ─────────

async def validate_against_db(
    conn: Any, entity_type: str, clean: dict, branch_code: str,
) -> dict | None:
    """Validasi semua aturan integritas. Return baris rekening terkunci (edit/delete) atau None.

    `branch_code` = cabang submission (dari sesi maker; BFF mengunci user single-branch)."""
    action = clean['action']
    effective_branch = clean.get('branch_code') or branch_code
    if effective_branch != branch_code:
        raise ValueError('Cabang pengajuan tidak sesuai dengan cabang rekening')

    existing: dict | None = None
    if action in ('edit', 'delete'):
        existing = await _lock_account(conn, entity_type, clean['account_no'])
        if (existing['branchcode'] or '').strip() != effective_branch:
            # Tidak membocorkan keberadaan rekening cabang lain.
            raise ValueError(f"Rekening {KIND_LABEL[entity_type]} '{clean['account_no']}' tidak ditemukan")

    if action == 'delete':
        used = await fetch_one(
            'SELECT 1 AS used FROM transaction.accounttransactionitem WHERE accountno = $1 LIMIT 1',
            clean['account_no'], conn=conn,
        )
        if used:
            raise ValueError('Data tidak dapat dihapus karena menjadi referensi oleh data lain')
        if existing and existing['balance'] not in (None, 0):
            raise ValueError('Rekening yang masih memiliki saldo tidak dapat dihapus')
        return existing

    if action == 'edit' and clean.get('currency_code') and (
        clean['currency_code'] != (existing['currencycode'] or '').strip()
    ):
        raise ValueError('Valuta rekening tidak dapat diubah')

    if action == 'create':
        branch = await fetch_one(
            "SELECT 1 AS ok FROM transaction.branch WHERE branchcode = $1 AND isactive = 'T'",
            effective_branch, conn=conn,
        )
        if not branch:
            raise ValueError(f"Cabang '{effective_branch}' tidak ditemukan atau tidak aktif")
        currency = await fetch_one(
            'SELECT 1 AS ok FROM transaction.currency WHERE currency_code = $1',
            clean['currency_code'], conn=conn,
        )
        if not currency:
            raise ValueError(f"Valuta '{clean['currency_code']}' tidak ditemukan")
        if entity_type == ENTITY_CASH_BRANCH:
            dup = await fetch_one(
                """
                SELECT ca.accountno
                FROM transaction.cashaccount ca
                JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
                WHERE ca.cashaccounttype = 'R' AND fa.branchcode = $1 AND fa.currencycode = $2
                LIMIT 1
                """,
                effective_branch, clean['currency_code'], conn=conn,
            )
            if dup:
                raise ValueError('Untuk 1 Kode Cabang hanya diperbolehkan memiliki 1 Kas Besar per valuta')

    gl = await fetch_one(
        "SELECT 1 AS ok FROM transaction.account WHERE account_code = $1 AND is_detail = 'T'",
        clean['account_interface'], conn=conn,
    )
    if not gl:
        raise ValueError(f"GL Interface '{clean['account_interface']}' bukan akun detail yang valid")

    if clean.get('cash_code'):
        params: list[Any] = [clean['cash_code']]
        sql = 'SELECT accountno FROM transaction.cashaccount WHERE cashcode = $1'
        if action == 'edit':
            params.append(clean['account_no'])
            sql += ' AND accountno <> $2'
        if await fetch_one(sql + ' LIMIT 1', *params, conn=conn):
            raise ValueError('Kode Kas yang diinput telah digunakan')

    if entity_type == ENTITY_PETTY_CASH and clean.get('holder_username'):
        holder = await fetch_one(
            'SELECT 1 AS ok FROM enterprise.userapp WHERE UPPER(id_user) = $1',
            clean['holder_username'], conn=conn,
        )
        if not holder:
            raise ValueError(f"Pemegang kas '{clean['holder_username']}' tidak ditemukan")
    return existing


# ── Submit guard (hold + pra-validasi) ────────────────────────────────────────

@asynccontextmanager
async def submit_guard(
    entity_type: str, payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Kanonkan payload, tolak 409 bila ada pengajuan kas tertunda pada objek yang sama, pra-validasi (422).

    Lock advisory ditahan sampai pengajuan tersimpan (blok `yield` mencakup `create_submission`)."""
    try:
        clean = canonical_payload(entity_type, payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e
    normalize_in_place(entity_type, payload)

    async with transaction() as conn:
        await _acquire_locks(conn, lock_keys(entity_type, clean))
        conflict = await _hold_exists(conn, clean, entity_type, exclude_submission_id)
        if conflict:
            raise HTTPException(409, conflict)
        try:
            await validate_against_db(conn, entity_type, clean, branch_code)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, safe_error(e)) from e
        yield


# ── Dispatcher ────────────────────────────────────────────────────────────────

async def dispatch(entity_type: str, payload: dict, user_id: str, branch_code: str) -> None:
    """Eksekusi create/edit/delete dalam satu transaksi. Validasi ulang penuh (payload tersimpan tak dipercaya)."""
    clean = canonical_payload(entity_type, payload)
    cash_type = KIND_TYPE[entity_type]
    action = clean['action']

    async with transaction() as conn:
        await _acquire_locks(conn, lock_keys(entity_type, clean))
        await validate_against_db(conn, entity_type, clean, branch_code)

        if action == 'create':
            branch, currency = clean['branch_code'], clean['currency_code']
            if entity_type == ENTITY_CASH_BRANCH:
                account_no = f'BC.{branch}.{currency}'
            else:
                seq = await fetch_one("SELECT nextval('transaction.seq_pettycashid') AS seq", conn=conn)
                account_no = f"PC.{branch}.{currency}.{int((seq or {}).get('seq', 0)):04d}"
            if await fetch_one(
                'SELECT 1 AS used FROM transaction.financialaccount WHERE accountno = $1',
                account_no, conn=conn,
            ):
                raise ValueError(f"Rekening '{account_no}' sudah ada")
            await execute(
                """
                INSERT INTO transaction.financialaccount
                    (accountno, accountname, branchcode, currencycode,
                     financialaccounttype, status, balance, balancedeposit, openingdate)
                VALUES ($1, $2, $3, $4, 'C', 'A', 0, 0, $5)
                """,
                account_no, clean['account_name'], branch, currency,
                date.fromisoformat(clean['opening_date']) if clean.get('opening_date') else date.today(),
                conn=conn,
            )
            await execute(
                """
                INSERT INTO transaction.cashaccount
                    (accountno, cashaccounttype, accountinterface, cashcode, accountcurrency,
                     username, fundcategory)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                account_no, cash_type, clean['account_interface'], clean.get('cash_code'), currency,
                clean.get('holder_username'), clean.get('fund_category'),
                conn=conn,
            )
            return

        account_no = clean['account_no']
        if action == 'edit':
            # Cabang & valuta dikunci (AccountNo memuat keduanya) → tidak ada di SET.
            await execute(
                'UPDATE transaction.financialaccount SET accountname = $1 WHERE accountno = $2',
                clean['account_name'], account_no, conn=conn,
            )
            if entity_type == ENTITY_PETTY_CASH:
                await execute(
                    """
                    UPDATE transaction.cashaccount SET
                        accountinterface = $1, cashcode = $2, username = $3, fundcategory = $4
                    WHERE accountno = $5 AND cashaccounttype = 'P'
                    """,
                    clean['account_interface'], clean.get('cash_code'),
                    clean.get('holder_username'), clean.get('fund_category'), account_no, conn=conn,
                )
            else:
                await execute(
                    """
                    UPDATE transaction.cashaccount SET accountinterface = $1, cashcode = $2
                    WHERE accountno = $3 AND cashaccounttype = 'R'
                    """,
                    clean['account_interface'], clean.get('cash_code'), account_no, conn=conn,
                )
            return

        # delete — urutan legacy: cashaccount lalu financialaccount
        await execute(
            'DELETE FROM transaction.cashaccount WHERE accountno = $1 AND cashaccounttype = $2',
            account_no, cash_type, conn=conn,
        )
        await execute(
            "DELETE FROM transaction.financialaccount WHERE accountno = $1 AND financialaccounttype = 'C'",
            account_no, conn=conn,
        )
