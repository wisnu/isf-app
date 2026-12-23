"""Export laporan di belakang layar (#52 Fase 2) — `/api/exports`.

Semua route butuh login. Hak akses per laporan = menu laporan di registry
(`export_jobs.REPORTS`), dicek saat membuat job DAN saat mengunduh. Scope cabang via
`_resolve_branch` (sama dengan route laporan); cabang hasil resolve yang disimpan di job.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from app.modules.finance.reports import _resolve_branch
from app.services import export_jobs as jobs
from app.services.auth import current_user_id_or_401, get_menus_for_roles, menus_allow
from app.shared.response import err, ok

router = APIRouter(prefix="/api/exports", tags=["exports"])


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=err(code, message))


def _not_found() -> JSONResponse:
    return _error(404, "NOT_FOUND", "Export tidak ditemukan")


async def _audit(request: Request, event: str, user_id: str, payload: dict) -> None:
    audit = getattr(request.app.state, "audit", None)
    if audit is not None:
        await audit.log(event, user_id=user_id, payload=payload)


async def _menu_denied(request: Request, user_id: str, menu_key: str) -> JSONResponse | None:
    """403 MENU_DENIED bila role session tidak punya 'view' pada menu laporan."""
    menus = await get_menus_for_roles(request.session.get("roles") or [], request.app.state.auth_db)
    if menus_allow(menus, menu_key, "view"):
        return None
    await _audit(request, "menu_denied", user_id,
                 {"menu_key": menu_key, "action": "view", "endpoint": str(request.url.path)})
    return _error(403, "MENU_DENIED", f"Menu '{menu_key}' (aksi 'view') tidak diizinkan")


def _branch_denied(request: Request, job: dict) -> JSONResponse | None:
    """Cek ulang scope cabang job terhadap session saat ini (akses bisa berubah)."""
    branch = (job.get("params") or {}).get("branch")
    if not branch:
        if request.session.get("branch_access", "single") == "all":
            return None
        return _error(403, "BRANCH_DENIED", "Anda hanya boleh mengakses cabang sendiri")
    _, error = _resolve_branch(request, branch)
    return error


async def _owned_job(request: Request, job_id: str, user_id: str) -> dict | None:
    canonical = jobs.parse_job_id(job_id)
    if canonical is None:
        return None
    row = await jobs.get_store(request.app).get(canonical)
    if row is None or row.get("user_id") != user_id:
        return None
    return row


@router.get("/config")
async def export_config(request: Request):
    _, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    cfg = request.app.state.settings
    return ok({
        "retention_hours": jobs.retention_hours(cfg),
        "max_active_per_user": jobs.max_active_per_user(cfg),
    })


@router.post("", status_code=202)
async def create_export(request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return _error(422, "VALIDATION_ERROR", "Body harus berupa objek JSON")
    unknown = sorted(set(body) - {"report", "format", "params"})
    if unknown:
        return _error(422, "VALIDATION_ERROR", f"Field tidak dikenal: {', '.join(unknown)}")
    spec = jobs.REPORTS.get(body.get("report")) if isinstance(body.get("report"), str) else None
    if spec is None:
        return _error(422, "VALIDATION_ERROR", "Laporan tidak dikenal")
    fmt = body.get("format")
    if fmt not in spec.paths:
        return _error(422, "VALIDATION_ERROR", "Format export tidak dikenal (xlsx atau csv)")

    denied = await _menu_denied(request, user_id, spec.menu_key)
    if denied is not None:
        return denied
    try:
        params = jobs.validate_params(spec, body.get("params"))
    except ValueError as exc:
        return _error(422, "VALIDATION_ERROR", str(exc))

    resolved, branch_error = _resolve_branch(request, params.pop("branch", None))
    if branch_error is not None:
        return branch_error
    if resolved:
        params["branch"] = resolved
    # Param yang tidak berlaku untuk format ini tidak disimpan (mis. scope untuk CSV).
    params = jobs.upstream_params(spec, fmt, params)

    cfg = request.app.state.settings
    store = jobs.get_store(request.app)
    max_active = jobs.max_active_per_user(cfg)
    job = await store.create(
        job_id=str(uuid.uuid4()), user_id=user_id, report=spec.key, fmt=fmt,
        title=jobs.build_title(spec, params), params=params, max_active=max_active,
    )
    if job is None:
        return _error(429, "TOO_MANY_JOBS",
                      f"Maksimal {max_active} export berjalan bersamaan. Tunggu export sebelumnya selesai.")
    await _audit(request, "export_job_create", user_id,
                 {"job_id": job["id"], "report": spec.key, "format": fmt, "menu_key": spec.menu_key})
    jobs.start_job(job, store, cfg)
    return JSONResponse(status_code=202, content=ok(jobs.public_job(job)))


@router.get("")
async def list_exports(request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    rows = await jobs.get_store(request.app).list_for_user(user_id)
    return ok([jobs.public_job(r) for r in rows])


@router.get("/{job_id}")
async def get_export(job_id: str, request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    row = await _owned_job(request, job_id, user_id)
    if row is None:
        return _not_found()
    return ok(jobs.public_job(row))


@router.get("/{job_id}/download")
async def download_export(job_id: str, request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    row = await _owned_job(request, job_id, user_id)
    if row is None:
        return _not_found()
    spec = jobs.REPORTS.get(row["report"])
    if spec is None:
        return _not_found()
    denied = await _menu_denied(request, user_id, spec.menu_key) or _branch_denied(request, row)
    if denied is not None:
        return denied

    expires_at = row.get("expires_at")
    expired = row["status"] == "EXPIRED" or (
        row["status"] == "DONE" and isinstance(expires_at, datetime) and expires_at <= datetime.now(timezone.utc)
    )
    if expired:
        return _error(410, "EXPIRED", "File export sudah kedaluwarsa. Silakan buat export baru.")
    if row["status"] != "DONE":
        return _error(409, "NOT_READY", "Export belum selesai")
    path = jobs.file_path_for(row["id"], row["format"], request.app.state.settings)
    if not path.is_file():
        return _error(410, "EXPIRED", "File export sudah tidak tersedia. Silakan buat export baru.")
    await _audit(request, "export_job_download", user_id,
                 {"job_id": row["id"], "report": row["report"], "menu_key": spec.menu_key})
    return FileResponse(
        path,
        media_type=jobs.MEDIA_TYPES[row["format"]],
        filename=row.get("file_name") or path.name,
        content_disposition_type="attachment",
    )


@router.delete("/{job_id}", status_code=204)
async def delete_export(job_id: str, request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    canonical = jobs.parse_job_id(job_id)
    if canonical is None:
        return _not_found()
    row = await jobs.delete_job(jobs.get_store(request.app), canonical, user_id, request.app.state.settings)
    if row is None:
        return _not_found()
    await _audit(request, "export_job_delete", user_id,
                 {"job_id": canonical, "report": row["report"], "status": row["status"]})
    return Response(status_code=204)
