# isf-app / web-vue — Claude Code Instructions

## Active Skills

### nuwis-* — Wajib untuk fitur baru & migrasi

| Situasi | Command / Agent |
|---|---|
| Fitur baru (CRUD, laporan, approval workflow) | `/nuwis-build <nama>` |
| Migrasi dari legacy DAF | `/nuwis-migrate <modul> [--portal=zakat\|wakaf]` |
| Analisis codebase / legacy sebelum mulai | `/nuwis-analyze <modul>` |
| Generate specs + plan + ADR | `/nuwis-doc <fitur>` |
| Verifikasi implementasi (E2E + parity + security) | `/nuwis-verify <fitur-slug> [--portal=zakat\|wakaf]` |
| Security review diff / fitur / PR | `/nuwis-security [fitur-slug \| pr=<N> \| base=<ref>]` |
| Panduan operator MkDocs | `/nuwis-userguide <fitur>` |

Jangan langsung menulis kode saat ada permintaan fitur baru atau migrasi legacy
— gunakan command di atas atau agent `nuwis-architect` terlebih dahulu.

### Vue / UI Skills

For any Vue component, page, layout, or UI code in this project, use **both** skills:

1. **`vue-primevue-zakat-ui`** (primary) — project-specific conventions, stack
   boundaries, PrimeVue unstyled patterns, pagination, date handling, report
   pages, brand tokens. **These rules override everything else. No exceptions.**

2. **`vue-best-practices`** (supporting) — general Vue 3 Composition API best
   practices, `<script setup>` patterns, reactivity, component design.
   Apply when `vue-primevue-zakat-ui` doesn't address the specific case.

3. **`ui-ux-pro-max`** (reference only) — UI/UX design intelligence (UX guidelines,
   accessibility, chart choice, palettes, typography). Use it to review/justify design
   decisions, e.g. `python3 .claude/skills/ui-ux-pro-max/scripts/search.py "<query>" --domain ux`.
   Do **not** generate a new design system, palette, or fonts for this app — the existing
   tokens in `styles.css` and the rules below are fixed. Source: `.claude/skills/ui-ux-pro-max/SOURCE.md`.

When they conflict, `vue-primevue-zakat-ui` always wins, then `vue-best-practices`; `ui-ux-pro-max` is advisory.

---

## Project Identity

**App:** isf-app — ZISWAF Platform (Zakat + Wakaf)
**Service:** `web-vue` — Vue 3 SPA, the only UI layer
**Portal Zakat:** runs on `:5173`, talks to `bff-api` on `:7000`
**Portal Wakaf:** runs on `:5174`, talks to `bff-api` on `:7001`

The frontend ONLY knows `VITE_API_BASE_URL` (points to bff-api).
Never call `api-python` (:8000) or `report-api` (:8010) directly from the browser.

---

## Topology: 2 Portal × 2 Database

Each portal has two separate databases:

| Portal | Business DB    | Auth DB           |
|--------|---------------|-------------------|
| Zakat  | `mziss_laz`   | `isf_auth_zakat`  |
| Wakaf  | `mziss_wakaf` | `isf_auth_wakaf`  |

Business DB schemas: `transaction` / `accounting` / `enterprise` / `fund` / `program` / `personalia` + `dwh` (datamart final).
Auth DB schema: `isf_auth` — tables: `users`, `user_credentials`, `tenants`, `tenant_memberships`, `menu`, `role_menu`, `audit_log`.

Env vars (in `infra/.env`):
- `DATABASE_URL_ZAKAT` / `DATABASE_URL_WAKAF` — business DB
- `ISF_AUTH_DATABASE_URL_ZAKAT` / `ISF_AUTH_DATABASE_URL_WAKAF` — auth DB
- DB credentials on this host: `transaction:CHANGE_ME`

---

## Tech Stack (actual, from architecture.md)

| Layer              | Tool                                        |
|--------------------|---------------------------------------------|
| Framework          | Vue 3.5 + Vite 5 + **TypeScript**           |
| Component Library  | PrimeVue 4.5 — **unstyled** mode            |
| UI Primitives      | reka-ui (shadcn-vue pattern)                |
| Styling            | Tailwind CSS 4.0                            |
| State              | Pinia 2.2                                   |
| Routing            | Vue Router 4.4 (named routes only)          |
| Charts             | Chart.js 4.4 via vue-chartjs                |
| Icons              | **Lucide icons** (not PrimeIcons)           |
| HTTP               | `shared/api/client.ts` — custom fetch wrapper  |
| Testing            | Vitest + Vue Test Utils                     |

> ⚠️ PrimeVue is in **unstyled** mode — do NOT assume default PrimeVue styles.
> All visual styling comes from Tailwind + reka-ui + custom `shared/components/`.

---

## Non-Negotiable Rules

### 1. Pagination Always on Top
- NEVER use `:paginator="true"` on `<DataTable>`
- ALWAYS use a standalone `<Paginator>` component placed ABOVE the table
- Default rows per page: **25**
- Always show record count: "Showing X–Y of Z records"

### 2. Hybrid Stack — Strict Boundaries
- **PrimeVue** → complex headless components (DataTable, Dialog, Steps, etc.)
- **reka-ui / shared/components/** → buttons, inputs, cards, alerts, badges
- **Tailwind** → layout, spacing, flex/grid, responsive, all visual styling
- PrimeVue is unstyled — never rely on its default theme classes

### 3. Always TypeScript + `<script setup>`
- All files use `.ts` / `.vue` with `<script setup lang="ts">`
- No Options API, no `defineComponent()`, no `.js` files in `src/`
- Type all props, emits, and composable return values

### 4. API — Use `shared/api/client.ts` Only
- Use the project's fetch wrapper: `GET()`, `POST()`, `blob()` from `shared/api/client.ts`
- Never use raw `fetch()` or install Axios — client.ts is the only HTTP layer
- Base URL is always `VITE_API_BASE_URL` (resolves to bff-api)

### 5. Date Handling
- **Display:** always use `dmy()` from `shared/utils/date.ts` → formats to `DD-MM-YYYY`
- **Internal / API payload:** always ISO `YYYY-MM-DD`
- **User input:** always use `shared/components/DateField.vue` (v-model = ISO string)
- Never format dates inline in templates — always go through `dmy()`
- Backend columns stay ISO (`to_char(...,'YYYY-MM-DD')`) — never alias to DD-MM-YYYY (breaks ORDER BY)

### 6. UI Components — Use Existing First
Before creating a new component, check `shared/components/` for:
- `Button`, `Card`, `Input`, `Alert` — standard primitives
- `DateField.vue` — all date inputs
- `SearchSelect.vue` — all long dropdowns (combobox + keyboard nav + clear)
- `TablePagination.vue` — pagination display
- `Modal.vue` — dialogs/modals

Only create a new `shared/components/` component if nothing fits.

### 7. Report Pages — No Auto-Load
- Report/laporan pages must NOT fetch data on mount
- Data is fetched only when the user clicks "Tampilkan" (Show)
- Always show an empty/prompt state before the button is clicked
- Export disabled until data is present

### 8. Menu Keys — Use Registry
- All menu keys must be registered in `shared/constants/menu-keys.ts` (MENU_KEYS)
- Every route that requires a menu permission must have `meta.menu_key`
- Never hardcode menu key strings outside of the registry

### 9. Async Feedback Is Mandatory
Every async operation must have all three:
- `loading = true` before the call
- success toast on success
- error toast on failure + `finally` resets loading
- Never use `alert()`, `confirm()`, or `console.log` in components

### 10. Role-Based UI
- Use `v-if` tied to Pinia `auth` store — never CSS `display:none`
- Auth store (`app/stores/auth.store.ts`) exposes: `user`, `roles`, `menus[]`, `branches`, `active_tenant_id`
- Check menu access via `menus[]` — session snapshot from login
- `menus[]` is populated at login time; new `role_menu` rows only take effect after **logout + login**

### 11. English Naming Across the Stack
All public identifiers are **English**; Indonesian is allowed **only** in user-facing text (labels, titles, toasts), error messages (`raise ... detail=`), and comments.
- **URL paths**: English kebab-case — `/fund-collection`, `/cash-advance`, `/report/balance-sheet`. Never `/penghimpunan`, `/transaksi/...`, `/keuangan/...`.
- **Python** (folders/files/functions/classes): English snake_case — `fund_collection_service.py`, `list_receivable()`. **JSON fields** (request/response): English snake_case — `account_no`, `transaction_date`, `opening_balance`.
- **Frontend**: API path strings, TS interfaces, and template bindings all English; view folders `modules/finance/views/transaction/fund-collection/`.
- **Legacy Indonesian DB columns**: never `ALTER`/rename — **alias in SELECT** (`no_rekening AS account_no`, `tanggal AS date`). WHERE/ORDER/INSERT keep the real column name.
- **FROZEN (do not translate)**: `entity_type` values (`penghimpunan`, `penyaluran`, `budget_owner`, …) — they key `otorisasi.entity_config` + dispatcher registry + FE literals; `transactioncode` (SD001/DD001/KK/EAR/PEAR/TI/GT/CI); `fund_entity` 1–5; Islamic terms (`ashnaf`, `zakat_fitrah`, `infaq`, `wakaf`, `qurban`, `amil`).
- Canonical glossary: `docs/todos/2026-06-20-002-refactor-naming-english/glossary.md`. The nuwis-* builder skills encode this per-layer.

---

## Actual Folder Structure

```
src/
├── app/
│   ├── main.ts               ← entry: mount + Pinia + router + PrimeVue
│   ├── App.vue
│   ├── router/
│   │   ├── index.ts          ← imports module routes + registerGuards
│   │   └── guards.ts         ← beforeEach navigation guards
│   ├── stores/
│   │   ├── auth.store.ts     ← user, roles, menus[], branches, active_tenant
│   │   ├── sidebar.store.ts  ← collapsed state
│   │   ├── notification.store.ts
│   │   └── theme.store.ts
│   └── views/                ← LoginView, NoTenantView, profile/PasswordView
│
├── layouts/                  ← navigation chrome
│   ├── AppDomainRail.vue     ← leftmost domain switcher (new)
│   ├── AppSidebar.vue        ← white/light sidebar, search, ⭐ Favorit
│   ├── AppHeader.vue
│   └── AppLogo, UserMenu, SystemDate, NotificationBell, UserAvatar
│
├── shared/                   ← cross-domain shared code
│   ├── api/client.ts         ← fetch wrapper: GET/POST/blob
│   ├── components/           ← Button, Card, Input, Alert, DateField,
│   │                            SearchSelect, TablePagination, Modal, ...
│   ├── composables/          ← useFetch.ts, useToast.ts
│   ├── utils/                ← date.ts, format.ts, charts.ts, download.ts
│   └── constants/
│       ├── menu-keys.ts      ← MENU_KEYS — single source of truth
│       └── domains.ts        ← DomainConfig types + DOMAIN_MAP
│
├── modules/
│   ├── finance/              ← Keuangan domain
│   │   ├── routes.ts         ← 53 finance routes + meta.domain:'finance'
│   │   ├── menu.ts           ← DomainConfig (8 groups)
│   │   ├── components/       ← authorization/, finance/, modals/, parameter/, widgets/
│   │   └── views/
│   │       ├── dashboard/    ← DashboardView, DashboardFinanceView, ...
│   │       ├── master/       ← coa/, cash/, bank/, petty-cash/, budget-owner/
│   │       ├── budget/       ← import/, revise/, item/, period/
│   │       ├── transaction/  ← fund-collection/, fund-distribution/, cash-advance/, ...
│   │       ├── inquiry/      ← budget/, transaction-history/, cash-advance/
│   │       ├── upload/       ← collection/, zis-routine/
│   │       ├── reports/      ← all Report*View.vue
│   │       └── monitoring/   ← AuthorizationView, SubmissionHistoryView
│   ├── appadmin/             ← Pengaturan Akses (user, role, branch)
│   │   ├── routes.ts
│   │   ├── menu.ts
│   │   └── views/users/, views/role-menu/
│   ├── fundraising/          ← Fase 3 stub
│   ├── distribution/         ← Penyaluran (active)
│   └── generalaffair/        ← Administrasi & Umum stub (kepegawaian, aset, surat)
```

---

## API Response Shape

Always handle these shapes from bff-api:

```ts
// Single object
{ data: { ... }, meta: { request_id: string } }

// List with pagination
{
  data: [...],
  pagination: { page: number, limit: number, total: number, total_pages: number },
  meta: { request_id: string }
}

// Error
{ error: { code: string, message: string, details: null }, meta: { request_id: string } }
```

Common error codes to handle in UI:
- `UNAUTHORIZED` (401) → redirect to login
- `MENU_DENIED` (403) → show "Access Denied" message
- `BRANCH_DENIED` (403) → show branch restriction message
- `VALIDATION_ERROR` (422) → show field-level errors

---

## Table Page Layout (3-Part Structure)

```
┌────────────────────────────────────────────────────┐
│ TOOLBAR  [Search input]  [Filter btn]  [Add btn]   │  rounded-t border
├────────────────────────────────────────────────────┤
│ PAGINATION  Showing 1–25 of 342      [< 1 2 3 >]  │  border-x
├────────────────────────────────────────────────────┤
│ DataTable (lazy, no built-in paginator)            │  rounded-b border
└────────────────────────────────────────────────────┘
```

---

## Auth & RBAC (Frontend Context)

- **Login flow**: BFF authenticates → fetches profile via IdentityClient → populates session with `user_id`, `active_tenant_id`, `roles[]`, `branches[]`, `primary_branch`, `branch_access`, `menus[]`
- **Branch RBAC**: `branch_access='all'` if `enterprise.userapp.tipe_akses_cabang='S'` (Seluruh); else `'single'` (Tunggal — default branch only). BFF locks `'single'` users to `primary_branch` (403 on others)
- **Sidebar filtering**: sidebar children filtered by `auth.menus` (each item has `menu_key`). Wakaf portal filters; zakat portal currently does not
- **Username convention**: input case-insensitive, stored uppercase. Normalized at BFF boundary — `wisnu`, `WISNU`, `Wisnu` all match `username='WISNU'`
- **Dev E2E users** (password `test1234`, set manually in `isf_auth_*.user_credentials`): `HADI` (DIST/SPVDIST, branch_access=all) for dashboard/jurnal; `RAIS` (ACC/KEU, single-branch 001) for laporan kas/finance

---

## Dashboard — Independent Widget Load

Dashboard pages (`DashboardPage`, `DashboardKeuanganPage`, `DashboardPenyaluranPage`) have no shared loading state — each widget loads independently via `useFetch(fetcher)` in `lib/useFetch.ts`. A failed widget shows its own error; other widgets render normally.

---

## Report System (Laporan)

**report-api** = separate FastAPI service per portal, read-only to business DB + DWH.
Ports: zakat **:8010**, wakaf **:8011**. BFF proxies via `stream_report_api`.

### Adding a New Report Page (5-Step Pattern)

When asked to add a laporan/report page, always follow this order:

1. **DWH view** — `dwh.v_<name>` in `mziss_*` (backend, not frontend)
2. **report-api module** — `service.py` + `router.py` + `export.py` (openpyxl)
3. **BFF route** — `require_menu('keuangan.report.<key>')` + `_resolve_branch` + `stream_report_api` for xlsx
4. **Frontend** — new `modules/finance/views/reports/Laporan*View.vue` + key in `shared/constants/menu-keys.ts` + sidebar child in "Laporan" group + route with `meta.menu_key`
5. **Seed** — menu + role_menu rows in `seed-menu-and-rolemenu.sql`, apply to `isf_auth_zakat`

Frontend step (4) is the only step this agent handles.

### Report UX Rules
- Filter: use `DateField.vue` (v-model = ISO string, displays DD-MM-YYYY) — never `<input type="date">`
- Preview: wrap date cells with `dmy()` from `shared/utils/date.ts`
- Long dropdowns (rekening, akun): use `SearchSelect.vue`
- Export: BFF sets `Content-Disposition`; `downloadBlob` defers `revokeObjectURL` so Chrome preserves filename

### Active Reports: Zakat + Wakaf (mirrored 2026-06-01)
Jurnal Harian, List Transaksi Umum, Transaksi Kas/Bank Harian, Rekapitulasi Kas/Bank, Monitoring Saldo Bulanan.
DWH views are portal-neutral (`infra/db/migrations/dwh/v_*.sql`, applied to both DBs).

### Active Reports: Zakat Only (17 laporan)
Akuntansi: Trial Balance, Neraca, Arus Kas, Perubahan Dana, Perubahan Dana Detail, Buku Besar.
Transaksi: Penghimpunan (accounttitype='D'), Penyaluran ('Z'), Penerimaan/Pengeluaran Amil (akun 530000),
Piutang Karyawan/Non-Karyawan/Rekap Uang Muka (accountreceivabletype E/D/C), List UPZ (akun 210302/110109),
List Uang Muka, Realisasi Memo, Piutang Realisasi.

### Config Arus Kas/Perubahan Dana
- Config in `transaction.balancesum*` — portal-specific, do NOT cross-apply seeders
- Zakat: `infra/db/migrations/seed/balancesum-config-zakat.sql` (31 AK_MUT items)
- Wakaf: `infra/db/migrations/seed/balancesum-config-wakaf.sql` (6 items, different COA)

---

## Otorisasi System (Maker-Checker Workflow)

**Schema:** `otorisasi` di business DB (`mziss_laz` / `mziss_wakaf`)
**Files:** `apps_{portal}/api-python/app/modules/otorisasi/`
**Menu key:** `finance.monitoring.authorization`

### Konsep

Semua transaksi keuangan dan master data sensitif **tidak langsung masuk tabel utama**.
Data disimpan dulu di `otorisasi.submission` dengan status DRAFT/PENDING, lalu dieksekusi
ke tabel target setelah disetujui supervisor (maker-checker).

### Status Lifecycle

```
DRAFT → PENDING → PROCESSING → AUTHORIZED
                              ↘ PENDING (dispatcher gagal, + dispatch_error)
              ↘ REJECTED → DRAFT (revisi)
```

| Status | Keterangan |
|---|---|
| `DRAFT` | Belum disubmit — inputer masih bisa edit/hapus |
| `PENDING` | Sudah disubmit — menunggu approval supervisor |
| `PROCESSING` | Supervisor sudah approve, **dispatcher sedang berjalan di background** |
| `AUTHORIZED` | Dispatcher selesai — transaksi sudah masuk tabel target |
| `REJECTED` | Ditolak supervisor — inputer bisa revisi → kembali DRAFT |

### Async Dispatch — BackgroundTasks Pattern

Sejak `005_add_processing_status.sql`, approval endpoint **tidak lagi blocking**.
Ketika supervisor meng-approve, endpoint segera mengembalikan `PROCESSING`,
lalu FastAPI BackgroundTask menjalankan dispatcher setelah response dikirim.

```
POST /approve → set PROCESSING → return { status: "PROCESSING" }  ← < 1s
                                 ↓ background
                              dispatcher() → INSERT transaksi
                              UPDATE status = 'AUTHORIZED'
```

Ini penting untuk operasi berat: upload batch 50+ item, penghimpunan besar, dsb.
Jika dispatcher gagal → status kembali ke `PENDING` + `dispatch_error` terisi.

**Kolom penting di `otorisasi.submission`:**
- `payload JSONB` — full data submission
- `status` — lifecycle state (lihat di atas)
- `dispatch_error VARCHAR(500)` — pesan error jika dispatcher gagal
- `result_entity_id` — ID entitas yang dibuat setelah AUTHORIZED

### Portal Wakaf (sejak 2026-12-04, ADR `docs/adr/0001-otorisasi-wakaf-port-generik.md`)

- api-python wakaf `finance/monitoring/authorization/`: **core generik** (tanpa import modul entity) +
  `registry.py` (`register_defaults()`: dispatcher, validator, submit guard per entity). Entity aktif: `budget_owner`.
- Pemilik Anggaran wakaf **hanya** lewat `save-and-submit` (jalur tulis langsung dihapus). RBAC submit = sub-key
  `finance.parameter.budget_owner.{create,edit,delete}`; approve = `finance.monitoring.authorization` aksi `edit`.
- Entity wakaf baru: daftarkan di `registry.py` + `_ENTITY_MENU` BFF wakaf (`modules/finance/monitoring.py`) +
  seed `otorisasi.entity_config` (mziss_wakaf) + renderer `components/authorization/payload/`.
- Migrasi wakaf: `otorisasi/001–006` + `008` (lewati 007); lihat `infra/db/migrations/otorisasi/README.md`.

### Dua Jalur Submit

| Jalur | Endpoint | Kapan | Hasil |
|---|---|---|---|
| **Save-and-submit** | `POST /api/otorisasi/save-and-submit/` | Inputer submit form | Langsung cek limit — jika ≤ limit → AUTHORIZED otomatis; jika > limit → PENDING |
| **Approve** | `POST /api/otorisasi/submission/{id}/approve` | Supervisor approve | PROCESSING (lalu background → AUTHORIZED) |

> ⚠️ JANGAN pakai `POST /api/otorisasi/submission/` (hanya DRAFT, tidak muncul di Otorisasi).
> Selalu pakai `save-and-submit` agar langsung PENDING.

### Entity Types & Dispatcher Registry

Setiap entity type punya dispatcher yang dipanggil saat AUTHORIZED:

| entity_type | Dispatcher | Apa yang dilakukan saat AUTHORIZED |
|---|---|---|
| `penghimpunan` | `penghimpunan_service.create_from_payload` | INSERT transaksi + jurnal + balance update |
| `penyaluran` | `penyaluran_service.create_from_payload` | INSERT transaksi + jurnal + balance update |
| `bank` | `bank_service.create_from_payload` | INSERT/UPDATE/DELETE cashaccount + financialaccount |
| `coa` | *(belum ada)* | — |
| `kas` | *(belum ada)* | — |

Dispatcher didaftarkan di `otorisasi/service.py:_register_defaults()` saat app startup.

**Upload batch penghimpunan** punya jalur terpisah — tidak melalui `otorisasi.submission`.
Endpoint: `POST /api/transaction/upload/penghimpunan/batches/{id}/approve`
Background task: `commit.approve_batch_background()` → set authstatus='A'
Status batch: `'P'`=pending, `'Q'`=processing, `'A'`=authorized, `'F'`=failed

### Menambah Entity Type Baru

1. Daftarkan dispatcher di `otorisasi/service.py:_register_defaults()`
2. Tambah row ke `otorisasi.entity_config` (via `nuwis-seed-gen`)
3. Tambah `ENTITY_TRANSACTION_CODE` jika perlu limit check

### UI — Halaman Otorisasi

- Route: `/finance/monitoring/authorization` (name `finance-monitoring-authorization`, menu key
  `finance.monitoring.authorization`) — `modules/finance/views/monitoring/AuthorizationView.vue`
- Riwayat Submission: `/finance/monitoring/history` (menu key `finance.monitoring.history`) —
  `modules/finance/views/monitoring/SubmissionHistoryView.vue`; filter status termasuk "Diproses" (`PROCESSING`)
- Komponen: `modules/finance/components/authorization/StatusBadge.vue` dan `SubmissionDetailDrawer.vue`;
  helper `needsManualCheck()` / `isActivelyProcessing()` di `types/authorization.ts`
- Data: BFF `GET /api/finance/monitoring/authorization/pending/` → api-python
  `submissions/?status=PENDING,PROCESSING` (api-python menerima daftar status, koma atau param berulang,
  dengan allowlist DRAFT/PENDING/PROCESSING/AUTHORIZED/REJECTED; status lain → 422 `VALIDATION_ERROR`)
- Baris `PENDING` dan `PROCESSING` tampil. `PROCESSING` → badge "Diproses"; bila `dispatch_error` berawalan
  `PERLU_CEK_MANUAL` → badge "Perlu cek manual" (+ alert `dispatch_error` di drawer). Baris `PROCESSING`
  **tidak bisa dicentang** untuk approve/tolak (checkbox nonaktif; tombol approve di drawer hanya untuk `PENDING`)
- **Auto-refresh 5 detik** aktif selama ada baris `PROCESSING` yang **bukan** `PERLU_CEK_MANUAL`
  (`isActivelyProcessing`); refresh otomatis mempertahankan centang baris `PENDING`
- Bulk approve: centang baris `PENDING` → tombol "Otorisasi (N)" / "Tolak (N)"
- Detail: tombol "Lihat Detail" → `SubmissionDetailDrawer.vue` (slide dari kanan)

### Recovery Manual (jika server restart saat PROCESSING)

> ⚠️ **JANGAN** lagi menjalankan `UPDATE ... SET status='PENDING' WHERE status='PROCESSING'`
> atau `UPDATE transaction.batchupload SET authstatus='P' WHERE authstatus='Q'` massal.
> Reset buta mengabaikan `dispatch_started_at` → submission yang dispatcher-nya sudah
> memposting bisa di-approve ulang = **posting ganda**. Sumber kebenaran:
> header `infra/db/migrations/otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql`.

**Submission `PROCESSING` — biarkan sweeper bekerja dulu.** api-python menjalankan sweeper
saat startup lalu tiap 5 menit, untuk baris `PROCESSING` yang `updated_at`-nya > 15 menit:

| Kondisi | Aksi sweeper otomatis |
|---|---|
| `dispatched_at` / `result_entity_id` terisi, atau `dispatch_error` berawalan `DISPATCHED_OK` | → `AUTHORIZED` |
| `dispatch_started_at` **dan** `dispatched_at` kosong (dispatcher belum mulai) | → `PENDING` + `dispatch_error` (aman di-approve ulang) |
| `dispatch_started_at` terisi, `dispatched_at` kosong (hasil tidak diketahui) | tetap `PROCESSING` + `dispatch_error` `PERLU_CEK_MANUAL: ...` (UI: badge "Perlu cek manual") |

Hanya baris `PERLU_CEK_MANUAL` yang butuh tindakan manusia, **satu per satu** setelah
memeriksa apakah transaksi target (jurnal/transaksi untuk submission itu) sudah tercatat:

```sql
-- Lihat kandidat
SELECT id, entity_type, branch_code, dispatch_started_at, dispatch_error
FROM otorisasi.submission
WHERE status = 'PROCESSING' AND dispatch_error LIKE 'PERLU_CEK_MANUAL%';

-- (a) Transaksi SUDAH tercatat → tandai selesai; sweeper berikutnya → AUTHORIZED
UPDATE otorisasi.submission
SET dispatched_at = NOW(), result_entity_id = <id_entitas_hasil>
WHERE id = <submission_id> AND status = 'PROCESSING';

-- (b) Transaksi BELUM tercatat → buka klaim; sweeper berikutnya → PENDING (boleh approve ulang)
UPDATE otorisasi.submission
SET dispatch_started_at = NULL
WHERE id = <submission_id> AND status = 'PROCESSING' AND dispatched_at IS NULL;
```

Jangan ubah `updated_at` / `status` langsung — biarkan sweeper yang memfinalisasi.

**Batch upload `'Q'` — tidak perlu SQL manual.** Sweeper batch (startup + tiap 5 menit) menandai
batch `'Q'` yang heartbeat-nya di `otorisasi.batch_processing` > 30 menit menjadi `'F'` + pesan
error. Batch yang masih berjalan terus memperbarui heartbeat sehingga tidak tersentuh. Batch `'F'`
cukup di-approve ulang dari UI: item yang sudah `'A'` dilewati, hanya sisanya yang diproses.

---

## Commit Convention

**Mandatory format:**

```
[TAG] type(scope): subject
```

- `[TAG]` = short UPPER-KEBAB tag relevant to the change (e.g. `[UX]`, `[DASHBOARD]`, `[UPLOAD-PENGHIMPUNAN]`). Reuse active tags or create a descriptive new one
- Conventional-commit follows: `feat`, `fix`, `chore`, `docs`, `refactor` + scope naming the feature/context
- Check history for examples: `git log --grep='\['`

Active tags: `UX`, `PRIMEVUE`, `INDEPENDENT-LOAD`, `DASHBOARD`, `DASHBOARD-KEUANGAN`, `ETL`, `DWH`, `DOCS`, `RECOVERY`, `ADMIN-USERS`, `CHANGE-PASSWORD`, `AUTH-PG`, `MIGRATE-AUTHDB`

---

## Testing Convention

Every new feature → reusable E2E script in `testing/api-e2e/` (API/curl); UI browser QA lives in `testing/ui-e2e/`:
- `testing/api-e2e/e2e-<feature>.sh` (curl-based, targets localhost ports)
- Per-service test wrappers: `apps_*/api-python/test.sh`, `apps_*/bff-api/test.sh`
- Python tests in `tests/` with pytest. TDD for service logic with non-trivial branching

---

## Dev Workflow

**Host**: Fedora 44 / kernel 7 / crun / SELinux Enforcing.
`podman build` inside `podman-compose up --build` fails at `pip install`/`npm install` due to SELinux MCS mprotect block.
Workaround: pre-build with `--security-opt label=disable`, then `up -d` without `--build`.
Compose already carries `security_opt: [label=disable]` per service.

Use **`Makefile`** shortcuts: `make build`, `make run`, `make health`, `make migrate`.

```bash
# Pre-build (only when pyproject.toml / package.json changes — source is bind-mounted)
for portal in zakat wakaf; do
  for svc in api-python report-api bff-api web-vue; do
    (cd apps_$portal/$svc && \
     podman build --security-opt label=disable -t isf-$portal-$svc:dev -f Dockerfile.dev .)
  done
done

# Start (no --build)
cd infra
podman-compose -f docker-compose.zakat.yml up -d   # → http://localhost:5173
podman-compose -f docker-compose.wakaf.yml up -d   # → http://localhost:5174
```

`.env` optional — compose uses `${VAR:-...}` defaults for dev. Copy `.env.example → .env` to override HOST_IP, Google OAuth, etc.

> ⚠️ Never host the working repo on NTFS — the repo was lost once (2026-05-27) due to NTFS corruption. Working tree is now at `~/workshop/isf-app/` (ext4).

---

## Subagent Skills (untuk Workflow)

> **Default: lingkungan herdr** (user selalu bekerja di herdr; cek `HC_TERMINAL_ID`): sub-agent untuk pekerjaan paralel/panjang dijalankan
> sebagai terminal `hc` (`hc run --bg --name <nama> --cwd <worktree> -- claude --agent <nuwis-agent> ...`)
> di git worktree terpisah, bukan Agent in-process, agar terlihat & bisa di-attach user.
> Detail: `.claude/rules/herdr-subagents.md`.
>
> **Keamanan**: setiap agent `nuwis-*` memuat bagian "Ketentuan Keamanan" (hasil audit 2026-12-04);
> checklist lengkap di `.claude/skills/nuwis-skill-security-review.md` (A1–A12, B1–B16, C1–C9, D, E1–E6, F).

### Agents — gunakan sebagai `subagent_type` di `Agent` tool atau Workflow scripts

| agentType | Model | Domain | Path scope |
|---|---|---|---|
| `nuwis-architect` | sonnet | Orchestrator: fitur baru + migrasi | semua layer |
| `nuwis-ui-builder` | haiku | Vue 3 frontend | `apps_{portal}/web-vue/src/` |
| `nuwis-bff-builder` | haiku | BFF-API gateway | `apps_{portal}/bff-api/app/` |
| `nuwis-python-builder` | haiku | Business API + report-api | `apps_{portal}/api-python/` + `report-api/` |
| `nuwis-db-migrator` | haiku | DB migrations + DWH views | `infra/db/migrations/` |
| `nuwis-seed-gen` | haiku | Seed SQL menu + role_menu | `infra/db/migrations/seed/` |
| `nuwis-legacy-reader` | sonnet† | Baca & analisis kode DAF legacy | `docs/legacy-apps/{modul}/` |
| `nuwis-schema-analyst` | sonnet | Analisis schema PostgreSQL + DWH | business DB |
| `nuwis-test-gen` | haiku | E2E curl scripts + pytest | `testing/api-e2e/` |
| `nuwis-validator` | sonnet | Parity check legacy vs baru | semua layer |
| `nuwis-security-reviewer` | sonnet | Security review read-only (authz, SQLi, maker-checker, log sensitif) | semua layer |
| `nuwis-doc-gen` | haiku | specs.md + plan.md + ADR | `docs/` |
| `nuwis-userguide` | haiku | Panduan operator MkDocs | `docs/panduan/` |

† escalate ke opus untuk modul >5 dialog atau logika akuntansi kompleks

### Skills — reference docs dibaca oleh agents (atau via Skill tool)

| Skill | Dipakai oleh | Konten |
|---|---|---|
| `nuwis-skill-vue-isf` | ui-builder | Konvensi Vue 3 spesifik isf-app |
| `nuwis-skill-bff-proxy` | bff-builder | Pola BFF-API routes + proxy |
| `nuwis-skill-fastapi-isf` | python-builder | Pola FastAPI api-python |
| `nuwis-skill-pg-migration` | db-migrator | Pola migration PostgreSQL |
| `nuwis-skill-seed-sql` | seed-gen | Pola seed SQL menu & role_menu |
| `nuwis-skill-daf-reader` | legacy-reader | Panduan baca kode legacy DAF |
| `nuwis-skill-parity-check` | validator | Metodologi validasi parity |
| `nuwis-skill-security-review` | security-reviewer | Checklist keamanan A–F + filter false positive |
| `nuwis-skill-e2e-script` | test-gen | Pola E2E smoke test script |
| `nuwis-skill-mkdocs-isf` | userguide | Template MkDocs panduan operator |

```js
// Contoh di Workflow script
const ui = await agent("Buat MuzakkiPage", { agentType: 'nuwis-ui-builder', model: 'haiku' })
const bff = await agent("Tambah endpoint /api/muzakki", { agentType: 'nuwis-bff-builder', model: 'haiku' })
```

---

## What This Agent Does NOT Do

- No backend code (bff-api, api-python, report-api)
- No database queries or migrations
- No Docker/podman compose changes
- No direct calls to api-python (:8000) or report-api (:8010) from frontend
- No raw `fetch()` — always use `shared/api/client.ts`
- No Options API, no Vuex, no Axios
- No inline `style="..."` — Tailwind classes only

---

## Agent skills

### Issue tracker

Issues live in GitHub Issues on `wisnu/isf-app` (via `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five canonical labels (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.
