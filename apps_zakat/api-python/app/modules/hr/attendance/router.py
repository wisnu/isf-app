"""Router kehadiran. Prefix `/hr/attendance` (main.py menambah `/api`).

KONTRAK INTERNAL BFF → api-python (dikirim BFF dari session; BUKAN dari body klien):
  - `viewer_user_id` (query, wajib untuk semua endpoint kecuali `lookups/symbols`): user login pelaku.
      Dipakai untuk memetakan karyawan (`personalia.logincorporate`) dan sebagai `actor` penulisan.
  - `is_hr_admin` (query, bool, default `false` = fail-closed, self-only): `true` HANYA bila session
      memiliki menu HRD `hr.attendance.manual` (ADM/GA/SPVGA). Non-HR:
        * list/rekap/detail/today/lookup dipaksa ke karyawan milik `viewer_user_id` (tanpa `scope_employee_id`;
          api menurunkannya sendiri dari `viewer_user_id` sehingga BFF tidak perlu mengirim field itu);
        * `POST /manual`, `PUT /{id}`, seluruh `/import/*` → 403 FORBIDDEN.
  - `scope_branch` (query, opsional): cabang single-branch dari session (`branch_scope`). Diterapkan
      ke semua list/detail/mutasi/import/lookup lewat `personalia.individu.branchcode`.
  - Clock (`POST /clock`) selalu memakai karyawan hasil mapping `viewer_user_id` dan jam server. BFF
      wajib menolak field selain `clock_type` & `notes` (api juga menolak: `extra="forbid"`).
  - BFF wajib membaca file `/import/preview` lewat `read_upload`-style check; api melakukan ulang
      validasi ukuran/ekstensi/signature (.xls OLE2, .xlsx ZIP).

Error bisnis: `{"error": {"code", "message"}}` (HrError / UploadError → handler di main.py).
Route statis (`/lookups/*`, `/today`, `/clock`, `/manual`, `/import/*`) didefinisikan sebelum `/{attendance_id}`.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Path, Query, UploadFile
from fastapi.responses import JSONResponse

from app.modules.hr.access import ViewerUserId
from app.modules.hr.errors import HrError
from app.modules.hr.attendance import service
from app.modules.hr.attendance.import_parser import read_excel_upload
from app.modules.hr.attendance.schema import ClockBody, ImportCommitBody, ManualBody, UpdateBody
from app.shared.response import ok
from app.shared.scope import ScopeBranch

AttendanceId = Annotated[int, Path(ge=1, le=2_147_483_647)]

router = APIRouter(prefix="/hr/attendance", tags=["hr-attendance"])

IsHrAdmin = Annotated[bool, Query(description="true hanya untuk pemegang menu HRD (diisi BFF dari session)")]


@router.get("")
async def list_attendance(
    date_from: date = Query(...),
    date_to: date = Query(...),
    employee_id: str | None = Query(default=None, max_length=20),
    status: str | None = Query(default=None, pattern="^(H|I|S|A|C|T)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.list_attendance(
        date_from=date_from, date_to=date_to, employee_id=employee_id, status=status,
        page=page, page_size=page_size, is_hr_admin=is_hr_admin,
        viewer_user_id=viewer_user_id, scope_branch=scope_branch,
    ))


@router.get("/today")
async def get_today(viewer_user_id: ViewerUserId = ""):
    return ok(await service.today(viewer_user_id=viewer_user_id))


@router.post("/clock")
async def clock(body: ClockBody, viewer_user_id: ViewerUserId = "", scope_branch: ScopeBranch = None):
    data, status_code = await service.clock(viewer_user_id=viewer_user_id, body=body, scope_branch=scope_branch)
    return JSONResponse(status_code=status_code, content=ok(data))


@router.post("/manual", status_code=201)
async def create_manual(
    body: ManualBody,
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.create_manual(
        body=body, actor_id=viewer_user_id, is_hr_admin=is_hr_admin, scope_branch=scope_branch,
    ))


@router.post("/import/preview")
async def import_preview(
    file: UploadFile = File(...),
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    if not is_hr_admin:
        # cek awal sebelum membaca isi file (fail-closed); service mengulang pemeriksaan ini
        raise HrError(403, "FORBIDDEN", "Aksi ini hanya untuk HRD.")
    data, ext = await read_excel_upload(file)
    return ok(await service.import_preview(
        data, ext, actor_id=viewer_user_id, is_hr_admin=is_hr_admin, scope_branch=scope_branch,
    ))


@router.post("/import/commit")
async def import_commit(
    body: ImportCommitBody,
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.import_commit(
        token=body.preview_token, actor_id=viewer_user_id, is_hr_admin=is_hr_admin, scope_branch=scope_branch,
    ))


@router.get("/lookups/employees")
async def lookup_employees(
    search: str | None = Query(default=None, max_length=100),
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.lookup_employees(
        search=search, is_hr_admin=is_hr_admin, viewer_user_id=viewer_user_id, scope_branch=scope_branch,
    ))


@router.get("/lookups/symbols")
async def lookup_symbols():
    return ok(await service.lookup_symbols())


@router.get("/{attendance_id}")
async def get_attendance(
    attendance_id: AttendanceId,
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.get_attendance(
        attendance_id, is_hr_admin=is_hr_admin, viewer_user_id=viewer_user_id, scope_branch=scope_branch,
    ))


@router.put("/{attendance_id}")
async def update_attendance(
    attendance_id: AttendanceId,
    body: UpdateBody,
    is_hr_admin: IsHrAdmin = False,
    viewer_user_id: ViewerUserId = "",
    scope_branch: ScopeBranch = None,
):
    return ok(await service.update_attendance(
        attendance_id, body=body, actor_id=viewer_user_id, is_hr_admin=is_hr_admin, scope_branch=scope_branch,
    ))
