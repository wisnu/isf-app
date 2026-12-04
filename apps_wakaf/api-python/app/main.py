from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.modules.finance.master.coa.router import router as coa_router
from app.modules.finance.master.parameter.router import router as parameter_router
from app.modules.appadmin.router import router as admin_router
from app.modules.appadmin.identity.router import router as identity_router
from app.shared.db import close_pool, init_isf_auth_pool, init_pool, ping
from app.shared.errors import install_error_handling, setup_logging
from app.shared.config import settings
from app.shared.internal_auth import install_internal_auth
from app.shared.actor import MissingIdentityError
from app.shared.response import err, ok

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = await init_pool()
    isf_auth_pool = await init_isf_auth_pool()
    app.state.db_pool = pool
    app.state.isf_auth_pool = isf_auth_pool
    yield
    await close_pool()


def docs_kwargs(app_env: str) -> dict:
    """S11: matikan /docs, /redoc, /openapi.json di production."""
    if app_env == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


app = FastAPI(title="isf-app api-python (wakaf)", version="0.2.0", lifespan=lifespan, **docs_kwargs(settings.app_env))
install_internal_auth(app, settings.app_env, settings.internal_api_token)
install_error_handling(app)  # S8: request_id + 422 VALIDATION_ERROR + 500 generik


@app.exception_handler(MissingIdentityError)
async def missing_identity_handler(request: Request, exc: MissingIdentityError) -> JSONResponse:
    # S7: jalur tulis tanpa identitas user → 400 (sama dengan zakat).
    return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", str(exc)))


@app.get("/health")
def health() -> dict:
    return ok({"status": "ok"})


@app.get("/ready")
async def ready() -> dict:
    db_ok = await ping() if app.state.db_pool else False
    return ok({"status": "ready", "db": db_ok})


# Finance routers carry /finance/master/... prefix; mounted under /api (same as zakat)
app.include_router(coa_router, prefix="/api")
app.include_router(parameter_router, prefix="/api")

# Administration
app.include_router(admin_router, prefix="/api")
app.include_router(identity_router, prefix="/api")
