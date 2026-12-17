---
name: nuwis-skill-bff-proxy
description: >-
  Pola route BFF-API isf-app (require_menu(menu_key, action), session_ctx, proxy internal_client ke api-python/report-api, CSRF, read_upload, stream_report_export, naming English). Gunakan sebelum menulis atau mengubah apps_{portal}/bff-api/app/modules/.
---

# Skill: nuwis-skill-bff-proxy
## Pola BFF-API Routes untuk isf-app

---

## Naming Convention — Bahasa Inggris (WAJIB)

BFF adalah permukaan kontrak ke frontend → semua **English**.

- **Prefix & route path**: domain-grouped English kebab-case → `prefix='/api/finance/transaction/fund-collection'`, `@fund_collection_router.get('/lookup/account')`. JANGAN `/penghimpunan`, `/lookup/rekening`, `/transaksi-umum`.
- **Downstream path** ke api-python harus cocok persis dengan prefix English api-python → `get_api_python('/api/finance/transaction/fund-collection/...')`. JANGAN `/api/transaksi/...` atau `/api/fund-collection/...` (tanpa domain prefix).
- **URL scheme**: `/api/{domain}/{group}/{resource}` — contoh: `/api/finance/master/coa`, `/api/finance/transaction/fund-collection`, `/api/finance/monitoring/authorization`.
- **Query param & JSON field**: English snake_case (`date`, `month`, `year`, `account_no`) — JANGAN `tanggal`, `bulan`, `tahun`.
- **File module**: `modules/finance/master.py` (grup entity), `modules/finance/transaction.py` — BUKAN satu file per entity.
- **BEKU**: nilai `entity_type` di payload otorisasi (`'penghimpunan'`, `'budget_owner'`, …) dan `menu_key` (`finance.transactions.fund_collection`) — sudah disepakati English/kode, jangan ubah.
- Bahasa Indonesia hanya di pesan error & komentar.

> Glossary: `docs/todos/2026-06-20-002-refactor-naming-english/glossary.md`

---

## Peran BFF dalam isf-app

```
Vue (browser) → BFF-API (:7000/:7001) → api-python (:8000/:8001)
                                       → report-api (:8010/:8011)
```

BFF bertanggung jawab:
1. **Auth + RBAC menu**: session cookie → `require_menu(menu_key, action)` (aksi dari HTTP method).
2. **Jangan percaya body client**: identitas (`created_by`, `inputer_id`, …) & cabang SELALU dari session
   lewat `app/services/session_ctx.py` (`session_json`, `resolve_branch`, `branch_scope`).
3. **Proxy internal**: SEMUA panggilan ke api-python/report-api lewat helper `app/services/proxy.py`
   (`internal_client()` → header `X-Internal-Token` + `X-Request-ID`). Jangan `httpx.AsyncClient(` mentah.
4. **Batas keamanan lain**: CSRF header wajib untuk mutasi, upload via `read_upload`, export via
   `stream_report_export`.

Vue **tidak pernah** memanggil api-python atau report-api langsung.

---

## `require_menu(menu_key, action=None)` — RBAC menu + aksi

```python
from app.services.auth import require_menu, require_any_menu

@router.get("/accounts")                       # GET    → action 'view'
async def list_accounts(request: Request, _: str = Depends(require_menu("finance.coa"))): ...

@router.post("/accounts")                      # POST   → 'tambah'
@router.put("/accounts/{account_no}")          # PUT/PATCH → 'edit'
@router.delete("/accounts/{account_no}")       # DELETE → 'hapus'
```

- Aksi valid: `view`, `tambah`, `edit`, `hapus`, `detail`. Tanpa `action=` → diturunkan dari method
  (`METHOD_ACTION` di `services/auth.py`; method tak dikenal → `edit`, fail-closed).
- **Override wajib** bila method tidak mencerminkan aksinya:
  ```python
  # POST read-only (preview/parse/search) → view
  _: str = Depends(require_menu("finance.upload.zis_multi_bank", action="view"))
  # POST approve/reject/repost → edit
  _: str = Depends(require_menu("finance.monitoring.authorization", action="edit"))
  ```
- Widget/endpoint yang dipakai beberapa halaman: `require_any_menu("dashboard.overview", "dashboard.finance", action="view")`.
- Dependency mengembalikan `user_id` session; 401 `UNAUTHORIZED` bila belum login, 403 `MENU_DENIED`
  (+ audit `menu_denied`) bila role tak punya aksi tsb.
- Menu+aksi dibaca **live** dari `isf_auth.role_menu_permission` untuk `session["roles"]` (cache per proses,
  diinvalidasi lintas worker via `isf_auth.menu_cache_version`). Jangan cek `if menu_key in session["menus"]`.
- `menu_key` harus terdaftar di `shared/constants/menu-keys.ts` (FE) + seed `role_menu_permission`.

---

## `session_ctx` — identitas & cabang dari session

```python
from app.services.session_ctx import branch_scope, resolve_branch, session_json, session_user_id
```

| Helper | Kapan | Perilaku |
|---|---|---|
| `await session_json(request, *, identity=(), branch_field="branch_code", force_branch=False)` | Body JSON route tulis | Baca JSON; field identitas yang ada di body (`IDENTITY_FIELDS`: `created_by`, `updated_by`, `user_id`, `inputer_id`, `submitted_by`, …) ditimpa user session; `identity=('inputer_id',)` memaksa set; `branch_code` di-resolve (create: `force_branch=True`). Body bukan objek → 422 |
| `resolve_branch(request, requested)` | Branch efektif untuk tulis/filter | `branch_access='all'` → yang diminta / primary / `'001'`; single → dikunci `primary_branch`, cabang lain → 403 `BRANCH_DENIED` |
| `branch_scope(request)` | Route **by-id** (GET/PUT/PATCH/DELETE `/{id}`, POST `/{id}/...`) dan list | single → `{"scope_branch": primary}` (api-python memfilter, cabang lain = 404); all → `{}` |
| `session_user_id(request)` | Butuh user id saja | 401 bila tidak ada |

Semua error di-raise sebagai `AppHTTPError` → envelope standar `{"error": {...}, "meta": {...}}`.

```python
@router.post("/save-and-submit")
async def create_amil_income(request: Request, _: str = Depends(require_menu(_MENU))):
    body = await session_json(request, identity=("inputer_id",), force_branch=True)
    downstream = await post_api_python(f"{_BASE}/save-and-submit", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

@router.get("/{transaction_id}")
async def get_detail(transaction_id: int, request: Request, _: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_BASE}/{transaction_id}", params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

@router.put("/{transaction_id}")
async def update(transaction_id: int, request: Request, _: str = Depends(require_menu(_MENU))):
    body = await session_json(request)
    downstream = await post_api_python(
        f"{_BASE}/{transaction_id}", json_body=body, method="PUT", params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
```

Finance by-id juga bisa memakai `modules/finance/_forward.py` (`scoped_params`, `forward_scoped`).
Laporan finance memakai `_resolve_branch(request, branch)` lokal di `modules/finance/reports.py`
(`''`/`ALL` = semua cabang hanya untuk all-access).

---

## Proxy internal — `app/services/proxy.py`

| Helper | Tujuan |
|---|---|
| `get_api_python(path, params=None)` | GET JSON ke api-python (timeout 10 dtk) |
| `post_api_python(path, *, json_body, method="POST", params=None)` | POST/PUT/PATCH/DELETE JSON; `params=` untuk `scope_branch` (jangan rakit query manual) |
| `post_multipart_api_python(path, *, data, file_content, filename, content_type)` | Upload ke api-python |
| `get_report_api(path, params=None)` | GET JSON ke report-api (timeout 30 dtk) |
| `stream_report_export(path, params=None, *, default_disposition=...)` | Export xlsx report-api sebagai `StreamingResponse` (tidak dimuat penuh); error JSON upstream diteruskan; non-JSON → `UPSTREAM_ERROR` |
| `stream_api_python(path, params=None)` | Export biner dari api-python (belum streaming) |
| `internal_client(timeout=...)` | Factory `httpx.AsyncClient` bila butuh request khusus — **satu-satunya** cara membuat client internal |

`internal_client()` selalu menambah `X-Internal-Token` (env `INTERNAL_API_TOKEN`; wajib ≥ 16 karakter di
production, startup gagal tanpa itu) dan meneruskan `X-Request-ID`. api-python & report-api menolak (401)
request tanpa token valid kecuali `/health`/`/ready`. Jangan pakai `internal_client` untuk URL eksternal
(mis. Google OAuth).

---

## CSRF & CORS

- `app/shared/csrf.py`: POST/PUT/PATCH/DELETE ke `/api/*` tanpa header `X-Requested-With: XMLHttpRequest`
  → 403 `CSRF_REJECTED`. GET/HEAD/OPTIONS & `/health` bebas.
- FE `shared/api/client.ts` sudah mengirim header ini; script E2E: source `testing/api-e2e/_internal-token.sh`.
- Test BFF: `TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"})` (fixture `client` di conftest).
- CORS dibatasi: methods GET/POST/PUT/PATCH/DELETE/OPTIONS, headers Content-Type/X-Requested-With/X-Request-ID.
  Header custom baru → tambahkan di `create_app`.

---

## Upload — `read_upload`

```python
from app.services.upload import EXCEL_EXT, read_upload

@router.post("/upload/fund-collection/parse")
async def parse(request: Request, file: UploadFile = File(...),
                _: str = Depends(require_menu(_UPLOAD_MENU, action="view"))):   # parse = read-only
    data = await read_upload(file, allowed_ext=EXCEL_EXT)   # batas settings.upload_max_bytes (10 MB)
    downstream = await post_multipart_api_python(
        "/api/finance/upload/fund-collection/parse",
        data={"branch_code": resolve_branch(request)},
        file_content=data, filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
```

`read_upload` memvalidasi ekstensi + MIME + signature file, membaca per-chunk: terlalu besar → 413
`PAYLOAD_TOO_LARGE`, tipe salah → 415 `UNSUPPORTED_MEDIA_TYPE`, kosong → 422. Jangan `await file.read()` langsung.

---

## Struktur File

```
apps_{portal}/bff-api/app/
├── modules/
│   ├── core/            ← auth.py, auth_google.py, tenants.py
│   ├── finance/
│   │   ├── master.py        ← coa_router, bank_router, petty_cash_router, parameter_router
│   │   ├── budget.py
│   │   ├── transaction.py   ← router per transaksi (fund_collection, amil_income, ...)
│   │   ├── upload.py
│   │   ├── inquiry.py
│   │   ├── monitoring.py    ← authorization (otorisasi)
│   │   ├── reports.py       ← report-api + _resolve_branch
│   │   ├── dashboard.py
│   │   └── _forward.py      ← scoped_params / forward_scoped
│   ├── distribution/ fundraising/ generalaffair/   (zakat)
│   └── appadmin/admin.py    ← role-menu-permission, branch, users
├── services/
│   ├── auth.py          ← require_menu, require_any_menu, current_user_id_or_401, AppHTTPError
│   ├── session_ctx.py   ← session_json, resolve_branch, branch_scope, session_user_id
│   ├── proxy.py         ← internal_client + helper get/post/stream
│   ├── upload.py        ← read_upload
│   └── identity_client.py
├── shared/              ← csrf.py, errors.py, request_id.py, response.py (ok/err), config.py
└── main.py              ← create_app(): middleware + include_router semua modul
```

Satu group file bisa punya beberapa named router dengan prefix penuh; `main.py` meng-include tanpa prefix tambahan:
```python
from app.modules.finance.master import coa_router, bank_router
app.include_router(coa_router)   # /api/finance/master/coa/...
```

---

## Template Router

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope, session_json

router = APIRouter(prefix="/api/finance/master/{resource}", tags=["{resource}"])
_MENU = "finance.{resource}"
_BASE = "/api/finance/master/{resource}"


@router.get("/accounts")
async def list_items(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params = {**branch_scope(request), "page": page, "page_size": page_size}
    if search:
        params["search"] = search
    downstream = await get_api_python(f"{_BASE}/accounts", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/accounts", status_code=201)
async def create_item(request: Request, _: str = Depends(require_menu(_MENU))):
    body = await session_json(request, identity=("created_by",), force_branch=True)
    downstream = await post_api_python(f"{_BASE}/accounts", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.delete("/accounts/{account_no}")
async def delete_item(account_no: str, request: Request, _: str = Depends(require_menu(_MENU))):
    downstream = await post_api_python(
        f"{_BASE}/accounts/{account_no}", json_body={}, method="DELETE", params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
```

---

## Laporan (report-api) — preview + export

```python
from app.services.proxy import get_report_api, stream_report_export

@router.get("/journal-daily")
async def journal_daily(request: Request, begin: str, end: str, branch: str | None = None,
                        _: str = Depends(require_menu("finance.reports.daily_journal"))):
    resolved, error = _resolve_branch(request, branch)
    if error is not None:
        return error
    params = {"begin": begin, "end": end, **({"branch": resolved} if resolved else {})}
    downstream = await get_report_api("/api/finance/report/journal-daily", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

@router.get("/journal-daily/export.xlsx")
async def journal_daily_export(request: Request, begin: str, end: str, branch: str | None = None,
                               _: str = Depends(require_menu("finance.reports.daily_journal"))):
    resolved, error = _resolve_branch(request, branch)
    if error is not None:
        return error
    return await stream_report_export(
        "/api/finance/report/journal-daily/export.xlsx",
        params={"begin": begin, "end": end, **({"branch": resolved} if resolved else {})},
        default_disposition='attachment; filename="jurnal-harian.xlsx"',
    )
```

Path report-api zakat & wakaf: `/api/finance/{report,dashboard}/*` (wakaf: `test_bff_path_parity.py` di report-api
membandingkan path BFF dengan `app.openapi()`).

---

## Otorisasi Pattern (maker-checker)

```python
# JANGAN proxy ke .../submission/ (status DRAFT, tidak muncul di Otorisasi).
# BENAR: save-and-submit (langsung PENDING / AUTHORIZED bila ≤ limit).
@router.post("/save-and-submit")
async def submit(request: Request, _: str = Depends(require_menu(_MENU))):
    body = await session_json(request, identity=("inputer_id",), force_branch=True)
    downstream = await post_api_python(f"{_BASE}/save-and-submit", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

# Approve/tolak = POST tapi aksi 'edit':
@router.post("/submission/{submission_id}/approve")
async def approve(submission_id: int, request: Request,
                  _: str = Depends(require_menu("finance.monitoring.authorization", action="edit"))):
    ...
```

### Registry Menu & Approver Gate per-Entity (`ADR-0001` & `ADR-0002`)
- **`_ENTITY_MENU`** (`modules/finance/monitoring.py`):
  - **Zakat**: memetakan `entity_type` → parent menu key (aksi diturunkan dari `payload.action`).
  - **Wakaf**: memetakan `(entity_type, payload.action)` → `(sub-key, action)`, mis. `("budget_owner", "create") → ("finance.parameter.budget_owner.create", "tambah")`. Entity/aksi tak dikenal → **403 fail-closed**.
- **`_ENTITY_APPROVER_MENU`** (gate approver terpisah untuk entity sensitif/PII seperti `donor_individual`, `donor_corporate` → `fundraising.approval.master` untuk `SPVPHP`, atau `collection_target` → `fundraising.approval.target` untuk `SPVADM`):
  - Gate simetris meneruskan `allow_entity_type` (untuk approver khusus entity tanpa `finance.monitoring.authorization:edit`) atau `deny_entity_type` (untuk approver finance yang tidak punya menu approver entity tsb.) ke api-python, serta memfilter daftar pending/detail agar PII tidak bocor.
- **Route tulis domain** (contoh `POST/PUT /api/fundraising/donors`): buang key reserved dari body client, injeksikan identitas & cabang dari session/DB, forward ke `save-and-submit`, dan kembalikan **202** `{submission_id, status}`.

---

## Error Responses

| Code | HTTP | Sumber |
|---|---|---|
| `UNAUTHORIZED` | 401 | Belum login / session kedaluwarsa (`current_user_id_or_401`) |
| `MENU_DENIED` | 403 | `require_menu` — role tak punya aksi untuk menu |
| `BRANCH_DENIED` | 403 | `resolve_branch`/`branch_scope` — user single-branch minta cabang lain / tanpa cabang utama |
| `CSRF_REJECTED` | 403 | Mutasi tanpa `X-Requested-With` |
| `VALIDATION_ERROR` | 422 | Body tidak valid (BFF / api-python) |
| `PAYLOAD_TOO_LARGE` / `UNSUPPORTED_MEDIA_TYPE` | 413 / 415 | `read_upload` |
| `NOT_FOUND` | 404 | Data tidak ada **atau** di luar `scope_branch` |
| `UPSTREAM_ERROR` / `UPSTREAM_TIMEOUT` | 502 / 504 | Downstream gagal/non-JSON |

Error tak tertangani → handler global (`shared/errors.py`): pesan generik + `request_id`, detail hanya di log.
Kode lama `MENU_FORBIDDEN`/`BRANCH_FORBIDDEN`/`NO_BRANCH` sudah tidak dipakai.

---

## Test BFF

- Fixture `client` (CSRF header terpasang) + `mock_identity` (profil identity palsu) + `grant_menus(role, *menu_keys, actions=("view",))`
  untuk mengisi `isf_auth.role_menu_permission` di DB test.
- Login palsu tanpa password flow: `establish_session` (lihat `tests/test_branch_scoping_distribution.py`).
- Patch proxy di modul pemakai: `monkeypatch.setattr(master_mod, "get_api_python", fake)`.
