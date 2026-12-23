"""Fase 3 security hardening otorisasi (tanpa DB — repo di-mock).

- S3  : approver yang sama tidak boleh menyetujui dua level pada submission yang sama
- S14 : idempotency dispatcher (dispatch_started_at / dispatched_at) — tidak pernah
        dijalankan ulang / di-reset bila hasil dispatch tidak diketahui
- S15 : sweeper batch upload 'Q' macet + approve_batch berhenti bila sudah 'F'
"""
from __future__ import annotations

import asyncio
import inspect
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import repo, service
from app.modules.finance.transaction._shared import commit, repository as txrepo
from tests.finance.test_authorization_hardening import SVC, FakeDB, _sub, _with

COMMIT = 'app.modules.finance.transaction._shared.commit'


# ── S3: satu approver per submission (per putaran) ───────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize('second', ['SPV1', 'spv1', ' Spv1 '])
async def test_same_approver_cannot_approve_next_level(second):
    db = FakeDB({1: _sub(level_required=2)})

    async def run():
        first = await service.start_approve(1, 'SPV1')
        assert first['status'] == 'PENDING' and first['level_current'] == 2
        return await service.start_approve(1, second)

    with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
        with pytest.raises(HTTPException) as exc:
            await _with(db, run)
    assert exc.value.status_code == 403
    assert db.rows[1]['status'] == 'PENDING'
    assert db.rows[1]['level_current'] == 2
    assert [(l[1], l[2]) for l in db.logs] == [(1, 'SPV1')]


def _dispatch_failed(db: FakeDB, sid: int = 1) -> None:
    """Simulasi revert_processing: dispatcher gagal → PENDING di level yang sama."""
    db.rows[sid].update(status='PENDING', dispatch_error='Saldo tidak cukup', dispatch_started_at=None)


@pytest.mark.asyncio
async def test_same_approver_may_retry_after_dispatch_failure_single_level():
    db = FakeDB({1: _sub()})

    async def run():
        assert (await service.start_approve(1, 'SPV1'))['status'] == 'PROCESSING'
        _dispatch_failed(db)
        return await service.start_approve(1, ' spv1 ')

    with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
        res = await _with(db, run)
    assert res['status'] == 'PROCESSING'
    assert [(l[1], l[2]) for l in db.logs] == [(1, 'SPV1'), (1, ' spv1 ')]


@pytest.mark.asyncio
async def test_retry_after_dispatch_failure_keeps_one_level_per_approver():
    """Level akhir gagal dispatch: approver level akhir boleh ulang, approver level 1 tetap tidak."""
    db = FakeDB({1: _sub(level_required=2)})

    async def run():
        await service.start_approve(1, 'SPV1')
        assert (await service.start_approve(1, 'SPV2'))['status'] == 'PROCESSING'
        _dispatch_failed(db)
        with pytest.raises(HTTPException) as exc:
            await service.start_approve(1, 'SPV1')
        assert exc.value.status_code == 403
        return await service.start_approve(1, 'SPV2')

    with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
        res = await _with(db, run)
    assert res['status'] == 'PROCESSING'
    assert db.rows[1]['level_current'] == 2


@pytest.mark.asyncio
async def test_different_approvers_complete_multi_level():
    db = FakeDB({1: _sub(level_required=3)})

    async def run():
        return [
            await service.start_approve(1, who) for who in ('SPV1', 'SPV2', 'SPV3')
        ]

    with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
        results = await _with(db, run)
    assert [r['status'] for r in results] == ['PENDING', 'PENDING', 'PROCESSING']


@pytest.mark.asyncio
async def test_bulk_approve_reports_403_for_repeat_approver():
    db = FakeDB({1: _sub(level_required=2, level_current=2), 2: _sub(id=2)})
    db.logs.append((1, 1, 'SPV1', 'APPROVED'))

    async def run():
        with patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
            return await service.bulk_approve([1, 2], 'SPV1', 'all')

    results = await _with(db, run)
    assert 'sudah menyetujui' in results[0]['error']
    assert results[0]['needs_dispatch'] is False
    assert results[1]['status'] == 'PROCESSING'


def test_s3_check_sql_is_scoped_to_current_round():
    src = inspect.getsource(repo.has_approved_in_current_round_tx)
    assert "l.status = 'APPROVED'" in src
    assert 'UPPER(TRIM(l.authorizer_id)) = UPPER(TRIM($2))' in src
    assert 's.submitted_at' in src  # approval sebelum submit ulang tidak dihitung
    assert 'l.level < $3' in src  # hanya level sebelumnya (approve ulang setelah dispatch gagal boleh)


@pytest.mark.asyncio
async def test_s3_check_runs_inside_lock_transaction():
    """Cek S3 memakai koneksi transaksi yang sama dengan lock_submission."""
    db = FakeDB({1: _sub(level_required=2, level_current=2)})
    seen = []

    async def spy(conn, sid, who, *, before_level):
        seen.append(conn)
        assert before_level == 2
        return False

    async def run():
        with patch(f'{SVC}.repo.has_approved_in_current_round_tx', spy), \
             patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': AsyncMock()}):
            return await service.start_approve(1, 'SPV2')

    await _with(db, run)
    assert len(seen) == 1 and isinstance(seen[0], dict) and seen[0]['held']


@pytest.mark.asyncio
async def test_approve_rejected_when_already_dispatched():
    db = FakeDB({1: _sub(dispatched_at='2026-12-04T00:00:00Z')})
    with pytest.raises(HTTPException) as exc:
        await _with(db, lambda: service.start_approve(1, 'SPV1'))
    assert exc.value.status_code == 409
    assert db.logs == []


# ── S14: idempotency dispatcher ──────────────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_dispatch_never_reruns_when_started():
    dispatcher = AsyncMock()
    finalize = AsyncMock()
    claim = AsyncMock(return_value=True)
    sub = _sub(status='PROCESSING', dispatch_started_at='2026-12-04T00:00:00Z')
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=sub)), \
         patch(f'{SVC}.repo.claim_dispatch', claim), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    dispatcher.assert_not_called()
    claim.assert_not_called()
    finalize.assert_not_called()


@pytest.mark.asyncio
async def test_execute_dispatch_finalizes_when_dispatched_at_set():
    dispatcher = AsyncMock()
    finalize = AsyncMock(return_value=True)
    sub = _sub(status='PROCESSING', dispatched_at='2026-12-04T00:00:00Z')
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=sub)), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    dispatcher.assert_not_called()
    finalize.assert_awaited_once_with(1, None)


@pytest.mark.asyncio
async def test_execute_dispatch_skips_when_claim_lost():
    dispatcher = AsyncMock()
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', AsyncMock(return_value=False)), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    dispatcher.assert_not_called()


@pytest.mark.asyncio
async def test_execute_dispatch_claims_before_dispatch_then_finalizes():
    order: list[str] = []

    async def claim(sid):
        order.append('claim')
        return True

    async def dispatcher(**kw):
        order.append('dispatch')
        return 77

    async def finalize(sid, rid):
        order.append(f'finalize:{rid}')
        return True

    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', claim), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001')
    assert order == ['claim', 'dispatch', 'finalize:77']


@pytest.mark.asyncio
async def test_concurrent_execute_dispatch_runs_dispatcher_once():
    """Dua background task untuk submission yang sama: klaim atomik → dispatcher 1x."""
    state = {'started': False}

    async def claim(sid):
        await asyncio.sleep(0)
        if state['started']:
            return False
        state['started'] = True
        return True

    dispatcher = AsyncMock(return_value=5)
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_sub(status='PROCESSING'))), \
         patch(f'{SVC}.repo.claim_dispatch', claim), \
         patch(f'{SVC}.repo.finalize_authorized', AsyncMock(return_value=True)), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': dispatcher}):
        await asyncio.gather(
            service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001'),
            service.execute_dispatch(1, 'penghimpunan', {}, 'RAIS', '001'),
        )
    assert dispatcher.await_count == 1


@pytest.mark.asyncio
async def test_bypass_dispatch_failure_reverts_to_draft():
    revert = AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.get_entity_config', AsyncMock(return_value={'entity_type': 'x'})), \
         patch(f'{SVC}.repo.get_user_limit', AsyncMock(return_value=500.0)), \
         patch(f'{SVC}.repo.create_submission', AsyncMock(return_value=9)), \
         patch(f'{SVC}.repo.claim_for_bypass_dispatch', AsyncMock(return_value=True)), \
         patch(f'{SVC}.repo.revert_processing', revert), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penyaluran': AsyncMock(side_effect=RuntimeError('x'))}):
        with pytest.raises(RuntimeError):
            await service.save_and_submit(
                'penyaluran', 'keuangan', {'items': [{'amount': 1}]}, 'RAIS', '001',
            )
    revert.assert_awaited_once_with(9, 'DRAFT', None)


def test_claim_sql_requires_never_dispatched():
    src = inspect.getsource(repo.claim_dispatch)
    assert 'SET dispatch_started_at = NOW()' in src
    assert "status = 'PROCESSING'" in src
    assert 'dispatch_started_at IS NULL AND dispatched_at IS NULL' in src
    assert 'RETURNING' in src

    src = inspect.getsource(repo.claim_for_bypass_dispatch)
    assert "SET status = 'PROCESSING', dispatch_started_at = NOW()" in src
    assert 'dispatched_at IS NULL' in src


def test_dispatched_at_written_on_success_paths():
    for fn in (repo.finalize_authorized, repo.mark_dispatched_unfinalized):
        assert 'dispatched_at = COALESCE(dispatched_at, NOW())' in inspect.getsource(fn)


def test_revert_releases_claim_only_if_not_dispatched():
    src = inspect.getsource(repo.revert_processing)
    assert 'dispatch_started_at = NULL' in src
    assert 'dispatched_at IS NULL' in src


def test_sweeper_never_resets_started_dispatch():
    src = inspect.getsource(repo.sweep_stale_processing)
    reset_sql = src[src.index("SET status = 'PENDING'"):src.index('manual = await')]
    assert 'dispatch_started_at IS NULL' in reset_sql
    assert 'dispatched_at IS NULL' in reset_sql
    finalize_sql = src[src.index("SET status = 'AUTHORIZED'"):src.index('reset = await')]
    assert 'dispatched_at IS NOT NULL' in finalize_sql
    manual_sql = src[src.index('manual = await'):]
    assert 'dispatch_started_at IS NOT NULL' in manual_sql
    assert "SET status" not in manual_sql  # status dibiarkan PROCESSING


# ── S15: sweeper batch upload 'Q' ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_batch_sweeper_service_passes_threshold_and_message():
    sweep = AsyncMock(return_value=[7])
    with patch(f'{COMMIT}.txrepo.sweep_stale_batches', sweep):
        assert await commit.sweep_stale_batches() == [7]
    minutes, msg = sweep.await_args.args
    assert minutes == commit.STALE_BATCH_MINUTES == 30
    assert 'Reset otomatis' in msg


@pytest.mark.asyncio
async def test_run_batch_sweeper_forever_survives_errors():
    calls = 0

    async def flaky(*a, **k):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError('db hiccup')
        if calls >= 3:
            raise asyncio.CancelledError
        return []

    with patch(f'{COMMIT}.txrepo.sweep_stale_batches', flaky):
        with pytest.raises(asyncio.CancelledError):
            await commit.run_batch_sweeper_forever(interval_seconds=0)
    assert calls == 3


def test_batch_sweeper_sql_only_touches_stale_q():
    src = inspect.getsource(txrepo.sweep_stale_batches)
    upd = src[src.index('UPDATE transaction.batchupload'):]
    assert "SET authstatus = 'F'" in upd
    assert "b.authstatus = 'Q'" in upd
    assert 'bp.heartbeat_at < NOW() - make_interval(mins => $1)' in upd
    # batch 'Q' tanpa pelacak diberi heartbeat baru (bukan langsung 'F')
    assert src.index('INSERT INTO otorisasi.batch_processing') < src.index('UPDATE transaction.batchupload')
    assert 'ON CONFLICT (batchid) DO NOTHING' in src


def test_batch_claim_records_tracking_row_in_same_transaction():
    src = inspect.getsource(txrepo.claim_batch_processing)
    assert 'conn.transaction()' in src
    assert src.index("SET authstatus = 'Q'") < src.index('INSERT INTO otorisasi.batch_processing')


def test_lock_batch_for_item_requires_q_and_heartbeats():
    src = inspect.getsource(txrepo.lock_batch_for_item)
    assert 'FOR UPDATE' in src
    assert "!= 'Q'" in src
    assert 'heartbeat_at = NOW()' in src


class _FakeConn:
    def __init__(self, item_status: dict[int, str]):
        self.item_status = item_status
        self.executed: list[str] = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchrow(self, sql, *args):
        if 'FROM transaction.batchuploaditem' in sql:
            return {'authstatus': self.item_status[args[0]]}
        if 'FROM transaction.batchupload' in sql:
            return {'authstatus': 'Q'}
        raise AssertionError(sql)

    async def fetch(self, sql, *args):
        return [{'batchitemid': i, 'validationstatus': 'T'} for i in self.item_status]

    async def execute(self, sql, *args):
        self.executed.append(sql)


class _FakePool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


@pytest.mark.asyncio
async def test_approve_batch_skips_item_already_authorized_under_lock():
    conn = _FakeConn({1: 'A', 2: 'P'})
    commit_item = AsyncMock(return_value=(10, 'TRX'))
    with patch(f'{COMMIT}.get_pool', return_value=_FakePool(conn)), \
         patch(f'{COMMIT}._get_default_donor', AsyncMock(return_value=(1, 'X'))), \
         patch(f'{COMMIT}._commit_item', commit_item), \
         patch(f'{COMMIT}.txrepo.lock_batch_for_item', AsyncMock(return_value=True)):
        committed = await commit.approve_batch(5, 'SPV', '001', 'RAIS')
    assert committed == 1
    assert commit_item.await_count == 1
    assert commit_item.await_args.args[1]['batchitemid'] == 2
    assert any('DELETE FROM otorisasi.batch_processing' in s for s in conn.executed)


@pytest.mark.asyncio
async def test_approve_batch_stops_when_sweeper_marked_failed():
    conn = _FakeConn({1: 'P', 2: 'P'})
    commit_item = AsyncMock(return_value=(10, 'TRX'))
    lock = AsyncMock(side_effect=[True, False])
    with patch(f'{COMMIT}.get_pool', return_value=_FakePool(conn)), \
         patch(f'{COMMIT}._get_default_donor', AsyncMock(return_value=(1, 'X'))), \
         patch(f'{COMMIT}._commit_item', commit_item), \
         patch(f'{COMMIT}.txrepo.lock_batch_for_item', lock):
        with pytest.raises(commit.BatchAbortedError):
            await commit.approve_batch(5, 'SPV', '001', 'RAIS')
    assert commit_item.await_count == 1
    assert not any("SET authstatus = 'A'" in s for s in conn.executed)


@pytest.mark.asyncio
async def test_background_does_not_overwrite_sweeper_failure():
    failed = AsyncMock()
    with patch(f'{COMMIT}.approve_batch', AsyncMock(side_effect=commit.BatchAbortedError('x'))), \
         patch(f'{COMMIT}.txrepo.set_batch_failed', failed):
        await commit.approve_batch_background(5, 'SPV', '001', 'RAIS')
    failed.assert_not_called()


@pytest.mark.asyncio
async def test_background_failure_records_error_message():
    failed = AsyncMock()
    with patch(f'{COMMIT}.approve_batch', AsyncMock(side_effect=ValueError('rusak'))), \
         patch(f'{COMMIT}.txrepo.set_batch_failed', failed):
        await commit.approve_batch_background(5, 'SPV', '001', 'RAIS')
    failed.assert_awaited_once()
    bid, msg = failed.await_args.args
    assert bid == 5 and 'rusak' in msg
