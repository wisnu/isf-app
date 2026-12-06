"""Router Inventaris ATK — prefix `/generalaffair/stationery` (main.py menambah `/api`).

Urutan route penting: path tetap (`/units`, `/items`) didaftarkan SEBELUM `/{tx_type}`.
Identitas & `branch_code` di-inject BFF dari session; service memvalidasi `require_actor`.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.shared.actor import MissingIdentityError, require_actor
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

from . import service
from .schema import ItemBody, TxBody, UnitBody, UnitStatusBody
from .service import StationeryError

router = APIRouter(prefix="/generalaffair/stationery", tags=["generalaffair-stationery"])


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))


def _error(e: StationeryError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content=err(e.code, e.message))


def _missing_identity(e: MissingIdentityError) -> JSONResponse:
    return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))


def _not_found(message: str) -> JSONResponse:
    return JSONResponse(status_code=404, content=err("NOT_FOUND", message))


# ── Satuan unit ──────────────────────────────────────────────────────────────


@router.get("/units")
async def list_units_endpoint(
    search: str | None = Query(default=None, max_length=100),
    status: str = Query(default="all", pattern="^(A|N|all)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    return ok(await service.list_units(search=search, status=status, page=page, page_size=page_size))


@router.get("/units/lookup")
async def lookup_units_endpoint():
    if not await ping():
        return _unavailable()
    return ok({"rows": await service.lookup_units()})


@router.post("/units", status_code=201)
async def create_unit_endpoint(body: UnitBody):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.create_actor_raw(), "inputuser")
        return ok(await service.create_unit(body, actor=actor))
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


@router.put("/units/{unit_id}")
async def update_unit_endpoint(unit_id: int, body: UnitBody):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.update_actor_raw(), "edituser")
        return ok(await service.update_unit(unit_id, body, actor=actor))
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


@router.patch("/units/{unit_id}/status")
async def set_unit_status_endpoint(unit_id: int, body: UnitStatusBody):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.update_actor_raw(), "edituser")
        return ok(await service.set_unit_status(unit_id, body.status, actor=actor))
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


# ── Master ATK ───────────────────────────────────────────────────────────────


@router.get("/items")
async def list_items_endpoint(
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=10),
    scope_branch: ScopeBranch = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    # scope_branch (user single-branch) menang atas `branch` dari client.
    effective = scope_branch or branch
    return ok(
        await service.list_items(search=search, branch=effective, page=page, page_size=page_size)
    )


@router.get("/items/lookup")
async def lookup_items_endpoint(
    branch: str | None = Query(default=None, max_length=10),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return _unavailable()
    return ok({"rows": await service.lookup_items(branch=scope_branch or branch)})


@router.get("/items/{inv_id}")
async def get_item_endpoint(inv_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return _unavailable()
    row = await service.get_item(inv_id, branch=scope_branch)
    if not row:
        return _not_found("ATK tidak ditemukan")
    return ok(row)


@router.post("/items", status_code=201)
async def create_item_endpoint(body: ItemBody):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.create_actor_raw(), "inputuser")
        return ok(await service.create_item(body, actor=actor, branch=body.branch_code or ""))
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


@router.put("/items/{inv_id}")
async def update_item_endpoint(inv_id: int, body: ItemBody, scope_branch: ScopeBranch = None):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.update_actor_raw(), "edituser")
        return ok(await service.update_item(inv_id, body, actor=actor, branch=scope_branch))
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


# ── Transaksi (receipts|returns|usages|disposals|stock-opnames) ──────────────


@router.get("/{tx_type}")
async def list_transactions_endpoint(
    tx_type: str,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=10),
    scope_branch: ScopeBranch = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    try:
        return ok(
            await service.list_transactions(
                tx_type,
                date_from=date_from,
                date_to=date_to,
                search=search,
                branch=branch,
                scope_branch=scope_branch,
                page=page,
                page_size=page_size,
            )
        )
    except StationeryError as e:
        return _error(e)


@router.get("/{tx_type}/{tx_id}")
async def get_transaction_endpoint(tx_type: str, tx_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return _unavailable()
    try:
        row = await service.get_transaction(tx_type, tx_id, scope_branch=scope_branch)
    except StationeryError as e:
        return _error(e)
    if not row:
        return _not_found("Transaksi tidak ditemukan")
    return ok(row)


@router.post("/{tx_type}", status_code=201)
async def create_transaction_endpoint(tx_type: str, body: TxBody):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.create_actor_raw(), "inputuser")
        return ok(
            await service.create_transaction(
                tx_type, body, actor=actor, branch=body.branch_code or ""
            )
        )
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)


@router.put("/{tx_type}/{tx_id}")
async def update_transaction_endpoint(
    tx_type: str, tx_id: int, body: TxBody, scope_branch: ScopeBranch = None
):
    if not await ping():
        return _unavailable()
    try:
        actor = require_actor(body.update_actor_raw(), "edituser")
        return ok(
            await service.update_transaction(
                tx_type, tx_id, body, actor=actor, scope_branch=scope_branch
            )
        )
    except StationeryError as e:
        return _error(e)
    except MissingIdentityError as e:
        return _missing_identity(e)
