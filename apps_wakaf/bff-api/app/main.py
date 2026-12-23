from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.services.server_session import ServerSessionMiddleware, PostgresSessionStore, cleanup_sessions
from app.services.push_notifier import run_poller
from app.modules.core.push import router as push_router
from app.modules.core.sessions import router as sessions_router
from app.modules.core.passkey import router as passkey_router

from app.modules.core.auth import router as auth_router
from app.modules.core.auth_google import router as google_router
from app.modules.core.tenants import router as tenants_router
from app.modules.finance.master import coa_router, parameter_router
from app.modules.finance.monitoring import router as monitoring_router
from app.modules.finance.dashboard import router as dashboard_router
from app.modules.finance.reports import router as report_router
from app.modules.appadmin.admin import router as admin_router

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
from app.shared.response import REQUEST_ID_HEADER, ok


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
            raise RuntimeError("ISF_AUTH_DATABASE_URL belum di-set")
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
        poller = None
        if cfg.push_enabled:
            poller = asyncio.create_task(run_poller(app.state.identity_client, db, cfg))
        try:
            yield
        finally:
            if poller is not None:
                poller.cancel()
                with suppress(asyncio.CancelledError):
                    await poller
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            await auth_pool.close_pool()

    app = FastAPI(title="isf-app bff-api (wakaf)", version="0.2.0", lifespan=lifespan, **docs_kwargs(getattr(cfg, "app_env", "development")))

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

    @app.get("/health")
    def health() -> dict:
        return ok({"status": "ok"})

    app.include_router(auth_router,    prefix="/api")
    app.include_router(google_router,  prefix="/api")
    app.include_router(tenants_router, prefix="/api")
    app.include_router(push_router)
    app.include_router(sessions_router)
    app.include_router(passkey_router)
    app.include_router(coa_router)
    app.include_router(parameter_router)
    app.include_router(monitoring_router)
    app.include_router(dashboard_router)
    app.include_router(report_router)
    app.include_router(admin_router)

    return app


app = create_app()
