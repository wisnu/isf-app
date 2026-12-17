# CHECKPOINT — Migrasi Legacy `personalia` (`generalaffair` + `hr`, Portal Zakat)

**Tanggal Checkpoint:** 2026-12-06 (WITA / UTC+8) — update pasca Gelombang 4  
**Branch aktif:** `dev` (repo `/home/ubuntu/workshop/isf-app`, clean working tree, **belum di-push**)  
**Target Portal:** **Zakat saja** (`apps_zakat/`, DB dev `mziss_laz_dev` & `isf_auth_zakat_dev`). Jangan menyentuh `apps_wakaf/`, `infra/.env`, atau `docs/legacy-apps/`.  
**Dokumen Induk:** [README.md](README.md) · **Daftar Todos:** [docs/todos/README.md](../README.md)

Dokumen ini disiapkan agar sesi **Claude Code** berikutnya dapat langsung melanjutkan pekerjaan tanpa mengulang analisis dari awal.

---

## 1. Status Global Saat Ini

| Fase / Gelombang | Cakupan | Status | Keterangan / Artefak |
|---|---|---|---|
| **Sync Skills & Adapters** | `docs/nuwis-agents/` → `.claude/`, `.agents/`, `GEMINI.md` | **SELESAI** | Commit `6540a8c` (`install.sh --update` & `agy/install.sh --regen --update`, 0 diff) |
| **Fase A (Analisis + Specs + Plan)** | Seluruh 9 grup kerja (`002`–`010`) + tracker `001` | **SELESAI** | Commit `b20640d` (docs-only, bebas secret/DSN) |
| **Keputusan Arsitektur (`K1–K10`)** | Semua opsi rekomendasi | **DISETUJUI USER** | Disetujui penuh pada 2026-12-06; detail di [README.md §4](README.md#4-keputusan-terbuka--status-persetujuan-k1k10) |
| **Fase B — Gelombang 1** | **Grup 9** (Fondasi `hr` & AuthZ), **Grup 2** (Hubungan Eksternal), **Grup 1** (Aset Tetap & Depresiasi) | **AKTIF di dev** | Commit `8a106f1`, `b6b9e6d`, `8e5b27b`, `0ff8341`, `6a1e0b9`, `8433dae`, `57fa060` (**SQL BELUM DI-APPLY ke DB dev & container BELUM di-restart**) |
| **Fase B — Gelombang 2** | **Grup 3** (`generalaffair` Inventaris ATK + 5 Laporan) & **Grup 4** (`hr` Parameter Organisasi & Master HR) | **MERGED KE `dev` & TERVERIFIKASI** | `20285d3`, `35a573b`, `82fdf98`, `30e5c4c` — detail & urutan apply di [README.md §7](README.md#7-progres--verifikasi-fase-b-gelombang-2-grup-3-grup-4) — **AKTIF di dev** (SQL applied, container recreated, 5 E2E live lulus; [README §8](README.md#8-aktivasi-dev-gelombang-1--2--tindak-lanjut-2026-12-06-disetujui-user)) |
| **Fase B — Gelombang 3** | **Grup 5** (`hr` Data Karyawan, Karier, Pelatihan & Laporan) | **AKTIF di dev** | Merge `4165a46` + `fix(hr-pii)`; E2E live 71 cek lulus; review 0 HIGH/0 MEDIUM — [README §9](README.md#9-fase-b-gelombang-3--grup-5-data-karyawan-karier-pelatihan--prestasi) |
| **Fase B — Gelombang 4** | **Grup 6** (Kehadiran & Cuti), **Grup 7** (Penggajian AST), **Grup 8** (Kinerja PA/PPK) | **AKTIF di dev** | Merge `b4d5ecb`, `6c53801`, `17aa47f` + fix `46d4ae4`, `1845081`; review 0 HIGH/0 MEDIUM; SQL 005–007 applied; 3 E2E live lulus — [README §11](README.md#11-fase-b-gelombang-4--grup-6-kehadiran--cuti-grup-7-penggajian-grup-8-kinerja) |

---

## 2. Apa yang Sudah Selesai di `dev` (Gelombang 1)

### A. Commit History Relevan
- `6540a8c` — `[DOCS] chore(nuwis): sync skills, agents, and adapters from latest docs`
- `b20640d` — `[PERSONALIA-MIGRATION] docs(personalia): Fase A gap analysis, specs, plan grup 002-010 + keputusan K1-K10`
- `8a106f1` — `[PERSONALIA-MIGRATION] merge(hr-authz): Gelombang 1 Grup 9 fondasi domain hr & otorisasi HR/GA`
- `b6b9e6d` — `[PERSONALIA-MIGRATION] merge(ga-external-relations): Gelombang 1 Grup 2 Hubungan Eksternal`
- `8e5b27b` — `[PERSONALIA-MIGRATION] merge(ga-fixed-asset): Gelombang 1 Grup 1 Aset Tetap & Depresiasi`
- `0ff8341` — `[PERSONALIA-MIGRATION] fix(wave1-integration): selaraskan ADR-0004, seed SPVGA-only K8, sort_order GA, dan test gate`
- `6a1e0b9` — `[PERSONALIA-MIGRATION] fix(security): persist guard-recomputed payload pada submit_for_auth dan blokir draft langsung aset GA`
- `8433dae` — `[PERSONALIA-MIGRATION] fix(wave1-integration): sesuaikan pola SQL scope_guard FIXED_ASSET & mock tx test`
- `57fa060` — `[PERSONALIA-MIGRATION] docs(todos): catat hasil integrasi, security review & regresi Gelombang 1`

### B. Ringkasan Artefak Gelombang 1 (`72` file diubah/ditambah dari `b20640d..HEAD`)
1. **ADR**:
   - `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`
   - `docs/adr/0004-otorisasi-generalaffair-asset.md`
2. **DB & Seed SQL *(BELUM di-apply ke DB dev)***:
   - `infra/db/migrations/seed/seed-roles-hr-parity.sql` (`MGR`, `GM`, `DIR`, `STAFF`)
   - `infra/db/migrations/personalia/001_asset_depreciation_guards.sql` (`uq_asset_tx_item_depr_period`)
   - `infra/db/migrations/dwh/v_ga_fixed_asset.sql` (`dwh.v_ga_fixed_asset`)
   - `infra/db/migrations/seed/seed-entity-config-ga-asset.sql` (`ga_asset_depreciation`, `ga_asset_mutation`)
   - `infra/db/migrations/seed/seed-menu-hr-otorisasi.sql` (`hr.approval.*`, `generalaffair.approval.asset`, pencabutan hak finance `SPVGA`)
   - `infra/db/migrations/seed/seed-menu-ga-external-relations.sql` (`sort_order` `1011–1013`)
   - `infra/db/migrations/seed/seed-menu-ga-fixed-asset.sql` (`sort_order` `1006–1009`, `QAC` di report, `SPVGA` di approver)
3. **Backend & Frontend (`apps_zakat/`)**:
   - `api-python`: `app/modules/hr/__init__.py`, `appadmin/service.py` (role parity), `distribution/scope_guard.py` (`FIXED_ASSET`), `finance/monitoring/authorization/{repo,service}.py` (persist guard-mutated payload di `submit_for_auth`), `generalaffair/external_relations/`, `generalaffair/assets/` (`gl_posting.py`, `authorization.py`, `repo/service/schema/router`).
   - `report-api`: `app/modules/hr/__init__.py`, `app/modules/generalaffair/assets/` (`safe_cell()` export `.xlsx`).
   - `bff-api`: `app/modules/hr/__init__.py`, `finance/monitoring.py` (gate `SPVGA`, `my_submissions` `O3=A`, blokir draft/edit langsung `ga_asset_*`), `generalaffair/external_relations.py`, `generalaffair/assets.py`.
   - `web-vue`: domain baru `modules/hr/`, `modules/appadmin/views/role-menu/RoleMenuView.vue`, `modules/finance/components/authorization/payload/GaAssetPayload.vue`, `modules/generalaffair/views/external-relations/*`, `modules/generalaffair/views/assets/*`, `shared/constants/{domains,menu-keys}.ts`, `types/authorization.ts`.
4. **Tests & E2E**:
   - Pytest baru/terupdate di `api-python/tests/{test_appadmin_roles_visibility.py,generalaffair/test_external_relations.py,generalaffair/test_assets.py}`, `report-api/tests/test_ga_assets_report.py`, `bff-api/tests/{test_hr_authorization_gate.py,test_ga_external_relations.py,test_ga_fixed_asset.py,test_donor_authorization.py}`.
   - Script E2E executable: `testing/api-e2e/e2e-{hr-ga-authorization,ga-external-relations,ga-fixed-asset}.sh`.

### C. Hasil Verifikasi & Security Review Terakhir (`dev` @ `8433dae`)
- **Security review (`nuwis-security-reviewer`)**: `0 HIGH, 1 MEDIUM` (`B12`/`B17`, preview spoofing pada jalur 2-langkah draft+submit) — **sudah diperbaiki di `6a1e0b9`**.
- `api-python` full pytest (`docker run --rm`): **938 passed, 16 skipped, 0 failed**.
- `report-api` full pytest (`docker run --rm`): **199 passed, 0 failed**.
- `bff-api` pytest (6 suite authz & GA): **60 passed, 0 failed**.
- `web-vue` (`npx vue-tsc --noEmit`): **exit 0 (0 error)**.
- `codemod-visual-tokens.mjs --check` (file Vue Gelombang 1): **`cek: 0 file`** *(file pra-eksis di luar cakupan: `modules/fundraising/views/account-manager/AccountManagerFormView.vue`)*.
- `bash -n` pada 3 E2E script: **exit 0**.

---

## 3. Catatan Lingkungan, Constraint & Pitfall Penting

1. **Docker & Pytest (WAJIB DIPERHATIKAN)**:
   - **JANGAN** jalankan `docker exec isf-zakat-api-python pytest` (akan gagal ~110 test karena env `INTERNAL_API_TOKEN` container live).
   - **SELALU** jalankan pytest lewat container bersih:
     ```bash
     sudo -n docker run --rm -v "$(pwd)/apps_zakat/api-python:/app" isf-zakat-api-python:dev python -m pytest -q
     sudo -n docker run --rm -v "$(pwd)/apps_zakat/report-api:/app" isf-zakat-report-api:dev python -m pytest -q
     sudo -n docker run --rm -v "$(pwd)/apps_zakat/bff-api:/app" isf-zakat-bff-api:dev python -m pytest tests/... -v
     ```
   - `vue-tsc` di repo utama: `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit` (di worktree: mount `src` & `tsconfig.json` ke `isf-zakat-web-vue:dev` agar `node_modules` image tetap terpakai).
   - Visual tokens: `cd apps_zakat/web-vue && node scripts/codemod-visual-tokens.mjs --check <files>`.
   - Catatan cleanup worktree: `docker run --rm` membuat `.pytest_cache` milik `root` di dalam mount; jika menghapus worktree nantinya, bersihkan cache milik `root` lewat `docker run --rm` terlebih dahulu sebelum `git worktree remove`.
2. **Keputusan & Aturan Aktif (`K1–K10`)**:
   - **Portal Isolation**: hanya `apps_zakat/` (`mziss_laz_dev` / `isf_auth_zakat_dev`). Jangan ubah `apps_wakaf/`.
   - **SQL Style**: wajib `CAST(x AS type)`, dilarang `x::type`. ID pakai `nextval('personalia.seq_*')` / advisory lock (`K9`), jangan bergantung pada `personalia.id_gen`.
   - **`personalia.individu`**: shared dengan Karyawan & `account_manager` — wajib proyeksi kolom eksplisit (larang `SELECT *`).
   - **Belum Diterapkan ke DB Dev**: seluruh SQL Gelombang 1 masih menunggu konfirmasi/eksekusi di environment dev.

---

## 4. Langkah Selanjutnya untuk Claude Code

Saat memulai sesi di Claude Code:

### Opsi 1 — Aktivasi & E2E Live Gelombang 1 di Dev *(opsional sebelum / paralel dengan Gelombang 2)*
1. Minta konfirmasi user jika akan memodifikasi container/DB dev.
2. Restart container Zakat (`isf-zakat-api-python`, `isf-zakat-report-api`, `isf-zakat-bff-api`, `isf-zakat-web-vue`).
3. Apply ke **`mziss_laz_dev`** (baca DSN dari `infra/.env` di shell tanpa echo/log):
   - `infra/db/migrations/seed/seed-roles-hr-parity.sql`
   - `infra/db/migrations/personalia/001_asset_depreciation_guards.sql`
   - `infra/db/migrations/dwh/v_ga_fixed_asset.sql`
   - `infra/db/migrations/seed/seed-entity-config-ga-asset.sql`
4. Apply ke **`isf_auth_zakat_dev`**:
   - `infra/db/migrations/seed/seed-menu-hr-otorisasi.sql`
   - `infra/db/migrations/seed/seed-menu-ga-external-relations.sql`
   - `infra/db/migrations/seed/seed-menu-ga-fixed-asset.sql`
5. Verifikasi live E2E (`testing/api-e2e/e2e-hr-ga-authorization.sh`, `testing/api-e2e/e2e-ga-external-relations.sh`, `testing/api-e2e/e2e-ga-fixed-asset.sh`). Catatan: pastikan 1 pending legacy `HR002` di `enterprise.otorentri` ditangani sebelum cut-over.

### Opsi 2 — Lanjut **Fase B Gelombang 2** *(User sudah memilih opsi B)*
Kerjakan **2 grup paralel** (masing-masing di worktree/branch terpisah dari `dev` terkini):

1. **Grup 3 — Inventaris ATK & 5 Laporan (`generalaffair`)**
   - Rujukan: [2026-12-06-004-ga-atk-inventory/](../2026-12-06-004-ga-atk-inventory/) (`MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`, `SUMMARY.md`).
   - Keputusan relevan: **`K3`** (direct write teraudit, `FOR UPDATE`, `qty > 0`, Stock Opname immutable, bersihkan 78 baris `inventorystock` `branchcode IS NULL` + tambah `UNIQUE (invid, branchcode)` & `NOT NULL`, perbaiki swap `R`/`T` di Rekap ATK, **tanpa** GL/core posting).
   - Catatan integrasi dengan Gelombang 1:
     - `generalaffair/routes.ts` dan `generalaffair/menu.ts` sudah berisi modul Document, Hubungan Eksternal (`sort_order` `1011–1013`), dan Aset Tetap (`sort_order` `1006–1009`) → pilih `sort_order` seed menu yang **tidak bentrok** (mis. mulai `1014+`).
     - Konfirmasikan detail opsi terbuka spesifik Grup 3 di `specs.md` (terutama penomoran `sort_order` & konfirmasi singkat opsi standar `A` sesuai `K3`/`K9`) sebelum menulis kode jika masih ada poin di luar `K1–K10`.

2. **Grup 4 — Parameter Organisasi & Master HR (`hr`)**
   - Rujukan: [2026-12-06-005-hr-org-master-parameter/](../2026-12-06-005-hr-org-master-parameter/) (`MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`, `SUMMARY.md`).
   - Keputusan relevan: **`K5`** (domain `hr` sudah aktif di fondasi Grup 9: `modules/hr/{menu,routes}.ts`, `shared/constants/domains.ts`, `api-python/app/modules/hr/`, `bff-api/app/modules/hr/`, `report-api/app/modules/hr/`), **`K7`** (`employee_id` opsional di `appadmin/users` sinkron ke `personalia.logincorporate`, guard C3/C7 khusus `ADM`), **`K8`** (Job Desk upload/download di disk terkanonik via `read_upload` + `Path.resolve()`), **`K9`** (`nextval('personalia.seq_*')`).
   - Catatan integrasi dengan Gelombang 1:
     - Domain `hr` **tidak perlu dibuat ulang** — isi `apps_zakat/web-vue/src/modules/hr/{menu,routes}.ts` serta tambah router `hr` di `api-python` dan `bff-api` (didaftarkan di `app/main.py` masing-masing).
     - Pastikan `appadmin/users` yang menyentuh `logincorporate` tetap memverifikasi hak `ADM` dan memelihara test di `api-python` & `bff-api`.

---

## 4b. Catatan Gelombang 2
- Sub-agent `nuwis-architect` bisa memecah kerja ke sub-worktree sendiri (`atk-{db,api,rpt,bff,ui}`); bersihkan setelah merge.
- `hc wait` hanya menerima **satu** terminal dan berhenti setelah `--timeout` (default 180 s) — cek `AGENT-REPORT.md`/status sebelum menganggap selesai.
- Migrasi `personalia/` paralel bisa bentrok nomor — cek saat merge (Gelombang 2: HR → `003`).
- Gelombang 3 (Grup 5) memakai `app/core/uploads.py` (Grup 4) & `employee_id` mapping di `appadmin/users`.

## 4c. Status Pasca Gelombang 4 (semua 9 grup sudah di `dev`)
- Semua grup Fase B (1–9) ter-merge & aktif di dev; belum di-push, produksi belum di-apply.
- Sisa pekerjaan: keputusan bisnis & gap di README §9 "Terbuka" dan §11 "Terbuka"; user dev `STAFF`/`MGR` ber-mapping `logincorporate` untuk uji ESS; rencana apply produksi (urutan SQL per gelombang di README §6–§11, pra-cek duplikat/orphan di `mziss_laz`) — **butuh persetujuan terpisah**.

## 5. Prompt Siap-Pakai untuk Memulai di Claude Code

Salin prompt berikut ke sesi **Claude Code** baru di `/home/ubuntu/workshop/isf-app`:

```text
Baca @docs/todos/2026-12-06-001-personalia-legacy-gap/CHECKPOINT.md dan @docs/todos/2026-12-06-001-personalia-legacy-gap/README.md.

Konteks singkat: Fase A selesai (`b20640d`), keputusan K1-K10 disetujui, dan Fase B Gelombang 1 (Grup 9, Grup 2, Grup 1) sudah ter-merge ke branch `dev` serta lolos security review & full regression (`57fa060` + docs update), namun SQL-nya belum di-apply ke DB dev.

Tugas sekarang:
1. Cek `git status` & `git log -n 5 --oneline` di `dev`.
2. Tinjau `docs/todos/2026-12-06-004-ga-atk-inventory/{specs,plan,SUMMARY}.md` (Grup 3 ATK) dan `docs/todos/2026-12-06-005-hr-org-master-parameter/{specs,plan,SUMMARY}.md` (Grup 4 HR Org Master).
3. Rangkum singkat apakah ada keputusan detail di `004` & `005` yang belum terkunci oleh `K1-K10`, siapkan rencana kerja paralel Gelombang 2 (2 worktree dari `dev`: `feat/ga-atk-inventory` dan `feat/hr-org-master`), dan tanyakan konfirmasi sebelum mulai menulis kode. (Atau jika saya minta apply SQL Gelombang 1 dulu, ikuti urutan di CHECKPOINT §4 Opsi 1.)
```
