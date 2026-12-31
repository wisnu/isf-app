import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse

# ── Finance — Master Data ─────────────────────────────────────────────────────
from app.modules.finance.master.coa.router import router as coa_router
from app.modules.finance.master.bank.router import router as bank_router
from app.modules.finance.master.petty_cash.router import router as petty_cash_router
from app.modules.finance.master.cash_branch.router import router as cash_branch_router  # [COA-KAS] cash_branch
from app.modules.finance.master.parameter.router import router as parameter_router
from app.modules.finance.master.accounting_period.router import router as accounting_period_router
from app.modules.finance.closing.router import router as closing_router

# ── Finance — Budget ──────────────────────────────────────────────────────────
from app.modules.finance.budget.router import router as budget_router

# ── Finance — Transaction ─────────────────────────────────────────────────────
from app.modules.finance.transaction.fund_collection.router import router as fund_collection_router
from app.modules.finance.transaction.fund_distribution.router import router as fund_distribution_router
from app.modules.finance.transaction.amil_income.router import router as amil_income_router
from app.modules.finance.transaction.amil_expense.router import router as amil_expense_router
from app.modules.finance.transaction.cash_advance.router import router as cash_advance_router
from app.modules.finance.transaction.cash_advance_settlement.router import router as cash_advance_settlement_router
from app.modules.finance.transaction.inter_account_transfer.router import router as inter_account_transfer_router
from app.modules.finance.transaction.general.router import router as general_transaction_router
from app.modules.finance.transaction.receivable.router import router as receivable_router

# ── Finance — Upload ──────────────────────────────────────────────────────────
from app.modules.finance.upload.collection.router import router as upload_collection_router
from app.modules.finance.upload.hc_zis.router import router as hc_zis_router
from app.modules.finance.upload.zis_multi_bank.router import router as zis_multi_bank_router
from app.modules.finance.upload.zis_non_routine.router import router as zis_non_routine_router

# ── Finance — Inquiry ─────────────────────────────────────────────────────────
from app.modules.finance.inquiry.transaction_history.router import router as transaction_history_router
from app.modules.finance.inquiry.cash_advance.router import router as ca_inquiry_router
from app.modules.finance.inquiry.receivable.router import router as receivable_inquiry_router

# ── Finance — Monitoring ──────────────────────────────────────────────────────
from app.modules.finance.monitoring.authorization.router import router as authorization_router
from app.modules.finance.monitoring.authorization.service import (
    _register_defaults,
    run_sweeper_forever,
    sweep_stale_processing,
)
from app.modules.finance.transaction._shared.commit import (
    run_batch_sweeper_forever,
    sweep_stale_batches,
)

from app.modules.dwh_refresh.service import (
    refresh_interval_seconds,
    run_collection_daily_refresh_forever,
)

# ── Distribution ─────────────────────────────────────────────────────────────
from app.modules.distribution.mustahiq.router import router as mustahiq_router
from app.modules.distribution.partner.router import router as partner_router
from app.modules.distribution.proposal.router import router as proposal_router
from app.modules.distribution.regular_program.router import router as regular_program_router
from app.modules.distribution.non_regular_program.router import router as non_regular_program_router
from app.modules.distribution.realization_memo.router import regular_router as realization_memo_regular_router, non_regular_router as realization_memo_non_regular_router
from app.modules.distribution.realization.router import regular_router as realization_regular_router, non_regular_router as realization_non_regular_router
from app.modules.distribution.monitoring.router import router as monitoring_router
from app.modules.distribution.dashboard.router import router as dist_dashboard_router
from app.modules.distribution.realization_return.router import router as realization_return_router
from app.modules.distribution.parameter.program_type.router import router as dist_param_program_type_router
from app.modules.distribution.parameter.program.router import router as dist_param_program_router
from app.modules.distribution.parameter.work_sector.router import router as dist_param_work_sector_router
from app.modules.distribution.parameter.cost_item.router import router as dist_param_cost_item_router

# ── Fundraising ──────────────────────────────────────────────────────────────
from app.modules.fundraising.donors.router import router as fundraising_donors_router
from app.modules.fundraising.donors.extras_router import router as fundraising_donor_extras_router  # FUND-MIGRATION 010
from app.modules.fundraising.account_manager.router import router as fundraising_account_manager_router  # [FUND-ZISAM]
from app.modules.fundraising.donation_confirm_router import router as donation_confirm_router
from app.modules.fundraising.bsz.router import router as bsz_router
from app.modules.fundraising.export_router import router as fundraising_export_router
from app.modules.fundraising.notification.router import router as fundraising_notification_router  # FUND-GATEWAY
# [FUND-MIGRATION 009] Target Penghimpunan (baca; tulis lewat otorisasi)
from app.modules.fundraising.collection_target.router import router as fundraising_collection_target_router
# [FUND-MIGRATION 007] parameter master: Kantor Wilayah & Bidang Pekerjaan
from app.modules.fundraising.parameter.work_area.router import router as fundraising_param_work_area_router
from app.modules.fundraising.parameter.field_of_work.router import router as fundraising_param_field_of_work_router

# ── Administration ────────────────────────────────────────────────────────────
from app.modules.appadmin.router import router as admin_router
from app.modules.appadmin.identity.router import router as identity_router
from app.modules.appadmin.announcement.router import user_router as announcement_user_router

# ── General Affair ────────────────────────────────────────────────────────────
from app.modules.generalaffair.document.router import router as ga_document_router
from app.modules.generalaffair.external_relations.router import router as ga_external_relations_router
from app.modules.generalaffair.assets.router import router as ga_assets_router
from app.modules.generalaffair.stationery.router import router as ga_stationery_router
from app.modules.hr.errors import HrError, error_response as hr_error_response
from app.core.uploads import UploadError
from app.modules.hr.master.work_units.router import router as hr_work_units_router
from app.modules.hr.master.positions.router import router as hr_positions_router
from app.modules.hr.master.work_unit_positions.router import router as hr_work_unit_positions_router
from app.modules.hr.parameter.work_hours.router import router as hr_work_hours_router
from app.modules.hr.parameter.attendance_codes.router import router as hr_attendance_codes_router
from app.modules.hr.employees.router import router as hr_employees_router
from app.modules.hr.lookups.router import router as hr_lookups_router
from app.modules.hr.career.router import router as hr_career_router
from app.modules.hr.training.router import router as hr_training_router
from app.modules.hr.achievement.router import router as hr_achievement_router
from app.modules.hr.attendance.router import router as hr_attendance_router
from app.modules.hr.leave.router import router as hr_leave_router
from app.modules.hr.payroll.router import router as hr_payroll_router

# ── Shared ────────────────────────────────────────────────────────────────────
from app.shared.db import close_pool, init_isf_auth_pool, init_pool, ping
from app.shared.errors import install_error_handling, safe_error, setup_logging
from app.shared.actor import MissingIdentityError
from app.shared.config import settings
from app.shared.internal_auth import install_internal_auth
from app.shared.request_log import install_request_log
from app.shared.response import err, ok

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = await init_pool()
    isf_auth_pool = await init_isf_auth_pool()
    app.state.db_pool = pool
    app.state.isf_auth_pool = isf_auth_pool
    _register_defaults()
    # Sweeper otorisasi: reset PROCESSING yang macet (mis. server restart saat
    # BackgroundTask berjalan) — sekali saat startup, lalu periodik ringan.
    # Sweeper batch upload (S15): batch 'Q' tanpa kemajuan > N menit → 'F'.
    sweeper_tasks: list[asyncio.Task] = []
    if pool is not None:
        for name, sweep_once, loop_forever in (
            ('otorisasi', sweep_stale_processing, run_sweeper_forever),
            ('batch upload', sweep_stale_batches, run_batch_sweeper_forever),
        ):
            try:
                await sweep_once()
            except Exception:  # noqa: BLE001 — jangan gagalkan startup
                logging.getLogger(__name__).exception('%s sweeper startup gagal', name)
            sweeper_tasks.append(asyncio.create_task(loop_forever()))
        # Ringkasan harian dashboard penghimpunan (Addendum A): putaran pertama langsung di
        # background (tidak memblokir startup), lalu periodik. Env COLLECTION_DAILY_REFRESH_SECONDS
        # (default 600; 0 = nonaktif).
        if refresh_interval_seconds() > 0:
            sweeper_tasks.append(asyncio.create_task(run_collection_daily_refresh_forever()))
    yield
    for task in sweeper_tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await close_pool()


def docs_kwargs(app_env: str) -> dict:
    """S11: matikan /docs, /redoc, /openapi.json di production."""
    if app_env == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


app = FastAPI(title="isf-app api-python", version="0.2.0", lifespan=lifespan, **docs_kwargs(settings.app_env))
install_internal_auth(app, settings.app_env, settings.internal_api_token)
install_error_handling(app)  # S8: request_id + 422 VALIDATION_ERROR + 500 generik
install_request_log(app, "api-python")  # lapisan terluar


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=err('HTTP_ERROR', exc.detail))


@app.exception_handler(MissingIdentityError)
async def missing_identity_handler(request: Request, exc: MissingIdentityError) -> JSONResponse:
    # S7: jalur tulis tanpa identitas user → 400 (dulu fallback 'SYSTEM').
    return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', str(exc)))


@app.exception_handler(HrError)
async def hr_error_handler(request: Request, exc: HrError) -> JSONResponse:
    return hr_error_response(exc)


@app.exception_handler(UploadError)
async def upload_error_handler(request: Request, exc: UploadError) -> JSONResponse:
    return hr_error_response(exc)


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', safe_error(exc)))


@app.get("/health")
def health() -> dict:
    return ok({"status": "ok"})


@app.get("/ready")
async def ready() -> dict:
    db_ok = await ping() if app.state.db_pool else False
    return ok({"status": "ready", "db": db_ok})


# ── Finance — Master Data ─────────────────────────────────────────────────────
app.include_router(coa_router,        prefix="/api")
app.include_router(bank_router,       prefix="/api")
app.include_router(petty_cash_router, prefix="/api")
app.include_router(cash_branch_router, prefix="/api")  # [COA-KAS] cash_branch
app.include_router(parameter_router,  prefix="/api")
app.include_router(accounting_period_router, prefix="/api")
app.include_router(closing_router, prefix="/api")  # [TUTUP-BUKU]

# ── Finance — Budget ──────────────────────────────────────────────────────────
app.include_router(budget_router, prefix="/api")

# ── Finance — Transaction ─────────────────────────────────────────────────────
app.include_router(fund_collection_router,         prefix="/api")
app.include_router(fund_distribution_router,       prefix="/api")
app.include_router(amil_income_router,             prefix="/api")
app.include_router(amil_expense_router,            prefix="/api")
app.include_router(cash_advance_router,            prefix="/api")
app.include_router(cash_advance_settlement_router, prefix="/api")
app.include_router(inter_account_transfer_router,  prefix="/api")
app.include_router(general_transaction_router,     prefix="/api")
app.include_router(receivable_router,              prefix="/api")

# ── Finance — Upload ──────────────────────────────────────────────────────────
app.include_router(upload_collection_router, prefix="/api")
app.include_router(hc_zis_router,            prefix="/api")
app.include_router(zis_multi_bank_router,    prefix="/api")
app.include_router(zis_non_routine_router,   prefix="/api")

# ── Finance — Inquiry ─────────────────────────────────────────────────────────
app.include_router(transaction_history_router, prefix="/api")
app.include_router(ca_inquiry_router,            prefix="/api")
app.include_router(receivable_inquiry_router,    prefix="/api")

# ── Finance — Monitoring ──────────────────────────────────────────────────────
app.include_router(authorization_router, prefix="/api")

# ── Distribution ─────────────────────────────────────────────────────────────
app.include_router(mustahiq_router,        prefix="/api")
app.include_router(partner_router,         prefix="/api")
app.include_router(proposal_router,        prefix="/api")
app.include_router(regular_program_router,     prefix="/api")
app.include_router(non_regular_program_router, prefix="/api")
app.include_router(realization_memo_regular_router,     prefix="/api")
app.include_router(realization_memo_non_regular_router, prefix="/api")
app.include_router(realization_regular_router,     prefix="/api")
app.include_router(realization_non_regular_router, prefix="/api")
app.include_router(monitoring_router,            prefix="/api")
app.include_router(dist_dashboard_router,        prefix="/api")
app.include_router(realization_return_router,    prefix="/api")
app.include_router(dist_param_program_type_router, prefix="/api")
app.include_router(dist_param_program_router,      prefix="/api")
app.include_router(dist_param_work_sector_router,  prefix="/api")
app.include_router(dist_param_cost_item_router,    prefix="/api")

# ── Fundraising ──────────────────────────────────────────────────────────────
app.include_router(fundraising_donors_router, prefix="/api")
app.include_router(fundraising_donor_extras_router, prefix="/api")  # FUND-MIGRATION 010 (NPWZ, histori, non aktivasi)
app.include_router(fundraising_account_manager_router, prefix="/api")  # [FUND-ZISAM]
app.include_router(donation_confirm_router, prefix="/api")
app.include_router(bsz_router,              prefix="/api")
app.include_router(fundraising_export_router, prefix="/api")
app.include_router(fundraising_notification_router, prefix="/api")  # FUND-GATEWAY
# [FUND-MIGRATION 009] Target Penghimpunan
app.include_router(fundraising_collection_target_router, prefix="/api")
# [FUND-MIGRATION 007] parameter master
app.include_router(fundraising_param_work_area_router, prefix="/api")
app.include_router(fundraising_param_field_of_work_router, prefix="/api")

# ── Administration ────────────────────────────────────────────────────────────
app.include_router(admin_router,    prefix="/api")
app.include_router(identity_router, prefix="/api")
app.include_router(announcement_user_router, prefix="/api")

# ── General Affair ────────────────────────────────────────────────────────────
app.include_router(ga_document_router, prefix="/api")
app.include_router(ga_external_relations_router, prefix="/api")
app.include_router(ga_assets_router,   prefix="/api")
app.include_router(ga_stationery_router, prefix="/api")

# ── HR & Kepegawaian (Grup 4: Parameter Organisasi & Master HR) ───────────────
app.include_router(hr_work_units_router,          prefix="/api")
app.include_router(hr_positions_router,           prefix="/api")
app.include_router(hr_work_unit_positions_router, prefix="/api")
app.include_router(hr_work_hours_router,          prefix="/api")
app.include_router(hr_attendance_codes_router,    prefix="/api")
app.include_router(hr_employees_router, prefix="/api")
app.include_router(hr_lookups_router, prefix="/api")
app.include_router(hr_career_router, prefix="/api")
app.include_router(hr_training_router, prefix="/api")
app.include_router(hr_achievement_router, prefix="/api")
app.include_router(hr_attendance_router, prefix="/api")
app.include_router(hr_leave_router, prefix="/api")
app.include_router(hr_payroll_router, prefix="/api")
from app.modules.hr.performance.parameters.router import router as hr_performance_parameters_router
from app.modules.hr.performance.unit_weights.router import router as hr_performance_unit_weights_router
from app.modules.hr.performance.targets.router import router as hr_performance_targets_router
from app.modules.hr.development.plans.router import router as hr_development_plans_router
app.include_router(hr_performance_parameters_router, prefix="/api")
app.include_router(hr_performance_unit_weights_router, prefix="/api")
app.include_router(hr_performance_targets_router, prefix="/api")
app.include_router(hr_development_plans_router, prefix="/api")
from app.modules.hr.performance.appraisals.router import router as hr_performance_appraisals_router
app.include_router(hr_performance_appraisals_router, prefix="/api")
