-- 06_incremental.sql — perubahan isf-app SETELAH snapshot 01–04 (portal ZAKAT).
-- Tidak menyalin DDL: memanggil migration asli di infra/db/migrations/ (satu sumber). Semua idempoten.
-- Dipakai dua jalur: migrasi penuh (setelah 05) dan `run_migration.sh <db> --upgrade`.
-- Migration baru: tambahkan \ir di grup yang sesuai + objeknya di 07_postcheck_incremental.sql.
-- Jalankan HANYA lewat runner: runner membuang BEGIN/COMMIT/CONCURRENTLY milik file agar semuanya
-- satu transaksi (tools/render_sql.py). Dengan `psql -f` langsung, tiap file commit sendiri-sendiri.

-- 02/03 (pg_dump) mengosongkan search_path & mengubah setelan sesi. v_distribution_reports_branch memakai
-- enum_varchar tanpa schema = transaction.enum_varchar (bawaan role `transaction`: "$user", public).
RESET ALL;
SET search_path = transaction, public;

-- ── Otorisasi: idempotensi dispatcher (cegah posting ganda), batch sweeper, index hold anggaran ──
\ir ../../migrations/otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql
\ir ../../migrations/otorisasi/007_submission_budget_hold_index.sql
\ir ../../migrations/otorisasi/008_submission_budget_owner_hold_index.sql

-- ── Keuangan: upload ZIS, laporan fund, Tutup Buku, kompatibilitas HC-ZIS ──
\ir ../../migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql
\ir ../../migrations/transaction/014_fund_reports_indexes.sql
\ir ../../migrations/transaction/015_accounting_close_run.sql
\ir ../../migrations/transaction/016_accounting_close_indexes.sql
\ir ../../migrations/transaction/018_hc_zis_schema_compat.sql
-- 019/020 sudah ada di 01; dipanggil lagi untuk DB yang dimigrasi tools sebelum 2026-12-23.
\ir ../../migrations/transaction/019_accounttransactionitem_accountno_index.sql
\ir ../../migrations/transaction/020_transaction_transactionid_unique_index.sql

-- ── Penyaluran & penghimpunan ──
\ir ../../migrations/program/001_realization_report_indexes.sql
\ir ../../migrations/fund/V002__colltarget_sequence_unique.sql

-- ── Personalia: aset, ATK, HR ── (002 & 007 MENGHAPUS data → dihitung + dicadangkan di 06a/06b lebih dulu)
\ir ../../migrations/personalia/001_asset_depreciation_guards.sql
\ir 06a_backup_inventorystock.sql
\ir ../../migrations/personalia/002_inventorystock_integrity.sql
\ir ../../migrations/personalia/003_hr_org_master_indexes.sql
\ir ../../migrations/personalia/004_inventoryunit_status_default.sql
\ir ../../migrations/personalia/005_hr_attendance_leave.sql
\ir ../../migrations/personalia/006_hr_payroll_guards.sql
\ir 06b_backup_performance.sql
\ir ../../migrations/personalia/007_hr_performance_development.sql

-- ── DWH: ringkasan harian + view laporan ── (urutan _branch lalu _perf wajib)
\ir ../../migrations/dwh/agg_collection_daily.sql
\ir ../../migrations/dwh/v_dashboard_branch.sql
\ir ../../migrations/dwh/v_distribution_reports_branch.sql
\ir ../../migrations/dwh/v_report_realization_regular_perf.sql
\ir ../../migrations/dwh/v_program_reports.sql
\ir ../../migrations/dwh/v_fund_donor.sql
\ir ../../migrations/dwh/v_fund_donor_transaction.sql
\ir ../../migrations/dwh/v_fund_collection_by_product.sql
\ir ../../migrations/dwh/v_fund_collection_target.sql
\ir ../../migrations/dwh/v_fund_marketer.sql
\ir ../../migrations/dwh/v_fund_marketer_target.sql
\ir ../../migrations/dwh/v_hc_batch_item.sql
\ir ../../migrations/dwh/v_hc_passed_report.sql
\ir ../../migrations/dwh/v_ga_fixed_asset.sql
\ir ../../migrations/dwh/v_ga_atk_receipt.sql
\ir ../../migrations/dwh/v_ga_atk_return.sql
\ir ../../migrations/dwh/v_ga_atk_usage.sql
\ir ../../migrations/dwh/v_ga_atk_disposal.sql
\ir ../../migrations/dwh/v_ga_atk_mutation.sql
\ir ../../migrations/dwh/v_hr_employee_list.sql
\ir ../../migrations/dwh/v_hr_attendance_recap.sql
\ir ../../migrations/dwh/v_hr_payroll_recap.sql
\ir ../../migrations/dwh/v_hr_performance_appraisal.sql

-- ── Data referensi: peran HR, entity otorisasi ──
\ir ../../migrations/seed/seed-roles-hr-parity.sql
\ir ../../migrations/seed/seed-otorisasi-entity-config.sql
\ir ../../migrations/seed/seed-otorisasi-zis-multi-bank-config.sql
\ir ../../migrations/seed/seed-entity-config-coa.sql
\ir ../../migrations/seed/seed-entity-config-cash.sql
\ir ../../migrations/seed/seed-entity-config-budget.sql
\ir ../../migrations/seed/seed-entity-config-budget-import.sql
\ir ../../migrations/seed/seed-entity-config-accounting-period.sql
\ir ../../migrations/seed/seed-entity-config-closing.sql
\ir ../../migrations/seed/seed-entity-config-donor.sql
\ir ../../migrations/seed/seed-entity-config-zisam.sql
\ir ../../migrations/seed/seed-entity-config-collection-target.sql
\ir ../../migrations/seed/seed-entity-config-ga-asset.sql
\ir ../../migrations/seed/seed-entity-config-hr-employee.sql
\ir ../../migrations/seed/seed-entity-config-hr-payroll.sql
