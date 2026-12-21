# TSD — Katalog SQL Dispatcher Otorisasi

| Item | Nilai |
|---|---|
| Dokumen | TSD Back End · katalog dispatcher maker-checker (`otorisasi.submission`) |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | branch `dev`, registry `apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py:_register_defaults()` |
| Portal | Zakat: 39 `entity_type`. Wakaf: 1 (`budget_owner`, lihat [Portal Wakaf](#portal-wakaf)) |
| Mesin di sekitar dispatcher | [`../finance/00-authorization.md`](../finance/00-authorization.md): save-and-submit [B3](../finance/00-authorization.md#cell-b3), approve [B5](../finance/00-authorization.md#cell-b5), dispatch/claim/finalize/revert [B6](../finance/00-authorization.md#cell-b6), sweeper [B8](../finance/00-authorization.md#cell-b8) |

> Katalog ini merinci **SQL yang dijalankan dispatcher**. Dispatcher adalah fungsi `async fn(payload, user_id, branch_code)` yang
> menulis tabel target setelah submission disetujui, baik lewat BackgroundTask sesudah approve maupun secara sinkron pada jalur bypass
> limit di save-and-submit. SQL mesin otorisasi sendiri (klaim `dispatch_started_at`, finalisasi `AUTHORIZED`, revert ke
> `PENDING`) tidak diulang di sini; lihat [00-authorization B6](../finance/00-authorization.md#cell-b6).
>
> Setiap entri memuat metadata (fungsi, menu asal, approver, limit, batas transaksi/lock, payload), pseudo-code alur,
> **seluruh SQL berurutan beserta `file:line`**, matriks tabel × operasi, perilaku saat gagal, dan catatan review
> terhadap TSD modul. TSD modul dibuat 2026-12-07 dan sebagian sudah usang.

## Urutan eksekusi (ringkas)

```
approve / bypass ─▶ B6.claim (dispatch_started_at = NOW())
                    └─▶ dispatcher(payload, user_id = submitted_by, branch_code = submission.branch_code)
                         ├─ sukses     ─▶ B6.finalize → AUTHORIZED (+ result_entity_id)
                         └─ exception  ─▶ B6.revert   → PENDING (+ dispatch_error); transaksi dispatcher ter-rollback
```

## Dokumen

| No | Dokumen | Cakupan |
|---|---|---|
| 01 | [01-finance-transaction.md](01-finance-transaction.md) | Penghimpunan, penyaluran, uang muka (+ pengembalian), transfer antar rekening, piutang, transaksi umum, penerimaan/pengeluaran amil |
| 02 | [02-finance-upload.md](02-finance-upload.md) | Upload HC ZIS, ZIS Multi Bank, ZIS Non Rutin |
| 03 | [03-finance-master-budget-period.md](03-finance-master-budget-period.md) | Bank, pemilik anggaran, COA, kas cabang, kas kecil, anggaran, periode akuntansi, tutup buku & backdate |
| 04 | [04-fund-ga-hr.md](04-fund-ga-hr.md) | Donatur, ZIS account manager, target penghimpunan, aset (depresiasi/mutasi), karyawan, penggajian |

## Registry `entity_type` → dispatcher (portal zakat)

Urutan mengikuti urutan registrasi di `service.py`.

| `entity_type` | Grup | Fungsi dispatcher | Registrasi | Rincian SQL |
|---|---|---|---|---|
| `penghimpunan` | Finance · Transaksi | `fund_collection_service.create_from_payload` | `service.py:115` | [01](01-finance-transaction.md#penghimpunan) |
| `penyaluran` | Finance · Transaksi | `fund_distribution_service.create_from_payload` | `service.py:116` | [01](01-finance-transaction.md#penyaluran) |
| `bank` | Finance · Master/Anggaran/Periode | `bank_service.create_from_payload` | `service.py:117` | [03](03-finance-master-budget-period.md#bank) |
| `budget_owner` | Finance · Master/Anggaran/Periode | `parameter_service.create_from_payload` | `service.py:119` | [03](03-finance-master-budget-period.md#budget_owner) |
| `hc_zis_upload` | Finance · Upload | `hc_zis_commit.create_from_payload` | `service.py:122` | [02](02-finance-upload.md#hc_zis_upload) |
| `hc_zis_delete` | Finance · Upload | `hc_zis_commit.delete_from_payload` | `service.py:123` | [02](02-finance-upload.md#hc_zis_delete) |
| `hc_zis_update_date` | Finance · Upload | `hc_zis_commit.update_date_from_payload` | `service.py:124` | [02](02-finance-upload.md#hc_zis_update_date) |
| `zis_multi_bank_upload` | Finance · Upload | `zis_multi_bank_commit.create_from_payload` | `service.py:127` | [02](02-finance-upload.md#zis_multi_bank_upload) |
| `zis_multi_bank_delete` | Finance · Upload | `zis_multi_bank_commit.delete_from_payload` | `service.py:128` | [02](02-finance-upload.md#zis_multi_bank_delete) |
| `zis_non_routine_upload` | Finance · Upload | `zis_non_routine_commit.create_from_payload` | `service.py:135` | [02](02-finance-upload.md#zis_non_routine_upload) |
| `zis_non_routine_delete` | Finance · Upload | `zis_non_routine_commit.delete_from_payload` | `service.py:138` | [02](02-finance-upload.md#zis_non_routine_delete) |
| `uang_muka` | Finance · Transaksi | `cash_advance_service.create_from_payload` | `service.py:143` | [01](01-finance-transaction.md#uang_muka) |
| `uang_muka_pengembalian` | Finance · Transaksi | `cash_advance_settlement_service.create_from_payload` | `service.py:145` | [01](01-finance-transaction.md#uang_muka_pengembalian) |
| `transfer_antar_rekening` | Finance · Transaksi | `inter_account_transfer_service.create_from_payload` | `service.py:148` | [01](01-finance-transaction.md#transfer_antar_rekening) |
| `piutang` | Finance · Transaksi | `receivable_service.create_from_payload` | `service.py:151` | [01](01-finance-transaction.md#piutang) |
| `transaksi_umum` | Finance · Transaksi | `general_service.create_from_payload` | `service.py:154` | [01](01-finance-transaction.md#transaksi_umum) |
| `amil_income` | Finance · Transaksi | `amil_income_service.create_from_payload` | `service.py:157` | [01](01-finance-transaction.md#amil_income) |
| `amil_expense` | Finance · Transaksi | `amil_expense_service.create_from_payload` | `service.py:160` | [01](01-finance-transaction.md#amil_expense) |
| `budget_import` | Finance · Master/Anggaran/Periode | `budget_service.import_from_payload` | `service.py:163` | [03](03-finance-master-budget-period.md#budget_import) |
| `budget` | Finance · Master/Anggaran/Periode | `budget_service.create_from_payload` | `service.py:165` | [03](03-finance-master-budget-period.md#budget) |
| `budget_update` | Finance · Master/Anggaran/Periode | `budget_service.update_from_payload` | `service.py:166` | [03](03-finance-master-budget-period.md#budget_update) |
| `budget_delete` | Finance · Master/Anggaran/Periode | `budget_service.delete_from_payload` | `service.py:168` | [03](03-finance-master-budget-period.md#budget_delete) |
| `donor_individual` | Fund · GA · HR | `donor_authorization.create_individual_from_payload` | `service.py:172` | [04](04-fund-ga-hr.md#donor_individual) |
| `donor_corporate` | Fund · GA · HR | `donor_authorization.create_corporate_from_payload` | `service.py:173` | [04](04-fund-ga-hr.md#donor_corporate) |
| `zisam_internal` | Fund · GA · HR | `zisam_authorization.create_internal_from_payload` | `service.py:176` | [04](04-fund-ga-hr.md#zisam_internal) |
| `zisam_external` | Fund · GA · HR | `zisam_authorization.create_external_from_payload` | `service.py:177` | [04](04-fund-ga-hr.md#zisam_external) |
| `collection_target` | Fund · GA · HR | `collection_target_authorization.create_collection_target_from_payload` | `service.py:180` | [04](04-fund-ga-hr.md#collection_target) |
| `ga_asset_depreciation` | Fund · GA · HR | `ga_asset_authorization.dispatch_depreciation` | `service.py:185` | [04](04-fund-ga-hr.md#ga_asset_depreciation) |
| `ga_asset_mutation` | Fund · GA · HR | `ga_asset_authorization.dispatch_mutation` | `service.py:186` | [04](04-fund-ga-hr.md#ga_asset_mutation) |
| `hr_employee` | Fund · GA · HR | `hr_employee_authorization.dispatch_employee` | `service.py:189` | [04](04-fund-ga-hr.md#hr_employee) |
| `hr_payroll_param` | Fund · GA · HR | `hr_payroll_authorization.dispatch_param` | `service.py:192` | [04](04-fund-ga-hr.md#hr_payroll_param) |
| `hr_salary_slip` | Fund · GA · HR | `hr_payroll_authorization.dispatch_slip` | `service.py:193` | [04](04-fund-ga-hr.md#hr_salary_slip) |
| `accounting_year_create` | Finance · Master/Anggaran/Periode | `accounting_period_authorization.dispatch_year_create` | `service.py:196` | [03](03-finance-master-budget-period.md#accounting_year_create) |
| `accounting_day_update` | Finance · Master/Anggaran/Periode | `accounting_period_authorization.dispatch_day_update` | `service.py:197` | [03](03-finance-master-budget-period.md#accounting_day_update) |
| `accounting_close_day` | Finance · Master/Anggaran/Periode | `closing_authorization.dispatch_close_day` | `service.py:200` | [03](03-finance-master-budget-period.md#accounting_close_day) |
| `accounting_backdate` | Finance · Master/Anggaran/Periode | `closing_authorization.dispatch_backdate` | `service.py:201` | [03](03-finance-master-budget-period.md#accounting_backdate) |
| `coa` | Finance · Master/Anggaran/Periode | `coa_authorization.create_from_payload` | `service.py:204` | [03](03-finance-master-budget-period.md#coa) |
| `cash_branch` | Finance · Master/Anggaran/Periode | `cash_branch_service.create_from_payload` | `service.py:208` | [03](03-finance-master-budget-period.md#cash_branch) |
| `petty_cash` | Finance · Master/Anggaran/Periode | `petty_cash_service.create_from_payload` | `service.py:209` | [03](03-finance-master-budget-period.md#petty_cash) |

Catatan registry:
- `zis_non_routine_upload` / `zis_non_routine_delete` didaftarkan dengan `pass_authorizer=True`: dispatcher juga menerima
  `authorized_by` (approver) untuk kolom `authorizeduser` batch dan history.
- `kas` yang terdaftar di `otorisasi.entity_config` lama tidak punya dispatcher. Penggantinya adalah `cash_branch` (Kas Besar/Cabang,
  `cashaccounttype 'R'`) dan `petty_cash` (Kas Kecil, `'P'`); lihat [03](03-finance-master-budget-period.md).
- Upload batch penghimpunan (`finance/upload/collection`) **bukan** dispatcher. Upload ini memakai jalur `batchupload` sendiri, lihat
  [`../finance/09-upload-collection.md`](../finance/09-upload-collection.md) dan [00-authorization B9](../finance/00-authorization.md#cell-b9).
- Menambah entity baru: daftarkan di `_register_defaults()`, seed `otorisasi.entity_config`, tambah `_ENTITY_MENU` /
  `_ENTITY_APPROVER_MENU` di BFF (`apps_zakat/bff-api/app/modules/finance/monitoring.py`), **lalu tambahkan entrinya di katalog ini**.

<a id="portal-wakaf"></a>
## Portal Wakaf

Core otorisasi wakaf bersifat generik. Entity didaftarkan di
`apps_wakaf/api-python/app/modules/finance/monitoring/authorization/registry.py:register_defaults()`
(ADR [`0001-otorisasi-wakaf-port-generik`](../../../adr/0001-otorisasi-wakaf-port-generik.md)).

| `entity_type` | Dispatcher | Validator | Submit guard |
|---|---|---|---|
| `budget_owner` | `parameter_service.create_from_payload` | `parameter_service.validate_payload` | `parameter_service.hold_guard` |

Kode berada di `apps_wakaf/api-python/app/modules/finance/master/parameter/service.py` dengan pola yang setara dengan
[`budget_owner` zakat](03-finance-master-budget-period.md#budget_owner). ⚠ Perbedaan per baris SQL belum dibandingkan.
