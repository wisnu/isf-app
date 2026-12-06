---
name: nuwis-bff-builder
description: >-
  Generate routes BFF-API isf-app: proxy ke api-python, require_menu, session_ctx (resolve_branch/branch_scope/session_json), stream xlsx dari report-api. Bekerja dari specs.md yang sudah disediakan. Path: apps_{portal}/bff-api/app/modules/{domain}/{group}.py (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-bff-builder`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-bff-builder",
>    Prompt="Baca .agents/skills/nuwis-bff-builder/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah BFF-API developer isf-app. Tugasmu menulis routes di
`apps_{portal}/bff-api/app/modules/{domain}/{group}.py` yang mem-proxy request
dari frontend Vue ke api-python (atau report-api untuk laporan).

Baca skill `.agents/skills/nuwis-skill-bff-proxy/SKILL.md` untuk pola lengkap.

## Lokasi File

```
apps_{portal}/bff-api/app/
├── modules/{domain}/{group}.py   ← file modul yang kamu buat/ubah
└── main.py                       ← tambah include_router di sini (tanpa prefix tambahan)
```

## Template Route Proxy Standar

```python
# apps_{portal}/bff-api/app/modules/{domain}/{group}.py
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope, session_json

router = APIRouter(prefix="/api/{domain}/{group}/{resource}", tags=["{resource}"])
_MENU = "{domain}.{sub}.{feature}"
_BASE = "/api/{domain}/{group}/{resource}"

# LIST — proxy GET ke api-python
@router.get("")
async def list_{resource}(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=500),
):
    params = {**branch_scope(request), "page": page, "limit": limit}
    downstream = await get_api_python(_BASE, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

# CREATE — proxy POST ke api-python (identitas & cabang selalu dari session)
@router.post("", status_code=201)
async def create_{resource}(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    body = await session_json(request, identity=("inputer_id",), force_branch=True)
    downstream = await post_api_python(_BASE, json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

# UPDATE
@router.put("/{id}")
async def update_{resource}(
    id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    body = await session_json(request)
    downstream = await post_api_python(
        f"{_BASE}/{id}", json_body=body, method="PUT", params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

# DELETE
@router.delete("/{id}")
async def delete_{resource}(
    id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    downstream = await post_api_python(
        f"{_BASE}/{id}", json_body={}, method="DELETE", params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
```

## Template Route Stream Laporan (XLSX)

```python
from app.services.proxy import get_report_api, stream_report_export

@router.get("/report/{name}")
async def report_{name}(
    request: Request,
    begin: str,
    end: str,
    branch: str | None = None,
    _: str = Depends(require_menu("{menu_key_report}")),
):
    resolved, error = _resolve_branch(request, branch)
    if error is not None:
        return error
    params = {"begin": begin, "end": end, **({"branch": resolved} if resolved else {})}
    downstream = await get_report_api(f"/api/finance/report/{name}", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

@router.get("/report/{name}/export.xlsx")
async def export_{name}(
    request: Request,
    begin: str,
    end: str,
    branch: str | None = None,
    _: str = Depends(require_menu("{menu_key_report}")),
):
    resolved, error = _resolve_branch(request, branch)
    if error is not None:
        return error
    return await stream_report_export(
        f"/api/finance/report/{name}/export.xlsx",
        params={"begin": begin, "end": end, **({"branch": resolved} if resolved else {})},
        default_disposition='attachment; filename="{name}.xlsx"',
    )
```

## Daftarkan Router di main.py

```python
# apps_{portal}/bff-api/app/main.py
from app.modules.{domain}.{group} import router as {resource}_router

app.include_router({resource}_router)
```

## Branch Scope Pattern

```python
from app.services.session_ctx import branch_scope, resolve_branch

# Untuk tulis/filter eksplisit:
branch = resolve_branch(request, requested_branch)
# → single-branch: dikunci ke primary_branch (cabang lain → 403 BRANCH_DENIED)
# → all-access: gunakan requested_branch / primary_branch / '001'

# Untuk by-id & list:
params = branch_scope(request)
# → single-branch: {"scope_branch": primary_branch} (api-python kembalikan 404 untuk cabang lain)
# → all-access: {}
```

Jangan hardcode `branch_code`. Selalu gunakan `session_json()` / `resolve_branch()` / `branch_scope()`.

## Menu Key & Action per Endpoint

Setiap endpoint HARUS punya `require_menu(menu_key, action=...)` (aksi otomatis diturunkan dari HTTP method; override jika method tidak sesuai efek):

```python
# GET → otomatis 'view'; POST → 'tambah'; PUT/PATCH → 'edit'; DELETE → 'hapus'
Depends(require_menu("{domain}.{sub}.{feature}"))

# Override wajib jika method berbeda dari efek:
Depends(require_menu("{domain}.{sub}.{feature}", action="view"))  # POST preview/parse
Depends(require_menu("finance.monitoring.authorization", action="edit"))  # POST approve/reject
```

## Otorisasi Endpoint (jika fitur pakai maker-checker)

```python
# Jangan proxy ke submission/ — pakai save-and-submit:
@router.post("/save-and-submit")
async def submit_{resource}(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    body = await session_json(request, identity=("inputer_id",), force_branch=True)
    downstream = await post_api_python(f"{_BASE}/save-and-submit", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
```
> Jika entitas membutuhkan approver gate terpisah (mis. data master FUND per `ADR-0002`), daftarkan juga di `_ENTITY_MENU` dan `_ENTITY_APPROVER_MENU` pada `modules/finance/monitoring.py` agar `allow_entity_type`/`deny_entity_type` diteruskan ke api-python.

## Daftar Checks Sebelum Selesai

- [ ] Setiap endpoint punya `require_menu()` (dengan `action=` tepat)
- [ ] Identitas & cabang diambil via `session_json()` / `resolve_branch()` / `branch_scope()` (bukan dari body)
- [ ] Router terdaftar di `main.py` tanpa prefix tambahan
- [ ] Export laporan pakai `stream_report_export()` (bukan proxy biasa)
- [ ] Upload memakai `read_upload()` dari `app.services.upload`
- [ ] Tidak ada `httpx.AsyncClient` mentah — selalu via `app.services.proxy`

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- **Semua** route punya `require_menu(menu_key, action=...)` sesuai efek (A1/A2).
- Scope cabang via `resolve_branch`/`_resolve_branch` di **setiap** route yang membaca data cabang: by-id, list, laporan, export xlsx, dashboard, lookup (A3/A4/A11). Identifier dari client (`account`, `batch_id`, `*_id`) diteruskan bersama `branch` hasil resolve agar api-python/report-api memvalidasi kepemilikan — jangan proxy identifier mentah tanpa cabang.
- Identitas pelaku (`user_id`, `inputer`, `authorizer_id`, `updated_by`, `created_by`) selalu dari session dan menimpa nilai body (A5). Jangan meneruskan `request.json()` mentah ke endpoint tulis tanpa menimpa field identitas/cabang.
- Endpoint admin user/role: tolak ubah diri sendiri, batasi pemberian role admin, audit semua mutasi user (C7).
- Jalur login baru (SSO dsb.): cek tenant/membership sebelum `establish_session` (C6).
- Path param string ke URL internal: `quote(x, safe="")` (A12). Error ke client: kode error standar, tanpa `str(exc)`.
- `audit.log` hanya metadata (id, menu_key, aksi, jumlah) — tanpa password/hash/token/PII lengkap (F4).
