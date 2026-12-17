# Plan: Upload ZIS Multi Bank
**Dibuat**: 2026-12-03
**Target Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Kompleksitas**: TINGGI (3 dialog legacy, 19-kolom multi-bank parser, 14 produk penghimpunan, auto-create donor, atomic journal commit `SDMULTI`, atomic rollback via temp table, otorisasi maker-checker `TRANS046` & `TRANS047`)

## Urutan Eksekusi

Layer 1 dan Layer 4 dapat dikerjakan paralel. Layer 2 (`api-python`) → Layer 3 (`bff-api`) → Layer 5 (`web-vue`) → Layer 6 (`tests`) → Layer 7 (`parity-check`) dikerjakan berurutan.

---

## Layer 1 — DB & Otorisasi Config (`nuwis-db-migrator`)

- [ ] `infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql` — idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` untuk memastikan kolom `amountzakatperusahaan`, `amountinfaqterikat`, `amounttitipanqurban` di `transaction.batchuploaditem` serta `authstatus` di `transaction.batchupload` tersedia.
- [ ] `infra/db/migrations/seed/seed-otorisasi-zis-multi-bank-config.sql` — daftarkan `zis_multi_bank_upload` dan `zis_multi_bank_delete` ke `otorisasi.entity_config`.

**Apply setelah selesai**:
```bash
PGPASSWORD=CHANGE_ME psql -h localhost -U transaction -d mziss_laz -f infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql
PGPASSWORD=CHANGE_ME psql -h localhost -U transaction -d mziss_laz -f infra/db/migrations/seed/seed-otorisasi-zis-multi-bank-config.sql
```

---

## Layer 2 — Python API (`nuwis-python-builder`)

Lokasi: `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/`

- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/schema.py` — `PRODUCT_ID_MAP` (14 produk), `FUND_ENTITY_MAP`, Pydantic schemas (`ParsedRow`, `InvalidRow`, `ParseSummary`, `ParseResponse`, `SubmitRequest`, `BatchSummary`, `BatchDetail`, `BatchItem`)
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/template.py` — generator `.xlsx` 19 kolom kompatibel parse
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/parse.py` — parser `.xlsx` (`openpyxl`) & `.xls` (`xlrd`), validasi tanggal, `bankaccountno`, duplikat, sum 14 produk, dan ekstraksi nama donor via 5 regex
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/repository.py` — query asyncpg (gunakan `CAST(x AS type)` bukan `::`) untuk bank accounts, existing refs, donors, `DEF_DONOR`, list/detail `batchupload` (`batchuploadtype='M'`)
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/service.py` — `parse_file()`, `submit_upload()`, `list_batches()`, `get_batch_detail()`, `submit_delete()`
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/commit.py` — 2 dispatcher async:
  - `create_from_payload(payload, user_id, branch_code)` — commit `batchupload` `'M'`, `batchuploaditem`, auto-create donor (`AUTOREG`), `transaction` (`SDMULTI`, `channelcode='A'`, `channelaccountno`), `transactionitem`, `accounttransactionitem` (`D` & `A`), update `financialaccount.balance`, upsert `fund.donortotalfund` (per `fundentity` + `fundentity=0`), `journal` + `journalitem` + `journalblock`, `transhistoryofchanges` `'I'`
  - `delete_from_payload(payload, user_id, branch_code)` — atomic rollback via `CREATE TEMP TABLE ... ON COMMIT DROP`, `FOR UPDATE NOWAIT`, reverse `donortotalfund` & `financialaccount.balance`, delete journal/transaction/batch, insert `transhistoryofchanges` `'D'`
- [ ] `apps_zakat/api-python/app/modules/finance/upload/zis_multi_bank/router.py` — 6 endpoints di bawah `/finance/upload/zis-multi-bank`
- [ ] Daftarkan router di `apps_zakat/api-python/app/main.py` (`prefix="/api"`)
- [ ] Daftarkan `zis_multi_bank_upload` dan `zis_multi_bank_delete` di `apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py` (`_register_defaults()` + `ENTITY_TRANSACTION_CODE`)

---

## Layer 3 — BFF (`nuwis-bff-builder`)

- [ ] Tambahkan `zis_multi_bank_router` di `apps_zakat/bff-api/app/modules/finance/upload.py` (atau file terpisah `upload_zis_multi_bank.py`):
  - `GET  /api/finance/upload/zis-multi-bank/template` (`require_menu("finance.upload.zis_multi_bank")`)
  - `POST /api/finance/upload/zis-multi-bank/parse` (`require_menu("finance.upload.zis_multi_bank")`)
  - `POST /api/finance/upload/zis-multi-bank/submit` (`require_menu("finance.upload.zis_multi_bank")`, inject `user_id` & `branch_code`)
  - `GET  /api/finance/upload/zis-multi-bank/batches` (`require_menu("finance.upload.zis_multi_bank_list")`)
  - `GET  /api/finance/upload/zis-multi-bank/batches/{batch_id}` (`require_menu("finance.upload.zis_multi_bank_list")`)
  - `DELETE /api/finance/upload/zis-multi-bank/batches/{batch_id}` (`require_menu("finance.upload.zis_multi_bank_list")`, inject `user_id` & `branch_code`)
- [ ] Daftarkan router di `apps_zakat/bff-api/app/main.py`

---

## Layer 4 — Seed Menu (`nuwis-seed-gen`)

- [ ] `infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql` — insert menu `finance.upload.zis_multi_bank` & `finance.upload.zis_multi_bank_list` + `role_menu`
- [ ] Verifikasi 3-way consistency: `menu-keys.ts` ↔ `routes.ts` ↔ `menu.ts` ↔ `seed-menu-upload-zis-multi-bank.sql`

**Apply setelah selesai**:
```bash
PGPASSWORD=CHANGE_ME psql -h localhost -U transaction -d isf_auth_zakat -f infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql
```

---

## Layer 5 — UI (`nuwis-ui-builder`)

- [ ] `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankView.vue`
- [ ] `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankListView.vue`
- [ ] `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankDetailView.vue`
- [ ] Tambah menu key di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`
- [ ] Tambah 3 route di `apps_zakat/web-vue/src/modules/finance/routes.ts` (dengan `meta.menu_key`)
- [ ] Tambah item sidebar di `apps_zakat/web-vue/src/modules/finance/menu.ts` (grup `Upload`)
- [ ] Tambah preview & label `zis_multi_bank_upload` + `zis_multi_bank_delete` di `AuthorizationView.vue`, `SubmissionHistoryView.vue`, dan `SubmissionDetailDrawer.vue`

---

## Layer 6 — Tests (`nuwis-test-gen`)

- [ ] `testing/api-e2e/e2e-upload-zis-multi-bank.sh` (lengkapi dari template di `docs/todos/2026-12-03-001-upload-zis-multi-bank/testing/api-e2e/e2e-upload-zis-multi-bank.sh`)
- [ ] `apps_zakat/api-python/tests/test_upload_zis_multi_bank.py` (unit test parser `.xlsx`/`.xls`, 5 regex nama donor, validasi mismatch/tanggal/duplikat)

---

## Layer 7 — Validasi Parity & Verifikasi (`nuwis-validator`)

- [ ] Jalankan parity check antara `MIGRATION_ANALYSIS.md` dan implementasi baru (fields, discriminators, roles, rollback logic)
- [ ] Jalankan unit test (`pytest apps_zakat/api-python/tests/test_upload_zis_multi_bank.py`)
- [ ] Build check frontend (`npm run type-check` / `npm run build` di `apps_zakat/web-vue`)
- [ ] Restart container zakat dan jalankan E2E (`bash testing/api-e2e/e2e-upload-zis-multi-bank.sh`)
