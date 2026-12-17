# Plan: Upload ZIS Non Rutin
**Dibuat**: 2026-12-18
**Target Portal**: `zakat` (`mziss_laz[_dev]`, `isf_auth_zakat[_dev]`)
**Kompleksitas**: TINGGI (parser per bank, posting jurnal SDULBA bertingkat, rollback `FOR UPDATE NOWAIT`, donor auto-create, 3 halaman) — turun ke SEDANG berkat reuse helper `zis_multi_bank`.
**Sumber**: `specs.md` (keputusan K1–K4, default A1–A8) + `MIGRATION_ANALYSIS.md`
**Rekomendasi model**: Layer 2 (`commit.py` create/delete) sebaiknya `opus`/`sonnet` (jurnal & rollback); layer lain `haiku` cukup.

## Urutan Eksekusi

```
Layer 1 (DB: cek saja) ─┐
Layer 4 (Seed)  ────────┼─ paralel (tidak saling bergantung; seed hanya butuh menu key & nama entity dari specs)
Layer 2 (api-python) ───┘
        │
        ▼
Layer 3 (BFF) ── bergantung kontrak Layer 2 (path & query)
        │
        ▼
Layer 5 (UI) ── bergantung kontrak BFF; boleh mulai paralel dengan Layer 3 memakai mock dari specs
        │
        ▼
Layer 6 (Test & Security) → Verifikasi
```

Dalam Layer 2: `parse.py` (TDD, tanpa DB) dan `repository.py` bisa paralel; `commit.py` menunggu `repository.py`; `service.py`/`router.py` menunggu `parse.py` + `repository.py`.
Dalam Layer 5: ketiga view + renderer otorisasi paralel setelah `routes.ts`/`menu-keys.ts` ditentukan.

> **Guard konflik merge**: sesi lain mengubah `zis_multi_bank/parse.py` & `hc_zis/*` (belum commit). **Jangan edit file di `zis_multi_bank/` maupun `hc_zis/`** — hanya `import`. Test Multi Bank harus tetap hijau.

---

## Layer 1 — DB/DWH (`nuwis-db-migrator`) — **tidak ada DDL**

- [ ] Konfirmasi (read-only, `mziss_laz_dev`): `batchupload`/`batchuploaditem` sudah punya kolom yang dipakai (`013_upload_zis_multi_bank_ensure_cols.sql` sudah ter-apply); catat hasil di `AGENT-REPORT` / komentar PR.
- [ ] Konfirmasi data: `cashaccount.productid` terisi untuk rekening uji Mandiri (`bankcode '001'`) & BSI (`'002'`); `productaccount` ada untuk cabang uji; `parameterglobal DEF_DONOR` ada.
- [ ] Ambil contoh format `transactionno` SDULBA dari data dev (read-only; hasil dipakai Layer 2).
- [ ] *Opsional, ditunda*: index `batchuploaditem(transactiondate, amount)` bila profiling cek duplikat per rekening lambat → migrasi terpisah `infra/db/migrations/transaction/0NN_...sql`; **jangan** dibuat tanpa bukti.
- Tidak ada DWH view (bukan laporan).

---

## Layer 2 — Python API (`nuwis-python-builder`)

Lokasi: `apps_zakat/api-python/app/modules/finance/upload/zis_non_routine/`. Pakai `CAST(x AS type)` bukan `::`; asyncpg; error via `safe_error`.

**TDD dulu** (`apps_zakat/api-python/tests/test_upload_zis_non_routine.py`, tulis test merah sebelum implementasi):

- [ ] Test **parser** (fixture sintetis dibangun di test dengan `xlwt`/`openpyxl`-setara **atau** byte fixture kecil di `tests/fixtures/zis_non_routine/`; cek `xlwt` tersedia di dev deps, bila tidak gunakan fixture biner minimal):
  - Mandiri `.xls`: baris mulai 2, hanya kredit>0, tanggal `d/m/Y` kol 2, stop 2 baris kosong, angka `1,000,000`
  - BSI `.xls`: mulai baris 13, hanya `CR`, tanggal `YYYY-MM-DD`
  - BSI `.csv`: skip 11 baris, hanya `K`, kutipan/koma di keterangan (modul `csv`), BOM/encoding
  - **Defensif**: sel debit kosong/`None`, tanggal rusak, nominal teks → baris invalid + pesan, **tidak raise**
  - ekstensi tak cocok per bank (`.csv` di Mandiri → `INVALID_FORMAT`); bank `003/004/005/006` → "Format mutasi bank <nama> belum didukung"
  - keterangan kosong → nama produk default; newline/backtick dibuang
- [ ] Test **validasi submit**: nominal ≤0/NaN/inf, tanggal rusak, deskripsi kosong, rows kosong, `is_valid=false` ditolak, `is_valid`/`total_amount` client diabaikan, rekening di luar scope cabang → 404, produk default kosong → 422, **tanpa fallback `'001'`**.
- [ ] Test **duplikat per rekening** (K3): sama `(rekening, tgl, desc, amount)` → duplikat; rekening berbeda → **bukan** duplikat; duplikat dalam satu file **bukan** duplikat (A6); item batch `'M'` dgn `bankaccountno` sama → duplikat (A5).
- [ ] Test **guard periode hapus** (K2): submit hapus ditolak bila ada tanggal di periode tertutup (mock `assert_posting_date_open` → `PeriodClosedError`); lolos bila semua terbuka; dispatcher menolak bila periode tertutup di antara submit & approve; konflik pending delete → 409.
- [ ] Test **extractor/limit** (padanan `test_h2_zis_multi_bank_limit.py`): Σ amount dihitung ulang; fail-closed (`None`) untuk rows kosong/negatif/NaN/non-numerik; `ENTITY_TRANSACTION_CODE['zis_non_routine_upload']=='SDULBA'`; `zis_non_routine_delete` tanpa kode limit.
- [ ] Test **discriminator**: query list/detail/delete memuat `batchuploadtype = 'B'` (batch `'M'` → tidak muncul / 404).
- [ ] Test dispatcher (integrasi ringan terhadap DB dev bila pola test lain memakainya; jika tidak, uji fungsi pembantu murni): urutan jurnal D bank / K produk, `validationstatus='T'`, `fundentity` map.

**Implementasi**:

- [ ] `__init__.py`
- [ ] `schema.py` — `FUND_ENTITY_MAP` (reuse bila ada), Pydantic: `BankOption`, `BankDefaults`, `ParsedRow`, `InvalidRow`, `ParseSummary`, `ParseResponse`, `SubmitRequest` (`filename`, `description`, `account_no`, `rows[]`; **tanpa** `total_amount`), `BatchSummary`, `BatchItemDetail`, `BatchDetail` (+ `can_delete`, `delete_blocked_reason`). Field English snake_case (specs).
- [ ] `parse.py` — registry `PARSERS = {'001': {'xls': parse_mandiri_xls}, '002': {'xls': parse_bsi_xls, 'csv': parse_bsi_csv}}`; konstanta konfigurasi per bank (baris mulai/indeks kolom); `Decimal` untuk nominal; **import** `extract_donor_name` dari `..zis_multi_bank.parse` (tanpa menyalin); `try/except` per baris; offload parse berat ke executor (pola `test_upload_parse_offload.py`).
- [ ] `repository.py` — query baru: `list_bank_options(scope_branch)`, `get_bank_by_account_no(account_no, scope_branch)` (join `cashaccount`/`bank`/`financialaccount`), `get_default_product(account_no, branch_code)` (**tanpa fallback**), `get_existing_keys_for_account(account_no, bank_account_no, date_min, date_max)` (A5), `list_batches` (`'B'`, `add_branch_filter`, join bank untuk nama), `get_batch_by_id(batch_id, scope_branch)` (`'B'`), `get_batch_items`, `get_batch_transaction_dates(batch_id)`, `has_pending_delete_submission` (entity `zis_non_routine_delete`). **Import** `get_individual_donor_map`/`get_default_donor_id` dari `zis_multi_bank.repository` apa adanya.
- [ ] `service.py` — `list_banks`, `get_bank_defaults`, `parse_upload(account_no, filename, data, scope_branch, branch_code)`, `submit_upload` (revalidasi penuh specs §4; `RowValidationError`), `list_batches`, `get_batch_detail`, `submit_delete` (guard: ada/scope/pending/`authstatus='A'`/periode semua tanggal terbuka).
- [ ] `commit.py` — `create_from_payload(payload, user_id, branch_code)` & `delete_from_payload(payload, user_id, branch_code)`. Mulai dari `zis_multi_bank/commit.py:181-488` / `:490+` sebagai referensi; beda: 1 produk/baris tanpa fallback `'001'`, `batchupload.accountno`=bank, `transactioncode='SDULBA'`, re-cek periode + duplikat vs DB di create (A6), re-cek periode di delete (K2), filter `batchid` + `'B'` + `'SDULBA'`, `transactionno` sesuai format dev (A8). **Import** `_create_nonemployee_individual_donor`, `_upsert_donor_total_fund`, `_get_default_donor` dari `..zis_multi_bank.commit` (tambahkan komentar `# reuse: zis_multi_bank`).
- [ ] `router.py` — prefix `/finance/upload/zis-non-routine`; endpoint `GET /banks`, `GET /banks/{account_no}/defaults`, `POST /parse` (Form `account_no` + `file`), `POST /submit`, `GET /batches`, `GET /batches/{batch_id}`, `DELETE /batches/{batch_id}`; `ScopeBranch`; kode error sesuai specs (`INVALID_FORMAT`, `PARSE_ERROR`, `VALIDATION_ERROR`, `SUBMIT_ERROR`, `NOT_FOUND`, `DELETE_CONFLICT`). **Tidak ada** `/template`.
- [ ] Daftarkan router di `apps_zakat/api-python/app/main.py` (`prefix="/api"`).
- [ ] `apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py`:
  - `_register_defaults()` → `register_dispatcher('zis_non_routine_upload', …create_from_payload)` & `('zis_non_routine_delete', …delete_from_payload)`
  - `ENTITY_TRANSACTION_CODE['zis_non_routine_upload'] = 'SDULBA'` (**biarkan** `upload_penghimpunan` apa adanya)
  - `ENTITY_AMOUNT_EXTRACTOR['zis_non_routine_upload']` = Σ `rows[*].amount` fail-closed (fungsi baru `_sum_zis_non_routine_amount`, atau `_sum_items_amount({'items': p.get('rows')})` bila perilakunya sama)
  - Putuskan & dokumentasikan hold guard (`_HOLD_GUARD_PROVIDERS`) — specs §Keamanan.
  - Bila ada daftar entity lain yang perlu diperbarui (mis. peta `entity_type → label` di api-python), cari `zis_multi_bank_upload` di seluruh `apps_zakat/api-python/app` dan padankan.

**Verifikasi layer**: `sudo -n docker exec isf-zakat-api-python python -m pytest tests/test_upload_zis_non_routine.py tests/test_upload_zis_multi_bank.py tests/test_h2_zis_multi_bank_limit.py -v` — untuk worktree gunakan `docker run` (lihat memory "Worktree test commands"; `docker exec` pada worktree memberi 401 palsu).

---

## Layer 3 — BFF (`nuwis-bff-builder`)

- [ ] `apps_zakat/bff-api/app/modules/finance/upload.py` (atau `upload_zis_non_routine.py`; pilih file terpisah bila `upload.py` sudah >380 baris) — router `zis_non_routine_router`, prefix `/api/finance/upload/zis-non-routine`, konstanta `_ZNR_UPLOAD_MENU='finance.upload.zis_non_routine'`, `_ZNR_LIST_MENU='finance.upload.zis_non_routine_list'`:
  - `GET /banks` — `require_menu(_ZNR_UPLOAD_MENU, action='view')` + `branch_scope(request)`
  - `GET /banks/{account_no}/defaults` — idem
  - `POST /parse` — `require_menu(… 'view')`; `read_upload(file, allowed_ext={'xls','csv'})` (**set ekstensi baru**, jangan ubah `EXCEL_EXT`); `post_multipart_api_python(…, data={'account_no': …, **scope})`
  - `POST /submit` — `require_menu(… 'tambah')`; inject `user_id` (session) + `branch_code` = **`primary_branch`** (A7, *bukan* `_branch_for_session` yang `''` untuk `all`) + scope; body dari frontend **tanpa** `user_id`/`branch_code`
  - `GET /batches` — `require_menu(_ZNR_LIST_MENU, action='view')` + `branch_scope`
  - `GET /batches/{batch_id}` — `action='detail'` + `branch_scope`
  - `DELETE /batches/{batch_id}` — `action='hapus'` + `user_id`/`branch_code`/scope
- [ ] Daftarkan router di `apps_zakat/bff-api/app/main.py`.
- [ ] `apps_zakat/bff-api/app/modules/finance/monitoring.py` — cek/tambah `_ENTITY_MENU` (peta entity→menu approve) untuk `zis_non_routine_upload|delete` bila Multi Bank terdaftar di sana (cari `zis_multi_bank`).
- [ ] BFF tests (`apps_zakat/bff-api/tests/`, pola test upload yang ada): 403 tanpa menu/aksi; body `user_id`/`branch_code` palsu **diabaikan**; `account_no` diteruskan; ekstensi `.exe`/`.xlsx` ditolak di BFF; `hapus` dipaksakan pada DELETE.

---

## Layer 4 — Seed (`nuwis-seed-gen`)

Tulis dulu ke `*_dev` (`isf_auth_zakat_dev`, `mziss_laz_dev`). **Jangan** menyentuh `isf_auth_zakat` produksi; baca DSN dari `infra/.env` saat apply, jangan tulis ke file/dok.

- [ ] `infra/db/migrations/seed/seed-menu-upload-zis-non-routine.sql` — `isf_auth.menu` (`finance.upload.zis_non_routine` sort 196, `…_list` sort 197; periksa tidak bentrok dengan 194/195 Multi Bank & key lain) + `role_menu_permission` (ACC/KEU/ADM `view,tambah`; list: ACC/KEU/SPVKEU/ADM `view,detail,hapus`, SPVACC `view,detail`). `ON CONFLICT DO NOTHING/UPDATE`, `BEGIN/COMMIT`, header 3-way consistency (pola `seed-menu-upload-zis-multi-bank.sql`).
- [ ] `infra/db/migrations/seed/seed-otorisasi-zis-non-routine-config.sql` — `otorisasi.entity_config`: `('zis_non_routine_upload','keuangan',1,'Upload ZIS Non Rutin','keuangan.monitoring.otorisasi')`, `('zis_non_routine_delete','keuangan',1,'Hapus Upload ZIS Non Rutin','keuangan.monitoring.otorisasi')` — `ON CONFLICT (entity_type) DO UPDATE`.
- [ ] Verifikasi **3-way consistency**: `menu-keys.ts` ↔ `routes.ts` (`meta.menu_key`) ↔ `menu.ts` ↔ seed.

**Apply (dev saja)** — urutan: kode api-python ter-deploy **sebelum** `entity_config` (memory "Prod deploy procedure"); DSN dari `infra/.env`:
```bash
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT_DEV:-...}" -f infra/db/migrations/seed/seed-menu-upload-zis-non-routine.sql'
bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT_DEV:-...}" -f infra/db/migrations/seed/seed-otorisasi-zis-non-routine-config.sql'
```
(nama variabel `*_DEV` dicek di `infra/.env`/compose easypanel; **jangan** meng-echo nilainya.) Setelah apply menu: **logout + login** ulang user uji.

---

## Layer 5 — UI (`nuwis-ui-builder`) — paralel antar file

Baca dulu: `UploadZisRoutineView.vue`, `UploadZisRoutineListView.vue`, `zis-multi-bank/*` (salin pola; jangan buat komponen shared baru).

- [ ] `apps_zakat/web-vue/src/modules/finance/views/upload/zis-non-routine/UploadZisNonRoutineView.vue` — specs UX §A (SearchSelect bank + defaults RO, file accept dinamis, Keterangan, preview 3 kartu + 2 tab, TablePagination di atas, Proses Transaksi, state submitted). **Tanpa** Download Template.
- [ ] `…/UploadZisNonRoutineListView.vue` — specs UX §B (no auto-load, DateField, TablePagination atas, kolom Bank/Rekening, Eye + Hapus Modal).
- [ ] `…/UploadZisNonRoutineDetailView.vue` — specs UX §C (header + items + `can_delete`/tooltip + Ajukan Hapus).
- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — 2 key baru di registry.
- [ ] `apps_zakat/web-vue/src/modules/finance/routes.ts` — 3 route (named; `/list` **sebelum** `/:id`; `meta.menu_key`, `meta.domain:'finance'`).
- [ ] `apps_zakat/web-vue/src/modules/finance/menu.ts` — 2 item di grup **Upload** (dengan `menu_key`).
- [ ] `apps_zakat/web-vue/src/modules/finance/components/authorization/payload/ZisNonRoutinePayload.vue` + registrasi `payload/index.ts` (preview baris + total + bank/produk; hapus: info batch).
- [ ] Label/opsi `zis_non_routine_upload|delete` di `views/monitoring/AuthorizationView.vue`, `views/monitoring/SubmissionHistoryView.vue`, `components/authorization/SubmissionDetailDrawer.vue` (cari `zis_multi_bank_upload` di ketiga file).
- [ ] Cek `src/types/authorization.ts` (peta entity/approver) — tambahkan bila Multi Bank ada di sana.

**Verifikasi layer**: `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit` (worktree: via `docker run`) + `npm run build`.

---

## Layer 6 — Test & Security

- [ ] `testing/api-e2e/e2e-upload-zis-non-routine.sh` — **template sudah disediakan** (lihat berikut); `nuwis-test-gen` melengkapi fixture (TODO fixture sampel asli) dan skenario approve/delete bila user SPV tersedia. Salinan referensi: `docs/todos/2026-12-18-001-upload-zis-non-routine/testing/e2e-upload-zis-non-routine.sh`.
- [ ] `apps_zakat/api-python/tests/test_upload_zis_non_routine.py` (TDD — Layer 2).
- [ ] BFF tests (Layer 3).
- [ ] **Regresi Multi Bank**: `tests/test_upload_zis_multi_bank.py`, `tests/test_h2_zis_multi_bank_limit.py`, `tests/test_upload_parse_offload.py` tetap hijau.
- [ ] UI QA browser (`testing/ui-e2e/`): alur upload → submitted; list tanpa auto-load; detail; modal hapus; menu sidebar muncul setelah relogin.
- [ ] **Validasi parser dengan file sampel asli** tiap bank (blocker rilis — Pertanyaan Terbuka #1).
- [ ] Uji rollback pada salinan batch legacy `'B'` di dev (Pertanyaan Terbuka #5).
- [ ] Security review (`/nuwis-security zis-non-routine`) lulus tanpa HIGH — fokus: scope cabang list/by-id/delete, revalidasi server, `primary_branch` posting, double posting (dispatcher idempotensi + duplikat re-cek), guard periode hapus, upload file (ukuran/ekstensi/parse), log tanpa isi baris, `v-html`.
- [ ] `/nuwis-verify zis-non-routine` (parity vs `MIGRATION_ANALYSIS`).

---

## Verifikasi

```bash
# Restart container (dev, via compose easypanel — lihat dev-environment rule)
cd infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml up -d

# Jalankan E2E (env, tanpa secret di file)
BFF_URL=http://localhost:7000 ACC_USER=<user-acc> ACC_PASS=<pass> \
  SPV_USER=<user-spv> SPV_PASS=<pass> \
  bash testing/api-e2e/e2e-upload-zis-non-routine.sh
```

- [ ] E2E passed (skenario: banks, defaults, parse fixture, submit, list, detail, delete-submit guard)
- [ ] Login manual di browser (`https://isf-zakat.ekyqmp.easypanel.host/`), menu "Upload ZIS Non Rutin" & "Daftar Upload ZIS Non Rutin" muncul (setelah logout+login)
- [ ] Upload file sampel asli Mandiri & BSI → preview benar → Proses → approve SPVKEU → batch muncul di Daftar → transaksi `SDULBA` + jurnal seimbang
- [ ] Hapus batch uji (periode terbuka) → approve → saldo & `DonorTotalFund` kembali; hapus batch di periode tertutup → ditolak (409)
- [ ] Test Multi Bank & Rutin tetap hijau; tidak ada perubahan pada `zis_multi_bank/` / `hc_zis/`
