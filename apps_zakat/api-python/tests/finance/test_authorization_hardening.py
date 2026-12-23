"""Hardening alur otorisasi maker-checker (tanpa DB — repo di-mock).

Cakupan:
- approve ganda/bersamaan → hanya satu yang lolos, dispatcher 1x
- bulk approve dengan ID ganda → dedupe
- maker = checker → 403
- limit: payload tanpa `items` / amount 0 → fail-closed (PENDING)
- execute_dispatch idempoten + finalisasi tidak pernah kembali ke PENDING
- sweeper mereset PROCESSING lama
- klaim atomik batch upload
"""
from __future__ import annotations

import asyncio
import copy
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service

SVC = 'app.modules.finance.monitoring.authorization.service'


class FakeDB:
    """Simulasi minimal otorisasi.submission dengan semantik row lock (FOR UPDATE)."""

    def __init__(self, rows: dict[int, dict]):
        self.rows = rows
        self.logs: list[tuple] = []
        self._locks: dict[int, asyncio.Lock] = {}

    def _lock(self, sid: int) -> asyncio.Lock:
        return self._locks.setdefault(sid, asyncio.Lock())

    @asynccontextmanager
    async def transaction(self):
        conn = {'held': [], 'snapshot': {}, 'logs': len(self.logs)}
        try:
            yield conn
        except BaseException:
            # rollback: pulihkan baris yang dikunci txn ini (snapshot saat lock diambil)
            for sid, row in conn['snapshot'].items():
                self.rows[sid] = row
            del self.logs[conn['logs']:]
            raise
        finally:
            for lk in conn['held']:
                lk.release()

    async def lock_submission(self, conn, sid):
        lk = self._lock(sid)
        await lk.acquire()
        conn['held'].append(lk)
        await asyncio.sleep(0)  # beri kesempatan request lain berjalan
        row = self.rows.get(sid)
        conn['snapshot'][sid] = copy.deepcopy(row)
        conn['logs'] = len(self.logs)
        return copy.deepcopy(row) if row else None

    async def insert_approval_log_tx(self, conn, sid, level, who, status, notes):
        self.logs.append((sid, level, who, status))
        return len(self.logs)

    async def has_approved_in_current_round_tx(self, conn, sid, who, *, before_level):
        norm = (who or '').strip().upper()
        return any(
            l[0] == sid and l[3] == 'APPROVED' and (l[2] or '').strip().upper() == norm
            and l[1] < before_level
            for l in self.logs
        )

    async def transition_status(self, conn, sid, frm, to, *, clear_dispatch_error=False):
        r = self.rows.get(sid)
        if r and r['status'] == frm:
            r['status'] = to
            return True
        return False

    async def authorize_tx(self, conn, sid, frm):
        return await self.transition_status(conn, sid, frm, 'AUTHORIZED')

    async def advance_level_tx(self, conn, sid, level):
        r = self.rows.get(sid)
        if r and r['status'] == 'PENDING' and r['level_current'] == level:
            r['level_current'] = level + 1
            return True
        return False

    def patches(self):
        return [
            patch(f'{SVC}.repo.transaction', self.transaction),
            patch(f'{SVC}.repo.lock_submission', self.lock_submission),
            patch(f'{SVC}.repo.insert_approval_log_tx', self.insert_approval_log_tx),
            patch(f'{SVC}.repo.has_approved_in_current_round_tx', self.has_approved_in_current_round_tx),
            patch(f'{SVC}.repo.transition_status', self.transition_status),
            patch(f'{SVC}.repo.authorize_tx', self.authorize_tx),
            patch(f'{SVC}.repo.advance_level_tx', self.advance_level_tx),
        ]


def _sub(**kw) -> dict:
    base = {
        'id': 1, 'status': 'PENDING', 'level_current': 1, 'level_required': 1,
        'entity_type': 'penghimpunan', 'submitted_by': 'RAIS', 'branch_code': '001',
        'payload': {'items': [{'amount': 1000}]}, 'result_entity_id': None,
        'dispatch_error': None, 'dispatch_started_at': None, 'dispatched_at': None,
    }
    base.update(kw)
    return base


async def _with(db: FakeDB, coro_fn):
    ps = db.patches()
    for p in ps:
        p.start()
    try:
        return await coro_fn()
    finally:
        for p in reversed(ps):
            p.stop()


# ── 1. double approve ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_concurrent_double_approve_only_one_passes():
    db = FakeDB({1: _sub()})
    dispatcher = AsyncMock(return_value=42)

    async def run():
        with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
            return await asyncio.gather(
                service.start_approve(1, 'SPV1'),
                service.start_approve(1, 'SPV2'),
                return_exceptions=True,
            )

    results = await _with(db, run)
    ok = [r for r in results if isinstance(r, dict)]
    errs = [r for r in results if isinstance(r, HTTPException)]
    assert len(ok) == 1 and ok[0]['status'] == 'PROCESSING' and ok[0]['needs_dispatch']
    assert len(errs) == 1 and errs[0].status_code == 409
    assert db.rows[1]['status'] == 'PROCESSING'
    # approval log hanya untuk yang lolos (log yang kalah ter-rollback / tidak ditulis)
    assert [l[3] for l in db.logs] == ['APPROVED']


@pytest.mark.asyncio
async def test_approve_non_pending_is_409():
    db = FakeDB({1: _sub(status='PROCESSING')})
    with pytest.raises(HTTPException) as exc:
        await _with(db, lambda: service.start_approve(1, 'SPV1'))
    assert exc.value.status_code == 409
    assert db.logs == []


@pytest.mark.asyncio
async def test_bulk_approve_dedupes_ids():
    db = FakeDB({1: _sub(), 2: _sub(id=2)})
    dispatcher = AsyncMock(return_value=1)

    async def run():
        with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
            return await service.bulk_approve([1, 1, 2, 1], 'SPV1', 'all')

    results = await _with(db, run)
    assert [r['id'] for r in results] == [1, 2]
    assert sum(1 for r in results if r.get('needs_dispatch')) == 2


@pytest.mark.asyncio
async def test_multi_level_advance_is_conditional():
    db = FakeDB({1: _sub(level_required=2)})

    async def run():
        return await asyncio.gather(
            service.start_approve(1, 'SPV1'),
            service.start_approve(1, 'SPV2'),
            return_exceptions=True,
        )

    with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
        results = await _with(db, run)
    # Keduanya serial di bawah lock: pertama naik level 1→2, kedua (level 2 ≥ 2) → PROCESSING.
    statuses = sorted(r['status'] for r in results if isinstance(r, dict))
    assert statuses == ['PENDING', 'PROCESSING']
    assert db.rows[1]['level_current'] == 2


@pytest.mark.asyncio
async def test_concurrent_reject_only_one_passes():
    db = FakeDB({1: _sub()})

    async def run():
        return await asyncio.gather(
            service.reject(1, 'SPV1', 'x'),
            service.reject(1, 'SPV2', 'y'),
            return_exceptions=True,
        )

    results = await _with(db, run)
    assert sum(isinstance(r, dict) for r in results) == 1
    assert [r.status_code for r in results if isinstance(r, HTTPException)] == [409]
    assert db.rows[1]['status'] == 'REJECTED'


# ── 2. maker = checker ───────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize('authorizer', ['RAIS', 'rais', ' Rais '])
async def test_maker_cannot_approve_own_submission(authorizer):
    db = FakeDB({1: _sub(submitted_by='RAIS')})
    with pytest.raises(HTTPException) as exc:
        await _with(db, lambda: service.start_approve(1, authorizer))
    assert exc.value.status_code == 403
    assert db.rows[1]['status'] == 'PENDING'
    assert db.logs == []


# ── 3. limit fail-closed ─────────────────────────────────────────────────────

def _limit_patches(limit: float, sub_id: int = 50):
    return [
        patch(f'{SVC}.repo.get_entity_config', AsyncMock(return_value={'entity_type': 'x'})),
        patch(f'{SVC}.repo.get_user_limit', AsyncMock(return_value=limit)),
        patch(f'{SVC}.repo.create_submission', AsyncMock(return_value=sub_id)),
        patch(f'{SVC}.repo.submit_submission', AsyncMock()),
        patch(f'{SVC}.repo.claim_for_bypass_dispatch', AsyncMock(return_value=True)),
        patch(f'{SVC}.repo.insert_approval_log', AsyncMock(return_value=1)),
        patch(f'{SVC}.repo.finalize_authorized', AsyncMock(return_value=True)),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize('entity_type,payload', [
    # entity tanpa extractor & tanpa items (mis. zis_multi_bank_upload kelak)
    ('zis_multi_bank_upload', {'rows': [{'nominal': 10_000_000}]}),
    ('penghimpunan', {'actual_date': '2026-06-08'}),          # tanpa items
    ('penghimpunan', {'items': []}),                           # items kosong
    ('penghimpunan', {'items': [{'amount': 0}]}),              # total 0
    ('penghimpunan', {'items': [{'coa': '1'}]}),               # amount hilang
    ('penghimpunan', {'items': [{'amount': 'abc'}]}),          # amount tak valid
    ('penyaluran', {'items': [{'amount': 900}, {'amount': -800}]}),  # negatif
    ('uang_muka', {'employee_id': 'E1'}),                      # amount hilang
])
async def test_limit_fail_closed_when_total_unknown(entity_type, payload):
    dispatcher = AsyncMock(return_value=1)
    ps = _limit_patches(1_000_000.0)
    with patch.dict(f'{SVC}._DISPATCHERS', {entity_type: dispatcher}), \
         patch.dict(f'{SVC}.ENTITY_TRANSACTION_CODE', {entity_type: 'TX'}):
        for p in ps:
            p.start()
        try:
            result = await service.save_and_submit(entity_type, 'keuangan', payload, 'RAIS', '001')
        finally:
            for p in reversed(ps):
                p.stop()
    assert result['status'] == 'PENDING'
    assert result['bypassed_auth'] is False
    dispatcher.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('entity_type,payload,limit,expected', [
    ('penyaluran', {'items': [{'amount': 100}, {'amount': 200}]}, 500.0, 'AUTHORIZED'),
    ('penyaluran', {'items': [{'amount': 400}, {'amount': 200}]}, 500.0, 'PENDING'),
    ('uang_muka', {'amount': 300}, 500.0, 'AUTHORIZED'),
    ('uang_muka', {'amount': 3000}, 500.0, 'PENDING'),
    ('piutang', {'amount': '499.99'}, 500.0, 'AUTHORIZED'),
])
async def test_limit_uses_entity_extractor(entity_type, payload, limit, expected):
    dispatcher = AsyncMock(return_value=7)
    ps = _limit_patches(limit)
    with patch.dict(f'{SVC}._DISPATCHERS', {entity_type: dispatcher}):
        for p in ps:
            p.start()
        try:
            result = await service.save_and_submit(entity_type, 'keuangan', payload, 'RAIS', '001')
        finally:
            for p in reversed(ps):
                p.stop()
    assert result['status'] == expected
    assert dispatcher.await_count == (1 if expected == 'AUTHORIZED' else 0)


@pytest.mark.asyncio
async def test_bypass_claim_lost_does_not_dispatch():
    dispatcher = AsyncMock(return_value=7)
    ps = _limit_patches(500.0)
    with patch.dict(f'{SVC}._DISPATCHERS', {'penyaluran': dispatcher}):
        for p in ps:
            p.start()
        try:
            with patch(f'{SVC}.repo.claim_for_bypass_dispatch', AsyncMock(return_value=False)):
                with pytest.raises(HTTPException) as exc:
                    await service.save_and_submit(
                        'penyaluran', 'keuangan', {'items': [{'amount': 1}]}, 'RAIS', '001',
                    )
        finally:
            for p in reversed(ps):
                p.stop()
    assert exc.value.status_code == 409
    dispatcher.assert_not_called()


# ── 4. dispatcher idempotent + finalisasi ────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_dispatch_skips_when_not_processing():
    dispatcher = AsyncMock()
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='AUTHORIZED'))), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    dispatcher.assert_not_called()


@pytest.mark.asyncio
async def test_execute_dispatch_skips_dispatcher_when_result_exists():
    dispatcher = AsyncMock()
    finalize = AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.get_submission',
               AsyncMock(return_value=_sub(status='PROCESSING', result_entity_id=99))), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    dispatcher.assert_not_called()
    finalize.assert_awaited_once_with(1, 99)


@pytest.mark.asyncio
async def test_execute_dispatch_failure_reverts_to_pending():
    revert = AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', AsyncMock(return_value=True)), \
         patch(f'{SVC}.repo.revert_processing', revert), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock(side_effect=RuntimeError('boom'))}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    # S8: pesan exception non-bisnis tidak bocor ke dispatch_error (ditampilkan di UI),
    # tapi alasan tetap informatif: jenis error + no. submission.
    sid, status, msg = revert.await_args.args
    assert (sid, status) == (1, 'PENDING')
    assert 'boom' not in msg and 'RuntimeError' in msg and '#1' in msg


@pytest.mark.asyncio
async def test_execute_dispatch_business_error_message_kept():
    revert = AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', AsyncMock(return_value=True)), \
         patch(f'{SVC}.repo.revert_processing', revert), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock(side_effect=ValueError('Saldo tidak cukup'))}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    revert.assert_awaited_once_with(1, 'PENDING', 'Saldo tidak cukup')


@pytest.mark.asyncio
async def test_finalize_failure_after_dispatch_never_reverts_to_pending():
    revert = AsyncMock()
    mark = AsyncMock()
    finalize = AsyncMock(side_effect=ConnectionError('db down'))
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', AsyncMock(return_value=True)), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch(f'{SVC}.repo.revert_processing', revert), \
         patch(f'{SVC}.repo.mark_dispatched_unfinalized', mark), \
         patch(f'{SVC}._FINALIZE_RETRY_DELAY_S', 0), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock(return_value=55)}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    assert finalize.await_count == service._FINALIZE_ATTEMPTS
    revert.assert_not_called()
    mark.assert_awaited_once()
    sid, rid, msg = mark.await_args.args
    assert (sid, rid) == (1, 55) and msg.startswith(service.DISPATCHED_MARKER)


# ── 4b. sweeper ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_sweeper_resets_stale_processing():
    sweep = AsyncMock(return_value={'finalized': [3], 'reset': [1, 2], 'manual': [4]})
    with patch(f'{SVC}.repo.sweep_stale_processing', sweep):
        result = await service.sweep_stale_processing()
    assert result == {'finalized': [3], 'reset': [1, 2], 'manual': [4]}
    minutes, marker, msg, manual_msg = sweep.await_args.args
    assert minutes == service.STALE_PROCESSING_MINUTES == 15
    assert marker == service.DISPATCHED_MARKER
    assert 'Reset otomatis' in msg
    assert manual_msg.startswith(service.MANUAL_CHECK_MARKER)


def test_sweeper_sql_only_touches_stale_processing():
    """Guard SQL: hanya PROCESSING lebih tua dari N menit; yang sudah didispatch → AUTHORIZED."""
    import inspect
    from app.modules.finance.monitoring.authorization import repo
    src = inspect.getsource(repo.sweep_stale_processing)
    assert src.count("WHERE status = 'PROCESSING'") == 3
    assert src.count('make_interval(mins => $1)') == 3
    assert 'result_entity_id IS NOT NULL' in src
    # finalisasi harus dijalankan SEBELUM reset agar baris tersebut tidak ikut di-reset
    assert src.index("SET status = 'AUTHORIZED'") < src.index("SET status = 'PENDING'")


@pytest.mark.asyncio
async def test_run_sweeper_forever_survives_errors():
    calls = 0

    async def flaky(*a, **k):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError('db hiccup')
        if calls >= 3:
            raise asyncio.CancelledError
        return {'finalized': [], 'reset': []}

    with patch(f'{SVC}.repo.sweep_stale_processing', flaky):
        with pytest.raises(asyncio.CancelledError):
            await service.run_sweeper_forever(interval_seconds=0)
    assert calls == 3


# ── 5. batch upload klaim atomik ─────────────────────────────────────────────

def test_batch_claim_sql_is_conditional():
    import inspect
    from app.modules.finance.transaction._shared import repository
    src = inspect.getsource(repository.claim_batch_processing)
    assert "SET authstatus = 'Q'" in src
    assert "COALESCE(authstatus, 'P') IN ('P', 'F')" in src
    assert 'RETURNING' in src


@pytest.mark.asyncio
async def test_batch_approve_endpoint_409_when_claim_lost():
    from app.modules.finance.upload.collection import router as r
    bg = type('BG', (), {'add_task': lambda self, *a, **k: tasks.append(a)})()
    tasks: list = []
    req = r.ApproveRequest(authorized_user='SPV', branch_code='001', inputer='RAIS')
    with patch.object(r.txrepo, 'get_batch_header', AsyncMock(return_value={'batchid': 1, 'authstatus': 'Q'})), \
         patch.object(r.txrepo, 'claim_batch_processing', AsyncMock(return_value=False)):
        resp = await r.approve_endpoint(1, req, bg)
    assert resp.status_code == 409
    assert tasks == []

    with patch.object(r.txrepo, 'get_batch_header', AsyncMock(return_value={'batchid': 1, 'authstatus': 'P'})), \
         patch.object(r.txrepo, 'claim_batch_processing', AsyncMock(return_value=True)):
        resp = await r.approve_endpoint(1, req, bg)
    assert len(tasks) == 1


_SQLSTATE = {'UniqueViolationError': '23505', 'ForeignKeyViolationError': '23503',
             'NotNullViolationError': '23502', 'CheckViolationError': '23514'}


def _pg(cls, **fields):
    import asyncpg
    exc = getattr(asyncpg, cls).new({'C': _SQLSTATE[cls], 'M': 'SECRET value=123', 'D': 'Key (x)=(SECRET)', **fields})
    assert type(exc).__name__ == cls
    return exc


@pytest.mark.parametrize('exc,expect', [
    (lambda: _pg('UniqueViolationError', n='uq_transaction_transactionid'), 'duplikat pada uq_transaction_transactionid'),
    (lambda: _pg('ForeignKeyViolationError', n='fk_item_account'), 'referensi tidak ditemukan (fk_item_account)'),
    (lambda: _pg('NotNullViolationError', t='transaction', c='actualdate'), 'transaction.actualdate kosong'),
    (lambda: _pg('CheckViolationError', n='ck_amount'), 'aturan validasi database (ck_amount)'),
    (lambda: KeyError('cash_account_no'), "field 'cash_account_no' tidak ada"),
    (lambda: ConnectionError('db host 10.0.0.1 down'), 'aman diotorisasi ulang'),
])
def test_dispatch_failure_message_informative_without_leaking(exc, expect):
    msg = service.dispatch_failure_message(exc(), 7)
    assert expect in msg
    assert 'SECRET' not in msg and '10.0.0.1' not in msg and len(msg) <= 500


def test_dispatch_failure_message_business_error_kept():
    assert service.dispatch_failure_message(ValueError('Saldo tidak cukup'), 7) == 'Saldo tidak cukup'
