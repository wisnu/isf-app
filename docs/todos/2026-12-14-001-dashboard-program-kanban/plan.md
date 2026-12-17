# Plan: Dashboard Program — Kanban Posisi Penyaluran
**Dibuat**: 2026-12-14
**Target Portal**: zakat saja
**Spec**: `specs.md` (folder ini)
**Worktree**: `isf-app-wt/dashboard-program-kanban` (branch `feat/dashboard-program-kanban`)

Urutan: python → bff → seed-verify → ui → test → security. Layer 1 (DB) **tidak ada** (tanpa migrasi/DWH).
Python dan BFF boleh paralel karena kontrak endpoint dibekukan di specs.md §Endpoint; UI menunggu BFF terkonfirmasi.
Larangan untuk semua builder: jangan sentuh `infra/.env`, jangan tulis secret, jangan push/merge, jangan migrasi DB, jangan restart container tanpa izin.

## Layer 1 — DB
- [x] Tidak ada (read-only atas `program.*`). Bila `EXPLAIN` menunjukkan seq scan lambat pada `program.realization.realmemoid` → **laporkan**, jangan buat index.

## Layer 2 — Python API (nuwis-python-builder, haiku)
- [x] `apps_zakat/api-python/app/modules/distribution/dashboard/__init__.py`
- [x] `.../dashboard/schema.py` — `MemoPipelineCard`, `MemoPipelineStage`, `MemoPipelineResponse` (field English snake_case sesuai specs).
- [x] `.../dashboard/service.py` — `classify_stage(...)` (fungsi murni) + `get_memo_pipeline(date_from, date_to, memo_type, branch_code)`: satu query CTE, parameterized, `CAST(... AS ...)`, selalu 4 kolom urut tetap.
- [x] `.../dashboard/router.py` — `GET /distribution/dashboard/memo-pipeline`; validasi ISO date, rentang ≤ 366 hari, `memo_type` ∈ {R,N}; `ScopeBranch` menimpa `branch_code`; `ping()`→503; error 500 via `safe_error`.
- [x] Daftarkan router di `apps_zakat/api-python/app/main.py` (impor dekat baris 61–62, `include_router(..., prefix="/api")` dekat baris 242).
- [x] `apps_zakat/api-python/tests/test_distribution_memo_pipeline.py` — pytest tanpa Postgres (monkeypatch `fetch_all`, pola `tests/test_branch_scoping_distribution.py`): `classify_stage` (4 cabang + prioritas partial>lpj + nominal sama persis → bukan partial + COALESCE statusreclpj NULL), perakitan 4 kolom (kolom kosong, count/total dari agregat, items ≤ 50), validasi param (422), `scope_branch` menimpa `branch_code`.

**Kriteria selesai**: pytest hijau; endpoint di dev (lewat docker run/curl internal) mengembalikan angka §Angka Verifikasi; tidak ada `::` cast / f-string berisi input user di SQL.
```bash
cd /home/ubuntu/workshop/isf-app-wt/dashboard-program-kanban
sudo -n docker run --rm -v "$PWD/apps_zakat/api-python":/app -w /app isf-zakat-api-python:dev \
  python -m pytest tests/test_distribution_memo_pipeline.py -v
sudo -n docker run --rm -v "$PWD/apps_zakat/api-python":/app -w /app isf-zakat-api-python:dev \
  python -m pytest tests/test_branch_scoping_distribution.py -q   # regresi scope distribution
```
(Memori: `docker exec` pytest ke container berjalan memberi 401 palsu — pakai `docker run` di worktree.)

## Layer 3 — BFF (nuwis-bff-builder, haiku)
- [x] `apps_zakat/bff-api/app/modules/distribution/dashboard.py` — route `GET /api/distribution/dashboard/memo-pipeline`; `require_any_menu(memo-regular, memo-non-regular, action='view')`; `memo_type` dipaksa sesuai hak menu (`has_menu`); single → `branch_code=primary_branch` dipaksa + `**branch_scope(request)`; `date_from`/`date_to` wajib (422 `VALIDATION_ERROR`); proxy `get_api_python`, relay status/JSON.
- [x] Daftarkan di `apps_zakat/bff-api/app/main.py` (impor dekat baris 64–65, `include_router` dekat 260–261).
- [x] Pytest BFF bila pola test dist ada di `apps_zakat/bff-api/tests/` (any-of lolos untuk satu key, 403 tanpa key, single-branch memaksa cabang, memo_type dipaksa).

**Kriteria selesai**: path BFF terkonfirmasi (curl login dev → 200 + payload); user tanpa kedua menu → 403 `MENU_DENIED`; single-branch dengan `branch_code=<cabang lain>` tidak bocor.
```bash
cd /home/ubuntu/workshop/isf-app-wt/dashboard-program-kanban
sudo -n docker run --rm -v "$PWD/apps_zakat/bff-api":/app -w /app isf-zakat-bff-api:dev python -m pytest -q
```

## Layer 4 — Seed (nuwis-seed-gen, haiku) — **VERIFIKASI SAJA, no-op**
- [x] Konfirmasi 3-way: `shared/constants/menu-keys.ts:91-92` ↔ `routes.ts:85-94` ↔ seed menu/role_menu existing untuk `distribution.program.memo-regular` & `memo-non-regular` (SELECT read-only di `isf_auth_zakat_dev`; jangan seed ke `isf_auth_zakat` produksi).
- [x] Catat role mana yang punya `view` di kedua key (dipakai E2E user). **Tidak** membuat file `seed/*.sql` baru.

**Kriteria selesai**: laporan 1 paragraf "key terkonfirmasi, role X/Y punya view, tidak ada seed baru".

## Layer 5 — UI (nuwis-ui-builder, haiku) — mulai setelah Layer 3 terkonfirmasi
- [x] `apps_zakat/web-vue/src/modules/distribution/components/dashboard/types.ts`
- [x] `.../components/dashboard/useMemoPipeline.ts` (composable berbasis `useFetch`, filter default tahun berjalan, validasi rentang)
- [x] `.../components/dashboard/MemoPipelineKanban.vue` (filter, 4 kolom, kartu, state loading/error/empty, responsif, Lucide, tanpa inline style)
- [x] Pasang di `.../views/DashboardView.vue` di bawah `ModuleDashboard`, `v-if` any-of `auth.hasMenu(MENU_KEYS...)`.
- [x] Tidak ada perubahan `routes.ts` / `menu.ts` / `menu-keys.ts` (key sudah ada).

**Kriteria selesai**: `vue-tsc` bersih; tampilan terverifikasi di browser dev (skill `run-isf-app`): 4 kolom, angka cocok §Angka Verifikasi, badge umur & pengembalian, klik kartu → route memo yang benar, error state saat BFF mati.
```bash
cd /home/ubuntu/workshop/isf-app-wt/dashboard-program-kanban/apps_zakat/web-vue
npx vue-tsc --noEmit
npx vitest run src/modules/distribution   # bila ada test composable
```

## Layer 6 — Test (nuwis-test-gen, haiku)
- [x] `testing/api-e2e/e2e-dashboard-program-kanban.sh` (pola `testing/api-e2e/e2e-branch-scoping-distribution.sh`: `source _internal-token.sh`, env `*_USER/*_PASS` dari env, tanpa password di script, `BASE_URL` default `http://localhost:7000`; catatan cookie dev lewat host easypanel). Cek: 401 tanpa login; 403 user tanpa menu; 200 + 4 kolom urut tetap; Σ count = total; angka dev (jika `E2E_EXPECT_DEV=1`); `items` ≤ 50 & urut; `memo_type=R|N` menyaring; 422 untuk `date_from` kosong/format salah/rentang > 366/`memo_type=X`; single-branch tidak bisa melihat cabang lain.
- [x] `chmod +x`, `jq` untuk parsing.

**Kriteria selesai**: script exit 0 di dev dengan user all-branch dan single-branch.
```bash
BASE_URL=https://isf-zakat.ekyqmp.easypanel.host E2E_PASS=<password-dev> bash testing/api-e2e/e2e-dashboard-program-kanban.sh
```

## Layer 7 — Security (nuwis-security-reviewer, sonnet)
- [x] Review diff `base=dev`: scope cabang (endpoint agregat), gate any-of + paksa `memo_type`, validasi input/SQLi (parameterized, CAST), kebocoran PII, DoS (rentang/limit), error leakage.
- [x] Simpan `SECURITY-REVIEW.md` di folder ini; HIGH wajib diperbaiki sebelum dinyatakan selesai.

## Verifikasi akhir (architect — Langkah 6, butuh izin restart terpisah)
1. Seed: tidak ada yang di-apply.
2. Restart service dev sesuai prosedur lingkungan (docker compose easypanel zakat) — **hanya setelah user menyetujui**.
3. `bash testing/api-e2e/e2e-dashboard-program-kanban.sh`.
4. Tanpa `nuwis-validator` (bukan migrasi legacy).
5. Commit per layer dengan tag `[DASHBOARD-PROGRAM]`; push/merge oleh user.

## Hasil (2026-12-14)
- pytest api-python 29 passed; pytest BFF 21 passed; vue-tsc bersih.
- E2E `testing/api-e2e/e2e-dashboard-program-kanban.sh` di dev (HADI all-branch, NOACCTEST single-branch, RAIS tanpa menu): 25/25 PASS, angka 245/66/0/197 cocok.
- Security review: PASS (0 HIGH/MEDIUM) — `SECURITY-REVIEW.md`.
- Browser (headless, HADI, 1600px): 4 kolom, filter, progress bar, "Menampilkan 50 dari N", klik kartu → route memo non-rutin. Viewport 800px hanya dicek sebagian (filter wrap rapi; scroll horizontal kolom belum ter-screenshot).
- Seed: no-op — DIST & SPVDIST sudah punya `view` di kedua menu memo (`isf_auth_zakat_dev`).

## Addendum — Detail kartu (2026-12-14)
- [x] api-python: route + service `get_memo_pipeline_detail` + 10 pytest (stage paritas Decimal, filter memo_type, in_scope 404, 422)
- [x] BFF: route detail + `_allowed_memo_type` + 4 pytest (403, paksa memo_type & cabang, 422 id non-angka)
- [x] FE: `MemoPipelineDetailModal.vue`, kartu → modal; vue-tsc bersih
- [x] E2E: +9 kasus detail → 34 PASS / 1 SKIP (memo cabang lain: dev tidak punya memo cabang ≠ 001; tercakup pytest `in_scope`)
- [x] Browser: modal MAI.DPNY/00902/2026 (Realisasi Sebagian, 86%), ganti kartu memuat ulang data, "Buka halaman memo" → route non-rutin
