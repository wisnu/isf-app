"""Helper bersama route BFF domain HR (Grup 4)."""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any

import httpx
from fastapi import File, Path, Request, UploadFile, Query
from fastapi.responses import JSONResponse, Response

from app.services.auth import AppHTTPError, current_user_id_or_401, has_menu
from app.services.proxy import post_multipart_api_python, stream_api_python
from app.services.session_ctx import branch_scope, session_user_id
from app.services.upload import JOBDESK_EXT, JOBDESK_MAX_BYTES, read_upload
from app.shared.response import err

logger = logging.getLogger(__name__)

# Defense-in-depth: ID master hanya karakter aman (selain itu 422), dan di-encode `seg()` ke path internal.
IdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,50}$")]
# Kode absensi legacy memuat `* ? / ,` dan spasi (mis. '*', 'I/PC', 'H, I/DT'); `/` tidak andal
# sebagai segmen path (didekode router/proxy), jadi kode dikirim sebagai query param `symbol`.
SYMBOL_PATTERN = r"^[A-Za-z0-9_.*?/, -]{1,10}$"
SymbolQuery = Annotated[str, Query(pattern=SYMBOL_PATTERN)]

_DOWNLOAD_MEDIA = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def relay(downstream: httpx.Response) -> JSONResponse:
    try:
        content: Any = downstream.json()
    except ValueError:
        return JSONResponse(
            status_code=502, content=err("UPSTREAM_ERROR", "Respons layanan tidak valid")
        )
    return JSONResponse(status_code=downstream.status_code, content=content)


async def audit_hr(request: Request, event: str, user_id: str, payload: dict[str, Any]) -> None:
    """Audit mutasi (best-effort) — HANYA metadata ID/kode, tanpa PII/isi file."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception as exc:  # pragma: no cover - audit tidak boleh memblok operasi
        logger.warning("audit %s gagal: %s", event, type(exc).__name__)


async def upload_jobdesk(path: str, user_id: str, file: UploadFile) -> httpx.Response:
    data = await read_upload(file, allowed_ext=JOBDESK_EXT, max_bytes=JOBDESK_MAX_BYTES)
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    # Nama file asli dari client TIDAK diteruskan (api-python membangkitkan nama uuid).
    return await post_multipart_api_python(
        path,
        data={"updated_by": user_id},
        file_content=data,
        filename=f"jobdesk.{ext}",
        content_type="application/octet-stream",
    )


async def download_jobdesk(path: str) -> Response:
    downstream = await stream_api_python(path)
    if downstream.status_code != 200:
        return relay(downstream)
    media = downstream.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media not in _DOWNLOAD_MEDIA:
        media = "application/octet-stream"
    disposition = downstream.headers.get("content-disposition", 'attachment; filename="jobdesk"')
    if not disposition.lower().startswith("attachment"):
        disposition = 'attachment; filename="jobdesk"'
    return Response(
        content=downstream.content,
        media_type=media,
        headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff"},
    )


JobdeskFile = File(...)


# ── Tier PII & scope (Grup 5, D2/D3) ─────────────────────────────────────────
_FULL_ROLES = frozenset({"ADM", "ADMIN", "GA", "SPVGA"})
_SUPERVISOR_ROLES = frozenset({"MGR", "GM", "DIR"})
IntId = Annotated[int, Path(ge=1, le=2_147_483_647)]
PhotoType = Annotated[str, Path(pattern=r"^(profile|signature|initial_paraf)$")]


def pii_tier_for(request: Request) -> str:
    """Tier PII dari role session (fail-closed: selain HR/atasan = `self`)."""
    roles = {str(r).strip().upper() for r in (request.session.get("roles") or [])}
    if roles & _FULL_ROLES:
        return "full"
    if roles & _SUPERVISOR_ROLES:
        return "supervisor"
    return "self"


def read_scope(request: Request) -> dict[str, str]:
    """Param baca untuk api-python/report-api: tier, viewer & scope cabang SEMUA dari session."""
    return {
        **branch_scope(request),
        "pii_tier": pii_tier_for(request),
        "viewer_user_id": session_user_id(request),
    }


async def require_login_dep(request: Request) -> str:
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        raise AppHTTPError(status_code=error.status_code, content=json.loads(error.body))
    return str(user_id)


def require_any_menu_actions(*pairs: tuple[str, str]):
    """Dependency: login + salah satu pasangan (menu_key, action) diizinkan; selain itu 403 MENU_DENIED."""

    async def _check(request: Request) -> str:
        user_id = await require_login_dep(request)
        for menu_key, action in pairs:
            if await has_menu(request, menu_key, action):
                return user_id
        raise AppHTTPError(status_code=403, content=err("MENU_DENIED", "Menu tidak diizinkan"))

    return _check
