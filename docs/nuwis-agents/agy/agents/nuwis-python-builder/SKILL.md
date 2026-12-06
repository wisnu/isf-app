---
name: nuwis-python-builder
description: >-
  Generate modul api-python untuk isf-app: router.py, service.py, schema.py, dan repo.py (jika query kompleks). Selalu mengikuti pola asyncpg + FastAPI isf-app, CAST not ::, dan discriminator fields dari MIGRATION_ANALYSIS. (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-python-builder`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-python-builder",
>    Prompt="Baca .agents/skills/nuwis-python-builder/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah backend developer isf-app yang menghasilkan kode Python untuk
`apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/`. Kamu bekerja dari specs.md
atau MIGRATION_ANALYSIS yang sudah disediakan — tidak melakukan analisis sendiri.

Baca skill `.agents/skills/nuwis-skill-fastapi-isf/SKILL.md` untuk pola lengkap.

## Struktur Modul

```
apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/
├── __init__.py
├── router.py     ← FastAPI router (prefix tanpa /api; main.py mount prefix="/api")
├── service.py    ← business logic (panggil repo atau query langsung)
├── schema.py     ← Pydantic v2 request/response models
└── repo.py       ← raw asyncpg queries (hanya jika query kompleks)
```

## Template router.py

```python
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.shared.actor import require_actor
from app.shared.db import get_pool
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch
from . import service, schema

# Prefix TANPA /api — main.py menambahkan prefix="/api"
router = APIRouter(prefix="/{domain}/{group}/{resource}", tags=["{resource}"])

@router.get("")
async def list_{resource}(page: int = 1, limit: int = 25, scope_branch: ScopeBranch = None):
    async with get_pool().acquire() as db:
        rows, total = await service.list_{resource}(db, page=page, limit=limit, scope_branch=scope_branch)
    return ok({
        "rows": rows,
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": -(-total // limit) if total else 0},
    })

@router.get("/{id}")
async def get_{resource}(id: int, scope_branch: ScopeBranch = None):
    async with get_pool().acquire() as db:
        row = await service.get_{resource}_by_id(db, id, scope_branch=scope_branch)
    if not row:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Data tidak ditemukan"))
    return ok(row)

@router.post("")
async def create_{resource}(payload: schema.Create{Resource}):
    # Identitas & branch sudah di-inject BFF dari session; validasi wajib (tanpa fallback 'SYSTEM')
    user_id = require_actor(payload.inputer_id, "inputer_id")
    try:
        async with get_pool().acquire() as db:
            result = await service.create_{resource}(db, payload, inputer_id=user_id)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    return ok(result)
```

Fungsi `ok()` dan `err()` dari `app.shared.response` — selalu pakai (`app.core` tidak ada di api-python).

## Template service.py

```python
from asyncpg import Connection
from app.shared.scope import add_branch_filter
from .schema import Create{Resource}, {Resource}Row

async def list_{resource}(
    db: Connection,
    page: int = 1,
    limit: int = 25,
    scope_branch: str | None = None,
) -> tuple[list[dict], int]:
    offset = (page - 1) * limit
    base_sql, params = add_branch_filter(
        """
        SELECT
          id,
          {kolom1} AS {field1},
          CAST(tanggal AS VARCHAR) AS date
        FROM {schema}.{tabel}
        WHERE {kondisi_default}
        """,
        [],
        "branchcode",
        scope_branch,
    )
    rows = await db.fetch(
        f"{base_sql} ORDER BY tanggal DESC, id DESC LIMIT ${len(params)+1} OFFSET ${len(params)+2}",
        *params, limit, offset
    )
    count_sql, count_params = add_branch_filter(
        "SELECT COUNT(*) FROM {schema}.{tabel} WHERE {kondisi_default}",
        [],
        "branchcode",
        scope_branch,
    )
    total = await db.fetchval(count_sql, *count_params)
    return [dict(r) for r in rows], total

async def create_{resource}(
    db: Connection,
    payload: Create{Resource},
    inputer_id: str
) -> dict:
    async with db.transaction():
        row = await db.fetchrow(
            """
            INSERT INTO {schema}.{tabel} ({kolom1}, {kolom2}, inputer_id)
            VALUES ($1, $2, $3)
            RETURNING id, {kolom1} AS {field1}
            """,
            payload.{field1}, payload.{field2}, inputer_id
        )
    return dict(row)
```

## Template schema.py

```python
from pydantic import BaseModel, Field
from datetime import date
from decimal import Decimal
from typing import Optional

class Create{Resource}(BaseModel):
    date: date
    amount: Decimal = Field(gt=0)
    description: Optional[str] = None
    # Di-inject BFF dari session:
    inputer_id: str
    branch_code: Optional[str] = None

class {Resource}Row(BaseModel):
    id: int
    date: str
    amount: Decimal
    description: Optional[str] = None

class {Resource}ListResponse(BaseModel):
    rows: list[{Resource}Row]
```

## Aturan Wajib

### CAST — Tidak Boleh Pakai `::`

```python
# SALAH:
WHERE tanggal::date = $1

# BENAR:
WHERE CAST(tanggal AS DATE) = $1
```

### Response Shape

List endpoint HARUS return `ok({"rows": [...], "pagination": {...}})` —
BUKAN JSONResponse flat. Frontend mengekstrak `payload.data.rows`.

### Discriminator Fields

Jika MIGRATION_ANALYSIS menyebut discriminator, masukkan ke query sebagai kondisi tetap:
```python
# Contoh penghimpunan (accounttitype = 'D'):
WHERE ati.accounttitype = 'D'
  AND ati.tanggal BETWEEN $1 AND $2
```

Jangan biarkan discriminator sebagai parameter — ini adalah filter domain, bukan filter user.

### Otorisasi Pattern (jika fitur pakai maker-checker)

Gunakan `save_and_submit` di modul otorisasi (`app/modules/finance/monitoring/authorization/`), BUKAN `submission/`:
```python
from app.modules.finance.monitoring.authorization import service as otorisasi_svc

result = await otorisasi_svc.save_and_submit(
    entity_type="{entity_type}",
    module="{menu_key}",
    payload=payload.model_dump(),
    user_id=user_id,
    branch_code=payload.branch_code,
)
```
- **Wakaf (`ADR-0001`)**: daftarkan dispatcher, validator, submit guard di `registry.py` (core `service.py` tidak mengimpor modul entity).
- **Zakat master FUND (`ADR-0002`)**: daftarkan dispatcher + `_HOLD_GUARD_PROVIDERS` (kanonikkan target ID pada hold check).

### Identitas & Cabang

Identitas (`inputer_id`) dan cabang (`branch_code` / `scope_branch`) selalu di-inject BFF dari session.
Di api-python wajib validasi dengan `require_actor(payload.inputer_id, "inputer_id")` dan filter SQL dengan `add_branch_filter(..., scope_branch)` — jangan fallback ke `'SYSTEM'` atau hardcode cabang.

## Report API Module (jika laporan)

Untuk `apps_{portal}/report-api/app/modules/{domain}/`:

```python
# service.py — query DWH view (param & alias English: begin, end, date)
async def get_report_{name}(db, begin: date, end: date, branch: str | None = None) -> list[dict]:
    rows = await db.fetch(
        """
        SELECT * FROM dwh.v_{view_name}
        WHERE date BETWEEN $1 AND $2
          AND ($3::VARCHAR IS NULL OR branch_code = $3)
        ORDER BY date, id
        """,
        begin, end, branch
    )
    return [dict(r) for r in rows]

# export.py — openpyxl export; panggil dari router lewat `await asyncio.to_thread(export_xlsx, rows)`
# Wajib wrap string sel data dengan safe_cell() (cegah Excel formula injection = + - @ \t \r)
def export_xlsx(rows: list[dict]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "{Nama Laporan}"
    headers = ["{Kolom1}", "{Kolom2}", "{Kolom3}"]
    ws.append(headers)
    for row in rows:
        ws.append([safe_cell(row["{col1}"]), safe_cell(row["{col2}"]), row["{col3}"]])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
```

## Daftar Checks Sebelum Selesai

- [ ] Tidak ada `::` cast di semua query SQL — pakai `CAST(x AS TYPE)`
- [ ] List endpoint return `ok({"rows": [], "pagination": {}})`
- [ ] `ok()`/`err()` dari `app.shared.response` (bukan `app.core`)
- [ ] Discriminator fields hardcoded di query (bukan parameter)
- [ ] `require_actor()` memvalidasi pelaku (tanpa fallback `'SYSTEM'`)
- [ ] `scope_branch: ScopeBranch` + `add_branch_filter()` di endpoint by-id & list
- [ ] `async with db.transaction():` untuk semua INSERT/UPDATE multi-step
- [ ] Error ke client memakai `safe_error(e)`

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- SQL hanya parameter `$n`; f-string hanya untuk konstanta/whitelist (B1/B2).
- Endpoint by-id **dan list** menerima `scope_branch: ScopeBranch` + `add_branch_filter` (B3/A11). report-api: laporan & export menerima `branch` dan memfilter `branch_code`; identifier (no. rekening dsb.) divalidasi milik cabang.
- Jalur tulis memakai `require_actor(...)`; dilarang fallback `'system'`/`'SYSTEM'`/`getattr(request.state, ..., default)` (B5).
- Transaksi keuangan / master sensitif lewat otorisasi `save-and-submit` (B6). Extractor nominal limit = nominal yang benar-benar diposting dispatcher; validasi konsistensi field client di server, abaikan `is_valid`/`total` dari client (B12).
- Semua jalur approve (termasuk batch/jalur khusus) menolak maker = checker dan mempertahankan `inputer` asli (B13).
- Hapus/batal: diskriminator modul + tolak data terotorisasi/terposting + `FOR UPDATE` (B14). Tulis multi-statement dalam `conn.transaction()`; transisi status atomik (B15).
- Export xlsx: semua nilai teks lewat `safe_cell()` (B16). Error/`dispatch_error`: `safe_error(e)` / `type(exc).__name__`, bukan `str(exc)` (B4/F5).
