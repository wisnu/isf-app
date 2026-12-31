from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.modules.finance.dashboard.router import router as dashboard_router
from app.modules.finance.reports.router import router as report_router
from app.modules.distribution.router import router as distribution_router
from app.modules.fundraising.router import router as fundraising_router
from app.modules.fundraising.dashboard.router import router as fundraising_dashboard_router
from app.modules.generalaffair.document.router import router as ga_document_router
from app.modules.generalaffair.assets.router import router as ga_assets_report_router
from app.modules.generalaffair.stationery.router import router as ga_stationery_report_router
from app.modules.hr.report.router import router as hr_report_router
from app.modules.hr.attendance_recap.router import router as hr_attendance_recap_router
from app.modules.hr.payroll_recap.router import router as hr_payroll_recap_router
from app.modules.hr.payroll_slip.router import router as hr_payroll_slip_router
from app.shared.db import (
    close_dwh_pool,
    close_pool,
    init_dwh_pool,
    init_pool,
    ping,
    ping_dwh,
)
from app.shared.errors import install_error_handling
from app.shared.config import settings
from app.shared.internal_auth import install_internal_auth
from app.shared.request_log import install_request_log
from app.shared.response import ok


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_pool = await init_pool()
    app.state.dwh_pool = await init_dwh_pool()
    yield
    await close_pool()
    await close_dwh_pool()


def docs_kwargs(app_env: str) -> dict:
    """S11: matikan /docs, /redoc, /openapi.json di production."""
    if app_env == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


app = FastAPI(title="isf-app report-api", version="0.2.0", lifespan=lifespan, **docs_kwargs(settings.app_env))
install_internal_auth(app, settings.app_env, settings.internal_api_token)
install_error_handling(app)  # S8: request_id + 422 VALIDATION_ERROR + 500 generik
install_request_log(app, "report-api")  # lapisan terluar


@app.get("/health")
def health() -> dict:
    return ok({"status": "ok"})


@app.get("/ready")
async def ready() -> dict:
    db_ok = await ping() if app.state.db_pool else False
    dwh_ok = await ping_dwh() if app.state.dwh_pool else False
    return ok({"status": "ready", "db": db_ok, "dwh": dwh_ok})


app.include_router(dashboard_router, prefix="/api")
app.include_router(report_router, prefix="/api")
app.include_router(distribution_router, prefix="/api")
app.include_router(fundraising_router, prefix="/api")
app.include_router(fundraising_dashboard_router, prefix="/api")
app.include_router(ga_document_router, prefix="/api")
app.include_router(ga_assets_report_router, prefix="/api")
app.include_router(ga_stationery_report_router, prefix="/api")
app.include_router(hr_report_router, prefix="/api")
app.include_router(hr_attendance_recap_router, prefix="/api")
app.include_router(hr_payroll_recap_router, prefix="/api")
app.include_router(hr_payroll_slip_router, prefix="/api")
