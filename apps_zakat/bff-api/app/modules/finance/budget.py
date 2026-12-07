from __future__ import annotations

import httpx
from app.services.proxy import internal_client  # S7: header X-Internal-Token
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from app.services.auth import require_menu
from app.services.session_ctx import branch_scope, resolve_branch, session_json, session_user_id
from app.modules.finance._forward import forward_scoped
from app.services.proxy import (
    get_api_python,
    post_api_python,
    post_multipart_api_python,
)
from app.services.upload import EXCEL_EXT, read_upload
from app.shared.config import settings
from app.shared.response import ok

router = APIRouter(prefix="/api/finance/budget", tags=["budget"])

_MENU_INQUIRY = "finance.budget.inquiry"
_MENU_REVISI = "finance.budget.revise"
_MENU_IMPORT = "finance.budget.import"


def _session(request: Request) -> dict:
    """Extract user_id and branch from session, respecting branch access rules."""
    user_id = request.session.get("user_id", "")
    access = request.session.get("branch_access", "single")
    primary = request.session.get("primary_branch") or ""
    # If branch_access='all', pass empty string (api-python will decide)
    # If branch_access='single', pass primary_branch
    branch = "" if access == "all" else primary
    return {"user_id": user_id, "branch": branch}


# ---------------------------------------------------------------------------
# Lookup endpoints (used by forms)
# ---------------------------------------------------------------------------


@router.get("/owners")
async def get_owners(
    request: Request,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """List BudgetOwner (is_detail='T'). Lookup endpoint, no pagination."""
    downstream = await get_api_python("/api/finance/budget/owners")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/periods")
async def get_periods(
    request: Request,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """List tahun anggaran (parentperiodid IS NULL). Lookup endpoint, no pagination."""
    downstream = await get_api_python("/api/finance/budget/periods")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/periods/{owner_id}")
async def get_periods_by_owner(
    request: Request,
    owner_id: int,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """List periode per owner (query: branch_code). Lookup endpoint, no pagination."""
    s = _session(request)
    params: dict = {}
    if s["branch"]:
        params["branch_code"] = s["branch"]
    downstream = await get_api_python(f"/api/finance/budget/periods/{owner_id}", params=params or None)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/search/codes")
async def search_codes(
    request: Request,
    actual_date: str = Query(...),
    filter_category: str | None = Query(default=None),
    filter_text: str | None = Query(default=None),
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """Lookup kode anggaran berdasar tanggal transaksi."""
    s = _session(request)
    params: dict = {"actual_date": actual_date}
    if s["branch"]:
        params["branch_code"] = s["branch"]
    if filter_category:
        params["filter_category"] = filter_category
    if filter_text:
        params["filter_text"] = filter_text
    downstream = await get_api_python("/api/finance/budget/search/codes", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Parameter master endpoints (BudgetItem + BudgetPeriod)
# ---------------------------------------------------------------------------

_MENU_PARAM = "finance.parameter.budget.item"
_MENU_PERIOD = "finance.parameter.budget.period"


@router.get("/parameter/items")
async def get_parameter_items(
    request: Request,
    owner_id: int | None = Query(default=None),
    _: str = Depends(require_menu(_MENU_PARAM)),
):
    """List master BudgetItem."""
    s = _session(request)
    params: dict = {}
    if owner_id:
        params["owner_id"] = owner_id
    if s["branch"]:
        params["branch_code"] = s["branch"]
    downstream = await get_api_python("/api/finance/budget/parameter/items", params=params or None)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/parameter/items")
async def create_parameter_item(
    request: Request,
    _: str = Depends(require_menu(_MENU_PARAM)),
):
    """Buat BudgetItem baru."""
    body = await session_json(request)
    # parent_item_id cabang lain → 404 (api-python memfilter via scope_branch).
    downstream = await post_api_python(
        "/api/finance/budget/parameter/items", json_body=body, params=branch_scope(request) or None
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/parameter/items/{item_id}")
async def update_parameter_item(
    request: Request,
    item_id: int,
    _: str = Depends(require_menu(_MENU_PARAM)),
):
    """Update BudgetItem."""
    body = await session_json(request)
    # Item cabang lain → 404 (api-python memfilter via scope_branch).
    return await forward_scoped(request, "PUT", f"/api/finance/budget/parameter/items/{item_id}", json=body)


@router.delete("/parameter/items/{item_id}")
async def delete_parameter_item(
    request: Request,
    item_id: int,
    _: str = Depends(require_menu(_MENU_PARAM)),
):
    """Hapus BudgetItem."""
    return await forward_scoped(request, "DELETE", f"/api/finance/budget/parameter/items/{item_id}")


@router.get("/parameter/periods")
async def get_parameter_periods(
    request: Request,
    _: str = Depends(require_menu(_MENU_PERIOD)),
):
    """List master BudgetPeriod (tahun root)."""
    downstream = await get_api_python("/api/finance/budget/parameter/periods")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/parameter/periods")
async def create_parameter_period(
    request: Request,
    year: int = Query(...),
    _: str = Depends(require_menu(_MENU_PERIOD)),
):
    """Buat tahun anggaran baru + 12 bulan otomatis."""
    downstream = await post_api_python(
        "/api/finance/budget/parameter/periods", json_body={}, params={"year": year}
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Summary per owner (inquiry)
# ---------------------------------------------------------------------------


@router.get("/summary")
async def get_budget_summary(
    request: Request,
    period_id: int = Query(...),
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """Summary anggaran per pemilik untuk satu tahun."""
    s = _session(request)
    params: dict = {"period_id": period_id}
    if s["branch"]:
        params["branch_code"] = s["branch"]
    downstream = await get_api_python("/api/finance/budget/summary", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/summary/export.xlsx")
async def export_budget_summary(
    request: Request,
    period_id: int = Query(...),
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """Export xlsx Inquiry Anggaran — cabang dikunci sama seperti /summary."""
    s = _session(request)
    params: dict = {"period_id": period_id}
    if s["branch"]:
        params["branch_code"] = s["branch"]
    downstream = await get_api_python("/api/finance/budget/summary/export.xlsx", params=params)
    if downstream.status_code != 200:
        try:
            return JSONResponse(status_code=downstream.status_code, content=downstream.json())
        except ValueError:
            return Response(content=downstream.content, status_code=downstream.status_code)
    return Response(
        content=downstream.content,
        media_type=downstream.headers.get("content-type", "application/octet-stream"),
        headers={
            "Content-Disposition": downstream.headers.get(
                "Content-Disposition", 'attachment; filename="inquiry-anggaran.xlsx"'
            ),
        },
    )


# ---------------------------------------------------------------------------
# List & Detail endpoints (inquiry + revisi)
# ---------------------------------------------------------------------------


@router.get("/")
async def list_budgets(
    request: Request,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
    owner_id: int | None = Query(default=None),
    period_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=500),
):
    """List BudgetYear dengan filter owner_id, period_id, dan branch_code."""
    s = _session(request)
    params: dict = {"page": page, "limit": limit}
    if owner_id:
        params["owner_id"] = owner_id
    if period_id:
        params["period_id"] = period_id
    if s["branch"]:
        params["branch_code"] = s["branch"]
    downstream = await get_api_python("/api/finance/budget", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/{budget_id}")
async def get_budget(
    request: Request,
    budget_id: int,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """Detail satu anggaran (BudgetYear + items)."""
    downstream = await get_api_python(f"/api/finance/budget/{budget_id}", params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/{budget_id}/transactions")
async def get_budget_transactions(
    request: Request,
    budget_id: int,
    _: str = Depends(require_menu(_MENU_INQUIRY)),
):
    """Histori transaksi yang meng-reference anggaran ini."""
    downstream = await get_api_python(
        f"/api/finance/budget/{budget_id}/transactions", params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Create (POST /) & Edit (PUT /{budget_id}) — maker-checker otorisasi
#   create → entity `budget` (TRANS038), edit → entity `budget_update` (TRANS037).
# api-python memvalidasi lalu membuat submission PENDING; data anggaran ditulis
# dispatcher setelah disetujui supervisor. Identitas & cabang SELALU dari session.
# ---------------------------------------------------------------------------

_CREATE_FIELDS = ("owner_id", "period_id", "budget_code", "item_group", "item_name", "amount")
_EDIT_FIELDS = ("budget_code", "item_group", "item_name", "amount")


@router.post("/", status_code=201)
async def create_budget(
    request: Request,
    # Form "Tambah Anggaran" ada di halaman Revisi Anggaran (legacy fBudgetNew = sub-dialog
    # fBudgetEditList) → menu revise, aksi tambah.
    _: str = Depends(require_menu(_MENU_REVISI, action="tambah")),
):
    """Ajukan anggaran baru → submission otorisasi `budget` (PENDING)."""
    body = await session_json(request, force_branch=True)
    params = {"user_id": session_user_id(request), "branch_code": body.pop("branch_code")}
    payload = {k: body.get(k) for k in _CREATE_FIELDS}
    url = f"{settings.api_python_base_url}/api/finance/budget/submit"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=payload, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.put("/{budget_id}")
async def update_budget(
    request: Request,
    budget_id: int,
    _: str = Depends(require_menu(_MENU_REVISI, action="edit")),
):
    """Ajukan edit anggaran → submission otorisasi `budget_update` (PENDING).

    Budget cabang lain → 404 (api-python memfilter via scope_branch). Cabang submission =
    cabang budget (ditentukan api-python), bukan dari body."""
    body = await session_json(request, branch_field=None)
    payload = {k: body.get(k) for k in _EDIT_FIELDS}
    params = {**branch_scope(request), "user_id": session_user_id(request)}
    url = f"{settings.api_python_base_url}/api/finance/budget/{budget_id}/submit-edit"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=payload, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


# ---------------------------------------------------------------------------
# Delete (DELETE /{budget_id}) — maker-checker otorisasi `budget_delete`
# Baris anggaran baru dihapus dispatcher setelah disetujui supervisor.
# ---------------------------------------------------------------------------


@router.delete("/{budget_id}")
async def delete_budget(
    request: Request,
    budget_id: int,
    _: str = Depends(require_menu(_MENU_REVISI, action="hapus")),
):
    """Ajukan hapus anggaran → submission otorisasi `budget_delete` (PENDING).

    Tanpa body: identitas dari session; budget cabang lain → 404 (api-python memfilter via
    scope_branch); cabang submission = cabang budget (ditentukan api-python)."""
    params = {**branch_scope(request), "user_id": session_user_id(request)}
    url = f"{settings.api_python_base_url}/api/finance/budget/{budget_id}/submit-delete"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json={}, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


# ---------------------------------------------------------------------------
# Batch revise (POST /revise) — langsung (tidak via otorisasi)
# ---------------------------------------------------------------------------


@router.post("/revise")
async def revise_batch(
    request: Request,
    _: str = Depends(require_menu(_MENU_REVISI, action="edit")),
):
    """Revisi amount batch. Langsung ke api-python (tidak via otorisasi)."""
    s = _session(request)
    # Update: branch hanya dipaksa untuk single-access (perilaku lama); all-access
    # tidak memindahkan branch kecuali dikirim eksplisit.
    body = await session_json(
        request,
        identity=("inputer_id",),
        force_branch=request.session.get("branch_access") != "all",
    )

    # api-python: POST /api/finance/budget/revise?user_id=... (dulu /api/budget/revise → 404).
    # SECURITY: `scope_branch` → api-python menolak (404) budget_id cabang lain di body.
    downstream = await post_api_python(
        "/api/finance/budget/revise",
        json_body=body,
        params={**branch_scope(request), "user_id": s["user_id"]},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ---------------------------------------------------------------------------
# Import Excel — template → preview (parse, tanpa tulis) → submit (otorisasi TRANS036)
# Data anggaran ditulis oleh dispatcher otorisasi `budget_import` setelah disetujui
# supervisor (maker-checker, sama dengan pembuatan anggaran tunggal di POST /).
# ---------------------------------------------------------------------------

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/import/template")
async def import_template(
    request: Request,
    _: str = Depends(require_menu(_MENU_IMPORT, action="view")),
):
    """Unduh template Excel import anggaran."""
    downstream = await get_api_python("/api/finance/budget/import/template")
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="template-import-anggaran.xlsx"'},
    )


@router.post("/import/preview")
async def import_preview(
    request: Request,
    period_id: int = Query(...),
    branch_code: str | None = Query(default=None),
    _: str = Depends(require_menu(_MENU_IMPORT, action="view")),
    file: UploadFile = File(...),
):
    """Parse + validasi Excel per baris (cek duplikat di cabang efektif). Tidak menulis."""
    file_data = await read_upload(file, allowed_ext=EXCEL_EXT)  # 413 / 415
    downstream = await post_multipart_api_python(
        "/api/finance/budget/import/preview",
        data={},
        file_content=file_data,
        filename=file.filename or "import.xlsx",
        content_type=file.content_type or _XLSX_MIME,
        params={"period_id": period_id, "branch_code": resolve_branch(request, branch_code)},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/import")
async def import_budget(
    request: Request,
    _: str = Depends(require_menu(_MENU_IMPORT)),
):
    """Submit baris hasil preview → submission otorisasi `budget_import` (PENDING).

    Body: `{period_id, rows: [{row_number, owner_code, item_group, item_name, budget_code, amount}]}`.
    Identitas & cabang dari session; api-python memvalidasi ulang seluruh baris (all-or-nothing)."""
    body = await session_json(request, force_branch=True)
    params = {"user_id": session_user_id(request), "branch_code": body.pop("branch_code")}
    payload = {"period_id": body.get("period_id"), "rows": body.get("rows")}
    url = f"{settings.api_python_base_url}/api/finance/budget/import/submit"
    async with internal_client(timeout=60.0) as client:
        resp = await client.post(url, json=payload, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())
