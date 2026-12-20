from __future__ import annotations
import json as _json
from datetime import datetime, date
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import JSONResponse
from app.shared.response import ok, err
from app.shared.scope import ScopeBranch
from .schema import SubmissionIn, UpdatePayloadIn, ApproveIn, RejectIn, BulkApproveIn, BulkRejectIn, SaveAndSubmitIn, UpdateAndSubmitIn
from . import repo, service


def _serialize(obj: dict) -> dict:
    """Convert datetime/date to ISO strings; parse payload JSONB string to dict."""
    result = {}
    for k, v in obj.items():
        if isinstance(v, datetime):
            result[k] = v.isoformat()
        elif isinstance(v, date):
            result[k] = v.isoformat()
        elif k == 'payload' and isinstance(v, str):
            try:
                result[k] = _json.loads(v)
            except Exception:
                result[k] = v
        else:
            result[k] = v
    return result

router = APIRouter(prefix='/finance/monitoring/authorization', tags=['authorization'])

_NOT_FOUND_MSG = 'Submission tidak ditemukan'


def _not_found() -> JSONResponse:
    """Tidak ada ATAU di luar scope branch — sama-sama 404 (tidak bocorkan keberadaan)."""
    return JSONResponse(err('NOT_FOUND', _NOT_FOUND_MSG), status_code=404)


async def _out_of_scope(submission_id: int, scope_branch: str | None) -> bool:
    """True bila `scope_branch` terisi dan submission tidak ada / milik cabang lain."""
    if not scope_branch:
        return False
    return await repo.get_submission(submission_id, scope_branch=scope_branch) is None


async def _split_scope(ids: list[int], scope_branch: str | None) -> tuple[list[int], list[dict]]:
    """Pisahkan ids bulk: (dalam scope, hasil error untuk yang di luar scope)."""
    if not scope_branch:
        return list(ids), []
    allowed = await repo.submission_ids_in_scope(ids, scope_branch)
    keep = [i for i in ids if i in allowed]
    denied = [
        {'id': i, 'error': _NOT_FOUND_MSG, 'needs_dispatch': False}
        for i in dict.fromkeys(ids) if i not in allowed
    ]
    return keep, denied


@router.post('/submission/')
async def create_submission(
    body: SubmissionIn,
    user_id: str = Query(...),
    branch_code: str = Query(...),
):
    try:
        result = await service.save_draft(body.entity_type, body.module, body.payload, user_id, branch_code)
        return JSONResponse(ok(result))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


@router.get('/submission/{submission_id}')
async def get_submission(
    submission_id: int, scope_branch: ScopeBranch = None,
    submitted_by: str | None = Query(None),
):
    owner_filter = {'submitted_by': submitted_by} if submitted_by is not None else {}
    sub = await repo.get_submission(submission_id, scope_branch=scope_branch, **owner_filter)
    if not sub:
        return _not_found()
    log = await repo.get_approval_log(submission_id)
    data = _serialize(dict(sub))
    data['approval_log'] = [_serialize(dict(l)) for l in log]
    return JSONResponse(ok(data))


@router.put('/submission/{submission_id}')
async def update_submission(
    submission_id: int,
    body: UpdatePayloadIn,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    sub = await repo.get_submission(submission_id, scope_branch=scope_branch)
    if not sub:
        return _not_found()
    if sub['submitted_by'] != user_id:
        return JSONResponse(err('FORBIDDEN', 'Bukan submission Anda'), status_code=403)
    if sub['status'] not in ('DRAFT', 'REJECTED'):
        return JSONResponse(err('INVALID_STATUS', 'Tidak bisa diedit'), status_code=400)
    payload = await service.attach_display(sub.get('entity_type') or '', body.payload, sub.get('branch_code'))
    if not await repo.update_payload(submission_id, payload, user_id):
        return JSONResponse(err('INVALID_STATUS', 'Status submission sudah berubah'), status_code=409)
    return JSONResponse(ok({'id': submission_id, 'status': 'DRAFT'}))


@router.delete('/submission/{submission_id}')
async def delete_submission(
    submission_id: int,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    sub = await repo.get_submission(submission_id, scope_branch=scope_branch)
    if not sub:
        return _not_found()
    if sub['submitted_by'] != user_id:
        return JSONResponse(err('FORBIDDEN', 'Bukan submission Anda'), status_code=403)
    if sub['status'] not in ('DRAFT', 'REJECTED'):
        return JSONResponse(err('INVALID_STATUS', 'Tidak bisa dihapus'), status_code=400)
    if not await repo.delete_submission(submission_id, user_id):
        return JSONResponse(err('INVALID_STATUS', 'Status submission sudah berubah'), status_code=409)
    return JSONResponse(ok({'deleted': True}))


@router.post('/submission/{submission_id}/submit')
async def submit_submission(
    submission_id: int,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    if await _out_of_scope(submission_id, scope_branch):
        return _not_found()
    try:
        result = await service.submit_for_auth(submission_id, user_id)
        return JSONResponse(ok(result))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


# Status yang boleh dipakai sebagai filter list (allowlist — nilai lain → 422).
SUBMISSION_STATUSES = frozenset({'DRAFT', 'PENDING', 'PROCESSING', 'AUTHORIZED', 'REJECTED'})


def _parse_statuses(values: list[str] | None) -> list[str] | None:
    """`status=PENDING,PROCESSING` dan/atau `status=PENDING&status=PROCESSING` → daftar unik.

    Mengembalikan None bila tidak ada filter; melempar ValueError bila ada status di luar allowlist.
    """
    if not values:
        return None
    out: list[str] = []
    for v in values:
        for part in v.split(','):
            st = part.strip().upper()
            if not st:
                continue
            if st not in SUBMISSION_STATUSES:
                raise ValueError(st)
            if st not in out:
                out.append(st)
    return out or None


@router.get('/submissions/')
async def list_submissions(
    module: str | None = Query(None),
    entity_type: str | None = Query(None),
    status: list[str] | None = Query(None),
    submitted_by: str | None = Query(None),
    branch: str | None = Query(None),
    branch_access: str = Query('single'),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    exclude_entity_type: list[str] | None = Query(None),
    include_entity_type: list[str] | None = Query(None),
):
    try:
        statuses = _parse_statuses(status)
    except ValueError:
        return JSONResponse(
            err('VALIDATION_ERROR', 'Status tidak valid', details={'allowed': sorted(SUBMISSION_STATUSES)}),
            status_code=422,
        )
    rows, total = await repo.list_submissions(
        module=module, entity_type=entity_type, status=statuses,
        submitted_by=submitted_by, branch=branch, branch_access=branch_access,
        date_from=date_from, date_to=date_to,
        page=page, page_size=page_size,
        exclude_entity_types=exclude_entity_type,
        include_entity_types=include_entity_type,
    )
    return JSONResponse(ok({
        'rows': [_serialize(dict(r)) for r in rows],
        'pagination': {'page': page, 'limit': page_size, 'total': total, 'total_pages': -(-total // page_size)},
    }))


@router.post('/submission/{submission_id}/approve')
async def approve_submission(
    submission_id: int,
    body: ApproveIn,
    background_tasks: BackgroundTasks,
    authorizer_id: str = Query(...),
    branch_access: str = Query('single'),
    deny_entity_type: list[str] | None = Query(None),
    allow_entity_type: list[str] | None = Query(None),
    scope_branch: ScopeBranch = None,
):
    if await _out_of_scope(submission_id, scope_branch):
        return _not_found()
    try:
        result = await service.start_approve(
            submission_id, authorizer_id, branch_access, body.notes,
            deny_entity_types=deny_entity_type, allow_entity_types=allow_entity_type,
        )
        if result.get('needs_dispatch'):
            background_tasks.add_task(
                service.execute_dispatch,
                result['id'],
                result['entity_type'],
                result['payload'],
                result['submitted_by'],
                result['branch_code'],
            )
        return JSONResponse(ok({'id': result['id'], 'status': result['status']}))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


@router.post('/submission/{submission_id}/reject')
async def reject_submission(
    submission_id: int,
    body: RejectIn,
    authorizer_id: str = Query(...),
    deny_entity_type: list[str] | None = Query(None),
    allow_entity_type: list[str] | None = Query(None),
    scope_branch: ScopeBranch = None,
):
    if await _out_of_scope(submission_id, scope_branch):
        return _not_found()
    try:
        result = await service.reject(
            submission_id, authorizer_id, body.notes, deny_entity_types=deny_entity_type, allow_entity_types=allow_entity_type,
        )
        return JSONResponse(ok(result))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


@router.post('/bulk/approve')
async def bulk_approve(
    body: BulkApproveIn,
    background_tasks: BackgroundTasks,
    authorizer_id: str = Query(...),
    branch_access: str = Query('single'),
    deny_entity_type: list[str] | None = Query(None),
    allow_entity_type: list[str] | None = Query(None),
    scope_branch: ScopeBranch = None,
):
    ids, denied = await _split_scope(body.ids, scope_branch)
    results = (
        await service.bulk_approve(ids, authorizer_id, branch_access, deny_entity_types=deny_entity_type,
            allow_entity_types=allow_entity_type)
        if ids else []
    ) + denied
    for r in results:
        if r.get('needs_dispatch'):
            background_tasks.add_task(
                service.execute_dispatch,
                r['id'],
                r['entity_type'],
                r['payload'],
                r['submitted_by'],
                r['branch_code'],
            )
    clean = [
        {'id': r['id'], 'status': r.get('status', 'ERROR'),
         **({'error': r['error']} if 'error' in r else {})}
        for r in results
    ]
    return JSONResponse(ok(clean))


@router.post('/bulk/reject')
async def bulk_reject(
    body: BulkRejectIn,
    authorizer_id: str = Query(...),
    deny_entity_type: list[str] | None = Query(None),
    allow_entity_type: list[str] | None = Query(None),
    scope_branch: ScopeBranch = None,
):
    ids, denied = await _split_scope(body.ids, scope_branch)
    results = (
        await service.bulk_reject(ids, authorizer_id, body.notes, deny_entity_types=deny_entity_type,
            allow_entity_types=allow_entity_type)
        if ids else []
    )
    results += [{'id': d['id'], 'error': d['error']} for d in denied]
    return JSONResponse(ok(results))


@router.get('/entity-config/')
async def get_entity_configs(module: str | None = Query(None)):
    configs = await repo.list_entity_configs(module)
    return JSONResponse(ok([dict(c) for c in configs]))


@router.post('/save-and-submit/')
async def save_and_submit_endpoint(
    body: SaveAndSubmitIn,
    user_id: str = Query(...),
    branch_code: str = Query(...),
):
    try:
        result = await service.save_and_submit(
            body.entity_type, body.module, body.payload, user_id, branch_code,
        )
        return JSONResponse(ok(result))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


@router.put('/save-and-submit/{submission_id}')
async def update_and_submit_endpoint(
    submission_id: int,
    body: UpdateAndSubmitIn,
    user_id: str = Query(...),
    scope_branch: ScopeBranch = None,
):
    if await _out_of_scope(submission_id, scope_branch):
        return _not_found()
    try:
        result = await service.update_and_submit(submission_id, body.payload, user_id)
        return JSONResponse(ok(result))
    except HTTPException as e:
        return JSONResponse(err(getattr(e, 'code', None) or 'ERROR', e.detail), status_code=e.status_code)


@router.get('/user-limit/')
async def get_user_limit_endpoint(
    user_id: str = Query(...),
    entity_type: str = Query(...),
):
    nilai_limit = await service.get_user_limit_for_entity(user_id, entity_type)
    return JSONResponse(ok({
        'entity_type': entity_type,
        'nilai_limit': nilai_limit,
        'has_limit': nilai_limit > 0,
    }))
