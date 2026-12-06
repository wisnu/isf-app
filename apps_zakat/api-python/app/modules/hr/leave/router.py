"""Endpoint cuti kerja `/api/hr/leave/*` (prefix `/api` ditambahkan main.py).

KONTRAK INTERNAL BFF → api-python (diisi dari session, bukan dari klien):
  - `scope_branch`  : cabang tunggal user (`branch_scope`); kosong = semua cabang. Di-filter via `individu.branchcode`.
  - `pii_tier`      : `full` (HR admin: ADM/ADMIN/GA/SPVGA) | `supervisor` (MGR/GM/DIR) | `self` (default, fail-closed).
                      Dipakai sebagai `is_hr_admin` := `pii_tier == "full"`.
  - `viewer_user_id`: user login (untuk resolve karyawan via `personalia.logincorporate`).
  - Body `actor_user_id` pada endpoint tulis: identitas pelaku dari session (wajib, `require_actor`).
Client tidak boleh mengirim `pii_tier`/`scope_branch`/`viewer_user_id`/`actor_user_id` sebagai kepercayaan;
BFF menimpanya dari session.

Urutan rute: statis (`/quotas/sync-missing`, `/quotas/reset-previous`, `/quotas/year-rollover`, `/quotas/my`,
`/requests`) SEBELUM rute param (`/quotas/{employee_id}`, `/requests/{offwork_id}`).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.leave import service
from app.modules.hr.leave.schema import (
    ActivateBody,
    ActorBody,
    QuotaCreate,
    QuotaUpdate,
    RequestCreate,
    ReviewBody,
    YearRolloverBody,
)
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

OffworkId = Annotated[int, Path(ge=1, le=2_147_483_647)]

router = APIRouter(prefix="/hr/leave", tags=["hr-leave"])


# ── Plafond (statis dulu) ────────────────────────────────────────────────────

@router.get("/quotas/my")
async def my_quota(viewer_user_id: ViewerUserId = ""):
    return ok(await service.my_quota(viewer_user_id=viewer_user_id))


@router.post("/quotas/sync-missing")
async def sync_missing_quotas(
    body: ActorBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.sync_missing_quotas(actor=actor, scope_branch=scope_branch, pii_tier=pii_tier))


@router.post("/quotas/reset-previous")
async def reset_previous_quotas(
    body: ActorBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.reset_previous(actor=actor, scope_branch=scope_branch, pii_tier=pii_tier))


@router.post("/quotas/year-rollover")
async def year_rollover(
    body: YearRolloverBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.year_rollover(
        year=body.year, actor=actor, scope_branch=scope_branch, pii_tier=pii_tier))


@router.get("/quotas")
async def list_quotas(
    search: str | None = Query(default=None, max_length=100),
    year: str | None = Query(default=None, pattern=r"^[0-9]{4}$"),
    allowance_taken: str | None = Query(default=None, pattern=r"^[TF]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_quotas(
        year=year, search=search, allowance_taken=allowance_taken, scope_branch=scope_branch,
        pii_tier=pii_tier, page=page, page_size=page_size,
    ))


@router.post("/quotas", status_code=201)
async def create_quota(
    body: QuotaCreate, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.create_quota(body, scope_branch=scope_branch, pii_tier=pii_tier))


@router.put("/quotas/{employee_id}")
async def update_quota(
    employee_id: str, body: QuotaUpdate, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.update_quota(employee_id, body, scope_branch=scope_branch, pii_tier=pii_tier))


# ── Pengajuan (statis dulu) ──────────────────────────────────────────────────

@router.get("/requests")
async def list_requests(
    stage: str = Query(default="mine", max_length=30),
    search: str | None = Query(default=None, max_length=100),
    leave_type: str | None = Query(default=None, pattern=r"^[RMP]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_requests(
        stage=stage, search=search, leave_type=leave_type, scope_branch=scope_branch,
        pii_tier=pii_tier, viewer_user_id=viewer_user_id, page=page, page_size=page_size,
    ))


@router.post("/requests", status_code=201)
async def create_request(
    body: RequestCreate, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.create_request(body, scope_branch=scope_branch, pii_tier=pii_tier))


@router.get("/requests/{offwork_id}")
async def get_request(
    offwork_id: OffworkId, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_request(
        offwork_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("/requests/{offwork_id}/review")
async def review_request(
    offwork_id: OffworkId, body: ReviewBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.review_request(offwork_id, body, scope_branch=scope_branch, pii_tier=pii_tier))


@router.post("/requests/{offwork_id}/activate")
async def activate_request(
    offwork_id: OffworkId, body: ActivateBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    require_actor(body.actor_user_id, "actor_user_id")
    return ok(await service.activate_request(offwork_id, body, scope_branch=scope_branch, pii_tier=pii_tier))
