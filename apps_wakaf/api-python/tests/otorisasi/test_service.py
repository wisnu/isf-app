"""Core otorisasi wakaf (repo di-mock, tanpa DB): maker≠checker, approve atomik,
dispatch idempoten, registry generik (validator/guard/dispatcher), sweeper."""
from __future__ import annotations

import asyncio
import contextlib
import re
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service

SVC = 'app.modules.finance.monitoring.authorization.service'
CORE_DIR = Path(service.__file__).parent


def run(coro):
    return asyncio.run(coro)


# ── core generik: tanpa import modul entity ──────────────────────────────────

@pytest.mark.parametrize('name', ['service.py', 'repo.py', 'router.py', 'schema.py'])
def test_core_does_not_import_entity_modules(name):
    src = (CORE_DIR / name).read_text()
    assert not re.search(r'^\s*(from|import)\s+app\.modules\b', src, re.M), name


def test_wakaf_has_no_default_transaction_code_or_extractor():
    assert service.ENTITY_TRANSACTION_CODE == {}


# ── draft / submit dasar ─────────────────────────────────────────────────────

def test_save_draft_unknown_entity_type():
    with patch(f'{SVC}.repo.get_entity_config', AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc:
            run(service.save_draft('unknown', 'keuangan', {}, 'KEU1', '001'))
    assert exc.value.status_code == 400


def test_submit_rejects_already_pending():
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value={'submitted_by': 'KEU1', 'status': 'PENDING'})):
        with pytest.raises(HTTPException) as exc:
            run(service.submit_for_auth(1, 'KEU1'))
    assert exc.value.status_code == 400


# ── fake transaksi + state submission (meniru SELECT ... FOR UPDATE) ─────────

class FakeStore:
    """State satu submission + lock; repo.* di-patch memakainya."""

    def __init__(self, **over):
        self.sub = {
            'id': 1, 'status': 'PENDING', 'entity_type': 'budget_owner', 'submitted_by': 'KEU1',
            'branch_code': '001', 'payload': {'action': 'delete', 'owner_id': 5},
            'level_current': 1, 'level_required': 1, 'dispatched_at': None,
            'result_entity_id': None, 'dispatch_error': None, 'dispatch_started_at': None,
        }
        self.sub.update(over)
        self.lock = None
        self.logs: list[tuple] = []
        self.approved_by: set[str] = set()

    def patches(self):
        store = self

        @contextlib.asynccontextmanager
        async def tx():
            if store.lock is None:
                store.lock = asyncio.Lock()
            async with store.lock:
                yield object()

        async def lock_submission(conn, sid):
            return dict(store.sub)

        async def transition(conn, sid, frm, to, *, clear_dispatch_error=False):
            if store.sub['status'] != frm:
                return False
            store.sub['status'] = to
            return True

        async def log(conn, sid, level, who, status, notes):
            store.logs.append((who, status))
            store.approved_by.add(who.strip().upper())
            return 1

        async def approved(conn, sid, who):
            return who.strip().upper() in store.approved_by

        async def get_submission(sid, scope_branch=None):
            return dict(store.sub)

        async def claim(sid):
            s = store.sub
            if s['status'] != 'PROCESSING' or s['dispatch_started_at'] or s['dispatched_at']:
                return False
            s['dispatch_started_at'] = 'now'
            return True

        async def finalize(sid, rid):
            if store.sub['status'] not in ('PROCESSING', 'PENDING'):
                return False
            store.sub.update(status='AUTHORIZED', result_entity_id=rid, dispatched_at='now')
            return True

        async def revert(sid, to, err):
            s = store.sub
            if s['status'] != 'PROCESSING' or s['dispatched_at']:
                return False
            s.update(status=to, dispatch_error=err, dispatch_started_at=None)
            return True

        return [
            patch(f'{SVC}.repo.transaction', tx),
            patch(f'{SVC}.repo.lock_submission', lock_submission),
            patch(f'{SVC}.repo.transition_status', transition),
            patch(f'{SVC}.repo.insert_approval_log_tx', log),
            patch(f'{SVC}.repo.has_approved_in_current_round_tx', approved),
            patch(f'{SVC}.repo.get_submission', get_submission),
            patch(f'{SVC}.repo.claim_dispatch', claim),
            patch(f'{SVC}.repo.finalize_authorized', finalize),
            patch(f'{SVC}.repo.revert_processing', revert),
        ]


@contextlib.contextmanager
def applied(store, dispatchers=None):
    ps = store.patches() + [patch.dict(f'{SVC}._DISPATCHERS', dispatchers or {'budget_owner': AsyncMock(return_value=None)})]
    with contextlib.ExitStack() as st:
        for p in ps:
            st.enter_context(p)
        yield


# ── maker ≠ checker ──────────────────────────────────────────────────────────

@pytest.mark.parametrize('submitter,approver', [
    ('KEU1', 'KEU1'), ('KEU1', 'keu1'), ('KEU1', '  Keu1 '), (' keu1', 'KEU1'),
])
def test_self_approve_403_regardless_of_case_and_whitespace(submitter, approver):
    store = FakeStore(submitted_by=submitter)
    with applied(store):
        with pytest.raises(HTTPException) as e:
            run(service.start_approve(1, approver))
    assert e.value.status_code == 403
    assert store.sub['status'] == 'PENDING' and store.logs == []


def test_different_user_can_approve_and_enters_processing():
    store = FakeStore()
    with applied(store):
        r = run(service.start_approve(1, 'SPV1'))
    assert r['status'] == 'PROCESSING' and r['needs_dispatch'] is True
    assert r['submitted_by'] == 'KEU1' and r['entity_type'] == 'budget_owner'


def test_approve_non_pending_409():
    store = FakeStore(status='AUTHORIZED')
    with applied(store):
        with pytest.raises(HTTPException) as e:
            run(service.start_approve(1, 'SPV1'))
    assert e.value.status_code == 409


def test_approve_already_dispatched_409():
    store = FakeStore(dispatched_at='x')
    with applied(store):
        with pytest.raises(HTTPException) as e:
            run(service.start_approve(1, 'SPV1'))
    assert e.value.status_code == 409


def test_double_approve_concurrent_one_success_one_409():
    store = FakeStore()

    async def go():
        return await asyncio.gather(
            service.start_approve(1, 'SPV1'), service.start_approve(1, 'SPV2'),
            return_exceptions=True,
        )

    with applied(store):
        res = run(go())
    ok = [r for r in res if isinstance(r, dict)]
    bad = [r for r in res if isinstance(r, HTTPException)]
    assert len(ok) == 1 and len(bad) == 1
    assert bad[0].status_code == 409
    assert sum(1 for _, st in store.logs if st == 'APPROVED') == 1


def test_bulk_approve_dedupes_and_reports_errors():
    store = FakeStore()
    with applied(store):
        res = run(service.bulk_approve([1, 1, 1], 'SPV1', 'all'))
    assert len(res) == 1 and res[0]['status'] == 'PROCESSING'


def test_reject_requires_pending():
    store = FakeStore(status='DRAFT')
    with applied(store):
        with pytest.raises(HTTPException) as exc:
            run(service.reject(1, 'SPV1', 'alasan'))
    assert exc.value.status_code == 409


# ── execute_dispatch: idempoten & aman ───────────────────────────────────────

def test_execute_dispatch_calls_dispatcher_and_finalizes():
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(return_value=42)
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {'action': 'create'}, 'KEU1', '001'))
    disp.assert_awaited_once_with(payload={'action': 'create'}, user_id='KEU1', branch_code='001')
    assert store.sub['status'] == 'AUTHORIZED' and store.sub['result_entity_id'] == 42


def test_execute_dispatch_twice_sequential_dispatches_once():
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(return_value=7)
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    assert disp.await_count == 1


def test_execute_dispatch_concurrent_dispatches_once():
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(return_value=7)

    async def go():
        await asyncio.gather(*[
            service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001') for _ in range(3)
        ])

    with applied(store, {'budget_owner': disp}):
        run(go())
    assert disp.await_count == 1


def test_execute_dispatch_skips_when_already_started():
    store = FakeStore(status='PROCESSING', dispatch_started_at='x')
    disp = AsyncMock()
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    disp.assert_not_awaited()
    assert store.sub['status'] == 'PROCESSING'


def test_execute_dispatch_already_dispatched_only_finalizes():
    store = FakeStore(status='PROCESSING', dispatched_at='x', result_entity_id=9)
    disp = AsyncMock()
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    disp.assert_not_awaited()
    assert store.sub['status'] == 'AUTHORIZED'


def test_dispatcher_failure_reverts_to_pending_with_safe_error():
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(side_effect=RuntimeError('password=hunter2 host=10.0.0.5 relation x'))
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    assert store.sub['status'] == 'PENDING'
    err = store.sub['dispatch_error']
    assert err and len(err) <= 500
    assert 'hunter2' not in err and '10.0.0.5' not in err
    assert store.sub['dispatch_started_at'] is None  # klaim dilepas → boleh approve ulang


def test_dispatcher_http_error_reverts_pending_with_sanitized_error():
    """HTTPException dispatcher (mis. 409 delete) → PENDING; pesan lewat safe_error (identik zakat)."""
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(side_effect=HTTPException(409, 'Tidak bisa dihapus — ada pemilik anggaran child'))
    with applied(store, {'budget_owner': disp}):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    assert store.sub['status'] == 'PENDING'
    assert store.sub['dispatch_error'] and len(store.sub['dispatch_error']) <= 500
    assert store.sub['dispatch_started_at'] is None


def test_finalize_failure_after_dispatch_marks_unfinalized_with_exception_name_only():
    store = FakeStore(status='PROCESSING')
    disp = AsyncMock(return_value=3)
    mark = AsyncMock()
    with applied(store, {'budget_owner': disp}), \
         patch(f'{SVC}.repo.finalize_authorized', AsyncMock(side_effect=ConnectionError('dsn=secret'))), \
         patch(f'{SVC}.repo.mark_dispatched_unfinalized', mark), \
         patch(f'{SVC}._FINALIZE_RETRY_DELAY_S', 0):
        run(service.execute_dispatch(1, 'budget_owner', {}, 'KEU1', '001'))
    msg = mark.await_args.args[2]
    assert msg.startswith(service.DISPATCHED_MARKER) and 'ConnectionError' in msg and 'secret' not in msg
    assert store.sub['status'] == 'PROCESSING'  # tidak kembali PENDING


# ── sweeper ──────────────────────────────────────────────────────────────────

def test_sweeper_passes_markers_and_returns_result():
    out = {'finalized': [1], 'reset': [2], 'manual': [3]}
    m = AsyncMock(return_value=out)
    with patch(f'{SVC}.repo.sweep_stale_processing', m):
        res = run(service.sweep_stale_processing())
    assert res == out
    minutes, marker, reset_err, manual_err = m.await_args.args
    assert minutes == service.STALE_PROCESSING_MINUTES == 15
    assert marker == service.DISPATCHED_MARKER
    assert 'PROCESSING' in reset_err
    assert manual_err.startswith(service.MANUAL_CHECK_MARKER)


def test_sweeper_loop_survives_errors_and_cancels():
    calls = {'n': 0}

    async def flaky():
        calls['n'] += 1
        if calls['n'] == 1:
            raise RuntimeError('db down')
        return {'finalized': [], 'reset': [], 'manual': []}

    async def go():
        with patch(f'{SVC}.sweep_stale_processing', flaky):
            t = asyncio.create_task(service.run_sweeper_forever(interval_seconds=0.01))
            await asyncio.sleep(0.1)
            t.cancel()
            with pytest.raises(asyncio.CancelledError):
                await t

    run(go())
    assert calls['n'] >= 2


# ── save_and_submit generik: validator, guard, fail-closed, no-bypass ────────

def _submit_patches(limit=0.0, sub_id=10):
    return dict(
        get_entity_config=AsyncMock(return_value={'entity_type': 'budget_owner'}),
        get_user_limit=AsyncMock(return_value=limit),
        create_submission=AsyncMock(return_value=sub_id),
        submit_submission=AsyncMock(return_value=True),
        claim_for_bypass_dispatch=AsyncMock(return_value=True),
        insert_approval_log=AsyncMock(return_value=1),
        finalize_authorized=AsyncMock(return_value=True),
    )


@contextlib.contextmanager
def submit_env(limit=0.0, dispatchers=None, validators=None, guards=None, tx_code=None, extractors=None):
    repo_mocks = _submit_patches(limit)
    with contextlib.ExitStack() as st:
        for name, m in repo_mocks.items():
            st.enter_context(patch(f'{SVC}.repo.{name}', m))
        st.enter_context(patch.dict(f'{SVC}._DISPATCHERS', dispatchers or {}, clear=True))
        st.enter_context(patch.dict(f'{SVC}._VALIDATORS', validators or {}, clear=True))
        st.enter_context(patch.dict(f'{SVC}._SUBMIT_GUARDS', guards or {}, clear=True))
        st.enter_context(patch.dict(f'{SVC}.ENTITY_TRANSACTION_CODE', tx_code or {}, clear=True))
        st.enter_context(patch.dict(f'{SVC}.ENTITY_AMOUNT_EXTRACTOR', extractors or {}, clear=True))
        yield repo_mocks


def test_save_and_submit_entity_without_config_400():
    with submit_env() as m:
        m['get_entity_config'].return_value = None
        with pytest.raises(HTTPException) as e:
            run(service.save_and_submit('budget_owner', 'keuangan', {}, 'KEU1', '001'))
    assert e.value.status_code == 400
    m['create_submission'].assert_not_awaited()


def test_save_and_submit_entity_without_dispatcher_400_fail_closed():
    with submit_env(dispatchers={}) as m:
        with pytest.raises(HTTPException) as e:
            run(service.save_and_submit('budget_owner', 'keuangan', {'action': 'create'}, 'KEU1', '001'))
    assert e.value.status_code == 400
    m['create_submission'].assert_not_awaited()
    m['submit_submission'].assert_not_awaited()


def test_validator_called_before_guard_and_insert_and_result_stored():
    order: list[str] = []
    validated = {'action': 'edit', 'owner_id': 5, 'before': {'owner_name': 'Lama'}}

    async def validator(payload, branch_code):
        order.append('validator')
        assert payload == {'action': 'edit', 'owner_id': 5, 'evil': 1} and branch_code == '001'
        return validated

    @contextlib.asynccontextmanager
    async def guard_cm(payload, branch_code, exclude):
        order.append('guard')
        assert payload is validated  # guard menerima payload hasil validator
        yield

    def guard(payload, branch_code, exclude):
        return guard_cm(payload, branch_code, exclude)

    with submit_env(dispatchers={'budget_owner': AsyncMock()}, validators={'budget_owner': validator},
                    guards={'budget_owner': guard}) as m:
        async def create(*a):
            order.append('insert')
            return 10
        m['create_submission'].side_effect = create
        res = run(service.save_and_submit('budget_owner', 'keuangan', {'action': 'edit', 'owner_id': 5, 'evil': 1},
                                          'KEU1', '001'))
    assert order == ['validator', 'guard', 'insert']
    # payload yang disimpan = hasil validator
    assert m['create_submission'].await_args.args[3] is validated
    assert res['status'] == 'PENDING' and res['bypassed_auth'] is False


def test_validator_error_aborts_before_insert():
    async def validator(payload, branch_code):
        raise HTTPException(422, 'tidak valid')

    with submit_env(dispatchers={'budget_owner': AsyncMock()}, validators={'budget_owner': validator}) as m:
        with pytest.raises(HTTPException) as e:
            run(service.save_and_submit('budget_owner', 'keuangan', {}, 'KEU1', '001'))
    assert e.value.status_code == 422
    m['create_submission'].assert_not_awaited()


def test_guard_conflict_blocks_insert():
    @contextlib.asynccontextmanager
    async def guard(payload, branch_code, exclude):
        raise HTTPException(409, 'Masih ada perubahan')
        yield

    with submit_env(dispatchers={'budget_owner': AsyncMock()}, guards={'budget_owner': guard}) as m:
        with pytest.raises(HTTPException) as e:
            run(service.save_and_submit('budget_owner', 'keuangan', {}, 'KEU1', '001'))
    assert e.value.status_code == 409
    m['create_submission'].assert_not_awaited()


def test_guarded_entity_never_bypassed_even_with_limit():
    """B9/B12: budget_owner ber-guard → selalu PENDING walau user punya limit > total."""
    disp = AsyncMock(return_value=1)

    @contextlib.asynccontextmanager
    async def guard(payload, branch_code, exclude):
        yield

    with submit_env(limit=10_000_000.0, dispatchers={'budget_owner': disp},
                    guards={'budget_owner': guard}, tx_code={'budget_owner': 'XX'},
                    extractors={'budget_owner': lambda p: 1.0}) as m:
        res = run(service.save_and_submit('budget_owner', 'keuangan', {'action': 'create'}, 'KEU1', '001'))
    assert res['status'] == 'PENDING' and res['bypassed_auth'] is False
    disp.assert_not_awaited()
    m['claim_for_bypass_dispatch'].assert_not_awaited()
    m['submit_submission'].assert_awaited_once()


def test_unguarded_entity_with_limit_can_bypass():
    """Kontrol: tanpa guard, mekanisme limit generik tetap bekerja."""
    disp = AsyncMock(return_value=77)
    with submit_env(limit=100.0, dispatchers={'budget_owner': disp}, tx_code={'budget_owner': 'XX'},
                    extractors={'budget_owner': lambda p: 5.0}) as m:
        res = run(service.save_and_submit('budget_owner', 'keuangan', {}, 'KEU1', '001'))
    assert res['status'] == 'AUTHORIZED' and res['bypassed_auth'] is True
    disp.assert_awaited_once()


def test_wakaf_budget_owner_without_tx_code_zero_limit_pending():
    with submit_env(limit=0.0, dispatchers={'budget_owner': AsyncMock()}) as m:
        res = run(service.save_and_submit('budget_owner', 'keuangan', {'action': 'create'}, 'KEU1', '001'))
    assert res['status'] == 'PENDING'
    m['get_user_limit'].assert_not_awaited()  # tanpa kode transaksi → limit 0 tanpa query


# ── update_and_submit ────────────────────────────────────────────────────────

def _rejected(**over):
    s = {'id': 3, 'submitted_by': 'KEU1', 'status': 'REJECTED', 'entity_type': 'budget_owner', 'branch_code': '001'}
    s.update(over)
    return s


def test_update_and_submit_only_own_rejected():
    for sub, who, code in (
        (None, 'KEU1', 404), (_rejected(), 'KEU2', 403), (_rejected(status='PENDING'), 'KEU1', 400),
        (_rejected(status='DRAFT'), 'KEU1', 400), (_rejected(status='AUTHORIZED'), 'KEU1', 400),
    ):
        with submit_env(dispatchers={'budget_owner': AsyncMock()}), \
             patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=sub)):
            with pytest.raises(HTTPException) as e:
                run(service.update_and_submit(3, {'action': 'create'}, who))
        assert e.value.status_code == code


def test_update_and_submit_validates_and_stores_validator_output():
    validated = {'action': 'edit', 'owner_id': 5, 'before': {}}
    seen = {}

    async def validator(payload, branch_code):
        seen['branch'] = branch_code
        return validated

    upd = AsyncMock(return_value=True)
    with submit_env(dispatchers={'budget_owner': AsyncMock()}, validators={'budget_owner': validator}), \
         patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_rejected())), \
         patch(f'{SVC}.repo.update_payload_if_status', upd):
        res = run(service.update_and_submit(3, {'action': 'edit', 'owner_id': 5}, 'KEU1'))
    assert seen['branch'] == '001'  # cabang dari submission, bukan dari client
    upd.assert_awaited_once_with(3, validated, 'REJECTED', 'KEU1')
    assert res['status'] == 'PENDING'


def test_update_and_submit_guard_excludes_own_submission_id():
    got = {}

    @contextlib.asynccontextmanager
    async def guard(payload, branch_code, exclude):
        got['exclude'] = exclude
        yield

    with submit_env(dispatchers={'budget_owner': AsyncMock()}, guards={'budget_owner': guard}), \
         patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_rejected())), \
         patch(f'{SVC}.repo.update_payload_if_status', AsyncMock(return_value=True)):
        run(service.update_and_submit(3, {}, 'KEU1'))
    assert got['exclude'] == 3


def test_update_and_submit_entity_without_dispatcher_400():
    with submit_env(dispatchers={}), \
         patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=_rejected())):
        with pytest.raises(HTTPException) as e:
            run(service.update_and_submit(3, {}, 'KEU1'))
    assert e.value.status_code == 400


# ── fail-closed: baris PENDING lama tanpa dispatcher tidak boleh AUTHORIZED ──

def test_approve_pending_without_dispatcher_is_rejected_not_authorized():
    sub = {
        'id': 9, 'entity_type': 'entity_tanpa_dispatcher', 'status': 'PENDING', 'submitted_by': 'MAKER',
        'branch_code': '001', 'payload': {}, 'level_current': 1, 'level_required': 1, 'dispatched_at': None,
    }

    @contextlib.asynccontextmanager
    async def tx():
        yield object()

    log, authorize = AsyncMock(), AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.transaction', tx), \
         patch(f'{SVC}.repo.lock_submission', AsyncMock(return_value=sub)), \
         patch(f'{SVC}.repo.has_approved_in_current_round_tx', AsyncMock(return_value=False)), \
         patch(f'{SVC}.repo.insert_approval_log_tx', log), \
         patch(f'{SVC}.repo.authorize_tx', authorize), \
         patch.dict(service._DISPATCHERS, {}, clear=True):
        with pytest.raises(HTTPException) as exc:
            run(service.start_approve(9, 'CHECKER'))
    assert exc.value.status_code == 422
    log.assert_not_awaited()
    authorize.assert_not_awaited()
