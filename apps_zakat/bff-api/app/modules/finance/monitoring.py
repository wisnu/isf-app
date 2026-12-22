from __future__ import annotations

import httpx
from app.services.proxy import internal_client  # S7: header X-Internal-Token
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, get_menus_for_roles, has_menu, menus_allow, require_menu
from app.services.proxy import get_api_python
from app.services.session_ctx import branch_scope, resolve_branch
from app.shared.config import settings
from app.shared.response import err, ok

router = APIRouter(prefix='/api/finance/monitoring/authorization', tags=['authorization'])

_ENTITY_MENU: dict[str, str] = {
    'penghimpunan':        'finance.transactions.fund_collection',
    'penyaluran':          'finance.transactions.fund_distribution',
    'upload_penghimpunan': 'finance.upload.collection',
    # [COA-KAS] coa: aksi menu dari payload.action (create→tambah, edit→edit, delete→hapus) pada finance.coa
    'coa':                 'finance.coa',
    # [COA-KAS] 'kas' generik dipecah: cash_branch (Kas Besar) + petty_cash (Kas Kecil); aksi dari payload.action
    'cash_branch':         'finance.cash',
    'petty_cash':          'finance.petty_cash',
    'bank':                'finance.bank',
    'transaksi_umum':      'finance.transactions.general',
    'budget_owner':        'finance.parameter.budget_owner',
    # ── Fund / Penghimpunan (grup FUND-011): menu inputer (maker) ──
    'donor_individual':    'fundraising.donor.individual',
    'donor_corporate':     'fundraising.donor.corporate',
    # [FUND-ZISAM] Account Manager Internal/Independen: menu inputer (maker)
    'zisam_internal':      'fundraising.account-manager.internal',
    'zisam_external':      'fundraising.account-manager.external',
    # [FUND-MIGRATION 009] Target Penghimpunan: maker = ADM (edit)
    'collection_target':   'fundraising.target.collection',
    # [GA-ASSET] Aset Tetap & Depresiasi: maker GA/ADM
    'ga_asset_depreciation': 'generalaffair.asset.depreciation',
    'ga_asset_mutation':     'generalaffair.asset.list',
    # [HR-EMPLOYEE] Tambah/ubah karyawan: maker = menu hr.employees (aksi dari payload.action)
    'hr_employee':           'hr.employees',
    # [HR-PAYROLL] Parameter/skema/variabel gaji (RBAC per `kind` — lihat _PAYROLL_PARAM_KIND_MENU) & slip gaji
    'hr_payroll_param':      'hr.payroll.parameters',
    'hr_salary_slip':        'hr.payroll.slips',
    # [PERIODE-AKUNTANSI] Buat Tahun & Tandai Hari Libur/Kerja: maker ACC/KEU (sub-key per aksi)
    'accounting_year_create': 'finance.parameter.accounting_period.create_year',
    'accounting_day_update':  'finance.parameter.accounting_period.edit_day',
    # [TUTUP-BUKU] Tutup Buku & BackDate: maker SPVACC (sub-key per aksi)
    'accounting_close_day':   'finance.closing.close_day',
    'accounting_backdate':    'finance.closing.backdate',
}

# Gate approver per-entity (grup FUND-011). Entity yang terdaftar di sini hanya boleh
# di-approve/ditolak — dan dilihat di daftar/detail otorisasi — oleh pemegang menu approver-nya
# (aksi `edit` untuk memutuskan, `view` untuk melihat), BUKAN sekadar pemegang
# `finance.monitoring.authorization` (SPVACC/SPVKEU/SPVGA tidak boleh menyetujui donor).
# Entity yang TIDAK terdaftar (semua entity finance) berperilaku seperti sebelumnya.
# Entity fund baru: tambahkan di sini + `_ENTITY_MENU` + registry api-python + seed
# (lihat docs/todos/2026-12-04-011-fund-otorisasi-parity/README.md).
_APPROVER_MENU_FUND_MASTER = 'fundraising.approval.master'  # SPVPHP — donor, marketer
# [FUND-MIGRATION 009] approver Target Penghimpunan = SPVADM (menu izin tanpa halaman)
_APPROVER_MENU_FUND_TARGET = 'fundraising.approval.target'
# [HR-AUTHZ] menu izin approver HR & GA (tanpa halaman/route; target SPVGA — ADR-0003 O2=A).
# Registrasi entity HR ke _ENTITY_MENU / _ENTITY_APPROVER_MENU dilakukan di grup masing-masing
# setelah dispatcher & hold guard siap (Grup 1 GA aset sudah terdaftar, Grup 5 karyawan, Grup 7/8 payroll).
_APPROVER_MENU_HR_EMPLOYEE = 'hr.approval.employee'
_APPROVER_MENU_HR_PAYROLL = 'hr.approval.payroll_param'
_APPROVER_MENU_HR_SALARY_SLIP = 'hr.approval.salary_slip'
_APPROVER_MENU_GA_ASSET = 'generalaffair.approval.asset'
# [PERIODE-AKUNTANSI] menu izin approver (tanpa halaman/route): SPVACC, ADM
_APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD = 'finance.approval.accounting_period'
# [TUTUP-BUKU] menu izin approver (tanpa halaman/route): ADM
_APPROVER_MENU_FINANCE_CLOSING = 'finance.approval.closing'
_ENTITY_APPROVER_MENU: dict[str, str] = {
    'donor_individual': _APPROVER_MENU_FUND_MASTER,
    'donor_corporate':  _APPROVER_MENU_FUND_MASTER,
    # [FUND-ZISAM]
    'zisam_internal':   _APPROVER_MENU_FUND_MASTER,
    'zisam_external':   _APPROVER_MENU_FUND_MASTER,
    'collection_target': _APPROVER_MENU_FUND_TARGET,
    # [GA-ASSET]
    'ga_asset_depreciation': _APPROVER_MENU_GA_ASSET,
    'ga_asset_mutation':     _APPROVER_MENU_GA_ASSET,
    # [HR-EMPLOYEE] approver SPVGA
    'hr_employee':           _APPROVER_MENU_HR_EMPLOYEE,
    # [HR-PAYROLL] approver SPVGA
    'hr_payroll_param':      _APPROVER_MENU_HR_PAYROLL,
    'hr_salary_slip':        _APPROVER_MENU_HR_SALARY_SLIP,
    # [PERIODE-AKUNTANSI] approver SPVACC/ADM (SPVKEU/SPVADM otomatis masuk deny_entity_type)
    'accounting_year_create': _APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD,
    'accounting_day_update':  _APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD,
    # [TUTUP-BUKU] approver ADM (SPVACC otomatis masuk deny_entity_type)
    'accounting_close_day':   _APPROVER_MENU_FINANCE_CLOSING,
    'accounting_backdate':    _APPROVER_MENU_FINANCE_CLOSING,
}

# [PERIODE-AKUNTANSI] Entity data GLOBAL (kalender akuntansi seluruh cabang): pengajuan hanya
# oleh user akses seluruh cabang ATAU kantor pusat ('001'). Ditegakkan di route dedicated
# (modules/finance/accounting_period.py) DAN semua jalur submit generik di bawah.
_GLOBAL_ONLY_ENTITIES = frozenset({
    'accounting_year_create', 'accounting_day_update',
    'accounting_close_day', 'accounting_backdate',  # [TUTUP-BUKU]
    # [COA-KAS] coa: master global (instance dibuat untuk SEMUA cabang) → hanya kantor pusat / akses seluruh cabang
    'coa',
})
_HEAD_OFFICE_BRANCH = '001'
GLOBAL_SUBMIT_DENIED_MESSAGE = (
    'Periode akuntansi bersifat global; hanya user kantor pusat (001) atau akses seluruh '
    'cabang yang dapat mengajukan perubahan.'
)


def _can_submit_global(session) -> bool:
    """True bila session boleh mengajukan entity global: branch_access == 'all'
    ATAU primary_branch == '001' (kantor pusat). `session` = mapping (request.session)."""
    if session.get('branch_access') == 'all':
        return True
    return str(session.get('primary_branch') or '').strip() == _HEAD_OFFICE_BRANCH


def require_global_submit(request: Request, message: str = GLOBAL_SUBMIT_DENIED_MESSAGE) -> None:
    """Raise 403 BRANCH_DENIED bila session tidak boleh mengajukan entity global."""
    if not _can_submit_global(request.session):
        raise AppHTTPError(
            status_code=403,
            content=err('BRANCH_DENIED', message),
        )


# [COA-KAS] pesan khusus per entity global (default: pesan periode akuntansi)
_GLOBAL_DENIED_MESSAGES: dict[str, str] = {
    'coa': 'Master COA bersifat global; hanya user kantor pusat (001) atau akses seluruh cabang '
           'yang dapat mengajukan perubahan.',
}


def _enforce_global_only(request: Request, entity_type: str) -> None:
    if entity_type in _GLOBAL_ONLY_ENTITIES:
        require_global_submit(
            request, _GLOBAL_DENIED_MESSAGES.get(entity_type, GLOBAL_SUBMIT_DENIED_MESSAGE),
        )
_MENU_MONITORING = 'finance.monitoring.authorization'


def _session(request: Request) -> dict:
    return {
        'user_id': request.session.get('user_id', ''),
        'branch': '' if request.session.get('branch_access') == 'all'
                  else (request.session.get('primary_branch') or ''),
        'branch_access': request.session.get('branch_access', 'single'),
    }


# payload.action (dipakai submission master data: bank/budget_owner/…) → aksi menu.
_PAYLOAD_ACTION: dict[str, str] = {
    'create': 'tambah',
    'add':    'tambah',
    'edit':   'edit',
    'update': 'edit',
    'delete': 'hapus',
}


def _submission_action(body: dict, default: str = 'tambah') -> str:
    """Aksi menu yang dibutuhkan untuk submission, dari `payload.action` jika ada."""
    payload = body.get('payload') if isinstance(body, dict) else None
    act = payload.get('action') if isinstance(payload, dict) else None
    if not act:
        return default
    # Aksi tak dikenal → 'edit' (fail-closed, bukan 'view').
    return _PAYLOAD_ACTION.get(str(act).lower(), 'edit')


# Entity yang menu entity-nya juga menu BACA umum (STAFF/MGR memegang `view` untuk profil sendiri/bawahan).
# Payload submission-nya memuat PII penuh, jadi akses "sebagai maker" butuh aksi tulis, BUKAN `view`.
_ENTITY_VIEW_NEEDS_WRITE = frozenset({'hr_employee', 'hr_payroll_param', 'hr_salary_slip'})


async def _has_entity_menu(request: Request, entity_type: str, menu_key: str, action: str) -> bool:
    if action == 'view' and entity_type in _ENTITY_VIEW_NEEDS_WRITE:
        return await has_menu(request, menu_key, 'tambah') or await has_menu(request, menu_key, 'edit')
    return await has_menu(request, menu_key, action)


# [HR-PAYROLL] RBAC submit `hr_payroll_param` per `payload.kind` (sub-key menu) + aksi dari `payload.action`.
_PAYROLL_PARAM_KIND_MENU: dict[str, str] = {
    'group':    'hr.payroll.parameter-groups',
    'item':     'hr.payroll.parameters',
    'scheme':   'hr.payroll.schemes',
    'variable': 'hr.payroll.variables',
}


async def _payroll_param_menu(request: Request, payload: object) -> str:
    """Menu maker untuk payload `hr_payroll_param` menurut `kind`. kind tak dikenal → 422 (fail-closed)."""
    kind = payload.get('kind') if isinstance(payload, dict) else None
    menu_key = _PAYROLL_PARAM_KIND_MENU.get(kind) if isinstance(kind, str) else None
    if not menu_key:
        await _require_login(request)
        raise AppHTTPError(
            status_code=422,
            content=err('VALIDATION_ERROR', "payload.kind tidak dikenal untuk 'hr_payroll_param'"),
        )
    return menu_key


async def _check_dynamic_menu(
    request: Request, entity_type: str, action: str, *, menu_key_override: str | None = None,
) -> None:
    """Resolve entity_type → menu_key, lalu cek `action`. entity_type tak dikenal → 403.

    `menu_key_override`: sub-key menu yang sudah ditentukan dari payload (mis. `hr_payroll_param` per kind)."""
    menu_key = menu_key_override or _ENTITY_MENU.get(entity_type)
    if not menu_key:
        # Pastikan 401 untuk yang belum login, lalu 403 (tidak ada fallback menu).
        await _require_login(request)
        raise AppHTTPError(
            status_code=403,
            content=err('MENU_DENIED', f"entity_type tidak diizinkan: '{entity_type}'"),
        )
    if action == 'view' and entity_type in _ENTITY_VIEW_NEEDS_WRITE:
        if await _has_entity_menu(request, entity_type, menu_key, 'view'):
            return
        await require_menu(menu_key, action='tambah')(request)  # raise 401/403
        return
    await require_menu(menu_key, action=action)(request)


async def _decision_scope(request: Request) -> dict:
    """Parameter gate keputusan (approve/reject/bulk) untuk user ini, dikirim ke api-python.

    - approver finance (`finance.monitoring.authorization:edit`): boleh semua entity finance;
      entity fund bergate yang approver-nya bukan dia → `deny_entity_type`.
    - BUKAN approver finance tapi pemegang menu approver fund (mis. SPVPHP): `allow_entity_type`
      = hanya entity fund miliknya (allow-list ketat, fail-closed; entity finance ditolak).
    """
    approver_of = [
        et for et, menu in _ENTITY_APPROVER_MENU.items()
        if await has_menu(request, menu, 'edit')
    ]
    if await has_menu(request, _MENU_MONITORING, 'edit'):
        denied = [et for et in _ENTITY_APPROVER_MENU if et not in approver_of]
        return {'deny_entity_type': denied} if denied else {}
    return {'allow_entity_type': approver_of}


async def _require_decider(request: Request) -> str:
    """Dependency approve/reject/bulk: `finance.monitoring.authorization:edit` ATAU `edit` pada
    salah satu menu approver entity (`_ENTITY_APPROVER_MENU`). Selebihnya 403 (menu monitoring)."""
    await _require_login(request)
    for menu in dict.fromkeys(_ENTITY_APPROVER_MENU.values()):
        if await has_menu(request, menu, 'edit'):
            return request.session.get('user_id', '')
    return await require_menu(_MENU_MONITORING, action='edit')(request)


async def _viewable_entity_types(request: Request) -> list[str]:
    """Daftar entity_type di `_ENTITY_MENU` yang menu-nya boleh dilihat (`view`) user ini."""
    return [
        et for et, menu_key in _ENTITY_MENU.items()
        if await _has_entity_menu(request, et, menu_key, 'view')
    ]


async def _request_menus(request: Request) -> list[dict]:
    if not request.session.get('user_id'):
        return []
    return await get_menus_for_roles(request.session.get('roles') or [], request.app.state.auth_db)


def _hidden_entity_types(menus: list[dict]) -> list[str]:
    """Entity bergate membutuhkan view approver atau izin maker yang sesuai."""
    hidden = []
    for entity_type, approver_menu in _ENTITY_APPROVER_MENU.items():
        if menus_allow(menus, approver_menu, 'view'):
            continue
        own = _ENTITY_MENU.get(entity_type)
        actions = ('tambah', 'edit') if entity_type in _ENTITY_VIEW_NEEDS_WRITE else ('view',)
        if own and any(menus_allow(menus, own, action) for action in actions):
            continue
        hidden.append(entity_type)
    return hidden


def _visibility(menus: list[dict]) -> tuple[list[str] | None, list[str] | None]:
    """(exclude, include) untuk daftar otorisasi."""
    hidden = _hidden_entity_types(menus)
    if menus_allow(menus, _MENU_MONITORING, 'edit'):
        return (hidden or None), None
    return None, [et for et in _ENTITY_APPROVER_MENU if et not in hidden]


def pending_scope(menus: list[dict], profile: dict) -> dict | None:
    """Filter bersama daftar pending dan poller; None berarti tidak ada entity terlihat."""
    exclude, include = _visibility(menus)
    if include == []:
        return None
    params = {}
    access = profile.get('branch_access', 'single')
    branch = profile.get('primary_branch') if access != 'all' else None
    if branch:
        params['branch'] = branch
    if access:
        params['branch_access'] = access
    if exclude:
        params['exclude_entity_type'] = exclude
    if include is not None:
        params['include_entity_type'] = include
    return params


def _with_denied(params: dict, scope: dict) -> dict:
    """Gabungkan parameter gate keputusan (`_decision_scope`) ke query downstream."""
    return {**params, **scope}


async def _require_login(request: Request) -> None:
    if not request.session.get('user_id'):
        raise AppHTTPError(status_code=401, content=err('UNAUTHORIZED', 'Not authenticated'))


async def _precheck_any(request: Request, action: str, *, include_monitoring: bool = False) -> None:
    """Gate SEBELUM memanggil downstream untuk route yang menu-nya baru diketahui
    setelah fetch detail: user wajib punya `action` di minimal satu menu entity
    (atau menu monitoring bila `include_monitoring`). Cek presisi per entity
    tetap dilakukan setelah fetch."""
    await _require_login(request)
    keys = list(dict.fromkeys(_ENTITY_MENU.values()))
    if include_monitoring:
        keys.append(_MENU_MONITORING)
    for key in keys:
        if await has_menu(request, key, action):
            return
    raise AppHTTPError(
        status_code=403,
        content=err('MENU_DENIED', 'Menu otorisasi tidak diizinkan'),
    )


# ---------------------------------------------------------------------------
# Fixed-menu endpoints (monitoring)
# ---------------------------------------------------------------------------

_PENDING_LIST_STATUSES = 'PENDING,PROCESSING'


@router.get('/pending/')
async def list_pending(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING)),
    module: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    # PROCESSING ikut tampil (badge "Diproses" / "Perlu cek manual"); approve tetap hanya PENDING.
    params: dict = {'status': _PENDING_LIST_STATUSES, 'page': page, 'page_size': page_size}
    if module:
        params['module'] = module
    if entity_type:
        params['entity_type'] = entity_type
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    scope = pending_scope(await _request_menus(request), request.session)
    if scope is None:
        return JSONResponse(ok({
            'rows': [],
            'pagination': {'page': page, 'limit': page_size, 'total': 0, 'total_pages': 0},
        }))
    params.update(scope)
    downstream = await get_api_python('/api/finance/monitoring/authorization/submissions/', params=params)
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    raw = _flatten_list(downstream.json())
    # api-python returns flat {data: [...], pagination: {...}, meta: {...}}
    # Repack to standard ok({rows, pagination}) so api.get() unwraps correctly
    return JSONResponse(ok({
        'rows': raw.get('data', []),
        'pagination': raw.get('pagination', {}),
    }))


@router.post('/submission/{submission_id}/approve')
async def approve_submission(
    submission_id: int,
    request: Request,
    _: str = Depends(_require_decider),
):
    s = _session(request)
    body = await request.json() if await _has_body(request) else {}
    params = _with_denied(
        {**branch_scope(request), 'authorizer_id': s['user_id'], 'branch_access': s['branch_access']},
        await _decision_scope(request),
    )
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/{submission_id}/approve"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.post('/submission/{submission_id}/reject')
async def reject_submission(
    submission_id: int,
    request: Request,
    _: str = Depends(_require_decider),
):
    s = _session(request)
    body = await request.json() if await _has_body(request) else {}
    params = _with_denied(
        {**branch_scope(request), 'authorizer_id': s['user_id']},
        await _decision_scope(request),
    )
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/{submission_id}/reject"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.post('/bulk/approve')
async def bulk_approve(
    request: Request,
    _: str = Depends(_require_decider),
):
    s = _session(request)
    body = await request.json()
    params = _with_denied(
        {**branch_scope(request), 'authorizer_id': s['user_id'], 'branch_access': s['branch_access']},
        await _decision_scope(request),
    )
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/bulk/approve"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.post('/bulk/reject')
async def bulk_reject(
    request: Request,
    _: str = Depends(_require_decider),
):
    s = _session(request)
    body = await request.json()
    params = _with_denied(
        {**branch_scope(request), 'authorizer_id': s['user_id']},
        await _decision_scope(request),
    )
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/bulk/reject"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.get('/entity-config/')
async def list_entity_config(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING)),
    module: str | None = Query(default=None),
):
    params: dict = {}
    if module:
        params['module'] = module
    downstream = await get_api_python('/api/finance/monitoring/authorization/entity-config/', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Dynamic-menu endpoints (entity_type resolved from request)
# ---------------------------------------------------------------------------

_GA_SERVER_COMPUTED_ENTITIES = frozenset({'ga_asset_depreciation', 'ga_asset_mutation'})
# [HR-EMPLOYEE] hr_employee hanya boleh lewat save-and-submit (guard server menghitung ulang payload).
# [HR-PAYROLL] hr_payroll_param & hr_salary_slip: payload kanonik disusun BFF/guard server (item & total dihitung ulang).
_HR_SAVE_AND_SUBMIT_ONLY = frozenset({'hr_employee', 'hr_payroll_param', 'hr_salary_slip'})
# [PERIODE-AKUNTANSI] summary/before distempel guard server → jalur DRAFT langsung ditutup.
# Master rekening: snapshot "sebelum" & validasi cabang hanya lengkap lewat save-and-submit (review keamanan 2026-12-18).
_MASTER_ACCOUNT_ENTITIES = frozenset({'bank', 'cash_branch', 'petty_cash'})
_DIRECT_BLOCKED = (
    _GA_SERVER_COMPUTED_ENTITIES | _HR_SAVE_AND_SUBMIT_ONLY | _GLOBAL_ONLY_ENTITIES | _MASTER_ACCOUNT_ENTITIES
)


@router.post('/submission/')
async def create_submission(request: Request):
    """Create submission. Menu check is dynamic based on entity_type in body."""
    body = await request.json()
    entity_type = body.get('entity_type', '') if isinstance(body, dict) else ''
    await _check_dynamic_menu(request, entity_type, _submission_action(body))
    _enforce_global_only(request, entity_type)
    if entity_type in _DIRECT_BLOCKED:
        return JSONResponse(
            status_code=400,
            content=err(
                'DIRECT_SUBMISSION_DISABLED',
                f"Pengajuan '{entity_type}' wajib melalui endpoint modul terkait (save-and-submit).",
            ),
        )
    s = _session(request)
    params = {'user_id': s['user_id'], 'branch_code': resolve_branch(request, _requested_branch(body))}
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


def _flatten_list(raw: dict) -> dict:
    """Normalize api-python list responses to flat {data: [...], pagination: {...}}.

    api-python may return either the flat shape or ok({rows, pagination}) where
    data is already {rows, pagination}; repacking the latter as-is yields rows.rows.
    """
    data = raw.get('data')
    if isinstance(data, dict) and 'rows' in data:
        return {'data': data.get('rows', []), 'pagination': data.get('pagination', {})}
    return raw


@router.get('/my-submissions/')
async def my_submissions(
    request: Request,
    entity_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    """List own submissions.

    - Jika `entity_type` diisi: cek hak `view` pada menu entity terkait.
    - Jika `entity_type` kosong: izinkan pemegang `finance.monitoring.authorization:view`
      (menyembunyikan entity bergate yang tidak berhak dilihat) ATAU pemegang minimal
      satu menu di `_ENTITY_MENU` (difilter ketat ke `include_entity_type` entity haknya).
    """
    include_entities: list[str] | None = None
    exclude_entities: list[str] | None = None
    if entity_type:
        await _check_dynamic_menu(request, entity_type, 'view')
    else:
        await _require_login(request)
        if await has_menu(request, _MENU_MONITORING, 'view'):
            exclude_entities = _hidden_entity_types(await _request_menus(request)) or None
        else:
            allowed = await _viewable_entity_types(request)
            if allowed:
                include_entities = allowed
            else:
                await require_menu(_MENU_MONITORING, action='view')(request)
    s = _session(request)
    params: dict = {
        'submitted_by': s['user_id'],
        'page': page,
        'page_size': page_size,
    }
    if entity_type:
        params['entity_type'] = entity_type
    if include_entities is not None:
        params['include_entity_type'] = include_entities
    if exclude_entities:
        params['exclude_entity_type'] = exclude_entities
    if status:
        params['status'] = status
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    downstream = await get_api_python('/api/finance/monitoring/authorization/submissions/', params=params)
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    raw = _flatten_list(downstream.json())
    # Repack to standard ok({rows, pagination}) so api.get() unwraps correctly
    return JSONResponse(ok({
        'rows': raw.get('data', []),
        'pagination': raw.get('pagination', {}),
    }))


@router.get('/my-submissions/{submission_id}')
async def my_submission_detail(submission_id: int, request: Request):
    """Detail riwayat sendiri, dengan visibility yang sama seperti my-submissions."""
    await _require_login(request)
    monitoring = await has_menu(request, _MENU_MONITORING, 'view')
    allowed = None if monitoring else await _viewable_entity_types(request)
    if allowed == []:
        await require_menu(_MENU_MONITORING, action='view')(request)
    downstream = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params={'submitted_by': _session(request)['user_id']},
    )
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    data = downstream.json()
    row = data.get('data') or {}
    entity_type = row.get('entity_type', '')
    if (row.get('submitted_by') != _session(request)['user_id']
            or (allowed is not None and entity_type not in allowed)
            or (monitoring and entity_type in _hidden_entity_types(await _request_menus(request)))):
        return JSONResponse(status_code=404, content=err('NOT_FOUND', 'Submission tidak ditemukan'))
    return JSONResponse(status_code=200, content=data)


@router.get('/submission/{submission_id}')
async def get_submission(submission_id: int, request: Request):
    """Get submission detail.
    Accessible by otorisator (monitoring menu) OR inputer (entity's own menu).
    Pre-check (otorisator ATAU punya view di salah satu menu entity) SEBELUM fetch;
    cek presisi per entity_type setelah fetch.
    """
    await _precheck_any(request, 'view', include_monitoring=True)
    downstream = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params=branch_scope(request),
    )
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    entity_type = (downstream.json().get('data') or {}).get('entity_type', '')

    # Entity bergate (donor: memuat PII) — hanya approver/pemegang menu entity-nya.
    if entity_type in _hidden_entity_types(await _request_menus(request)):
        return JSONResponse(
            status_code=403,
            content=err('MENU_DENIED', 'Submission ini tidak boleh dilihat oleh role Anda'),
        )

    # Approver finance (monitoring:edit) → semua entity. Pemegang monitoring tanpa edit
    # (mis. SPVPHP) hanya entity bergate yang boleh dilihatnya — entity finance disembunyikan.
    if await has_menu(request, _MENU_MONITORING, 'edit'):
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    if entity_type in _ENTITY_APPROVER_MENU and await has_menu(request, _MENU_MONITORING, 'view'):
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    # Fallback: allow if user has entity's own menu (inputer editing their draft)
    try:
        await _check_dynamic_menu(request, entity_type, 'view')
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    except AppHTTPError:
        return JSONResponse(
            status_code=403,
            content=err('MENU_DENIED', f"Menu '{entity_type}' tidak diizinkan"),
        )


@router.put('/submission/{submission_id}')
async def update_submission(
    submission_id: int,
    request: Request,
):
    """Update submission. Pre-check aksi (menu entity mana pun) SEBELUM fetch detail; cek presisi per entity_type setelahnya."""
    await _precheck_any(request, 'edit')
    detail = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params=branch_scope(request),
    )
    if detail.status_code != 200:
        return JSONResponse(status_code=detail.status_code, content=detail.json())
    detail_data = detail.json()
    entity_type = (detail_data.get('data') or {}).get('entity_type', '')
    await _check_dynamic_menu(request, entity_type, 'edit')
    _enforce_global_only(request, entity_type)
    if entity_type in _DIRECT_BLOCKED:
        return JSONResponse(
            status_code=400,
            content=err(
                'DIRECT_SUBMISSION_DISABLED',
                f"Perubahan '{entity_type}' wajib melalui endpoint modul terkait (save-and-submit).",
            ),
        )
    s = _session(request)
    body = await request.json()
    params = {**branch_scope(request), 'user_id': s['user_id']}
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/{submission_id}"
    async with internal_client(timeout=30.0) as client:
        resp = await client.put(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.delete('/submission/{submission_id}')
async def delete_submission(
    submission_id: int,
    request: Request,
):
    """Delete submission. Pre-check aksi (menu entity mana pun) SEBELUM fetch detail; cek presisi per entity_type setelahnya."""
    await _precheck_any(request, 'hapus')
    detail = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params=branch_scope(request),
    )
    if detail.status_code != 200:
        return JSONResponse(status_code=detail.status_code, content=detail.json())
    detail_data = detail.json()
    entity_type = (detail_data.get('data') or {}).get('entity_type', '')
    await _check_dynamic_menu(request, entity_type, 'hapus')
    s = _session(request)
    params = {**branch_scope(request), 'user_id': s['user_id']}
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/{submission_id}"
    async with internal_client(timeout=30.0) as client:
        resp = await client.request('DELETE', url, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.post('/submission/{submission_id}/submit')
async def submit_submission(
    submission_id: int,
    request: Request,
):
    """Mark draft as PENDING. Pre-check aksi (menu entity mana pun) SEBELUM fetch detail; cek presisi per entity_type setelahnya."""
    await _precheck_any(request, 'tambah')
    detail = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params=branch_scope(request),
    )
    if detail.status_code != 200:
        return JSONResponse(status_code=detail.status_code, content=detail.json())
    detail_data = detail.json()
    entity_type = (detail_data.get('data') or {}).get('entity_type', '')
    await _check_dynamic_menu(request, entity_type, 'tambah')
    _enforce_global_only(request, entity_type)
    s = _session(request)
    body = await request.json() if await _has_body(request) else {}
    params = {**branch_scope(request), 'user_id': s['user_id']}
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/submission/{submission_id}/submit"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


# ---------------------------------------------------------------------------
# Limit Transaksi endpoints
# ---------------------------------------------------------------------------

@router.post('/save-and-submit/')
async def save_and_submit(request: Request):
    """Simpan submission baru + cek limit + dispatch atau PENDING."""
    body = await request.json()
    entity_type = body.get('entity_type', '') if isinstance(body, dict) else ''
    # entity_type tak dikenal → 403 (tidak ada fallback ke menu monitoring).
    override = None
    if entity_type == 'hr_payroll_param':
        override = await _payroll_param_menu(request, body.get('payload') if isinstance(body, dict) else None)
    await _check_dynamic_menu(request, entity_type, _submission_action(body), menu_key_override=override)
    _enforce_global_only(request, entity_type)
    s = _session(request)
    params = {'user_id': s['user_id'], 'branch_code': resolve_branch(request, _requested_branch(body))}
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/save-and-submit/"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.put('/save-and-submit/{submission_id}')
async def update_and_submit(submission_id: int, request: Request):
    """Update submission REJECTED + cek limit + dispatch atau PENDING."""
    await _precheck_any(request, 'edit')
    detail = await get_api_python(
        f'/api/finance/monitoring/authorization/submission/{submission_id}',
        params=branch_scope(request),
    )
    if detail.status_code != 200:
        return JSONResponse(status_code=detail.status_code, content=detail.json())
    detail_row = detail.json().get('data') or {}
    entity_type = detail_row.get('entity_type', '')
    body = await request.json()
    if entity_type == 'hr_payroll_param':
        # Revisi: hak `edit` pada kind submission asal DAN pada kind/aksi payload baru (tak boleh pindah kind).
        stored = await _payroll_param_menu(request, detail_row.get('payload'))
        await _check_dynamic_menu(request, entity_type, 'edit', menu_key_override=stored)
        new_payload = body.get('payload') if isinstance(body, dict) else None
        new_menu = await _payroll_param_menu(request, new_payload)
        await _check_dynamic_menu(request, entity_type, _submission_action(body, 'edit'),
                                  menu_key_override=new_menu)
    else:
        await _check_dynamic_menu(request, entity_type, 'edit')
    _enforce_global_only(request, entity_type)
    s = _session(request)
    url = f"{settings.api_python_base_url}/api/finance/monitoring/authorization/save-and-submit/{submission_id}"
    async with internal_client(timeout=30.0) as client:
        resp = await client.put(url, json=body, params={**branch_scope(request), 'user_id': s['user_id']})
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.get('/user-limit/')
async def get_user_limit(
    request: Request,
    entity_type: str = Query(...),
):
    """Return limit user untuk entity_type."""
    # entity_type tak dikenal → 403 (tidak ada fallback ke menu monitoring).
    await _check_dynamic_menu(request, entity_type, 'view')
    s = _session(request)
    downstream = await get_api_python(
        '/api/finance/monitoring/authorization/user-limit/',
        params={'user_id': s['user_id'], 'entity_type': entity_type},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _requested_branch(body: dict) -> str | None:
    """Branch yang diminta client untuk submission baru: `branch_code` top-level atau di payload."""
    if not isinstance(body, dict):
        return None
    payload = body.get('payload')
    top = body.get('branch_code')
    inner = payload.get('branch_code') if isinstance(payload, dict) else None
    # Keduanya diisi tetapi berbeda → tolak: hanya satu nilai yang divalidasi resolve_branch, sementara
    # dispatcher bisa memakai yang lain (spoof cabang, review keamanan 2026-12-18).
    if top and inner and str(top).strip() != str(inner).strip():
        raise AppHTTPError(
            status_code=400,
            content=err('BRANCH_MISMATCH', 'Cabang pengajuan tidak sesuai dengan cabang pada data'),
        )
    return top or inner


async def _has_body(request: Request) -> bool:
    """Returns True if the request has a non-empty body."""
    body = await request.body()
    return bool(body)
