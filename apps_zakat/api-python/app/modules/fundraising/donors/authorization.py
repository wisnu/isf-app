"""Otorisasi maker-checker Donatur Individu & Korporat (grup FUND-011, keputusan K2 hybrid).

Entity (`entity_type` FROZEN — key `otorisasi.entity_config`, registry, literal FE):
  - `donor_individual`  (legacy FUND007 + FUND008)
  - `donor_corporate`   (legacy FUND005 + FUND006)

`payload.action` = `create` | `update`. Tambah/ubah donatur TIDAK langsung menulis
`fund.donor`; BFF memanggil `save-and-submit`, lalu dispatcher di sini dijalankan setelah
SPVPHP menyetujui. Aktif/nonaktif tetap langsung (`service.toggle_status`).

Isi modul:
  - dispatcher `create_individual_from_payload` / `create_corporate_from_payload`
    (signature registry: `(payload, user_id, branch_code) -> donor_id`);
  - `*_submit_guard` — dipasang otorisasi di SEMUA jalur submit: pre-validasi payload
    (422 sinkron) + hold "satu perubahan tertunda per donatur" (409);
  - `list_pending` — submission PENDING/PROCESSING per entity (badge "Menunggu otorisasi").

Pola entity fund lain (marketer, target): lihat README grup 011.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.modules.fundraising.donors import service
from app.modules.fundraising.donors.schema import (
    CreateUpdateCorporateBody,
    CreateUpdateIndividualBody,
)
from app.shared.db import fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

ENTITY_INDIVIDUAL = 'donor_individual'
ENTITY_CORPORATE = 'donor_corporate'
DONOR_ENTITIES = frozenset({ENTITY_INDIVIDUAL, ENTITY_CORPORATE})

# Nilai kolom fund.donor.donortype per entity.
_DONOR_TYPE = {ENTITY_INDIVIDUAL: 'P', ENTITY_CORPORATE: 'C'}
_BODY_MODEL = {
    ENTITY_INDIVIDUAL: CreateUpdateIndividualBody,
    ENTITY_CORPORATE: CreateUpdateCorporateBody,
}
_LABEL = {ENTITY_INDIVIDUAL: 'Donatur Individu', ENTITY_CORPORATE: 'Donatur Korporat'}

HOLD_STATUSES = ('PENDING', 'PROCESSING')
_ACTIONS = ('create', 'update')

# Kunci payload yang bukan field form (metadata otorisasi) — dibuang sebelum membentuk body.
_META_KEYS = frozenset({'action', 'donor_id', 'before'})


# ── Payload helpers ───────────────────────────────────────────────────────────

def payload_action(payload: dict) -> str:
    action = str((payload or {}).get('action') or 'create').lower()
    if action not in _ACTIONS:
        raise ValueError("payload.action harus 'create' atau 'update'")
    return action


def payload_donor_id(payload: dict) -> int:
    raw = (payload or {}).get('donor_id')
    try:
        donor_id = int(raw)
    except (TypeError, ValueError):
        raise ValueError('payload.donor_id wajib berupa angka untuk action update') from None
    if donor_id <= 0:
        raise ValueError('payload.donor_id tidak valid')
    return donor_id


def build_body(entity_type: str, payload: dict):
    """Bentuk body form (pydantic) dari payload. Field tak dikenal diabaikan."""
    fields = {k: v for k, v in (payload or {}).items() if k not in _META_KEYS}
    return _BODY_MODEL[entity_type].model_validate(fields)


async def _validate(entity_type: str, payload: dict, exclude_donor_id: int | None) -> None:
    """Validasi bisnis yang SAMA dengan tulis langsung (dipakai saat submit dan saat dispatch)."""
    body = build_body(entity_type, payload)
    if not (body.donor_name or '').strip():
        raise ValueError('Nama donatur wajib diisi')
    if entity_type == ENTITY_INDIVIDUAL:
        await service.check_individual_rules(body, exclude_donor_id=exclude_donor_id)


async def _load_donor(conn: Any, donor_id: int, entity_type: str, branch_code: str, *, lock: bool):
    """Donatur milik cabang submission dan bertipe sesuai entity; None bila tidak cocok."""
    sql = (
        'SELECT donorid, status FROM fund.donor '
        'WHERE donorid = $1 AND donortype = $2 AND branchcode = $3'
    )
    if lock:
        sql += ' FOR UPDATE'
    return await fetch_one(sql, donor_id, _DONOR_TYPE[entity_type], branch_code or '', conn=conn)


# ── Dispatcher (dipanggil otorisasi setelah approve) ─────────────────────────

async def _dispatch(entity_type: str, payload: dict, user_id: str, branch_code: str) -> int:
    action = payload_action(payload)
    if action == 'update':
        donor_id = payload_donor_id(payload)
        await _validate(entity_type, payload, exclude_donor_id=donor_id)
        # Cek cabang: donatur WAJIB milik cabang submission (bukan dari body).
        row = await _load_donor(None, donor_id, entity_type, branch_code, lock=False)
        if not row:
            raise ValueError(f'{_LABEL[entity_type]} {donor_id} tidak ditemukan di cabang submission')
        body = build_body(entity_type, payload)
        # Status aktif/nonaktif hanya lewat toggle langsung — jangan ditimpa oleh edit tertunda.
        body.status = row['status']
        body.branch_code = branch_code
        if entity_type == ENTITY_INDIVIDUAL:
            await service.update_individual(donor_id, body)
        else:
            await service.update_corporate(donor_id, body)
        return donor_id

    await _validate(entity_type, payload, exclude_donor_id=None)
    body = build_body(entity_type, payload)
    body.branch_code = branch_code  # cabang dari submission (session maker), bukan body
    # input_user = MAKER (submitted_by), bukan approver.
    if entity_type == ENTITY_INDIVIDUAL:
        return await service.create_individual(body, input_user=user_id)
    return await service.create_corporate(body, input_user=user_id)


async def create_individual_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    return await _dispatch(ENTITY_INDIVIDUAL, payload, user_id, branch_code)


async def create_corporate_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    return await _dispatch(ENTITY_CORPORATE, payload, user_id, branch_code)


# ── Submit guard: pre-validasi + hold ─────────────────────────────────────────

async def _pending_for_donor(
    conn: Any, entity_type: str, donor_id: int, exclude_submission_id: int | None,
):
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) '
        "AND s.payload->>'donor_id' = $3"
    )
    params: list = [entity_type, list(HOLD_STATUSES), str(donor_id)]
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn)


@asynccontextmanager
async def _submit_guard(
    entity_type: str, payload: dict, branch_code: str, exclude_submission_id: int | None,
) -> AsyncIterator[None]:
    try:
        action = payload_action(payload)
        donor_id = payload_donor_id(payload) if action == 'update' else None
        if donor_id is not None:
            payload['donor_id'] = donor_id  # kanonik (int) agar hold tidak lolos via '05'/5.0
        await _validate(entity_type, payload, exclude_donor_id=donor_id)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 — ValidationError/ValueError → 422 sinkron
        raise HTTPException(422, safe_error(e)) from e

    if action == 'create':
        yield  # donor belum ada → tidak ada objek yang dikunci
        return

    # update: kunci baris donatur (cabang submission), tolak bila sudah ada perubahan tertunda.
    async with transaction() as conn:
        row = await _load_donor(conn, donor_id, entity_type, branch_code, lock=True)
        if not row:
            raise HTTPException(
                422, f'{_LABEL[entity_type]} {donor_id} tidak ditemukan di cabang submission',
            )
        if await _pending_for_donor(conn, entity_type, donor_id, exclude_submission_id):
            raise HTTPException(
                409,
                f'{_LABEL[entity_type]} ini masih memiliki perubahan yang menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        yield


def individual_submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return _submit_guard(ENTITY_INDIVIDUAL, payload, branch_code, exclude_submission_id)


def corporate_submit_guard(payload: dict, branch_code: str, exclude_submission_id: int | None = None):
    return _submit_guard(ENTITY_CORPORATE, payload, branch_code, exclude_submission_id)


# ── Daftar pending (badge "Menunggu otorisasi" di list donatur) ───────────────

async def list_pending(entity_type: str, scope_branch: str | None = None) -> list[dict]:
    if entity_type not in DONOR_ENTITIES:
        raise ValueError('entity_type tidak dikenal')
    params: list = [entity_type, list(HOLD_STATUSES)]
    sql = (
        'SELECT s.id AS submission_id, s.status, '
        "s.payload->>'action' AS action, s.payload->>'donor_id' AS donor_id, "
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
        did = r.get('donor_id')
        out.append({
            'submission_id': r['submission_id'],
            'status': r['status'],
            'action': r.get('action') or 'create',
            'donor_id': int(did) if did and str(did).isdigit() else None,
            'submitted_at': r.get('submitted_at'),
        })
    return out
