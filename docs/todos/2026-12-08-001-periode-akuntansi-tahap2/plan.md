# Plan: Periode Akuntansi Tahap 2 — Buat Tahun & Tandai Hari Libur/Kerja
**Dibuat**: 2026-12-08
**Target Portal**: zakat (`mziss_laz[_dev]`, `isf_auth_zakat[_dev]`)
**Rujukan**: `specs.md`, `MIGRATION_ANALYSIS.md` (folder ini)

## Urutan Eksekusi

Python → BFF → Seed → UI → Test → Security. Tidak ada layer DB (tanpa migrasi/DWH).
Layer 2 (Python) dan Layer 4 (Seed — file SQL saja) bisa ditulis paralel; **apply** entity_config **setelah** api-python baru berjalan.
Jangan menyentuh `isf_auth_zakat` / `mziss_laz` produksi dan container `isf-app_zakat-*`; semua apply ke DB `_dev`.

---

## Layer 0 — Gate keputusan (sebelum coding)

- [ ] Jawaban atas pertanyaan di `AGENT-REPORT.md` (terutama: P1 maker `branch_access='all'` vs user dev, P2 `periodid` budgetperiod, P3 ADM sebagai maker)
- [ ] `psql` (SELECT saja) verifikasi ulang: `max(periode_code)`, `transaction.seq_budgetperiod` ≥ `max(periodid)`, nama kolom `transaction.parameter.parametervalue`

**Selesai bila**: semua pertanyaan "blokir" terjawab/diasumsikan secara tertulis.

---

## Layer 1 — DB/DWH

- [x] Tidak ada migrasi dan tidak ada DWH view (semua tabel sudah ada).
- [ ] `EXPLAIN` query cek jurnal D6 di `mziss_laz_dev` (tidak ada index `journal_date`); bila > ~200 ms, catat sebagai tindak lanjut index terpisah (bukan bagian tahap ini).

---

## Layer 2 — Python API (nuwis-python-builder)

Path: `apps_zakat/api-python/app/modules/finance/master/accounting_period/`

- [ ] `authorization.py` (baru)
  - [ ] konstanta `ENTITY_YEAR='accounting_year_create'`, `ENTITY_DAY='accounting_day_update'`, `HOLD_STATUSES=('PENDING','PROCESSING')`
  - [ ] `canonical_year_payload()` / `canonical_day_payload()` — kanonkan tipe, buang kunci reserved (`summary`, `before`, `user_id`, `inputer_id`, …), set `action`
  - [ ] `year_create_submit_guard` (asynccontextmanager): advisory lock `acc_period:year` → tolak 409 bila ada submission lain `PENDING/PROCESSING` (global) → validasi Y1–Y7 → stamp `summary`
  - [ ] `day_update_submit_guard`: advisory lock `acc_period:day:{date}` → hold per `payload->>'date'` (D8) → validasi D1–D7 dengan `FOR UPDATE` → stamp `before`
  - [ ] `dispatch_year_create(payload, user_id, branch_code) -> int` — satu `transaction()`, lock, re-validasi Y2/Y3/Y7, insert tahun/bulan/hari persis `specs.md` §Insert, `budgetperiod` bila belum ada (`periodid` dari `nextval('transaction.seq_budgetperiod')`), return `year`
  - [ ] `dispatch_day_update(...)` — lock, `FOR UPDATE` hari aktif + hari target, re-validasi D1–D6, `UPDATE` (T→F: `'F'`/`'C'`; F→T: `'T'`/`'O'`), return `YYYYMMDD`
  - [ ] `list_pending()` — dua entity, status hold, max 500, tanpa `submitted_by`
- [ ] `service.py`: `get_next_year()`, `build_calendar(year, eom, eoy, holidays)` (murni, mudah dites), `MONTH_NAMES_ID`, `read_period_params(conn)` (fallback 31/12, validasi rentang)
- [ ] `schema.py` (opsional): model respons `next-year`, `pending`
- [ ] `router.py`: `GET /next-year`, `GET /pending` — didaftarkan **sebelum** route `/years/{year}/...`; `ping()` + 503 `DB_UNAVAILABLE`
- [ ] `finance/monitoring/authorization/service.py`: `_register_defaults()` +2 `register_dispatcher`; `_HOLD_GUARD_PROVIDERS` +2 baris
- [ ] **Jangan** mengubah `ENTITY_TRANSACTION_CODE`
- [ ] Aturan kode: parameterized `$n`, `CAST(x AS type)` (bukan `::`), pesan error Indonesia via `safe_error`, identifier English

**Selesai bila**: pytest Layer 6 hijau; `docker run` pytest di worktree (bukan `docker exec` — lihat memory *worktree-test-commands*); tidak ada f-string nilai pengguna di SQL.

---

## Layer 3 — BFF (nuwis-bff-builder)

- [ ] `apps_zakat/bff-api/app/modules/finance/accounting_period.py`
  - [ ] `GET /next-year`, `GET /pending` → `require_menu(_MENU)` + proxy
  - [ ] `POST /years` → `require_menu('finance.parameter.accounting_period.create_year', 'tambah')`; model pydantic `extra='forbid'` (`year:int`, `description:str|None≤100`, `holiday_dates:list[date]≤366`)
  - [ ] `PATCH /days/{date}` → `require_menu('…edit_day', 'edit')`; path pattern tanggal; model `is_workday:bool`, `description:str|None`
  - [ ] helper `_require_all_branches(request)` → 403 `BRANCH_DENIED` bila `branch_access != 'all'`
  - [ ] `_submit(...)` memanggil `/api/finance/monitoring/authorization/save-and-submit/` dengan `params={user_id, branch_code=resolve_branch(request, None)}`; `audit.log` metadata saja
  - [ ] perbarui docstring modul (tidak lagi read-only)
- [ ] `apps_zakat/bff-api/app/modules/finance/monitoring.py`
  - [ ] `_ENTITY_MENU` +2, `_APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD`, `_ENTITY_APPROVER_MENU` +2
  - [ ] `_GLOBAL_ONLY_ENTITIES` + cek `branch_access=='all'` di **semua** jalur submit generik (`save-and-submit`, `POST /submission/`, `…/submit`, `PUT save-and-submit/{id}`)
- [ ] Router sudah terdaftar di `main.py` (tahap 1) — verifikasi saja

**Selesai bila**: single-branch user → 403 `BRANCH_DENIED` di jalur dedicated **dan** generik; field asing → 422; `curl` tanpa `X-Requested-With` → 403 CSRF.

---

## Layer 4 — Seed (nuwis-seed-gen) — DB dev saja

- [ ] `infra/db/migrations/seed/seed-menu-accounting-period-write.sql` (target `isf_auth_zakat_dev`)
  - [ ] menu: `…accounting_period.create_year`, `…accounting_period.edit_day` (group `Parameter`, `route_path NULL`), `finance.approval.accounting_period` (group `Keuangan / Otorisasi`, `route_path NULL`); `sort_order` = nilai yang belum dipakai (cek `SELECT` dulu; 209/210 sudah terpakai)
  - [ ] role_menu_permission: ACC/KEU → `create_year` (`view`,`tambah`), `edit_day` (`view`,`edit`); SPVACC/ADM → `finance.approval.accounting_period` (`view`,`edit`,`detail`)
  - [ ] `ON CONFLICT DO NOTHING`; bump `menu_cache_version`
- [ ] `infra/db/migrations/seed/seed-entity-config-accounting-period.sql` (target `mziss_laz_dev`): 2 baris `otorisasi.entity_config (entity_type, module='finance', level_required=1, label, menu_key='finance.monitoring.authorization')`, `ON CONFLICT (entity_type) DO NOTHING`

**Apply** (setelah api-python baru jalan; DSN dari `infra/.env`, jangan di-echo):
```bash
bash -c 'set -a && source infra/.env && set +a && psql "$ISF_AUTH_DATABASE_URL_ZAKAT" -f infra/db/migrations/seed/seed-menu-accounting-period-write.sql'
bash -c 'set -a && source infra/.env && set +a && psql "$DATABASE_URL_ZAKAT" -f infra/db/migrations/seed/seed-entity-config-accounting-period.sql'
```
Verifikasi dulu `SELECT current_database()` = `*_dev` sebelum apply. **Logout + login** ulang user uji.

**Selesai bila**: 3-way consistency `menu-keys.ts` ↔ seed ↔ BFF `require_menu`/`_ENTITY_*` cocok.

---

## Layer 5 — UI (nuwis-ui-builder) — skill `vue-primevue-zakat-ui` berlaku

- [ ] `shared/constants/menu-keys.ts` +3 key
- [ ] `types/authorization.ts` `ENTITY_APPROVER_MENU` +2
- [ ] `AccountingPeriodView.vue` — tombol "Buat Tahun {N}" di `PageHeader #actions` (`v-if` sub-key, nonaktif bila ada pending), muat `next-year` + `pending` bersama `loadOverview()`, badge "Menunggu otorisasi"/"Diproses" (tahun, hari), sel hari klik-able **hanya** bila sub-key `edit_day` ∧ `date > active_date` ∧ (`O` ∨ (`C` ∧ libur))
- [ ] `CreateYearModal.vue` — `Modal.vue`, `DateField.vue` (min/max di tahun target), daftar libur sebagai chip, ringkasan; loading + toast sukses/gagal + `finally`
- [ ] `EditDayModal.vue` — toggle kerja/libur, keterangan, peringatan jurnal; `dmy()` untuk tampilan
- [ ] `payload/AccountingPeriodPayload.vue` + entri `index.ts` (2 entity) — hanya membaca `payload`
- [ ] `AuthorizationView.vue` — opsi filter entity + ringkasan baris (pola `ga_asset_*`); cek `SubmissionHistoryView.vue`
- [ ] Tidak ada `fetch()` mentah, Options API, inline `style`, `alert()`/`console.log`; Tailwind + Lucide

**Selesai bila**: `docker run … npx vue-tsc --noEmit` bersih; maker melihat tombol, SPVACC tidak; sel masa depan interaktif, sel ≤ aktif tidak; renderer tampil di Otorisasi.

---

## Layer 6 — Test & Security

- [ ] `apps_zakat/api-python/tests/test_accounting_period_authorization.py`
  - [ ] `build_calendar`: tahun kabisat (366) vs biasa (365); Februari 28/29; `islastperiod` (`min(EOM, hari bulan)`); `is_lastyearperiode` hanya bulan 12; nama bulan Indonesia; `description` hari tanpa nol di depan; libur → `'F'/'C'`
  - [ ] `dispatch_year_create`: insert 1+12+365/366; `budgetperiod` tahun+12 (`periodvalue` 1..12, tidak dobel; **tidak** dibuat bila tahun sudah ada); tolak tahun bukan `max+1`; tolak tahun sudah ada (tanpa insert ganda); rollback penuh bila gagal di tengah
  - [ ] guard tahun: 409 bila ada PENDING lain; 422 `holiday_dates` di luar tahun
  - [ ] guard/dispatch hari: tolak `D ≤ aktif`; tolak status `A`, `C`+kerja; T→F tolak bila ada jurnal (`journal_date` dan `journal_date_posting`; jurnal tgl `D+1 00:00` **tidak** menghalangi); T→F set `'F'/'C'`; F→T set `'T'/'O'`; no-op ditolak; hold 409 per tanggal
  - [ ] maker = approver → 403 (service sudah ada; tes integrasi); approve oleh SPVKEU/SPVADM → 403 (gate approver)
  - [ ] fixture pakai transaksi yang di-rollback / DB dev dengan tahun uji; **tidak** menyentuh `dailybalance`/`journal` selain INSERT jurnal uji yang dibersihkan
- [ ] `testing/api-e2e/e2e-accounting-period.sh` (template terlampir; `nuwis-test-gen` melengkapi)
- [ ] Security review `/nuwis-security accounting-period-tahap2` lulus **tanpa HIGH** — fokus: jalur generik `save-and-submit` (celah branch_access), approver gate, validasi ulang dispatcher, tidak ada PII/log payload, SQL parameterized, tidak ada perubahan pada baris `≤ hari aktif`

---

## Verifikasi

```bash
# Dev stack (lihat memory dev-environment): restart setelah semua layer
cd infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml up -d

# E2E (kredensial dari env, jangan di-hardcode)
MAKER_USER=… MAKER_PASS=… CHECKER_USER=… CHECKER_PASS=… SINGLE_USER=… SINGLE_PASS=… \
  bash testing/api-e2e/e2e-accounting-period.sh                       # aman: berhenti di Tolak
E2E_ALLOW_CREATE_YEAR=1 … bash testing/api-e2e/e2e-accounting-period.sh  # PERMANEN: membuat tahun di dev
```

- [ ] E2E passed (mode aman)
- [ ] Login manual: maker ajukan tahun & ubah hari; approver (user lain) setujui di Otorisasi; tahun/hari berubah; badge hilang
- [ ] Verifikasi SELECT: `accountingday` ≤ hari aktif tidak berubah, `dailybalance` tidak berubah
- [ ] Panduan operator `/nuwis-userguide accounting-period` (opsional, setelah selesai)
