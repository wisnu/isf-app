---
name: nuwis-skill-fastapi-isf
description: >-
  Pola FastAPI untuk modul api-python / report-api isf-app (router, service, schema, naming English, query DB, scope_branch, safe_error, require_actor). Gunakan sebelum menulis atau mengubah modul di apps_{portal}/api-python/app/modules/.
---

# Skill: nuwis-skill-fastapi-isf
## Pola FastAPI untuk api-python isf-app

Skill ini mencakup pola spesifik proyek untuk modul di `apps_{portal}/api-python/app/modules/`.

---

## Naming Convention — Bahasa Inggris (WAJIB)

Semua identifier publik **English**; Bahasa Indonesia hanya untuk teks UI/pesan/komentar.

- **URL path**: English kebab-case → `/fund-collection`, `/cash-advance`, `/inter-account-transfer`. JANGAN `/penghimpunan`, `/transaksi/uang-muka`.
- **Python** (folder/file/fungsi/class/var): English snake_case → `fund_collection_service.py`, `def list_receivable()`, `class FundCollectionCreate`. JANGAN `penghimpunan_service.py`, `def list_piutang()`.
- **JSON field** (request & response): English snake_case → `account_no`, `transaction_date`, `description`.
- **Kolom DB legacy berbahasa Indonesia**: JANGAN rename kolom. **Alias di SELECT**: `SELECT no_rekening AS account_no, tanggal AS date, valuta_code AS currency_code`. Sisi WHERE/ORDER/INSERT tetap pakai nama kolom asli.
- **BEKU — jangan diterjemahkan**: nilai `entity_type` (`penghimpunan`, `penyaluran`, `piutang`, …), kode `transactioncode` (SD001/DD001/KK/EAR/PEAR/TI/GT/CI), istilah Islam (`ashnaf`, `zakat_fitrah`, `infaq`, `wakaf`, `qurban`, `amil`).
- **Bahasa Indonesia BOLEH** hanya di: `raise HTTPException(..., detail="...")`, komentar, nama file export `.xlsx`.

> Glossary lengkap Indonesia→English: `docs/todos/2026-06-20-002-refactor-naming-english/glossary.md`

---

## Struktur Modul Standar

Modul diorganisasi berdasarkan domain → grup → entity:

```
apps_{portal}/api-python/app/modules/
├── finance/
│   ├── master/
│   │   ├── coa/
│   │   │   ├── __init__.py
│   │   │   ├── router.py      ← FastAPI endpoints
│   │   │   ├── service.py     ← business logic + asyncpg queries
│   │   │   ├── schema.py      ← Pydantic v2 models
│   │   │   └── export.py      ← (opsional) xlsx export
│   │   ├── bank/
│   │   ├── petty_cash/
│   │   └── parameter/
│   ├── budget/
│   │   ├── router.py
│   │   ├── service.py
│   │   └── schema.py
│   ├── transaction/
│   │   ├── _shared/           ← commit.py, parse.py, template.py, repository.py
│   │   ├── fund_collection/   ← router.py, service.py, schema.py, repo.py
│   │   ├── fund_distribution/
│   │   ├── amil_income/
│   │   ├── amil_expense/
│   │   ├── cash_advance/
│   │   └── ...
│   ├── upload/
│   │   ├── collection/        ← batch upload
│   │   └── hc_zis/
│   ├── inquiry/
│   │   └── transaction_history/
│   └── monitoring/
│       └── authorization/
├── appadmin/
│   ├── router.py
│   ├── service.py
│   ├── schema.py
│   └── identity/
└── fundraising/
    └── donors/

```

**File naming**: short names (`router.py`, `service.py`, `schema.py`, `repo.py`) — BUKAN `fund_collection_router.py` lagi. Prefix entity ada di folder name.

**Router prefix**: tidak mengandung `/api` — `main.py` yang menambahkan:
```python
# main.py
app.include_router(coa_router, prefix="/api")
# router prefix = /finance/master/coa → full path = /api/finance/master/coa
```

---

## router.py — Pola Standar

> ⚠️ **CRITICAL**: api-python TIDAK memiliki `app.core`. Jangan import dari `app.core.auth`,
> `app.core.db`, atau `app.core.response`. Auth/menu guard hanya ada di BFF-API layer.
> api-python adalah internal service — koneksi DB via `get_pool().acquire()` dari `app.shared.db`.

```python
# apps_{portal}/api-python/app/modules/finance/master/coa/router.py  (contoh)
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from app.shared.actor import require_actor
from app.shared.db import get_pool
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch
from . import service   # dari folder yang sama (finance/master/coa/service.py)
from .schema import CoaCreate, CoaUpdate

# Prefix WITHOUT /api — main.py adds prefix="/api" via include_router()
router = APIRouter(prefix="/finance/master/coa", tags=["coa"])

@router.get("/accounts")
async def list_coa(
    page: int = 1,
    limit: int = 25,
    search: str = "",
    branch_code: str = "",
):
    async with get_pool().acquire() as db:
        rows, total = await service.list_{resource}(db, page=page, limit=limit, search=search, branch_code=branch_code)
    return ok({
        "rows": rows,
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": -(-total // limit) if total else 0}
    })

@router.get("/{id}")
async def get_{resource}(id: int, scope_branch: ScopeBranch = None):
    # scope_branch diisi BFF (branch_scope) untuk user single-branch → data cabang lain = 404
    async with get_pool().acquire() as db:
        row = await service.get_{resource}_by_id(db, id, scope_branch=scope_branch)
    if not row:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok(row)

@router.post("")
async def create_{resource}(payload: schema.Create{Resource}):
    # Identitas & branch SUDAH ditimpa BFF dari session (session_json) → api-python
    # tidak punya session; ambil dari payload dan WAJIBKAN (tanpa fallback 'SYSTEM').
    user_id = require_actor(payload.inputer_id, "inputer_id")   # kosong → 400 VALIDATION_ERROR

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc
    result = await otorisasi_svc.save_and_submit(
        entity_type='{resource}',
        module='{menu_key}',
        payload=payload.model_dump(),
        user_id=user_id,
        branch_code=payload.branch_code,
    )
    return ok(result)

@router.put("/{id}")
async def update_{resource}(id: int, payload: schema.Update{Resource}, scope_branch: ScopeBranch = None):
    try:
        async with get_pool().acquire() as db:
            result = await service.update_{resource}(db, id, payload, scope_branch=scope_branch)
    except ValueError as e:                      # pesan bisnis kita sendiri
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    if result is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok(result)

@router.delete("/{id}")
async def delete_{resource}(id: int, scope_branch: ScopeBranch = None):
    async with get_pool().acquire() as db:
        deleted = await service.delete_{resource}(db, id, scope_branch=scope_branch)
    if not deleted:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok({"deleted": True})
```

---

## service.py — Pola Query asyncpg

```python
from asyncpg import Connection
from .schema import Create{Resource}, Update{Resource}  # relative import

async def list_{resource}(
    db: Connection,
    page: int = 1,
    limit: int = 25,
    search: str = ""
) -> tuple[list[dict], int]:
    offset = (page - 1) * limit

    # Gunakan CAST, bukan ::
    # JSON field English. Tabel baru → kolom English. Tabel legacy berkolom
    # Indonesia → alias di SELECT, mis. `no_rekening AS account_no, tanggal AS date`.
    rows = await db.fetch(
        """
        SELECT
          id,
          name,
          CAST(date AS VARCHAR) AS date,
          CAST(amount AS NUMERIC(20, 4)) AS amount,
          description
        FROM {schema}.{table}
        WHERE ($1 = '' OR name ILIKE '%' || $1 || '%')
        ORDER BY id DESC
        LIMIT $2 OFFSET $3
        """,
        search, limit, offset
    )

    total = await db.fetchval(
        "SELECT COUNT(*) FROM {schema}.{table} WHERE ($1 = '' OR name ILIKE '%' || $1 || '%')",
        search
    )

    return [dict(r) for r in rows], total

async def create_{resource}(
    db: Connection,
    payload: Create{Resource},
    inputer_id: str,
    branch_id: int | None = None
) -> dict:
    async with db.transaction():
        row = await db.fetchrow(
            """
            INSERT INTO {schema}.{table} (name, date, amount, inputer_id, branch_id)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING id, name, CAST(date AS VARCHAR) AS date, amount, inputer_id
            """,
            payload.name,
            payload.date,
            payload.amount,
            inputer_id,
            branch_id
        )
    return dict(row)
```

---

## Import Antar Modul

Gunakan path absolut saat import dari modul lain:

```python
# Import service dari modul lain (bukan parent):
from app.modules.finance.monitoring.authorization import service as otorisasi_service
from app.modules.finance.master.bank import service as bank_service
from app.modules.finance.transaction.fund_distribution import service as fund_dist_service

# Import shared transaction utilities:
from app.modules.finance.transaction._shared.commit import commit_transaction
from app.modules.finance.transaction._shared.repository import get_cashaccount

# Import dari modul yang sama (relative):
from . import service       # router.py mengimport service.py di folder yang sama
from .schema import MyModel # router.py mengimport schema.py
from .repo import get_data  # service.py mengimport repo.py
```

---

## schema.py — Pydantic v2

```python
from pydantic import BaseModel, Field, field_validator
from datetime import date
from decimal import Decimal
from typing import Optional

class Create{Resource}(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    date: date
    amount: Decimal = Field(gt=0, decimal_places=4)
    description: Optional[str] = None
    # Diinject oleh BFF — required di schema tapi diisi oleh server
    inputer_id: str
    branch_id: Optional[int] = None

class Update{Resource}(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class {Resource}Row(BaseModel):
    id: int
    name: str
    date: str   # ISO YYYY-MM-DD (sudah VARCHAR dari CAST)
    amount: Decimal
    description: Optional[str]
```

---

## Response Wrapper `ok()`

```python
from app.shared.response import ok  # BUKAN app.core.response

# Single object:
return ok({"id": 1, "nama": "test"})
# → {"data": {"id": 1, "nama": "test"}, "meta": {"request_id": "..."}}

# List + pagination:
return ok({"rows": rows, "pagination": pagination})
# → {"data": {"rows": [...], "pagination": {...}}, "meta": {...}}

# JANGAN pakai JSONResponse langsung:
return JSONResponse({"data": rows})  # SALAH — tidak ada meta.request_id
```

---

## Aturan SQL Kritis

### CAST — Tidak Boleh Pakai `::`

```python
# SALAH — Firebird/MSSQL syntax, tidak konsisten:
"WHERE CAST(tanggal::date AS VARCHAR) = $1"
"SELECT amount::numeric"

# BENAR — SQL standar:
"WHERE CAST(tanggal AS DATE) = $1"
"SELECT CAST(amount AS NUMERIC(20,4))"
```

### Date Column

```python
# Simpan dan query sebagai DATE, bukan VARCHAR:
INSERT INTO ... (tanggal) VALUES ($1)
# → payload.tanggal sudah date object dari Pydantic

# Di SELECT, return sebagai VARCHAR agar JSON-serializable:
SELECT CAST(tanggal AS VARCHAR) AS tanggal
# → "2026-01-15" (ISO, bukan "15-01-2026")
# Frontend yang format ke DD-MM-YYYY via dmy()
```

### Discriminator Hardcoded

```python
# Discriminator adalah domain constraint, BUKAN filter parameter:
rows = await db.fetch(
    """
    SELECT * FROM transaction.accounttransactionitem
    WHERE accounttitype = 'D'  -- ← hardcoded discriminator (BEKU), bukan $1
      AND CAST(tanggal AS DATE) BETWEEN $1 AND $2   -- kolom legacy 'tanggal' (jangan rename)
    """,
    begin, end
)
```

---

## asyncpg Pool Init — Wajib di shared/db.py

> Dipakai saat membuat `db.py` baru atau menambah pool. Jangan pakai pattern lama.

```python
import asyncio
import asyncpg

async def init_pool() -> asyncpg.Pool | None:
    global _pool
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        return None
    # Wajib: SSL default asyncpg gagal di podman rootless (host.containers.internal)
    if "sslmode" not in dsn:
        sep = "&" if "?" in dsn else "?"
        dsn = f"{dsn}{sep}sslmode=disable"
    last_exc: Exception | None = None
    for attempt in range(10):
        try:
            _pool = await asyncpg.create_pool(dsn, min_size=0, max_size=10, command_timeout=15)
            return _pool
        except (OSError, asyncpg.PostgresConnectionFailureError) as e:
            last_exc = e
            await asyncio.sleep(2)
    raise RuntimeError(f"Cannot connect to DB after 10 attempts: {last_exc}") from last_exc
```

**Tiga aturan wajib:**
1. `sslmode=disable` — Postgres host ini tidak pakai SSL; asyncpg default `ssl=prefer` menyebabkan `ConnectionRefusedError`
2. `min_size=0` — pool "berhasil init" tanpa actual connect; koneksi dibuat lazy saat `acquire()` pertama
3. Retry 10x dengan 2s delay — atasi race condition container startup vs network route

**bff-api extra:** tambah `await asyncio.sleep(3)` sebelum retry loop.

---

## Keamanan — Pola Wajib (security hardening 2026-12)

### Scope cabang by-id — `scope_branch` + `add_branch_filter`
BFF mengirim query `scope_branch=<primary_branch>` untuk user single-branch (all-access: tidak dikirim).
Semua endpoint by-id (GET/PUT/PATCH/DELETE `/{id}`, POST `/{id}/...`) dan list yang di-scope WAJIB
menerimanya dan memfilter di SQL; data di luar scope = **404** (jangan 403 — jangan bocorkan keberadaan).

```python
from app.shared.scope import ScopeBranch, add_branch_filter

# router
async def get_x(id: int, scope_branch: ScopeBranch = None): ...

# service/repo — WHERE sudah ada, ORDER BY/LIMIT/RETURNING ditambah SETELAH filter
sql, params = add_branch_filter(
    "SELECT ... FROM transaction.transaction t WHERE t.transactionid = $1", [id],
    "t.branchcode", scope_branch,          # nama kolom = konstanta kode, BUKAN input user
)
row = await db.fetchrow(sql, *params)
```

### Error ke client — `safe_error`
JANGAN kirim `str(e)` ke client (bisa membocorkan SQL/DSN/path). Pakai `safe_error(e)` dari
`app/shared/errors.py`: pesan `ValueError`/`LookupError`/`PermissionError` milik kode kita diteruskan;
selain itu (asyncpg, pydantic, KeyError, …) di-log dengan `request_id` lalu diganti pesan generik.
Berlaku juga untuk `dispatch_error` otorisasi dan pesan batch gagal. Exception tak tertangani & 422
validasi sudah ditangani global (`install_error_handling`) dengan envelope standar.

### Identitas wajib — `app/shared/actor.py`
Jalur tulis tidak boleh fallback ke `'SYSTEM'`. `require_actor(value, "inputer_id")` → kosong =
`MissingIdentityError` → 400 `VALIDATION_ERROR`. Jalur sistem sah (sweeper/auto-otorisasi) menulis
identitas sistem secara eksplisit (mis. `'SYSTEM_AUTO'`). Identitas datang dari BFF (session), bukan
dari user — api-python tetap memvalidasi keberadaannya.

### CPU-bound di event loop — `asyncio.to_thread`
Parse/build workbook (openpyxl/xlrd) bersifat sinkron & berat → jalankan di thread agar loop tidak blok:

```python
xlsx = await asyncio.to_thread(build_report_xlsx, rows, title)          # report-api export
rows = await parse_file_async(filename, data, known_accounts, seen_refs) # upload: wrapper *_async
```

### Autentikasi antar-service
Middleware `app/shared/internal_auth.py` menolak (401) request tanpa `X-Internal-Token` valid kecuali
`/health`/`/ready` (token kosong di dev = nonaktif + warning; production wajib ≥ 16 karakter).
api-python hanya dipanggil BFF — jangan tambah route publik baru yang melewati middleware ini.
Test: `TestClient` tanpa token berjalan karena env test tidak mengisi `INTERNAL_API_TOKEN`.

---

## Otorisasi (Maker-Checker) — Pola Portal & Entity Gate

Rujukan keputusan: `docs/adr/0001-otorisasi-wakaf-port-generik.md` (wakaf) & `docs/adr/0002-otorisasi-fund-master-data.md` (zakat FUND).

### Portal Wakaf — Core Generik + Registry (`ADR-0001`)
- `finance/monitoring/authorization/` dipisah menjadi **core generik** (`schema.py`, `repo.py`, `service.py`, `router.py`, tanpa import modul entity apa pun) + **`registry.py`** (`register_defaults()` mendaftarkan `_DISPATCHERS`, `_VALIDATORS`, `_SUBMIT_GUARDS`, `ENTITY_AMOUNT_EXTRACTOR`, `ENTITY_TRANSACTION_CODE`).
- `save_and_submit` **fail-closed (400)** untuk `entity_type` tanpa dispatcher terdaftar; endpoint tulis langsung untuk entitas terotorisasi (seperti `budget_owner`) dihapus.

### Entity Master FUND / Zakat — Dispatcher, Hold Guard & Approver Gate (`ADR-0002`)
1. **Dispatcher** (`modules/fundraising/<domain>/authorization.py`): validasi ulang payload di dalam dispatcher (jangan percaya payload client), ambil `branch_code` dari submission, isi kolom pelaku (`input_user`) dari `user_id` (= maker `submitted_by`, **bukan** approver), tegakkan cabang pada `update`, dan jangan menimpa kolom yang ditoggle langsung (mis. status aktif/nonaktif).
2. **Submit guard & Hold** (`_HOLD_GUARD_PROVIDERS` di `finance/monitoring/authorization/service.py` — otomatis masuk `HOLD_GUARDED_ENTITIES` sehingga tidak pernah bypass limit): validasi sinkron (422) + `SELECT ... FOR UPDATE` baris target + **409** bila sudah ada submission `PENDING`/`PROCESSING` untuk ID target tersebut. **Kanonikkan ID** (mis. `int(raw_id)`) agar input non-kanonik seperti `"05"` tidak lolos dari hold `"5"`.
3. **Per-entity approver gate**: BFF meneruskan `allow_entity_type` / `deny_entity_type` ke api-python; penegakan wajib di dalam transaksi `FOR UPDATE` (approve, reject, bulk) dan di query list/detail agar PII entity ber-gate (mis. `donor_individual`, `donor_corporate`) tersembunyi dari role lain.
4. **Snapshot `before`**: jangan percaya snapshot `before` dari payload client — drawer UI membandingkan payload dengan data saat ini dari server.

---

## Pendaftaran Router

```python
# apps_{portal}/api-python/app/main.py
from app.modules.{domain}.router import router as {domain}_router

app.include_router({domain}_router)
```

---

## Report API (report-api, bukan api-python)

Untuk laporan, modul ada di `apps_{portal}/report-api/app/modules/`:

```python
# service.py — query DWH view, read-only. Param & alias English (begin/end, date).
async def get_report_{name}(db, begin: date, end: date) -> list[dict]:
    rows = await db.fetch(
        """
        SELECT * FROM dwh.v_{view_name}
        WHERE date BETWEEN $1 AND $2
        ORDER BY date, id
        """,
        begin, end
    )
    return [dict(r) for r in rows]

# export.py — openpyxl xlsx export (dipanggil router via asyncio.to_thread, lihat Keamanan)
# Gunakan helper safe_cell() pada setiap nilai teks data untuk mencegah Excel formula injection (= + - @ \t \r) (B16)
import openpyxl, io

def export_xlsx(rows: list[dict], filename: str) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = filename
    if rows:
        ws.append(list(rows[0].keys()))  # header dari keys
        for row in rows:
            ws.append([safe_cell(v) if isinstance(v, str) else v for v in row.values()])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
```
