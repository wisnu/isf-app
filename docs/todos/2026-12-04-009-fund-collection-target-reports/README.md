# Grup 009 — Target Penghimpunan + 8 Laporan (build)

**Status:** BUILD BERJALAN · branch `feat/fund-reports` · portal zakat · 2026-12-04

## Keputusan builder (K1–K5 + rekomendasi specs)

| # | Topik | Pilihan |
|---|---|---|
| K1 | Role seed | ADM / PHP / SPVPHP / SPVADM (kode legacy) |
| K3 | Target | Ubah via otorisasi `collection_target` (save-and-submit), approver SPVADM lewat menu izin baru `fundraising.approval.target` (gate dua arah `_ENTITY_APPROVER_MENU`, K6) |
| Q1 | Buat periode baru | Tidak ada fitur "tambah periode" di API/UI (legacy "ubah saja"). Disediakan seed opsional periode tahun berjalan (file SQL terpisah, tidak diapply) |
| Q2 | Realisasi B4 | Per tahun target (`year(actualdate)=year`), bukan all-time |
| Q3 | authstatus | Laporan transaksi hanya `authstatus='T'` (terposting); view menyimpan kolom authstatus. B2/B3 jumlah `amount` mentah (paritas); B4/B8 `signed_amount` |
| Q4 | Batas ekspor | Filter wajib (rentang tanggal ≤ 366 hari untuk B2/B3/B6), CAP ekspor 100.000 baris + workbook write-only; lebih dari itu 422 `REPORT_TOO_LARGE` |
| Q5 | Kode role | K1 |
| Q6 | AllowedGroups kosong | Warisan parent: ADM, PHP, SPVPHP (target juga SPVADM view) |
| Q7 | B7 filter tgl gabung | Diterapkan pada `marketer.joindate` bila kolom ada |
| Q8 | Scope cabang | user `single` dikunci ke cabangnya (`_resolve_branch`); B4/B8: UI menampilkan catatan "realisasi mengikuti cabang, target global" |
| Q9 | Top N | Parameter opsional `limit` (1–1000), default semua |
| Sort order seed | 440 target, 441 approval.target, 442–449 laporan | |

## Status implementasi (2026-12-05) — BUILD SELESAI, belum di-apply/merge

| Layer | Status | File utama |
|---|---|---|
| DB | ✅ ditulis | `infra/db/migrations/fund/V002__colltarget_sequence_unique.sql`; DWH `dwh/v_fund_donor, v_fund_donor_transaction, v_fund_collection_by_product, v_fund_collection_target, v_hc_batch_item, v_hc_passed_report, v_fund_marketer, v_fund_marketer_target.sql` + `dwh/verify-fund-reports.sql`; index opsional `transaction/014_fund_reports_indexes.sql` |
| api-python | ✅ | `fundraising/collection_target/{schema,service,router,authorization}.py`, registrasi di `finance/monitoring/authorization/service.py` |
| report-api | ✅ | `modules/fundraising/{service,router,export}.py` |
| BFF | ✅ | `fundraising/{collection_target,reports}.py`, `finance/monitoring.py` (gate approver `fundraising.approval.target`) |
| Seed | ✅ ditulis | `seed-menu-fundraising-target.sql`, `seed-entity-config-collection-target.sql`, `seed-menu-fundraising-reports.sql`, `seed-collection-target-period-current-year.sql` (opsional) |
| web-vue | ✅ | `views/target/*`, 8 `views/reports/*ReportPage.vue`, `composables/useFundraisingReport.ts`, payload renderer |
| Test | ✅ | api-python 879 passed; report-api 194 passed; BFF (file terkait) 138 passed; vue-tsc bersih; e2e `bash -n` |
| Review | ✅ | Security: PASS (0 HIGH/MEDIUM). Parity: PASS, tanpa CRITICAL |

Kontrak API laporan: `report-contract.md`.

## Urutan apply (user)
1. `fund/V002__colltarget_sequence_unique.sql` → `mziss_laz_dev`
2. (opsional) `seed/seed-collection-target-period-current-year.sql` → `mziss_laz_dev`
3. Deploy kode (api-python → report-api → BFF → web-vue; restart)
4. `seed/seed-entity-config-collection-target.sql` → `mziss_laz_dev` (SETELAH kode baru jalan)
5. 8 view `dwh/v_fund_*.sql`, `v_hc_*.sql` (+ `v_fund_marketer*.sql`) → `mziss_laz_dev`; opsional index `transaction/014`; jalankan `dwh/verify-fund-reports.sql`
6. `seed/seed-menu-fundraising-target.sql` + `seed/seed-menu-fundraising-reports.sql` → `isf_auth_zakat`; logout + login
7. `testing/api-e2e/e2e-fundraising-collection-target.sh`, `testing/api-e2e/e2e-fundraising-reports.sh`

## Sisa TODO
- Laporan sebelum view diapply → 500. B7/B8 kosong di dev (marketer grup 008; `transaction.marketerid` NULL).
- Performa B3/B4 ±2,6–2,9 dtk tanpa index (Seq Scan); ukur ulang setelah `014`.
- LOW: persen B4 null tampil "0" (seharusnya "—"); ekspor tanpa `ping_dwh` (500 bukan 503); `lookup/hc-batches` & header batch tak ter-scope cabang (hanya metadata); spec §4.1 menyebut 422 untuk periode PENDING, implementasi 409.
- pytest BFF suite penuh tak diverifikasi (butuh DB auth/jaringan di container); hanya file terkait.
- Panduan operator (`/nuwis-userguide`) belum dibuat; vitest tak ada konfigurasi.
