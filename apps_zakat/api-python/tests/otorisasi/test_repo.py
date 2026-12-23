"""Repo otorisasi terhadap PostgreSQL live (opt-in, lihat conftest.py).

Mencakup SQL Fase 3: S3 (approval per putaran), S14 (klaim dispatch, finalisasi,
sweeper tidak me-reset dispatch yang sudah dimulai), S15 (sweeper batch 'Q').
"""
import pytest

from app.modules.finance.monitoring.authorization import repo
from app.modules.finance.transaction._shared import repository as txrepo
from app.shared.db import get_pool

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures('db_pool')]

MAKER = 'PYTEST_MAKER'


async def _new_submission(status: str | None = None) -> int:
    sub_id = await repo.create_submission(
        entity_type='penghimpunan', module='keuangan', branch_code='001',
        payload={'actual_date': '2026-06-08', 'payment_type': 'C', 'items': []},
        submitted_by=MAKER,
    )
    if status:
        await repo.submit_submission(sub_id)
        if status != 'PENDING':
            await _exec(
                "UPDATE otorisasi.submission SET status = $2 WHERE id = $1", sub_id, status,
            )
    return sub_id


async def _exec(sql: str, *args):
    async with get_pool().acquire() as conn:
        return await conn.execute(sql, *args)


async def _age(sub_id: int, minutes: int) -> None:
    await _exec(
        "UPDATE otorisasi.submission SET updated_at = NOW() - make_interval(mins => $2) WHERE id = $1",
        sub_id, minutes,
    )


# ── dasar ────────────────────────────────────────────────────────────────────

async def test_create_and_get_submission():
    sub_id = await _new_submission()
    sub = await repo.get_submission(sub_id)
    assert sub is not None
    assert sub['status'] == 'DRAFT'
    assert sub['entity_type'] == 'penghimpunan'
    assert isinstance(sub['payload'], dict)
    assert sub['payload']['payment_type'] == 'C'
    assert sub['entity_label'] == 'Penghimpunan Dana'  # dari join entity_config
    assert sub['dispatch_started_at'] is None and sub['dispatched_at'] is None


async def test_submit_and_reject_flow():
    sub_id = await _new_submission('PENDING')
    sub = await repo.get_submission(sub_id)
    assert sub['status'] == 'PENDING'
    assert sub['level_current'] == 1

    await repo.insert_approval_log(sub_id, 1, 'PYTEST_SPV', 'REJECTED', 'Jumlah tidak sesuai')
    await repo.reject_submission_db(sub_id)
    sub = await repo.get_submission(sub_id)
    assert sub['status'] == 'REJECTED'

    log = await repo.get_approval_log(sub_id)
    assert len(log) == 1
    assert log[0]['status'] == 'REJECTED'
    assert log[0]['notes'] == 'Jumlah tidak sesuai'


async def test_get_user_limit_unknown_user():
    assert await repo.get_user_limit('NONEXISTENT_USER_XYZ', 'DD001') == 0.0


async def test_get_user_limit_no_jenis_limit_mapping():
    assert await repo.get_user_limit('RAIS', 'COA999') == 0.0


# ── S3 ───────────────────────────────────────────────────────────────────────

async def test_s3_has_approved_in_current_round():
    sub_id = await _new_submission('PENDING')
    async with repo.transaction() as conn:
        assert await repo.lock_submission(conn, sub_id) is not None
        assert not await repo.has_approved_in_current_round_tx(conn, sub_id, 'PYTEST_SPV1', before_level=2)
        await repo.insert_approval_log_tx(conn, sub_id, 1, 'PYTEST_SPV1', 'APPROVED', None)
        assert await repo.has_approved_in_current_round_tx(conn, sub_id, ' pytest_spv1 ', before_level=2)
        assert not await repo.has_approved_in_current_round_tx(conn, sub_id, 'PYTEST_SPV2', before_level=2)
        # Level yang sama (approve ulang setelah dispatcher gagal) tidak dihitung.
        assert not await repo.has_approved_in_current_round_tx(conn, sub_id, 'PYTEST_SPV1', before_level=1)


async def test_s3_previous_round_not_counted():
    sub_id = await _new_submission('PENDING')
    await repo.insert_approval_log(sub_id, 1, 'PYTEST_SPV1', 'APPROVED', None)
    await _exec(
        "UPDATE otorisasi.approval_log SET logged_at = NOW() - INTERVAL '1 hour' WHERE submission_id = $1",
        sub_id,
    )
    await repo.submit_submission(sub_id)  # submit ulang → putaran baru (submitted_at = NOW())
    async with repo.transaction() as conn:
        assert not await repo.has_approved_in_current_round_tx(conn, sub_id, 'PYTEST_SPV1', before_level=2)


# ── S14 ──────────────────────────────────────────────────────────────────────

async def test_s14_claim_dispatch_only_once():
    sub_id = await _new_submission('PROCESSING')
    assert await repo.claim_dispatch(sub_id) is True
    assert await repo.claim_dispatch(sub_id) is False
    sub = await repo.get_submission(sub_id)
    assert sub['dispatch_started_at'] is not None and sub['dispatched_at'] is None


async def test_s14_revert_releases_claim():
    sub_id = await _new_submission('PROCESSING')
    assert await repo.claim_dispatch(sub_id)
    assert await repo.revert_processing(sub_id, 'PENDING', 'boom')
    sub = await repo.get_submission(sub_id)
    assert sub['status'] == 'PENDING' and sub['dispatch_started_at'] is None


async def test_s14_finalize_sets_dispatched_at_and_blocks_reclaim():
    sub_id = await _new_submission('PROCESSING')
    assert await repo.claim_dispatch(sub_id)
    assert await repo.finalize_authorized(sub_id, 123)
    sub = await repo.get_submission(sub_id)
    assert sub['status'] == 'AUTHORIZED' and sub['result_entity_id'] == 123
    assert sub['dispatched_at'] is not None
    # bypass claim juga ditolak bila sudah didispatch
    await _exec("UPDATE otorisasi.submission SET status = 'DRAFT' WHERE id = $1", sub_id)
    assert await repo.claim_for_bypass_dispatch(sub_id, 'DRAFT') is False


async def test_s14_sweeper_three_way():
    not_started = await _new_submission('PROCESSING')
    started = await _new_submission('PROCESSING')
    assert await repo.claim_dispatch(started)
    dispatched = await _new_submission('PROCESSING')
    await _exec(
        "UPDATE otorisasi.submission SET dispatch_started_at = NOW(), dispatched_at = NOW() WHERE id = $1",
        dispatched,
    )
    fresh = await _new_submission('PROCESSING')
    for sid in (not_started, started, dispatched):
        await _age(sid, 20)

    result = await repo.sweep_stale_processing(15, 'DISPATCHED_OK', 'reset', 'PERLU_CEK_MANUAL: x')
    assert not_started in result['reset']
    assert dispatched in result['finalized']
    assert started in result['manual']
    assert fresh not in result['reset'] + result['finalized'] + result['manual']

    s = {sid: await repo.get_submission(sid) for sid in (not_started, started, dispatched, fresh)}
    assert s[not_started]['status'] == 'PENDING'
    assert s[dispatched]['status'] == 'AUTHORIZED'
    assert s[started]['status'] == 'PROCESSING'
    assert s[started]['dispatch_error'].startswith('PERLU_CEK_MANUAL')
    assert s[fresh]['status'] == 'PROCESSING'

    # dijalankan ulang: penanda manual tidak ditulis berulang, tetap tidak di-reset
    again = await repo.sweep_stale_processing(15, 'DISPATCHED_OK', 'reset', 'PERLU_CEK_MANUAL: x')
    assert started not in again['manual'] + again['reset']


# ── S15 ──────────────────────────────────────────────────────────────────────

async def _new_batch(batch_id: int, authstatus: str = 'P') -> None:
    await _exec(
        """INSERT INTO transaction.batchupload
           (batchid, uploaduser, uploaddate, batchuploadtype, branchcode, authstatus)
           VALUES ($1, 'PYTEST_MAKER', NOW(), 'M', '001', $2)""",
        batch_id, authstatus,
    )


async def _batch(batch_id: int) -> dict:
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """SELECT b.authstatus, bp.heartbeat_at, bp.error
               FROM transaction.batchupload b
               LEFT JOIN otorisasi.batch_processing bp ON bp.batchid = b.batchid
               WHERE b.batchid = $1""",
            batch_id,
        )
        return dict(row)


async def test_s15_claim_creates_tracking_row():
    await _new_batch(-910001)
    assert await txrepo.claim_batch_processing(-910001)
    assert await txrepo.claim_batch_processing(-910001) is False
    b = await _batch(-910001)
    assert b['authstatus'] == 'Q' and b['heartbeat_at'] is not None


async def test_s15_sweeper_marks_only_stale_q_failed():
    await _new_batch(-910002)
    await _new_batch(-910003)
    await _new_batch(-910004, 'Q')  # 'Q' tanpa pelacak (diklaim sebelum migrasi)
    assert await txrepo.claim_batch_processing(-910002)
    assert await txrepo.claim_batch_processing(-910003)
    await _exec(
        "UPDATE otorisasi.batch_processing SET heartbeat_at = NOW() - INTERVAL '45 minutes' WHERE batchid = -910002",
    )

    ids = await txrepo.sweep_stale_batches(30, 'Reset otomatis: test')
    assert -910002 in ids
    assert -910003 not in ids and -910004 not in ids

    stale, running, untracked = [await _batch(i) for i in (-910002, -910003, -910004)]
    assert stale['authstatus'] == 'F' and stale['error'] == 'Reset otomatis: test'
    assert running['authstatus'] == 'Q' and running['error'] is None
    assert untracked['authstatus'] == 'Q' and untracked['heartbeat_at'] is not None


async def test_s15_lock_batch_for_item_stops_after_failure():
    await _new_batch(-910005)
    assert await txrepo.claim_batch_processing(-910005)
    async with repo.transaction() as conn:
        assert await txrepo.lock_batch_for_item(conn, -910005)
    await txrepo.set_batch_failed(-910005, 'gagal test')
    async with repo.transaction() as conn:
        assert await txrepo.lock_batch_for_item(conn, -910005) is False
    b = await _batch(-910005)
    assert b['authstatus'] == 'F' and b['error'] == 'gagal test'
