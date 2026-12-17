# Parity Report: Upload ZIS Multi Bank (`fFundCollectionUploadMulti`)

**Tanggal**: 2026-12-03
**Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Referensi Legacy**: `docs/legacy-apps/core/dialogs/Transaksi/fFundCollectionUploadMulti*`, `fFundCollectionUploadList*`, `fFundCollectionUploadMultiView*`
**Spesifikasi**: `docs/todos/2026-12-03-001-upload-zis-multi-bank/MIGRATION_ANALYSIS.md` & `specs.md`

---

## Ringkasan 5 Dimensi Parity

| Dimensi | Status | Catatan |
|---|---|---|
| 1. Field Coverage | ✅ | Header (`filename`, `description`), summary (`total_record`, `total_valid`, `total_invalid`, `total_amount`), dan seluruh 19 kolom input + 14 produk penghimpunan + donor extraction fields terpenuhi di `schema.py`, `parse.py`, dan 3 halaman Vue. |
| 2. Role Coverage | ✅ | `finance.upload.zis_multi_bank` (`ACC`, `KEU`, `ADM`) dan `finance.upload.zis_multi_bank_list` (`ACC`, `KEU`, `SPVKEU`, `ADM`, `SPVACC`) di `seed-menu-upload-zis-multi-bank.sql`; approval ke `SPVKEU` via `otorisasi.submission`. |
| 3. Discriminator Coverage | ✅ | Semua 10 discriminator hardcoded di `repository.py` & `commit.py`: `batchuploadtype='M'`, `transactioncode='SDMULTI'`, `channelcode='A'`, `channelaccountno`, `authstatus='A'`, `isposted='T'`, `accounttitype='D'/'A'`, `isupdatebalance='T'`, `fundentity` (`1..5` + `0`), `donortype='P'`/`isinternalemployee='F'`/`donorgroup='N'`, `subsystemcode='CORE'`/`transaction_tag='SDMULTI'`. |
| 4. Save & Rollback Logic | ✅ | `zis_multi_bank_upload` (`TRANS046`) + `zis_multi_bank_delete` (`TRANS047`) terhubung ke `otorisasi.submission` async dispatcher; rollback memakai `CREATE TEMP TABLE ... ON COMMIT DROP` + `FOR UPDATE NOWAIT` + reverse `donortotalfund` (termasuk `fundentity=0`) & `financialaccount.balance`. |
| 5. UI Flow & 3-Way Consistency | ✅ | 3-way consistency `menu-keys.ts` ↔ `routes.ts` ↔ `menu.ts` ↔ `bff-api/upload.py` ↔ `seed-menu-upload-zis-multi-bank.sql` sinkron; pagination di atas tabel (`TablePagination`), `DateField` + `dmy()`, `Modal.vue` (tanpa `window.confirm()`), serta preview payload ditambahkan ke `AuthorizationView.vue`, `SubmissionHistoryView.vue`, dan `SubmissionDetailDrawer.vue`. |

---

## Catatan Perbedaan Terencana (Acceptable Gaps)

| Legacy Behavior | Implementasi ISF-App | Status |
|---|---|---|
| `periodHelper.CheckDatePermit` pada saat parse | Validasi format tanggal `DD/MM/YYYY` + ISO; pengecekan periode tutup buku tidak dijalankan saat parse | ⚠️ Low — dapat ditambahkan bila modul periode tutup buku aktif |
| `CreateDonorTransactionItem` memanggil `oDonor.AddTransaction` (`SponsorTransaction`) | Update `fund.donortotalfund` (`fundentity` + `0`) dan `accounttransactionitem.donorid`; `SponsorTransaction` tidak ditulis terpisah | ⚠️ Medium — catat jika laporan sponsor memerlukannya |
| Hardcoded `'001'` pada `GetProductAccountById` | Lookup `branch_code` aktif dulu, lalu fallback `'001'` | ✅ Peningkatan kompatibilitas multi-cabang |
| Validasi rekening `BankCash` baru dicek saat `authorize` | Dicek lebih awal saat `POST /parse` agar error tampil di `Data Invalid` sebelum submit | ✅ Peningkatan UX & integritas data |

---

## Status Verifikasi Saat Ini

- **Python AST syntax check**: ✅ Lolos semua 13 file baru & termodifikasi (`zis_multi_bank/*.py`, `main.py`, `authorization/service.py`, `tests/test_upload_zis_multi_bank.py`, `bff-api/app/modules/finance/upload.py`).
- **Pytest unit test (`isf-zakat-api-python`)**: ✅ `python -m pytest tests/test_upload_zis_multi_bank.py -v` → **4 passed** (`test_template_roundtrip_xlsx`, `test_parse_donor_name_5_patterns`, `test_parse_validation_errors_and_skip_zero`, `test_parse_stops_on_two_empty_rows`).
- **TypeScript check (`isf-zakat-web-vue`)**: ✅ `npx vue-tsc --noEmit` → **0 error** pada semua file baru `views/upload/zis-multi-bank/*`, `menu-keys.ts`, `routes.ts`, `menu.ts`, `AuthorizationView.vue`, dan `SubmissionHistoryView.vue` (error yang muncul di output berasal dari file lain / pre-existing di repo).
- **Database Dev (`mziss_laz_dev` + `isf_auth_zakat`)**:
  - ✅ `013_upload_zis_multi_bank_ensure_cols.sql` dan `seed-otorisasi-zis-multi-bank-config.sql` diterapkan ke `mziss_laz_dev`.
  - ✅ `seed-menu-upload-zis-multi-bank.sql` diterapkan ke `isf_auth_zakat`.
  - ✅ Stack dev `isf-zakat-*` berjalan terhubung ke `mziss_laz_dev` dan dapat diakses eksternal melalui `https://isf-zakat.ekyqmp.easypanel.host/`.
- **Smoke test HTTP ke stack dev & eksternal**:
  - `GET https://isf-zakat.ekyqmp.easypanel.host/` → HTTP `200`
  - `GET https://isf-zakat.ekyqmp.easypanel.host/api/finance/upload/zis-multi-bank/batches` (tanpa login) → HTTP `401`
  - `GET http://127.0.0.1:8000/api/finance/upload/zis-multi-bank/template` → HTTP `200` (`.xlsx` valid)
  - `POST http://127.0.0.1:8000/api/finance/upload/zis-multi-bank/parse` → HTTP `200` (template kosong) & HTTP `422` (`.txt`)
  - `GET http://127.0.0.1:8000/api/finance/upload/zis-multi-bank/batches` → HTTP `200` (`494` batch `batchuploadtype='M'` terbaca dari `mziss_laz_dev`)
  - `GET http://127.0.0.1:8000/api/finance/upload/zis-multi-bank/batches/3732` → HTTP `200` (`22` item terbaca)
- **Belum dijalankan**:
  - Full E2E flow terautentikasi (`bash testing/api-e2e/e2e-upload-zis-multi-bank.sh`) dengan akun ACC & SPVKEU aktif di `mziss_laz_dev`.
