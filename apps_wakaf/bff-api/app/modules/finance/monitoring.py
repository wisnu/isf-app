"""BFF otorisasi (maker-checker) portal wakaf → api-python.

Port dari zakat dengan pembatasan (fail-closed):
- `_ENTITY_MENU` per (entity_type, payload.action) → (menu_key, aksi menu).
- Hanya endpoint yang dipakai UI; `POST /submission/`, `PUT /submission/{id}`,
  `POST /submission/{id}/submit`, `GET /user-limit/` TIDAK di-port.
- Identitas pelaku (`user_id`, `authorizer_id`) selalu dari session; key identitas
  di payload dibuang; cabang di-resolve via `resolve_branch` / `branch_scope`.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, current_user_id_or_401, has_menu, menus_allow, require_menu
from app.services.proxy import get_api_python, internal_client
from app.services.session_ctx import (
    IDENTITY_FIELDS,
    branch_scope,
    resolve_branch,
)
from app.shared.config import settings
from app.shared.response import err, ok

router = APIRouter(prefix="/api/finance/monitoring/authorization", tags=["authorization"])

_MENU_MONITORING = "finance.monitoring.authorization"
_MENU_HISTORY = "finance.monitoring.history"
_BASE = "/api/finance/monitoring/authorization"
_VIEW = "_view"

# entity_type → {payload.action → (menu_key, aksi)}; tak dikenal → 403 (fail-closed).
_ENTITY_MENU: dict[str, dict[str, tuple[str, str]]] = {
    "budget_owner": {
        "create": ("finance.parameter.budget_owner.create", "tambah"),
        "edit": ("finance.parameter.budget_owner.edit", "edit"),
        "delete": ("finance.parameter.budget_owner.delete", "hapus"),
        _VIEW: ("finance.parameter.budget_owner", "view"),
    },
}

_PENDING_LIST_STATUSES = "PENDING,PROCESSING"
_MAX_NOTES = 500
_MAX_BULK_IDS = 100


def can_approve_pending(menus: list[dict]) -> bool:
    """Checker memakai menu monitoring; registry entity dipakai untuk jenis submission."""
    return bool(_ENTITY_MENU) and menus_allow(menus, _MENU_MONITORING, "edit")


def pending_scope(menus: list[dict], fields: dict) -> dict | None:
    if not can_approve_pending(menus):
        return None
    access = fields.get("branch_access", "single")
    branch = fields.get("primary_branch")
    if access != "all" and not branch:
        return None
    return {"branch_access": access, **({"branch": branch} if access != "all" else {})}


# ── Helper umum ───────────────────────────────────────────────────────────────

def _denied(message: str = "Menu otorisasi tidak diizinkan") -> AppHTTPError:
    return AppHTTPError(status_code=403, content=err("MENU_DENIED", message))


def _invalid(message: str) -> AppHTTPError:
    return AppHTTPError(status_code=422, content=err("VALIDATION_ERROR", message))


async def _require_login(request: Request) -> str:
    """Validasi session penuh (user aktif, session_version, umur/idle, refresh roles &
    branch) lewat `current_user_id_or_401` — sama dengan `require_menu`. Dipakai semua
    gate manual (`_check_entity`, `_precheck_*`) sebelum `has_menu`/`branch_scope`."""
    user_id, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        raise AppHTTPError(
            status_code=error_response.status_code, content=json.loads(error_response.body),
        )
    return str(user_id)


def _session(request: Request) -> dict:
    return {
        "user_id": request.session.get("user_id", ""),
        "branch": "" if request.session.get("branch_access") == "all"
                  else (request.session.get("primary_branch") or ""),
        "branch_access": request.session.get("branch_access", "single"),
    }


def _seg(value: Any) -> str:
    """Path param ke URL internal (L-e): tanpa karakter pemisah path."""
    return quote(str(value), safe="")


def _relay(resp: httpx.Response) -> JSONResponse:
    try:
        content = resp.json()
    except ValueError:
        return JSONResponse(
            status_code=502,
            content=err("UPSTREAM_ERROR", "Respons layanan internal tidak valid"),
        )
    return JSONResponse(status_code=resp.status_code, content=content)


async def _send(method: str, path: str, *, params: dict, body: Any = None) -> httpx.Response:
    url = f"{settings.api_python_base_url}{_BASE}{path}"
    try:
        async with internal_client(timeout=30.0) as client:
            if body is None:
                return await client.request(method, url, params=params)
            return await client.request(method, url, params=params, json=body)
    except httpx.HTTPError:
        raise AppHTTPError(
            status_code=502, content=err("UPSTREAM_ERROR", "Layanan internal tidak dapat dihubungi")
        )


async def _json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise _invalid("Body JSON tidak valid")
    if not isinstance(body, dict):
        raise _invalid("Body harus berupa objek JSON")
    return body


async def _optional_body(request: Request) -> dict:
    if not await request.body():
        return {}
    return await _json_body(request)


def _flatten_list(raw: dict) -> dict:
    """Normalisasi list api-python ke `{data: [...], pagination: {...}}`."""
    data = raw.get("data")
    if isinstance(data, dict) and "rows" in data:
        return {"data": data.get("rows", []), "pagination": data.get("pagination", {})}
    return raw


def _repack_list(downstream: httpx.Response) -> JSONResponse:
    try:
        content = downstream.json()
    except ValueError:
        return _relay(downstream)
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=content)
    raw = _flatten_list(content)
    return JSONResponse(ok({"rows": raw.get("data", []), "pagination": raw.get("pagination", {})}))


async def _audit(request: Request, event: str, payload: dict) -> None:
    """Audit metadata saja; gagal audit tidak menggagalkan response."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(
            event,
            user_id=request.session.get("user_id"),
            tenant_id=request.session.get("active_tenant_id"),
            ip=request.client.host if request.client else None,
            payload=payload,
        )
    except Exception:  # noqa: BLE001 — audit best-effort
        pass


# ── Validasi input ────────────────────────────────────────────────────────────

def _notes(body: dict, *, required: bool) -> str | None:
    raw = body.get("notes")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise _invalid("Catatan wajib diisi")
        return None
    if not isinstance(raw, str):
        raise _invalid("Catatan tidak valid")
    text = raw.strip()
    if len(text) > _MAX_NOTES:
        raise _invalid(f"Catatan maksimal {_MAX_NOTES} karakter")
    return text


def _ids(body: dict) -> list[int]:
    ids = body.get("ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= _MAX_BULK_IDS:
        raise _invalid(f"ids wajib berisi 1–{_MAX_BULK_IDS} item")
    if any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
        raise _invalid("ids harus berupa bilangan bulat")
    return ids


# ── Resolusi menu entity (fail-closed) ───────────────────────────────────────

def _entity_menu(entity_type: Any, action: Any, *, view: bool = False) -> tuple[str, str] | None:
    """(menu_key, aksi) untuk entity_type + payload.action. `view=True` → menu baca entity
    (action diabaikan). `_view` BUKAN action yang valid dari client."""
    if not isinstance(entity_type, str):
        return None
    actions = _ENTITY_MENU.get(entity_type, {})
    if view:
        return actions.get(_VIEW)
    if not isinstance(action, str) or action == _VIEW:
        return None
    return actions.get(action)


async def _check_entity(
    request: Request, entity_type: Any, action: Any = None, *, view: bool = False
) -> None:
    """Cek menu untuk (entity_type, payload.action). Tak dikenal → 403; belum login → 401."""
    await _require_login(request)
    resolved = _entity_menu(entity_type, action, view=view)
    if resolved is None:
        raise _denied("entity_type/action tidak diizinkan")
    menu_key, menu_action = resolved
    await require_menu(menu_key, action=menu_action)(request)


async def _precheck_entity_write(request: Request) -> None:
    """Gate SEBELUM fetch detail untuk route by-id tulis: user wajib punya minimal satu
    (menu, aksi) tulis entity. Cek presisi dilakukan setelah fetch."""
    await _require_login(request)
    for actions in _ENTITY_MENU.values():
        for key, (menu_key, menu_action) in actions.items():
            if key != _VIEW and await has_menu(request, menu_key, menu_action):
                return
    raise _denied()


async def _precheck_view(request: Request) -> None:
    """Gate SEBELUM fetch detail untuk GET by-id: monitoring view ATAU view menu entity mana pun."""
    await _require_login(request)
    if await has_menu(request, _MENU_MONITORING, "view"):
        return
    for actions in _ENTITY_MENU.values():
        menu_key, menu_action = actions[_VIEW]
        if await has_menu(request, menu_key, menu_action):
            return
    raise _denied()


async def _fetch_detail(request: Request, submission_id: int) -> tuple[JSONResponse | None, dict, Any]:
    detail = await get_api_python(
        f"{_BASE}/submission/{_seg(submission_id)}", params=branch_scope(request)
    )
    if detail.status_code != 200:
        return _relay(detail), {}, None
    try:
        content = detail.json() or {}
    except ValueError:
        return _relay(detail), {}, None
    data = content.get("data") if isinstance(content, dict) else None
    return None, data if isinstance(data, dict) else {}, content


def _stored_action(data: dict) -> str:
    payload = data.get("payload")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            payload = None
    act = payload.get("action") if isinstance(payload, dict) else None
    return act if isinstance(act, str) else ""


def _sanitize_payload(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k not in IDENTITY_FIELDS}


def _result_rows(resp: httpx.Response, ids: list[int]) -> list[dict]:
    """Ringkas hasil approve/reject untuk audit: [{id, status|error}] tanpa notes/payload."""
    try:
        content = resp.json()
    except ValueError:
        content = None
    data = content.get("data") if isinstance(content, dict) else None
    rows: list[dict] = []
    items = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
    for item in items:
        if not isinstance(item, dict):
            continue
        row: dict = {"id": item.get("id", ids[0] if len(ids) == 1 else None)}
        if item.get("error"):
            e = item["error"]
            row["error"] = e.get("code") if isinstance(e, dict) else "ERROR"
        else:
            row["status"] = item.get("status")
        rows.append(row)
    if not rows and resp.status_code != 200:
        err_code = None
        if isinstance(content, dict) and isinstance(content.get("error"), dict):
            err_code = content["error"].get("code")
        rows = [{"id": i, "error": err_code or f"HTTP_{resp.status_code}"} for i in ids]
    return rows


# ── Endpoint monitoring (menu tetap) ─────────────────────────────────────────

@router.get("/pending/")
async def list_pending(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="view")),
    module: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    s = _session(request)
    if s["branch_access"] != "all" and not s["branch"]:
        # Single-branch tanpa cabang utama → fail-closed (sama dengan branch_scope/resolve_branch).
        raise AppHTTPError(403, err("BRANCH_DENIED", "User tidak memiliki cabang utama"))
    # PROCESSING ikut tampil; approve tetap hanya untuk PENDING.
    params: dict = {"status": _PENDING_LIST_STATUSES, "page": page, "page_size": page_size}
    for key, val in (("module", module), ("entity_type", entity_type),
                     ("date_from", date_from), ("date_to", date_to)):
        if val:
            params[key] = val
    if s["branch"]:
        params["branch"] = s["branch"]
    params["branch_access"] = s["branch_access"]
    downstream = await get_api_python(f"{_BASE}/submissions/", params=params)
    return _repack_list(downstream)


@router.get("/entity-config/")
async def list_entity_config(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="view")),
    module: str | None = Query(default=None),
):
    params: dict = {"module": module} if module else {}
    downstream = await get_api_python(f"{_BASE}/entity-config/", params=params)
    return _relay(downstream)


@router.post("/submission/{submission_id}/approve")
async def approve_submission(
    submission_id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="edit")),
):
    s = _session(request)
    body = await _optional_body(request)
    notes = _notes(body, required=False)
    params = {**branch_scope(request), "authorizer_id": s["user_id"], "branch_access": s["branch_access"]}
    resp = await _send("POST", f"/submission/{_seg(submission_id)}/approve",
                       params=params, body={"notes": notes})
    await _audit(request, "authorization_approve", {
        "submission_ids": [submission_id], "results": _result_rows(resp, [submission_id]),
    })
    return _relay(resp)


@router.post("/submission/{submission_id}/reject")
async def reject_submission(
    submission_id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="edit")),
):
    s = _session(request)
    body = await _optional_body(request)
    notes = _notes(body, required=True)
    params = {**branch_scope(request), "authorizer_id": s["user_id"]}
    resp = await _send("POST", f"/submission/{_seg(submission_id)}/reject",
                       params=params, body={"notes": notes})
    await _audit(request, "authorization_reject", {
        "submission_ids": [submission_id], "results": _result_rows(resp, [submission_id]),
    })
    return _relay(resp)


@router.post("/bulk/approve")
async def bulk_approve(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="edit")),
):
    s = _session(request)
    body = await _json_body(request)
    ids = _ids(body)
    notes = _notes(body, required=False)
    params = {**branch_scope(request), "authorizer_id": s["user_id"], "branch_access": s["branch_access"]}
    resp = await _send("POST", "/bulk/approve", params=params, body={"ids": ids, "notes": notes})
    await _audit(request, "authorization_approve", {
        "submission_ids": ids, "results": _result_rows(resp, ids),
    })
    return _relay(resp)


@router.post("/bulk/reject")
async def bulk_reject(
    request: Request,
    _: str = Depends(require_menu(_MENU_MONITORING, action="edit")),
):
    s = _session(request)
    body = await _json_body(request)
    ids = _ids(body)
    notes = _notes(body, required=True)
    params = {**branch_scope(request), "authorizer_id": s["user_id"]}
    resp = await _send("POST", "/bulk/reject", params=params, body={"ids": ids, "notes": notes})
    await _audit(request, "authorization_reject", {
        "submission_ids": ids, "results": _result_rows(resp, ids),
    })
    return _relay(resp)


# ── Endpoint dinamis (menu entity) ───────────────────────────────────────────

@router.get("/my-submissions/")
async def my_submissions(
    request: Request,
    entity_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if entity_type:
        await _check_entity(request, entity_type, view=True)
    else:
        await require_menu(_MENU_HISTORY, action="view")(request)
    params: dict = {
        "submitted_by": _session(request)["user_id"],
        "page": page,
        "page_size": page_size,
    }
    for key, val in (("entity_type", entity_type), ("status", status),
                     ("date_from", date_from), ("date_to", date_to)):
        if val:
            params[key] = val
    downstream = await get_api_python(f"{_BASE}/submissions/", params=params)
    return _repack_list(downstream)


@router.get("/submission/{submission_id}")
async def get_submission(submission_id: int, request: Request):
    """Detail: otorisator (monitoring view) ATAU pembuat (view menu entity). Pre-check
    sebelum fetch; cek presisi per entity_type setelah fetch."""
    await _precheck_view(request)
    failure, data, content = await _fetch_detail(request, submission_id)
    if failure is not None:
        return failure
    if not await has_menu(request, _MENU_MONITORING, "view"):
        await _check_entity(request, data.get("entity_type"), view=True)
    return JSONResponse(status_code=200, content=content)


@router.post("/save-and-submit/")
async def save_and_submit(request: Request):
    """Simpan + submit: master data tidak pernah bypass → PENDING."""
    await _require_login(request)
    body = await _json_body(request)
    entity_type = body.get("entity_type")
    payload = body.get("payload")
    if not isinstance(payload, dict):
        raise _invalid("payload harus berupa objek")
    action = payload.get("action")
    await _check_entity(request, entity_type, action if isinstance(action, str) else "")

    clean_payload = _sanitize_payload(payload)
    forwarded: dict = {"entity_type": entity_type, "payload": clean_payload}
    if isinstance(body.get("module"), str):
        forwarded["module"] = body["module"]
    requested = body.get("branch_code") or clean_payload.get("branch_code")
    params = {
        "user_id": _session(request)["user_id"],
        "branch_code": resolve_branch(request, requested if isinstance(requested, str) else None),
    }
    resp = await _send("POST", "/save-and-submit/", params=params, body=forwarded)
    if resp.status_code in (200, 201):
        data: Any = None
        try:
            data = (resp.json() or {}).get("data")
        except ValueError:
            pass
        data = data if isinstance(data, dict) else {}
        await _audit(request, "authorization_submit", {
            "entity_type": entity_type,
            "action": action,
            "submission_id": data.get("submission_id", data.get("id")),
            "status": data.get("status"),
        })
    return _relay(resp)


@router.put("/save-and-submit/{submission_id}")
async def update_and_submit(submission_id: int, request: Request):
    """Revisi submission REJECTED/DRAFT. Aksi baru wajib sama dengan aksi tersimpan, dan
    pembuat harus berhak atas aksi itu (kepemilikan dicek api-python)."""
    await _precheck_entity_write(request)
    failure, data, _c = await _fetch_detail(request, submission_id)
    if failure is not None:
        return failure
    entity_type = data.get("entity_type")
    old_action = _stored_action(data)
    await _check_entity(request, entity_type, old_action)

    body = await _json_body(request)
    payload = body.get("payload")
    if not isinstance(payload, dict):
        raise _invalid("payload harus berupa objek")
    new_action = payload.get("action")
    new_action = new_action if isinstance(new_action, str) else ""
    await _check_entity(request, entity_type, new_action)
    if new_action != old_action:
        raise _invalid("payload.action tidak boleh diubah")

    params = {**branch_scope(request), "user_id": _session(request)["user_id"]}
    resp = await _send("PUT", f"/save-and-submit/{_seg(submission_id)}",
                       params=params, body={"payload": _sanitize_payload(payload)})
    if resp.status_code in (200, 201):
        try:
            rdata = (resp.json() or {}).get("data")
        except ValueError:
            rdata = None
        rdata = rdata if isinstance(rdata, dict) else {}
        await _audit(request, "authorization_submit", {
            "entity_type": entity_type,
            "action": new_action,
            "submission_id": submission_id,
            "status": rdata.get("status"),
        })
    return _relay(resp)


@router.delete("/submission/{submission_id}")
async def delete_submission(submission_id: int, request: Request):
    """Hapus draft/rejected milik sendiri (kepemilikan dicek api-python)."""
    await _precheck_entity_write(request)
    failure, data, _c = await _fetch_detail(request, submission_id)
    if failure is not None:
        return failure
    await _check_entity(request, data.get("entity_type"), _stored_action(data))
    params = {**branch_scope(request), "user_id": _session(request)["user_id"]}
    resp = await _send("DELETE", f"/submission/{_seg(submission_id)}", params=params)
    return _relay(resp)
