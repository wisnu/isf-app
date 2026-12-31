from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.services.server_session import ServerSessionMiddleware, PostgresSessionStore, cleanup_sessions

# ── Core (auth, session) ──────────────────────────────────────────────────────
from app.modules.core.auth import router as auth_router
from app.modules.core.auth_google import router as google_router
from app.modules.core.tenants import router as tenants_router
from app.modules.core.push import router as push_router
from app.modules.core.sessions import router as sessions_router
from app.modules.core.passkey import router as passkey_router
from app.services.push_notifier import run_poller
from app.modules.core.exports import router as exports_router
from app.services import export_jobs

# ── Finance — Master Data ─────────────────────────────────────────────────────
from app.modules.finance.master import (
    coa_router, bank_router, petty_cash_router, cash_branch_router, parameter_router,
)

# ── Finance — Budget ──────────────────────────────────────────────────────────
from app.modules.finance.accounting_period import router as accounting_period_router
from app.modules.finance.closing import router as closing_router
from app.modules.finance.budget import router as budget_router

# ── Finance — Transaction ─────────────────────────────────────────────────────
from app.modules.finance.transaction import (
    fund_collection_router, fund_distribution_router,
    amil_income_router, amil_expense_router,
    cash_advance_router, cash_advance_settlement_router,
    inter_account_transfer_router, general_transaction_router,
    receivable_router,
)

# ── Finance — Upload ──────────────────────────────────────────────────────────
from app.modules.finance.upload import upload_collection_router, hc_zis_router, zis_multi_bank_router
from app.modules.finance.upload_zis_non_routine import zis_non_routine_router

# ── Finance — Inquiry ─────────────────────────────────────────────────────────
from app.modules.finance.inquiry import router as transaction_history_router, ca_router as ca_inquiry_router, cam_router as cam_inquiry_router, ar_router as ar_inquiry_router

# ── Finance — Monitoring ──────────────────────────────────────────────────────
from app.modules.finance.monitoring import router as authorization_router

# ── Finance — Reports + Dashboard ────────────────────────────────────────────
from app.modules.finance.reports import router as report_router
from app.modules.finance.dashboard import router as dashboard_router

# ── Distribution ─────────────────────────────────────────────────────────────
from app.modules.distribution.mustahiq import (
    corporate_router as mustahiq_corporate_router,
    personal_router as mustahiq_personal_router,
    mustahiq_lookup_router,
)
from app.modules.distribution.proposal import router as proposal_router
from app.modules.distribution.partner import router as partner_router
from app.modules.distribution.regular_program import router as regular_program_router
from app.modules.distribution.non_regular_program import router as non_regular_program_router
from app.modules.distribution.realization_memo import (
    regular_router as realization_memo_regular_router,
    non_regular_router as realization_memo_non_regular_router,
)
from app.modules.distribution.realization import (
    regular_router as realization_regular_router,
    non_regular_router as realization_non_regular_router,
)
from app.modules.distribution.monitoring import router as monitoring_visits_router
from app.modules.distribution.realization_return import router as realization_return_router
from app.modules.distribution.reports import router as distribution_report_router
from app.modules.distribution.dashboard import router as distribution_dashboard_router
from app.modules.distribution.parameter import (
    router_program_type as dist_param_program_type_router,
    router_program as dist_param_program_router,
    router_work_sector as dist_param_work_sector_router,
    router_cost_item as dist_param_cost_item_router,
)

# ── Fundraising ──────────────────────────────────────────────────────────────
from app.modules.fundraising.donors import (
    corporate_router as fundraising_corp_router,
    individual_router as fundraising_ind_router,
    lookup_router as fundraising_lookup_router,
)
from app.modules.fundraising.donation_confirm import router as fundraising_donation_confirm_router
from app.modules.fundraising.donor_extras import router as fundraising_donor_extras_router  # FUND-MIGRATION 010
from app.modules.fundraising.bsz import router as fundraising_bsz_router
from app.modules.fundraising.account_manager import router as fundraising_account_manager_router  # FUND-ZISAM
from app.modules.fundraising.export import router as fundraising_export_router
from app.modules.fundraising.notification import router as fundraising_notification_router  # FUND-GATEWAY
from app.modules.fundraising.reports import router as fundraising_reports_router  # FUND-009 laporan
from app.modules.fundraising.dashboard import router as fundraising_dashboard_router  # DASHBOARD-PENGHIMPUNAN
# [FUND-MIGRATION 009] Target Penghimpunan (baca + submit otorisasi)
from app.modules.fundraising.collection_target import router as fundraising_collection_target_router
# [FUND-MIGRATION 007] parameter master: Kantor Wilayah & Bidang Pekerjaan
from app.modules.fundraising.parameter import (
    work_area_router as fundraising_param_work_area_router,
    field_of_work_router as fundraising_param_field_of_work_router,
)

# ── Administration ────────────────────────────────────────────────────────────
from app.modules.appadmin.admin import router as admin_router
from app.modules.appadmin.announcement import router as announcement_admin_router
from app.modules.announcement.router import router as announcement_user_router

# ── General Affair ─────────────────────────────────────────────────────────────
from app.modules.generalaffair.document import router as ga_document_router
from app.modules.generalaffair.external_relations import router as ga_external_relations_router
from app.modules.generalaffair.assets import router as ga_assets_router
from app.modules.generalaffair.stationery import router as ga_stationery_router

# ── HR & Kepegawaian (Grup 4) ──────────────────────────────────────────────────
from app.modules.hr.achievement import router as hr_achievement_router
from app.modules.hr.career import router as hr_career_router
from app.modules.hr.development import router as hr_development_router
from app.modules.hr.employees import router as hr_employees_router
from app.modules.hr.lookups import router as hr_lookups_router
from app.modules.hr.master import router as hr_master_router
from app.modules.hr.parameter import router as hr_parameter_router
from app.modules.hr.payroll import router as hr_payroll_router
from app.modules.hr.performance import router as hr_performance_router
from app.modules.hr.reports import router as hr_reports_router
from app.modules.hr.training import router as hr_training_router
from app.modules.hr.attendance import router as hr_attendance_router
from app.modules.hr.attendance_report import router as hr_attendance_report_router
from app.modules.hr.leave import router as hr_leave_router

from app.services.audit import AuditWriter
from app.services.auth import register_exception_handlers
from app.services.auth_db import AuthDB
from app.services.auth_providers.google import GoogleOAuthProvider
from app.services.auth_providers.password import PasswordProvider
from app.services.auth_seed import seed_defaults
from app.shared import db as auth_pool
from app.services.proxy import validate_internal_token
from app.shared.config import Settings, settings as default_settings
from app.shared.csrf import CSRF_HEADER, CSRFMiddleware
from app.shared.errors import install_error_handling
from app.shared.request_id import RequestIDMiddleware
from app.shared.request_log import install_request_log
from app.shared.response import REQUEST_ID_HEADER, ok

logger = logging.getLogger(__name__)


def docs_kwargs(app_env: str) -> dict:
    """S11: matikan /docs, /redoc, /openapi.json di production."""
    if app_env == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or default_settings
    is_prod = getattr(cfg, "app_env", "development") == "production"
    weak_secrets = {
        "",
        "dev-secret-change-me",
        "dev-secret-zakat-change-me",
        "dev-secret-wakaf-change-me",
        "CHANGE_ME",
    }
    if is_prod and (cfg.session_secret in weak_secrets or len(cfg.session_secret) < 16):
        raise RuntimeError(
            "SESSION_SECRET tidak aman untuk production — set secret acak minimal 16 karakter"
        )
    validate_internal_token(getattr(cfg, "app_env", "development"), getattr(cfg, "internal_api_token", ""))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = await auth_pool.init_pool(cfg.isf_auth_database_url or None)
        if pool is None:
            raise RuntimeError(
                "ISF_AUTH_DATABASE_URL belum di-set — BFF butuh koneksi ke isf_auth_<portal> DB"
            )
        db = AuthDB()
        await db.migrate_usernames_to_uppercase()
        if not is_prod and cfg.seed_dev_users and not await db.has_users():
            await seed_defaults(db)
        app.state.auth_db = db
        app.state.audit = AuditWriter()
        app.state.settings = cfg
        app.state.password_provider = PasswordProvider(db)
        app.state.google_provider = GoogleOAuthProvider(db, cfg)
        from app.services.identity_client import IdentityClient
        app.state.identity_client = IdentityClient(
            cfg.api_python_base_url,
            timeout=cfg.identity_timeout,
            internal_token=cfg.internal_api_token,
        )
        app.state.session_store = PostgresSessionStore(pool)
        cleanup = asyncio.create_task(cleanup_sessions(app.state.session_store, cfg.session_idle_timeout_seconds))
        # #52 Fase 2: export di belakang layar — pastikan EXPORT_DIR ada + sweeper (advisory lock).
        export_store = export_jobs.get_store(app)
        try:
            export_jobs.export_dir(cfg)
        except OSError as exc:
            logger.warning("EXPORT_DIR tidak bisa dibuat type=%s", type(exc).__name__)
        export_sweeper = asyncio.create_task(export_jobs.run_sweeper(export_store, cfg))
        poller = None
        if cfg.push_enabled:
            poller = asyncio.create_task(run_poller(app.state.identity_client, db, cfg))
        try:
            yield
        finally:
            export_sweeper.cancel()
            with suppress(asyncio.CancelledError):
                await export_sweeper
            await export_jobs.shutdown_jobs()
            if poller is not None:
                poller.cancel()
                with suppress(asyncio.CancelledError):
                    await poller
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            await auth_pool.close_pool()

    app = FastAPI(title="isf-app bff-api", version="0.2.0", lifespan=lifespan, **docs_kwargs(getattr(cfg, "app_env", "development")))

    app.state.settings = cfg
    register_exception_handlers(app)
    # S8: 422 VALIDATION_ERROR + 500 generik (middleware request_id dipasang di bawah).
    install_error_handling(app, request_id_middleware=False)

    # S10: paling dalam → 403 CSRF_REJECTED tetap membawa request_id + header CORS.
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        ServerSessionMiddleware,
        secure=is_prod,
        require_store=is_prod,
        idle=cfg.session_idle_timeout_seconds,
        max_age=cfg.session_max_age_seconds,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        # S10: hanya method & header yang benar-benar dipakai web-vue.
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", CSRF_HEADER, REQUEST_ID_HEADER],
        expose_headers=["Content-Disposition"],
    )
    install_request_log(app, "bff-api")  # lapisan terluar

    @app.get("/health")
    def health() -> dict:
        return ok({"status": "ok"})

    # Core — needs /api prefix (router prefix is /auth, /tenants)
    app.include_router(auth_router,    prefix="/api")
    app.include_router(google_router,  prefix="/api")
    app.include_router(tenants_router, prefix="/api")
    app.include_router(push_router)
    app.include_router(sessions_router)
    app.include_router(passkey_router)
    app.include_router(exports_router)  # #52 Fase 2 — /api/exports

    # Finance — routers already carry full /api/finance/... prefix
    app.include_router(coa_router)
    app.include_router(bank_router)
    app.include_router(petty_cash_router)
    app.include_router(cash_branch_router)  # [COA-KAS]
    app.include_router(parameter_router)
    app.include_router(accounting_period_router)
    app.include_router(closing_router)
    app.include_router(budget_router)
    app.include_router(fund_collection_router)
    app.include_router(fund_distribution_router)
    app.include_router(amil_income_router)
    app.include_router(amil_expense_router)
    app.include_router(cash_advance_router)
    app.include_router(cash_advance_settlement_router)
    app.include_router(inter_account_transfer_router)
    app.include_router(general_transaction_router)
    app.include_router(receivable_router)
    app.include_router(upload_collection_router)
    app.include_router(hc_zis_router)
    app.include_router(zis_multi_bank_router)
    app.include_router(zis_non_routine_router)
    app.include_router(transaction_history_router)
    app.include_router(ca_inquiry_router)
    app.include_router(cam_inquiry_router)
    app.include_router(ar_inquiry_router)
    app.include_router(authorization_router)
    app.include_router(report_router)
    app.include_router(dashboard_router)

    # Distribution — routers carry full /api/distribution/... prefix
    app.include_router(mustahiq_corporate_router)
    app.include_router(mustahiq_personal_router)
    app.include_router(mustahiq_lookup_router)
    app.include_router(proposal_router)
    app.include_router(partner_router)
    app.include_router(regular_program_router)
    app.include_router(non_regular_program_router)
    app.include_router(realization_memo_regular_router)
    app.include_router(realization_memo_non_regular_router)
    app.include_router(realization_regular_router)
    app.include_router(realization_non_regular_router)
    app.include_router(monitoring_visits_router)
    app.include_router(realization_return_router)
    app.include_router(distribution_report_router)
    app.include_router(distribution_dashboard_router)
    app.include_router(dist_param_program_type_router)
    app.include_router(dist_param_program_router)
    app.include_router(dist_param_work_sector_router)
    app.include_router(dist_param_cost_item_router)

    # Fundraising — routers carry full /api/fundraising/... prefix
    app.include_router(fundraising_corp_router)
    app.include_router(fundraising_ind_router)
    app.include_router(fundraising_lookup_router)
    app.include_router(fundraising_donor_extras_router)  # FUND-MIGRATION 010
    app.include_router(fundraising_account_manager_router)  # FUND-ZISAM
    app.include_router(fundraising_donation_confirm_router)
    app.include_router(fundraising_bsz_router)
    app.include_router(fundraising_export_router)
    app.include_router(fundraising_notification_router)  # FUND-GATEWAY
    app.include_router(fundraising_reports_router)  # FUND-009 laporan
    app.include_router(fundraising_dashboard_router)  # DASHBOARD-PENGHIMPUNAN
    # [FUND-MIGRATION 009] Target Penghimpunan
    app.include_router(fundraising_collection_target_router)
    # [FUND-MIGRATION 007] parameter master
    app.include_router(fundraising_param_work_area_router)
    app.include_router(fundraising_param_field_of_work_router)

    # Appadmin — router carries full /api/appadmin/... prefix
    app.include_router(admin_router)
    app.include_router(announcement_admin_router)
    app.include_router(announcement_user_router)

    # General Affair — router carries full /api/generalaffair/... prefix
    app.include_router(ga_document_router)
    app.include_router(ga_external_relations_router)
    app.include_router(ga_assets_router)
    app.include_router(ga_stationery_router)

    # HR & Kepegawaian — router carries full /api/hr/... prefix
    app.include_router(hr_master_router)
    app.include_router(hr_parameter_router)
    app.include_router(hr_employees_router)
    app.include_router(hr_career_router)
    app.include_router(hr_training_router)
    app.include_router(hr_achievement_router)
    app.include_router(hr_lookups_router)
    app.include_router(hr_reports_router)
    app.include_router(hr_attendance_router)
    app.include_router(hr_attendance_report_router)
    app.include_router(hr_leave_router)
    app.include_router(hr_payroll_router)
    app.include_router(hr_performance_router)
    app.include_router(hr_development_router)

    return app


app = create_app()
