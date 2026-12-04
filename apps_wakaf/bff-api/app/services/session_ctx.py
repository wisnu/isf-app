"""Konteks session untuk route tulis: identitas user + branch.

SATU tempat untuk aturan "jangan percaya body client":

- `session_user_id(request)`   → user_id dari session (bukan dari body).
- `resolve_branch(request, requested)` → branch efektif:
    * `branch_access='all'`  → branch yang diminta (atau primary_branch / '001').
    * selain itu (single)     → dikunci ke `primary_branch`; meminta branch lain
                                → 403 `BRANCH_DENIED`.
- `apply_session(request, body, ...)` → menimpa field identitas di body
  (`created_by`, `updated_by`, `user_id`, `inputer_id`, ...) dengan user session
  dan me-resolve `branch_code`.

Semua error di-raise sebagai `AppHTTPError` sehingga envelope konsisten
`{"error": {...}, "meta": {...}}`.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from fastapi import Request

from app.services.auth import AppHTTPError
from app.shared.response import err

DEFAULT_BRANCH = "001"

# Field identitas yang — jika ada di body — SELALU ditimpa dengan user session.
IDENTITY_FIELDS: frozenset[str] = frozenset({
    "created_by",
    "updated_by",
    "deleted_by",
    "user_id",
    "inputer_id",
    "inputer",
    "user_input",
    "user_update",
    "upload_user",
    "authorized_user",
    "authorizer_id",
    "approved_by",
    "submitted_by",
    "posted_by",
})


def session_user_id(request: Request) -> str:
    user_id = request.session.get("user_id")
    if not user_id:
        raise AppHTTPError(401, err("UNAUTHORIZED", "Not authenticated"))
    return str(user_id)


def resolve_branch(
    request: Request,
    requested: str | None = None,
    *,
    default: str = DEFAULT_BRANCH,
) -> str:
    """Branch efektif untuk operasi tulis.

    single-access: hanya `primary_branch`; request ke branch lain → 403.
    all-access   : branch yang diminta, fallback primary_branch → `default`.
    """
    req = (str(requested).strip() if requested is not None else "")
    primary = (request.session.get("primary_branch") or "").strip()
    if request.session.get("branch_access", "single") == "all":
        return req or primary or default
    if not primary:
        raise AppHTTPError(
            403, err("BRANCH_DENIED", "User tidak memiliki cabang utama")
        )
    if req and req != primary:
        raise AppHTTPError(
            403, err("BRANCH_DENIED", f"Akses ke cabang '{req}' tidak diizinkan")
        )
    return primary


def apply_session(
    request: Request,
    body: Any,
    *,
    identity: Iterable[str] = (),
    branch_field: str | None = "branch_code",
    force_branch: bool = False,
) -> dict:
    """Timpa identitas & branch di `body` dengan nilai dari session (in-place + return).

    - Semua key di `IDENTITY_FIELDS` yang ADA di body ditimpa user_id session.
    - Key di `identity` SELALU di-set (dipakai downstream walau client tidak kirim).
    - `branch_field` di-resolve via `resolve_branch` jika ada di body atau
      `force_branch=True` (create). Update tanpa branch di body tidak disentuh.
    """
    if not isinstance(body, dict):
        raise AppHTTPError(
            422, err("VALIDATION_ERROR", "Body harus berupa objek JSON")
        )
    user_id = session_user_id(request)
    for key in IDENTITY_FIELDS:
        if key in body:
            body[key] = user_id
    for key in identity:
        body[key] = user_id
    if branch_field and (force_branch or branch_field in body):
        body[branch_field] = resolve_branch(request, body.get(branch_field))
    return body


async def session_json(
    request: Request,
    *,
    identity: Iterable[str] = (),
    branch_field: str | None = "branch_code",
    force_branch: bool = False,
) -> dict:
    """Baca JSON body request lalu `apply_session`."""
    try:
        body = await request.json()
    except ValueError:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body JSON tidak valid"))
    return apply_session(
        request,
        body,
        identity=identity,
        branch_field=branch_field,
        force_branch=force_branch,
    )


# ── Scoping baca/ubah by-id (S1) ──────────────────────────────────────────────
# Nama query param yang dikirim BFF ke api-python untuk membatasi akses by-id.
SCOPE_PARAM = "scope_branch"


def branch_scope(request: Request) -> dict[str, str]:
    """Query params scope branch untuk route by-id (GET/PUT/PATCH/DELETE `/{id}`).

    - single-access → `{"scope_branch": primary_branch}` (api-python memfilter;
      data cabang lain → 404).
    - all-access    → `{}` (tanpa filter).
    Gabungkan dengan params lain: `params={**branch_scope(request), ...}`.
    """
    session_user_id(request)
    if request.session.get("branch_access", "single") == "all":
        return {}
    primary = (request.session.get("primary_branch") or "").strip()
    if not primary:
        raise AppHTTPError(
            403, err("BRANCH_DENIED", "User tidak memiliki cabang utama")
        )
    return {SCOPE_PARAM: primary}
