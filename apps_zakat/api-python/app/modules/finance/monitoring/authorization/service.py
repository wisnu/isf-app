from __future__ import annotations
import asyncio
import contextlib
import copy
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable
import asyncpg
from fastapi import HTTPException
from . import repo
from .upload_summary import attach_upload_summary
from app.shared.errors import is_user_facing, safe_error

logger = logging.getLogger(__name__)

# Registry: entity_type → async fn(payload, user_id, branch_code) → int
_DISPATCHERS: dict = {}


# Entity yang dispatcher-nya menerima kwarg `authorized_by` (identitas approver). Opt-in agar
# dispatcher lain (signature lama payload/user_id/branch_code) tidak berubah perilakunya.
_AUTHORIZER_AWARE: set[str] = set()
# Approver untuk auto-AUTHORIZED (≤ limit) — sama dengan authorizer_id approval_log 'Dalam limit'.
AUTO_APPROVER = 'SYSTEM_AUTO'


def register_dispatcher(entity_type: str, fn, *, pass_authorizer: bool = False) -> None:
    _DISPATCHERS[entity_type] = fn
    if pass_authorizer:
        _AUTHORIZER_AWARE.add(entity_type)
    else:
        _AUTHORIZER_AWARE.discard(entity_type)


# Fail-closed: entity tanpa dispatcher tidak boleh masuk antrian maupun disetujui. Dulu approve
# entity seperti itu langsung AUTHORIZED tanpa efek apa pun ("sukses palsu", mis. coa/kas).
NO_DISPATCHER_MESSAGE = (
    "Jenis pengajuan '{entity_type}' belum dapat diproses otorisasi (pemroses belum tersedia). "
    'Hubungi administrator sistem.'
)


def _require_dispatcher(entity_type: str | None) -> None:
    if not entity_type or entity_type not in _DISPATCHERS:
        raise HTTPException(422, NO_DISPATCHER_MESSAGE.format(entity_type=entity_type or '-'))


async def _last_approver(submission_id: int) -> str | None:
    """authorizer_id APPROVED terakhir untuk submission (level akhir yang memicu dispatch)."""
    from app.shared.db import fetch_one

    row = await fetch_one(
        """SELECT authorizer_id
           FROM otorisasi.approval_log
           WHERE submission_id = $1 AND status = 'APPROVED'
           ORDER BY logged_at DESC, id DESC
           LIMIT 1""",
        submission_id,
    )
    return (row or {}).get('authorizer_id')


# Registry display-resolver: entity_type → async fn(conn, payload, branch_code) → {namespace: {kode: nama}}
# Hasil disimpan di payload['_display'] (kontrak v1, lihat display.py). Dispatcher mengabaikan key ini.
_DISPLAY_RESOLVERS: dict = {}
_WIB = timezone(timedelta(hours=7))


def register_display_resolver(entity_type: str, fn) -> None:
    _DISPLAY_RESOLVERS[entity_type] = fn


async def _attach_display(entity_type: str, payload: dict, branch_code: str | None) -> dict:
    """Buang `_display` kiriman klien, lalu isi ulang dari resolver server (bila ada).

    Mutasi in-place + dikembalikan. Resolver gagal TIDAK menggagalkan submit: lanjut tanpa `_display`.
    """
    if not isinstance(payload, dict):
        return payload
    attach_upload_summary(entity_type, payload)
    payload.pop('_display', None)
    resolver = _DISPLAY_RESOLVERS.get(entity_type)
    if not resolver:
        return payload
    try:
        from app.shared.db import get_pool
        async with get_pool().acquire() as conn:
            resolved = await resolver(conn, payload, branch_code)
    except Exception as exc:  # noqa: BLE001 — label tidak boleh menggagalkan submit
        logger.warning('display resolver gagal entity_type=%s: %s', entity_type, type(exc).__name__)
        return payload
    # Resolver boleh mengembalikan labels saja, atau (labels, before) — before = snapshot "sebelum" dari DB.
    labels, before = resolved if isinstance(resolved, tuple) else (resolved, None)
    clean = {
        str(ns): {str(k): str(v) for k, v in m.items()}
        for ns, m in (labels or {}).items() if m
    }
    payload['_display'] = {
        'v': 1,
        'resolved_at': datetime.now(_WIB).isoformat(timespec='seconds'),
        'labels': clean,
    }
    if isinstance(before, dict) and before:
        payload['_display']['before'] = before
    return payload


attach_display = _attach_display


def _register_defaults() -> None:
    """Dipanggil di app startup untuk daftarkan semua dispatcher."""
    from app.modules.finance.transaction.fund_collection import service as fund_collection_service
    from app.modules.finance.transaction.fund_distribution import service as fund_distribution_service
    from app.modules.finance.master.bank import service as bank_service
    register_dispatcher('penghimpunan', fund_collection_service.create_from_payload)
    register_dispatcher('penyaluran', fund_distribution_service.create_from_payload)
    register_dispatcher('bank', bank_service.create_from_payload)
    from app.modules.finance.master.parameter import service as parameter_service
    register_dispatcher('budget_owner', parameter_service.create_from_payload)
    # HC ZIS dispatchers
    from app.modules.finance.upload.hc_zis import commit as hc_zis_commit
    register_dispatcher('hc_zis_upload', hc_zis_commit.create_from_payload)
    register_dispatcher('hc_zis_delete', hc_zis_commit.delete_from_payload)
    register_dispatcher('hc_zis_update_date', hc_zis_commit.update_date_from_payload)
    # ZIS Multi Bank dispatchers
    from app.modules.finance.upload.zis_multi_bank import commit as zis_multi_bank_commit
    register_dispatcher('zis_multi_bank_upload', zis_multi_bank_commit.create_from_payload)
    register_dispatcher('zis_multi_bank_delete', zis_multi_bank_commit.delete_from_payload)
    # ZIS Non Rutin dispatchers (batch 'B', SDULBA). Tanpa hold guard (keputusan eksplisit, pola
    # Multi Bank): upload membuat data baru (tak ada objek target untuk di-hold) dan dispatcher
    # mengunci per rekening + re-cek duplikat/periode; hapus dijaga cek pending di service +
    # FOR UPDATE NOWAIT + cek batch masih ada di dispatcher (approve kedua gagal aman).
    from app.modules.finance.upload.zis_non_routine import commit as zis_non_routine_commit
    # pass_authorizer: authorizeduser batch & history 'D' = approver (parity legacy, M1)
    register_dispatcher(
        'zis_non_routine_upload', zis_non_routine_commit.create_from_payload, pass_authorizer=True,
    )
    register_dispatcher(
        'zis_non_routine_delete', zis_non_routine_commit.delete_from_payload, pass_authorizer=True,
    )
    # Uang Muka dispatcher
    from app.modules.finance.transaction.cash_advance import service as cash_advance_service
    register_dispatcher('uang_muka', cash_advance_service.create_from_payload)
    from app.modules.finance.transaction.cash_advance_settlement import service as cash_advance_settlement_service
    register_dispatcher('uang_muka_pengembalian', cash_advance_settlement_service.create_from_payload)
    # Transfer Antar Rekening dispatcher
    from app.modules.finance.transaction.inter_account_transfer import service as inter_account_transfer_service
    register_dispatcher('transfer_antar_rekening', inter_account_transfer_service.create_from_payload)
    # Piutang dispatcher
    from app.modules.finance.transaction.receivable import service as receivable_service
    register_dispatcher('piutang', receivable_service.create_from_payload)
    # Transaksi Umum (GT) dispatcher
    from app.modules.finance.transaction.general import service as general_service
    register_dispatcher('transaksi_umum', general_service.create_from_payload)
    # Penerimaan Amil (CI) dispatcher
    from app.modules.finance.transaction.amil_income import service as amil_income_service
    register_dispatcher('amil_income', amil_income_service.create_from_payload)
    # Pengeluaran Amil (CO) dispatcher
    from app.modules.finance.transaction.amil_expense import service as amil_expense_service
    register_dispatcher('amil_expense', amil_expense_service.create_from_payload)
    # Import anggaran dari Excel (TRANS036) — all-or-nothing via budget.import_budgets
    from app.modules.finance.budget import service as budget_service
    register_dispatcher('budget_import', budget_service.import_from_payload)
    # Anggaran tunggal: buat (TRANS038) & edit (TRANS037) — validasi ulang + cabang submission
    register_dispatcher('budget', budget_service.create_from_payload)
    register_dispatcher('budget_update', budget_service.update_from_payload)
    # Hapus anggaran — atomik, cabang submission + cek realisasi di dalam transaksi
    register_dispatcher('budget_delete', budget_service.delete_from_payload)
    # Donatur Individu/Korporat (grup FUND-011): tambah/ubah via save-and-submit, approver SPVPHP.
    # Entity fund baru (marketer, target) mengikuti pola yang sama — lihat README grup 011.
    from app.modules.fundraising.donors import authorization as donor_authorization
    register_dispatcher('donor_individual', donor_authorization.create_individual_from_payload)
    register_dispatcher('donor_corporate', donor_authorization.create_corporate_from_payload)
    # [FUND-ZISAM] ZIS Account Manager Internal/Independen (grup FUND-008): tambah/ubah via save-and-submit.
    from app.modules.fundraising.account_manager import authorization as zisam_authorization
    register_dispatcher('zisam_internal', zisam_authorization.create_internal_from_payload)
    register_dispatcher('zisam_external', zisam_authorization.create_external_from_payload)
    # [FUND-MIGRATION 009] Target Penghimpunan: upsert fund.colltarget, approver SPVADM, tanpa limit.
    from app.modules.fundraising.collection_target import authorization as collection_target_authorization
    register_dispatcher(
        'collection_target', collection_target_authorization.create_collection_target_from_payload,
    )
    # [GA-ASSET] Aset Tetap & Depresiasi (Grup 1): maker GA/ADM, approver SPVGA/SPVADM, tanpa limit.
    from app.modules.generalaffair.assets import authorization as ga_asset_authorization
    register_dispatcher('ga_asset_depreciation', ga_asset_authorization.dispatch_depreciation)
    register_dispatcher('ga_asset_mutation', ga_asset_authorization.dispatch_mutation)
    # [HR-EMPLOYEE] Tambah/ubah karyawan (Grup 5, ADR-0003): approver SPVGA, tanpa limit.
    from app.modules.hr.employees import authorization as hr_employee_authorization
    register_dispatcher('hr_employee', hr_employee_authorization.dispatch_employee)
    # [HR-PAYROLL] Parameter penggajian & slip gaji (Grup 7, ADR-0003): approver SPVGA, tanpa limit, tanpa GL.
    from app.modules.hr.payroll import authorization as hr_payroll_authorization
    register_dispatcher('hr_payroll_param', hr_payroll_authorization.dispatch_param)
    register_dispatcher('hr_salary_slip', hr_payroll_authorization.dispatch_slip)
    # [PERIODE-AKUNTANSI] Buat Tahun & tandai hari libur/kerja (tahap 2): approver SPVACC/ADM, tanpa limit.
    from app.modules.finance.master.accounting_period import authorization as accounting_period_authorization
    register_dispatcher('accounting_year_create', accounting_period_authorization.dispatch_year_create)
    register_dispatcher('accounting_day_update', accounting_period_authorization.dispatch_day_update)
    # [TUTUP-BUKU] Tutup Buku & BackDate: maker SPVACC, approver ADM, tanpa limit (selalu PENDING).
    from app.modules.finance.closing import authorization as closing_authorization
    register_dispatcher('accounting_close_day', closing_authorization.dispatch_close_day)
    register_dispatcher('accounting_backdate', closing_authorization.dispatch_backdate)
    # [COA-KAS] coa: create/edit/delete akun (account + hierarchy + instance), approver finance.monitoring.authorization
    from app.modules.finance.master.coa import authorization as coa_authorization
    register_dispatcher('coa', coa_authorization.create_from_payload)
    # [COA-KAS] cash_branch: Kas Besar/Cabang (cashaccounttype 'R'), petty_cash: Kas Kecil ('P'); approver = finance
    from app.modules.finance.master.cash_branch import service as cash_branch_service
    from app.modules.finance.master.petty_cash import service as petty_cash_service
    register_dispatcher('cash_branch', cash_branch_service.create_from_payload)
    register_dispatcher('petty_cash', petty_cash_service.create_from_payload)
    # [AUTHZ-DISPLAY] display-resolver label (payload._display) untuk modul transaksi P1
    from . import display as authz_display
    authz_display.register_defaults(register_display_resolver)


# Entity yang submit-nya dijaga "hold" (satu perubahan tertunda per objek) + pre-validasi payload.
# Guard = async context manager (payload, branch_code, exclude_submission_id) yang mengunci objek
# target dan menolak (409) bila sudah ada submission lain PENDING/PROCESSING; dipasang di
# SEMUA jalur submit (save-and-submit, submit DRAFT, revisi REJECTED). Dirujuk statis (bukan
# lewat _register_defaults) agar tetap fail-closed walau registry belum terisi.
#
# Entity baru yang butuh hold/pre-validasi: tambah satu baris "entity_type": "modul:fungsi".
# Fungsi di-import malas (hindari import melingkar) dan mengembalikan async context manager.
_HOLD_GUARD_PROVIDERS: dict[str, str] = {
    'budget_update':    'app.modules.finance.budget.service:hold_guard',
    'budget_delete':    'app.modules.finance.budget.service:hold_guard',
    'donor_individual': 'app.modules.fundraising.donors.authorization:individual_submit_guard',
    'donor_corporate':  'app.modules.fundraising.donors.authorization:corporate_submit_guard',
    # [FUND-ZISAM]
    'zisam_internal':   'app.modules.fundraising.account_manager.authorization:internal_submit_guard',
    'zisam_external':   'app.modules.fundraising.account_manager.authorization:external_submit_guard',
    # [FUND-MIGRATION 009]
    'collection_target': 'app.modules.fundraising.collection_target.authorization:collection_target_submit_guard',
    # [GA-ASSET]
    'ga_asset_depreciation': 'app.modules.generalaffair.assets.authorization:depreciation_submit_guard',
    'ga_asset_mutation':     'app.modules.generalaffair.assets.authorization:mutation_submit_guard',
    # [HR-EMPLOYEE]
    'hr_employee':           'app.modules.hr.employees.authorization:employee_submit_guard',
    # [HR-PAYROLL]
    'hr_payroll_param':      'app.modules.hr.payroll.authorization:param_submit_guard',
    'hr_salary_slip':        'app.modules.hr.payroll.authorization:slip_submit_guard',
    # [PERIODE-AKUNTANSI]
    'accounting_year_create': 'app.modules.finance.master.accounting_period.authorization:year_create_submit_guard',
    'accounting_day_update':  'app.modules.finance.master.accounting_period.authorization:day_update_submit_guard',
    # [TUTUP-BUKU] hold bersama (maks satu pengajuan Tutup Buku/BackDate PENDING/PROCESSING)
    'accounting_close_day':   'app.modules.finance.closing.authorization:close_day_submit_guard',
    'accounting_backdate':    'app.modules.finance.closing.authorization:backdate_submit_guard',
    # [COA-KAS] coa
    'coa':                    'app.modules.finance.master.coa.authorization:submit_guard',
    # [COA-KAS] cash_branch / petty_cash: satu pengajuan tertunda per rekening + pra-validasi integritas
    'cash_branch':            'app.modules.finance.master.cash_branch.service:submit_guard',
    'petty_cash':             'app.modules.finance.master.petty_cash.service:submit_guard',
    # [CASH-ADVANCE-LPJ] satu pengajuan LPJ per item uang muka + pra-validasi (cabang, nominal, kas amil)
    'uang_muka_pengembalian': 'app.modules.finance.transaction.cash_advance_settlement.service:hold_guard',
}
HOLD_GUARDED_ENTITIES = frozenset(_HOLD_GUARD_PROVIDERS)


def _submit_guard(
    entity_type: str, payload: dict, branch_code: str, exclude_submission_id: int | None = None,
):
    ref = _HOLD_GUARD_PROVIDERS.get(entity_type)
    if ref:
        import importlib
        module_path, _, attr = ref.partition(':')
        guard = getattr(importlib.import_module(module_path), attr)
        return guard(payload, branch_code, exclude_submission_id)
    return contextlib.nullcontext()


async def save_draft(
    entity_type: str, module: str, payload: dict,
    user_id: str, branch_code: str,
) -> dict:
    config = await repo.get_entity_config(entity_type)
    if not config:
        raise HTTPException(400, f"entity_type '{entity_type}' tidak dikenal")
    _require_dispatcher(entity_type)
    payload = await _attach_display(entity_type, payload, branch_code)
    submission_id = await repo.create_submission(
        entity_type, module, branch_code, payload, user_id,
    )
    return {'id': submission_id, 'status': 'DRAFT'}


async def submit_for_auth(submission_id: int, user_id: str) -> dict:
    sub = await repo.get_submission(submission_id)
    if not sub:
        raise HTTPException(404, 'Submission tidak ditemukan')
    if sub['submitted_by'] != user_id:
        raise HTTPException(403, 'Bukan submission Anda')
    if sub['status'] not in ('DRAFT', 'REJECTED'):
        raise HTTPException(400, f"Status '{sub['status']}' tidak bisa disubmit")
    _require_dispatcher(sub['entity_type'])
    original_payload = copy.deepcopy(sub.get('payload') or {})
    payload = copy.deepcopy(original_payload)
    await _attach_display(sub['entity_type'], payload, sub['branch_code'])
    async with _submit_guard(
        sub['entity_type'], payload, sub['branch_code'], submission_id,
    ):
        submit_kwargs = {'payload': payload} if payload != original_payload else {}
        if not await repo.submit_submission(submission_id, **submit_kwargs):
            raise HTTPException(409, 'Status submission sudah berubah')
    return {'id': submission_id, 'status': 'PENDING'}


def _norm_user(u: str | None) -> str:
    return (u or '').strip().upper()


def _assert_may_decide(
    sub: dict, deny_entity_types: list[str] | None, allow_entity_types: list[str] | None = None,
) -> None:
    """Gate approver per-entity. BFF mengirim salah satu/kedua:
    - `deny_entity_types`: entity yang TIDAK boleh diputuskan pemanggil (approver finance
      tanpa hak atas entity fund);
    - `allow_entity_types`: allow-list ketat untuk pemanggil yang BUKAN approver finance
      (mis. SPVPHP: hanya entity fund miliknya). Entity di luar daftar — termasuk entity
      tak dikenal — ditolak (fail-closed).
    Dicek di dalam transaksi yang mengunci baris submission → tanpa celah check-then-act.
    Keduanya kosong/None = perilaku lama (entity finance tidak terdampak)."""
    et = sub.get('entity_type')
    if deny_entity_types and et in set(deny_entity_types):
        raise HTTPException(403, 'Anda tidak berwenang mengotorisasi jenis submission ini')
    if allow_entity_types is not None and et not in set(allow_entity_types):
        raise HTTPException(403, 'Anda tidak berwenang mengotorisasi jenis submission ini')


async def start_approve(
    submission_id: int,
    authorizer_id: str,
    branch_access: str = 'single',
    notes: str | None = None,
    deny_entity_types: list[str] | None = None,
    allow_entity_types: list[str] | None = None,
) -> dict:
    """Validate, log approval, set PROCESSING jika dispatcher ada. Returns dict dengan 'needs_dispatch' flag.
    Tidak memanggil dispatcher — caller (router) yang menjadwalkan BackgroundTask.

    Seluruh keputusan dijalankan dalam SATU transaksi dengan SELECT ... FOR UPDATE,
    dan transisi status memakai UPDATE bersyarat (WHERE status='PENDING'), sehingga
    approve ganda/bersamaan hanya meloloskan satu request (yang lain → 409).
    """
    async with repo.transaction() as conn:
        sub = await repo.lock_submission(conn, submission_id)
        if not sub:
            raise HTTPException(404, 'Submission tidak ditemukan')
        _assert_may_decide(sub, deny_entity_types, allow_entity_types)
        if sub['status'] != 'PENDING':
            raise HTTPException(409, f"Submission sudah diproses (status '{sub['status']}')")
        if _norm_user(sub.get('submitted_by')) == _norm_user(authorizer_id):
            raise HTTPException(403, 'Pembuat submission tidak boleh mengotorisasi submission sendiri')
        if sub.get('dispatched_at') is not None:
            raise HTTPException(409, 'Submission sudah pernah didispatch')
        level = int(sub.get('level_current') or 1)
        # S3: satu orang hanya boleh menyetujui satu level per putaran submit. Approval di
        # level yang sama (approve ulang setelah dispatcher gagal) tidak dihitung.
        if await repo.has_approved_in_current_round_tx(
            conn, submission_id, authorizer_id, before_level=level,
        ):
            raise HTTPException(
                403, 'Anda sudah menyetujui level sebelumnya pada submission ini',
            )
        # Tanpa dispatcher, approve tidak punya efek → tolak (submission tetap PENDING, bisa ditolak).
        _require_dispatcher(sub['entity_type'])

        level_required = int(sub.get('level_required') or 1)

        await repo.insert_approval_log_tx(conn, submission_id, level, authorizer_id, 'APPROVED', notes)

        if level >= level_required:
            dispatcher = _DISPATCHERS.get(sub['entity_type'])
            if dispatcher:
                if not await repo.transition_status(
                    conn, submission_id, 'PENDING', 'PROCESSING', clear_dispatch_error=True,
                ):
                    raise HTTPException(409, 'Submission sudah diproses')
                return {
                    'id': submission_id,
                    'status': 'PROCESSING',
                    'needs_dispatch': True,
                    'entity_type': sub['entity_type'],
                    'payload': dict(sub['payload']),
                    'submitted_by': sub['submitted_by'],
                    'branch_code': sub['branch_code'],
                }
            if not await repo.authorize_tx(conn, submission_id, 'PENDING'):
                raise HTTPException(409, 'Submission sudah diproses')
            return {'id': submission_id, 'status': 'AUTHORIZED', 'needs_dispatch': False}

        if not await repo.advance_level_tx(conn, submission_id, level):
            raise HTTPException(409, 'Submission sudah diproses')
        return {'id': submission_id, 'status': 'PENDING', 'needs_dispatch': False, 'level_current': level + 1}


# Penanda di dispatch_error: dispatcher SUDAH sukses (transaksi tercatat) tetapi
# finalisasi AUTHORIZED gagal. Sweeper menyelesaikannya → AUTHORIZED, bukan PENDING.
DISPATCHED_MARKER = 'DISPATCHED_OK'
_FINALIZE_ATTEMPTS = 3
_FINALIZE_RETRY_DELAY_S = 0.5


async def _finalize_after_dispatch(submission_id: int, result_entity_id: int | None) -> None:
    """Dispatcher sudah sukses → WAJIB berakhir AUTHORIZED, jangan pernah kembali ke
    PENDING (itu membuka approve ulang → posting ganda). Coba ulang beberapa kali;
    jika tetap gagal, tandai agar sweeper yang menyelesaikan."""
    last_exc: Exception | None = None
    for attempt in range(_FINALIZE_ATTEMPTS):
        try:
            if await repo.finalize_authorized(submission_id, result_entity_id):
                return
            # 0 row: status bukan PROCESSING/PENDING (mis. sudah AUTHORIZED) — selesai.
            logger.warning('finalize submission %s: tidak ada baris PROCESSING/PENDING', submission_id)
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt + 1 < _FINALIZE_ATTEMPTS:
                await asyncio.sleep(_FINALIZE_RETRY_DELAY_S)
    # M7: jangan bocorkan pesan exception mentah ke dispatch_error (terlihat di UI);
    # detail lengkap sudah di-log lewat logger.exception di atas.
    exc_name = type(last_exc).__name__ if last_exc is not None else 'Error'
    logger.error('submission %s: finalisasi gagal setelah dispatch sukses: %r', submission_id, last_exc)
    msg = f'{DISPATCHED_MARKER}: transaksi tercatat (id={result_entity_id}), finalisasi gagal: {exc_name}'
    try:
        await repo.mark_dispatched_unfinalized(submission_id, result_entity_id, msg)
    except Exception:  # noqa: BLE001
        logger.exception('submission %s: dispatch sukses tapi status tidak bisa dicatat', submission_id)


_DISPATCH_ERROR_MAX = 500


def _ident(*parts: str | None) -> str:
    """Nama objek DB (schema.tabel.kolom / constraint) — identifier, bukan nilai data."""
    return '.'.join(p for p in parts if p)


def dispatch_failure_message(exc: BaseException, submission_id: int) -> str:
    """Alasan kegagalan dispatcher yang informatif untuk `dispatch_error` (tampil di UI).

    S8/M7: TIDAK memakai `str(exc)` / `exc.detail` dari exception non-bisnis (bisa memuat
    nilai data mentah); hanya jenis error + identifier terstruktur (constraint/kolom/field).
    Error bisnis (ValueError dsb. dari kode kita) diteruskan apa adanya. Detail lengkap
    selalu di-log server.
    """
    if is_user_facing(exc):
        return safe_error(exc)[:_DISPATCH_ERROR_MAX]

    logger.error('dispatch submission %s gagal: %s', submission_id, type(exc).__name__,
                 exc_info=(type(exc), exc, exc.__traceback__))
    retry = 'Submission dikembalikan ke PENDING; perbaiki data lalu otorisasi ulang, atau tolak.'
    if isinstance(exc, asyncpg.UniqueViolationError):
        msg = (f'Data sudah tercatat (duplikat pada {_ident(exc.constraint_name) or "unique constraint"}). '
               'Periksa apakah transaksi untuk submission ini sudah ada sebelum otorisasi ulang.')
    elif isinstance(exc, asyncpg.ForeignKeyViolationError):
        msg = (f'Data referensi tidak ditemukan ({_ident(exc.constraint_name) or "foreign key"}) — '
               f'mis. rekening/akun/cabang di submission sudah tidak ada. {retry}')
    elif isinstance(exc, asyncpg.NotNullViolationError):
        col = _ident(exc.table_name, exc.column_name) or 'kolom wajib'
        msg = f'Data submission tidak lengkap: {col} kosong. {retry}'
    elif isinstance(exc, asyncpg.CheckViolationError):
        msg = f'Data melanggar aturan validasi database ({_ident(exc.constraint_name) or "check constraint"}). {retry}'
    elif isinstance(exc, asyncpg.DataError):
        msg = f'Format/nilai data tidak valid untuk database ({type(exc).__name__}). {retry}'
    elif isinstance(exc, KeyError):
        field = exc.args[0] if exc.args and isinstance(exc.args[0], str) else '?'
        msg = f"Data submission tidak lengkap: field '{field[:60]}' tidak ada. {retry}"
    elif isinstance(exc, (asyncpg.PostgresConnectionError, asyncpg.InterfaceError,
                          ConnectionError, TimeoutError, asyncio.TimeoutError,
                          asyncpg.QueryCanceledError)):
        msg = ('Koneksi/waktu database habis saat memproses; transaksi dibatalkan. '
               'Submission dikembalikan ke PENDING dan aman diotorisasi ulang.')
    else:
        msg = (f'Kesalahan sistem saat memproses ({type(exc).__name__}). '
               f'Hubungi administrator dengan menyebut submission #{submission_id} (detail di log server).')
    return msg[:_DISPATCH_ERROR_MAX]


async def execute_dispatch(
    submission_id: int,
    entity_type: str,
    payload: dict,
    submitted_by: str,
    branch_code: str,
) -> None:
    """Background task: panggil dispatcher → AUTHORIZED. Jika dispatcher gagal → PENDING + catat error.

    Idempoten (S14):
    - dilewati jika submission tidak lagi PROCESSING;
    - sudah terbukti didispatch (dispatched_at / result_entity_id / penanda) → hanya difinalisasi;
    - dispatch_started_at sudah terisi (run lain sedang/pernah berjalan, hasil tak diketahui)
      → TIDAK dijalankan ulang;
    - dispatcher hanya dipanggil setelah klaim atomik `claim_dispatch` berhasil.
    """
    sub = await repo.get_submission(submission_id)
    if not sub or sub.get('status') != 'PROCESSING':
        logger.warning('execute_dispatch: submission %s bukan PROCESSING — dilewati', submission_id)
        return
    if (
        sub.get('dispatched_at') is not None
        or sub.get('result_entity_id') is not None
        or (sub.get('dispatch_error') or '').startswith(DISPATCHED_MARKER)
    ):
        await _finalize_after_dispatch(submission_id, sub.get('result_entity_id'))
        return
    if sub.get('dispatch_started_at') is not None:
        logger.warning('execute_dispatch: submission %s sudah pernah dimulai — tidak diulang', submission_id)
        return
    if not await repo.claim_dispatch(submission_id):
        logger.warning('execute_dispatch: klaim dispatch submission %s gagal — dilewati', submission_id)
        return

    try:
        dispatcher = _DISPATCHERS[entity_type]
        extra = {}
        if entity_type in _AUTHORIZER_AWARE:
            extra['authorized_by'] = await _last_approver(submission_id)
        result_entity_id = await dispatcher(
            payload=payload,
            user_id=submitted_by,
            branch_code=branch_code,
            **extra,
        )
    except Exception as exc:  # noqa: BLE001
        await repo.revert_processing(submission_id, 'PENDING', dispatch_failure_message(exc, submission_id))
        return
    await _finalize_after_dispatch(submission_id, result_entity_id)


async def reject(
    submission_id: int, authorizer_id: str, notes: str,
    deny_entity_types: list[str] | None = None,
    allow_entity_types: list[str] | None = None,
) -> dict:
    async with repo.transaction() as conn:
        sub = await repo.lock_submission(conn, submission_id)
        if not sub:
            raise HTTPException(404, 'Submission tidak ditemukan')
        _assert_may_decide(sub, deny_entity_types, allow_entity_types)
        if sub['status'] != 'PENDING':
            raise HTTPException(409, f"Submission sudah diproses (status '{sub['status']}')")
        await repo.insert_approval_log_tx(
            conn, submission_id, sub['level_current'], authorizer_id, 'REJECTED', notes,
        )
        if not await repo.transition_status(conn, submission_id, 'PENDING', 'REJECTED'):
            raise HTTPException(409, 'Submission sudah diproses')
    return {'id': submission_id, 'status': 'REJECTED'}


def _dedupe(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


async def bulk_approve(
    ids: list[int], authorizer_id: str, branch_access: str,
    deny_entity_types: list[str] | None = None,
    allow_entity_types: list[str] | None = None,
) -> list[dict]:
    """Returns list of start_approve results. Router menjadwalkan BackgroundTask untuk setiap needs_dispatch=True."""
    results = []
    for sid in _dedupe(ids):
        try:
            results.append(await start_approve(
                sid, authorizer_id, branch_access,
                deny_entity_types=deny_entity_types, allow_entity_types=allow_entity_types,
            ))
        except HTTPException as e:
            results.append({'id': sid, 'error': e.detail, 'needs_dispatch': False})
    return results


async def bulk_reject(
    ids: list[int], authorizer_id: str, notes: str,
    deny_entity_types: list[str] | None = None,
    allow_entity_types: list[str] | None = None,
) -> list[dict]:
    results = []
    for sid in _dedupe(ids):
        try:
            results.append(await reject(
                sid, authorizer_id, notes,
                deny_entity_types=deny_entity_types, allow_entity_types=allow_entity_types,
            ))
        except HTTPException as e:
            results.append({'id': sid, 'error': e.detail})
    return results


# ── Sweeper: PROCESSING macet ────────────────────────────────────────────────
STALE_PROCESSING_MINUTES = 15
SWEEP_INTERVAL_SECONDS = 300


MANUAL_CHECK_MARKER = 'PERLU_CEK_MANUAL'


async def sweep_stale_processing(older_than_minutes: int = STALE_PROCESSING_MINUTES) -> dict:
    """PROCESSING yang macet (> N menit): sudah didispatch → AUTHORIZED; dispatcher belum
    pernah dimulai → PENDING + dispatch_error; dispatcher dimulai tanpa bukti selesai →
    tetap PROCESSING + penanda cek manual (tidak pernah di-reset, S14)."""
    result = await repo.sweep_stale_processing(
        older_than_minutes,
        DISPATCHED_MARKER,
        f'Reset otomatis: PROCESSING > {older_than_minutes} menit (dispatcher tidak selesai)',
        f'{MANUAL_CHECK_MARKER}: dispatcher dimulai tetapi tidak tercatat selesai '
        f'(> {older_than_minutes} menit). Periksa apakah transaksi sudah terposting.',
    )
    if result['finalized'] or result['reset'] or result.get('manual'):
        logger.warning(
            'otorisasi sweeper: finalized=%s reset=%s manual=%s',
            result['finalized'], result['reset'], result.get('manual'),
        )
    return result


async def run_sweeper_forever(interval_seconds: int = SWEEP_INTERVAL_SECONDS) -> None:
    """Loop periodik ringan (dijalankan sebagai asyncio task di lifespan)."""
    while True:
        try:
            await sweep_stale_processing()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception('otorisasi sweeper gagal')
        await asyncio.sleep(interval_seconds)


ENTITY_TRANSACTION_CODE: dict[str, str] = {
    'penghimpunan':          'SD001',
    'penyaluran':            'DD001',
    'upload_penghimpunan':   'SDULBA',
    'zis_multi_bank_upload': 'SDMULTI',
    # Upload ZIS Non Rutin (K4). 'zis_non_routine_delete' sengaja TIDAK didaftarkan → selalu PENDING.
    'zis_non_routine_upload': 'SDULBA',
    'uang_muka':             'KK',
    'piutang':               'EAR',
    'amil_income':           'CI',
}


def _sum_items_amount(payload: dict) -> float | None:
    """Σ items[*].amount. None jika tidak ada items / ada amount tak valid atau negatif."""
    items = payload.get('items')
    if not isinstance(items, list) or not items:
        return None
    total = 0.0
    for it in items:
        if not isinstance(it, dict) or it.get('amount') is None:
            return None
        try:
            v = float(it['amount'])
        except (TypeError, ValueError):
            return None
        if v != v or v < 0:  # NaN / negatif
            return None
        total += v
    return total


def _sum_zis_multi_bank_products(payload: dict) -> float | None:
    """Σ semua field produk (PRODUCT_COLUMN_MAP) di rows[*]. Fail-closed (None) bila
    tidak ada baris / ada nilai negatif, NaN, inf, atau non-numerik."""
    from app.modules.finance.upload.zis_multi_bank.schema import row_products_total

    rows = payload.get('rows')
    if not isinstance(rows, list) or not rows:
        return None
    total = 0.0
    for r in rows:
        if not isinstance(r, dict):
            return None
        sub = row_products_total(r)
        if sub is None:
            return None
        total += sub
    return total


def _sum_zis_non_routine_amount(payload: dict) -> float | None:
    """Σ rows[*].amount (nominal yang benar-benar diposting dispatcher, 1 produk/baris).
    Fail-closed (None) bila tidak ada baris / ada amount ≤ 0, NaN, inf, bool, atau non-numerik."""
    import math

    rows = payload.get('rows')
    if not isinstance(rows, list) or not rows:
        return None
    total = 0.0
    for r in rows:
        if not isinstance(r, dict):
            return None
        raw = r.get('amount')
        if raw is None or isinstance(raw, bool):
            return None
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(v) or v <= 0:
            return None
        total += v
    return total


def _top_level_amount(payload: dict) -> float | None:
    """payload['amount'] (uang muka, piutang). None jika tidak ada / tak valid."""
    raw = payload.get('amount')
    if raw is None:
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if v != v or v < 0:
        return None
    return v


# Registry: entity_type → fn(payload) → total nominal (float) atau None jika tak bisa
# dihitung. Entity yang tidak terdaftar memakai _sum_items_amount. None/0 → fail-closed
# (submission tetap PENDING, tidak pernah auto-AUTHORIZED).
ENTITY_AMOUNT_EXTRACTOR: dict[str, Callable[[dict], float | None]] = {
    'penghimpunan': _sum_items_amount,
    'penyaluran':   _sum_items_amount,
    'amil_income':  _sum_items_amount,
    'uang_muka':    _top_level_amount,
    'piutang':      _top_level_amount,
    # Upload ZIS Multi Bank: hitung ulang dari rows[*].amount (jangan percaya total_amount)
    # H2: total = Σ field produk per baris (sama dengan yang diposting dispatcher),
    # BUKAN rows[*].amount dari client.
    'zis_multi_bank_upload': lambda p: _sum_zis_multi_bank_products(p),
    # Upload ZIS Non Rutin: Σ rows[*].amount dihitung ulang (total_amount payload diabaikan)
    'zis_non_routine_upload': _sum_zis_non_routine_amount,
    # Import anggaran: Σ rows[*].amount (jangan percaya total_amount)
    'budget_import': lambda p: _sum_items_amount({'items': p.get('rows')}),
    # Anggaran tunggal (buat / edit): nilai anggaran (baru) di payload['amount']
    'budget':        _top_level_amount,
    'budget_update': _top_level_amount,
    # Hapus anggaran: nilai anggaran yang dihapus (payload['amount'], diisi server dari DB).
    # Tanpa kode limit → selalu PENDING; 0/None → fail-closed.
    'budget_delete': _top_level_amount,
}


def register_amount_extractor(entity_type: str, fn: Callable[[dict], float | None]) -> None:
    ENTITY_AMOUNT_EXTRACTOR[entity_type] = fn


def compute_total_amount(entity_type: str, payload: dict) -> float | None:
    fn = ENTITY_AMOUNT_EXTRACTOR.get(entity_type, _sum_items_amount)
    try:
        return fn(payload if isinstance(payload, dict) else {})
    except Exception:  # noqa: BLE001 — extractor rusak → fail-closed
        return None


async def get_user_limit_for_entity(user_id: str, entity_type: str) -> float:
    """Return nilai_limit user untuk entity_type. 0.0 jika tidak ada mapping atau belum diset."""
    tx_code = ENTITY_TRANSACTION_CODE.get(entity_type)
    if not tx_code:
        return 0.0
    return await repo.get_user_limit(user_id, tx_code)


async def _decide_and_finalize(
    sub_id: int, entity_type: str, payload: dict,
    user_id: str, branch_code: str, nilai_limit: float,
) -> dict:
    """Cek limit, dispatch atau set PENDING. Dipanggil dari save_and_submit dan update_and_submit."""
    total = compute_total_amount(entity_type, payload)
    # Fail-closed: total tak bisa dihitung (None) atau ≤ 0 → tidak boleh bypass.
    # Entity ber-hold tidak pernah bypass: dispatcher-nya mengunci baris yang sedang
    # dikunci guard submit (koneksi lain) → akan saling menunggu.
    bypassed = (
        nilai_limit > 0 and total is not None and 0 < total <= nilai_limit
        and entity_type not in HOLD_GUARDED_ENTITIES
    )

    if bypassed:
        # Klaim DRAFT → PROCESSING (+ dispatch_started_at) secara atomik agar dua submit
        # bersamaan tidak menjalankan dispatcher dua kali (S14).
        if not await repo.claim_for_bypass_dispatch(sub_id, 'DRAFT'):
            raise HTTPException(409, 'Submission sudah diproses')
        dispatcher = _DISPATCHERS.get(entity_type)
        result_entity_id = None
        if not dispatcher:  # pertahanan berlapis; jalur submit sudah _require_dispatcher
            await repo.revert_processing(sub_id, 'DRAFT', None)
            _require_dispatcher(entity_type)
        if dispatcher:
            try:
                extra = {'authorized_by': AUTO_APPROVER} if entity_type in _AUTHORIZER_AWARE else {}
                result_entity_id = await dispatcher(
                    payload=dict(payload), user_id=user_id, branch_code=branch_code, **extra,
                )
            except Exception:
                await repo.revert_processing(sub_id, 'DRAFT', None)
                raise
        await repo.insert_approval_log(sub_id, 0, AUTO_APPROVER, 'APPROVED', 'Dalam limit')
        await _finalize_after_dispatch(sub_id, result_entity_id)
        return {
            'submission_id': sub_id,
            'status': 'AUTHORIZED',
            'transaction_id': result_entity_id,
            'bypassed_auth': True,
        }
    else:
        await repo.submit_submission(sub_id)
        return {
            'submission_id': sub_id,
            'status': 'PENDING',
            'transaction_id': None,
            'bypassed_auth': False,
        }


async def save_and_submit(
    entity_type: str, module: str, payload: dict,
    user_id: str, branch_code: str,
) -> dict:
    """Buat submission baru + cek limit + dispatch atau set PENDING."""
    config = await repo.get_entity_config(entity_type)
    if not config:
        raise HTTPException(400, f"entity_type '{entity_type}' tidak dikenal")
    _require_dispatcher(entity_type)

    nilai_limit = await get_user_limit_for_entity(user_id, entity_type)
    await _attach_display(entity_type, payload, branch_code)
    async with _submit_guard(entity_type, payload, branch_code):
        sub_id = await repo.create_submission(entity_type, module, branch_code, payload, user_id)
        return await _decide_and_finalize(sub_id, entity_type, payload, user_id, branch_code, nilai_limit)


async def update_and_submit(
    submission_id: int, payload: dict, user_id: str,
) -> dict:
    """Update payload submission REJECTED + cek limit + dispatch atau set PENDING."""
    sub = await repo.get_submission(submission_id)
    if not sub:
        raise HTTPException(404, 'Submission tidak ditemukan')
    if sub['submitted_by'] != user_id:
        raise HTTPException(403, 'Bukan submission Anda')
    if sub['status'] != 'REJECTED':
        raise HTTPException(400, f"Hanya submission REJECTED yang bisa di-update. Status saat ini: '{sub['status']}'")

    entity_type = sub['entity_type']
    branch_code = sub['branch_code']
    _require_dispatcher(entity_type)
    nilai_limit = await get_user_limit_for_entity(user_id, entity_type)
    await _attach_display(entity_type, payload, branch_code)
    async with _submit_guard(entity_type, payload, branch_code, submission_id):
        if not await repo.update_payload_if_status(submission_id, payload, 'REJECTED', sub['submitted_by']):
            raise HTTPException(409, 'Submission sudah diproses')
        return await _decide_and_finalize(
            submission_id, entity_type, payload, user_id, branch_code, nilai_limit,
        )
