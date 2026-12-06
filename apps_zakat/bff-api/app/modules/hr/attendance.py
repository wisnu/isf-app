"""BFF — HR Kehadiran (Grup 6): absensi harian, koreksi manual HRD, import Excel (preview → commit).

- `viewer_user_id`, `is_hr_admin`, `scope_branch` SELALU dari session (param klien dengan nama itu diabaikan).
  `is_hr_admin` = true hanya bila role session punya menu `hr.attendance.manual` (fail-closed).
- Body hanya meneruskan whitelist field (`_body`); field tak dikenal → 422. Field identitas/scope dari
  body dibuang diam-diam lalu diisi dari session.
- Jam absen (`clock`) ditentukan server; STAFF tidak bisa mengirim tanggal/status.
- Import: `read_upload` (ekstensi xls/xlsx, MIME, signature, ukuran ≤ 2 MB) lalu file dikirim ulang ke
  api-python dengan nama aman (nama asli klien tidak diteruskan).
- Audit hanya metadata (ID, menu_key, aksi, jumlah) — tanpa PII, isi file, atau preview_token.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile

from app.modules.hr._common import IntId, audit_hr, relay, require_any_menu_actions
from app.services.auth import AppHTTPError, has_menu, require_menu
from app.services.proxy import get_api_python, post_api_python, post_multipart_api_python
from app.services.session_ctx import branch_scope, resolve_branch, session_user_id
from app.services.upload import EXCEL_EXT, read_upload
from app.shared.response import err

router = APIRouter(prefix="/api/hr/attendance", tags=["hr-attendance"])

_B = "/api/hr/attendance"
_LIST = "hr.attendance.list"
_CLOCK = "hr.attendance.clock"
_MANUAL = "hr.attendance.manual"
_IMPORT = "hr.attendance.import"
_LEAVE_REQUEST = "hr.leave.request"

# Batas ukuran import — selaras MAX_IMPORT_BYTES api-python (2 MB).
IMPORT_MAX_BYTES = 2 * 1024 * 1024
_IMPORT_FILENAME = "import.{ext}"

# Field yang boleh diteruskan dari body klien (selaras schema api-python, extra=forbid).
_CLOCK_KEYS = ("clock_type", "notes")
_MANUAL_KEYS = (
    "employee_id", "attendance_date", "attendance_status", "arrive_time", "return_time",
    "attendance_symbol", "notes",
)
_UPDATE_KEYS = ("attendance_status", "arrive_time", "return_time", "attendance_symbol", "notes")
_IMPORT_COMMIT_KEYS = ("preview_token",)

# Identitas/scope yang dikirim klien diabaikan (selalu dari session).
_IGNORED_IDENTITY_KEYS = frozenset({"viewer_user_id", "is_hr_admin", "scope_branch", "actor_user_id", "updated_by"})


async def _json_body(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body JSON tidak valid"))


def _body(raw: Any, allowed: tuple[str, ...]) -> dict[str, Any]:
    """Whitelist body: field di luar `allowed` (selain identitas yang diabaikan) → 422."""
    if not isinstance(raw, dict):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body harus berupa objek JSON"))
    candidates = {k: v for k, v in raw.items() if k not in _IGNORED_IDENTITY_KEYS}
    unknown = set(candidates) - set(allowed)
    if unknown:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Field body tidak diizinkan"))
    return {k: candidates[k] for k in allowed if k in candidates}


async def _is_hr_admin(request: Request) -> bool:
    """HR admin hanya bila session memegang menu `hr.attendance.manual` (fail-closed)."""
    return await has_menu(request, _MANUAL, "view")


async def _ctx(request: Request) -> dict[str, Any]:
    """Query konteks kontrak api-python: viewer, tier HR, scope cabang — semua dari session."""
    return {
        "viewer_user_id": session_user_id(request),
        "is_hr_admin": await _is_hr_admin(request),
        **branch_scope(request),
    }


def _data(resp: httpx.Response) -> dict[str, Any]:
    try:
        content = resp.json()
    except ValueError:
        return {}
    data = content.get("data") if isinstance(content, dict) else None
    return data if isinstance(data, dict) else {}


async def _audit_ok(
    request: Request, resp: httpx.Response, event: str, user_id: str, *, menu_key: str,
    keys: tuple[str, ...] = (), extra: dict[str, Any] | None = None,
) -> None:
    """Audit hanya bila downstream sukses; ambil ID/jumlah skalar saja (tanpa PII)."""
    if resp.status_code >= 300:
        return
    data = _data(resp)
    payload: dict[str, Any] = {"menu_key": menu_key}
    for key in keys:
        value = data.get(key)
        if isinstance(value, (int, str)) and not isinstance(value, bool):
            payload[key] = value
    payload.update(extra or {})
    await audit_hr(request, event, user_id, payload)


# ── Route statis (didefinisikan sebelum /{attendance_id}) ─────────────────────


@router.get("")
async def list_attendance(
    request: Request,
    _: str = Depends(require_menu(_LIST, "view")),
    date_from: date = Query(...),
    date_to: date = Query(...),
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    status: str | None = Query(default=None, pattern="^(H|I|S|A|C|T)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if date_to < date_from:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Tanggal akhir tidak boleh sebelum tanggal awal"))
    params: dict[str, Any] = {
        **await _ctx(request),
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "page": page,
        "page_size": page_size,
    }
    if employee_id:
        params["employee_id"] = employee_id
    if status:
        params["status"] = status
    return relay(await get_api_python(_B, params=params))


@router.get("/today")
async def get_today(request: Request, _: str = Depends(require_menu(_CLOCK, "view"))):
    return relay(await get_api_python(f"{_B}/today", params={"viewer_user_id": session_user_id(request)}))


@router.post("/clock")
async def clock(
    request: Request,
    user_id: str = Depends(require_menu(_CLOCK, "tambah")),
):
    body = _body(await _json_body(request), _CLOCK_KEYS)
    resp = await post_api_python(f"{_B}/clock", json_body=body, params=await _ctx(request))
    await _audit_ok(request, resp, "attendance_clock", user_id, menu_key=_CLOCK, keys=("attendance_id",),
                    extra={"clock_type": body.get("clock_type")})
    return relay(resp)


@router.post("/manual", status_code=201)
async def create_manual(
    request: Request,
    user_id: str = Depends(require_menu(_MANUAL, "tambah")),
):
    body = _body(await _json_body(request), _MANUAL_KEYS)
    resolve_branch(request, None)  # single-branch tanpa cabang utama → 403 BRANCH_DENIED
    resp = await post_api_python(f"{_B}/manual", json_body=body, params=await _ctx(request))
    await _audit_ok(request, resp, "attendance_manual_created", user_id, menu_key=_MANUAL,
                    keys=("attendance_id",), extra={"employee_id": body.get("employee_id")})
    return relay(resp)


@router.post("/import/preview")
async def import_preview(
    request: Request,
    file: UploadFile = File(...),
    _: str = Depends(require_menu(_IMPORT, "view")),
):
    if not await _is_hr_admin(request):
        # Cek awal sebelum membaca isi file; api-python mengulang pemeriksaan ini.
        raise AppHTTPError(403, err("FORBIDDEN", "Aksi ini hanya untuk HRD."))
    data = await read_upload(file, allowed_ext=EXCEL_EXT, max_bytes=IMPORT_MAX_BYTES)
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    resp = await post_multipart_api_python(
        f"{_B}/import/preview",
        data={},
        file_content=data,
        filename=_IMPORT_FILENAME.format(ext=ext),
        content_type="application/octet-stream",
        params=await _ctx(request),
    )
    user_id = session_user_id(request)
    if resp.status_code < 300:
        await audit_hr(request, "attendance_import_previewed", user_id, {"menu_key": _IMPORT, "size_bytes": len(data)})
    return relay(resp)


@router.post("/import/commit")
async def import_commit(
    request: Request,
    user_id: str = Depends(require_menu(_IMPORT, "tambah")),
):
    body = _body(await _json_body(request), _IMPORT_COMMIT_KEYS)
    resp = await post_api_python(f"{_B}/import/commit", json_body=body, params=await _ctx(request))
    await _audit_ok(request, resp, "attendance_import_committed", user_id, menu_key=_IMPORT,
                    keys=("succeeded_count", "failed_count"))
    return relay(resp)


_LOOKUP_GATE = ((_LIST, "view"), (_MANUAL, "view"), (_LEAVE_REQUEST, "view"))


@router.get("/lookups/employees")
async def lookup_employees(
    request: Request,
    _: str = Depends(require_any_menu_actions(*_LOOKUP_GATE)),
    search: str | None = Query(default=None, max_length=100),
):
    params: dict[str, Any] = await _ctx(request)
    if search:
        params["search"] = search
    return relay(await get_api_python(f"{_B}/lookups/employees", params=params))


@router.get("/lookups/symbols")
async def lookup_symbols(_: str = Depends(require_any_menu_actions(*_LOOKUP_GATE))):
    return relay(await get_api_python(f"{_B}/lookups/symbols"))


# ── Route by-id (setelah route statis) ───────────────────────────────────────


@router.get("/{attendance_id}")
async def get_attendance(
    attendance_id: IntId,
    request: Request,
    _: str = Depends(require_menu(_LIST, "detail")),
):
    return relay(await get_api_python(f"{_B}/{attendance_id}", params=await _ctx(request)))


@router.put("/{attendance_id}")
async def update_attendance(
    attendance_id: IntId,
    request: Request,
    user_id: str = Depends(require_menu(_MANUAL, "edit")),
):
    body = _body(await _json_body(request), _UPDATE_KEYS)
    resp = await post_api_python(
        f"{_B}/{attendance_id}", json_body=body, method="PUT", params=await _ctx(request),
    )
    await _audit_ok(request, resp, "attendance_manual_updated", user_id, menu_key=_MANUAL,
                    keys=("attendance_id",), extra={"attendance_id": attendance_id})
    return relay(resp)
