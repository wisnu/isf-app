# Gap Migrasi Legacy `fund` (Penghimpunan) → isf-app

**Tanggal:** 2026-12-04 · **Portal:** zakat · **Status:** FASE A SELESAI · FASE B SELESAI (semua grup merge ke dev) · apply DB dev selesai

Sumber legacy: `docs/legacy-apps/fund/menus/Penghimpunan.mnu` (menu utama) + `menus/popupmenus/`.
Hanya menu **non-HIDDEN** yang dihitung (dikecualikan: SMS Pending, SMS Inbox, SMS Inbox Dihapus).
Pembanding: `apps_zakat/web-vue/src/modules/fundraising/` + api-python/bff `modules/fundraising/`.

## Sudah dimigrasi

| Menu legacy | Project baru |
|---|---|
| Kegiatan › Data Donatur Korporat | `/fundraising/donors/corporate` (CRUD + aktif/nonaktif) |
| Kegiatan › Data Donatur Individu | `/fundraising/donors/individual` |
| Kegiatan › Konfirmasi Transaksi Donasi | `/fundraising/donation-confirm` |
| Kegiatan › Cetak Bukti Setor Zakat | `/fundraising/bsz` |
| Kegiatan › Export Data Penghimpunan Untuk Website | Export Donasi HC Batch |
| Kegiatan › Export Data Penghimpunan Untuk Website (New) | Export Donasi Website (Baru) |

## Belum dimigrasi — dikelompokkan per grup kerja

| # | Grup | Fungsi legacy | Folder analisis |
|---|---|---|---|
| 1 | Master parameter | Kantor Wilayah Bank Mandiri (`qWorkArea`), Bidang Pekerjaan Donatur (`qFieldOfWork`) — CRUD; saat ini hanya lookup | [007-fund-parameter-master](../2026-12-04-007-fund-parameter-master/) |
| 2 | ZIS Account Manager | Internal (`fMarketer`, `f*InMarketer`) + Independen (`fZISAMIndependen`, `f*ExtMarketer`) — tambah/lihat/ubah/aktif-nonaktif | [008-fund-zis-account-manager](../2026-12-04-008-fund-zis-account-manager/) |
| 3 | Target + Laporan | Target Penghimpunan (`fDaftarTargetPenghimpunan`); 8 laporan: Data Donatur, Top Donatur, Transaksi Per Donatur, Target Penghimpunan, Upload HC, Rekap HC, Data ZIS AM, Target ZIS AM | [009-fund-collection-target-reports](../2026-12-04-009-fund-collection-target-reports/) |
| 3b | Fungsi donatur tambahan | Generate NPWZ (popup), Histori transaksi donatur (peragaan/ubah/hapus/cetak kwitansi), Non Aktivasi Muzakki Autodebet (`fDonorInactivated`). `DonorDetailView.vue` ada tapi belum di-route | [010-fund-donor-extras](../2026-12-04-010-fund-donor-extras/) |
| 4 | Otorisasi FUND | List Belum Otorisasi, Otorisasi Data, Histori Otorisasi (subsistem FUND). **Gap perilaku:** legacy simpan donatur/marketer via otorisasi; baru tulis langsung | [011-fund-otorisasi-parity](../2026-12-04-011-fund-otorisasi-parity/) |
| 5 | SMS & Email Gateway | 8 menu SMS + 5 menu Email (template, generator, kirim, log) | [012-fund-gateway-sms-email](../2026-12-04-012-fund-gateway-sms-email/) |

## Urutan eksekusi

1. **Fase A — analisis** (paralel, docs saja): grup 1–5 → `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`, `SUMMARY.md` per folder.
2. **Gerbang konfirmasi user**: specs grup 1–3b; keputusan grup 4 (maker-checker donatur/marketer) & grup 5 (masih dipakai? provider SMS/SMTP).
3. **Fase B — build** (worktree per grup, pipeline `/nuwis-migrate`): grup 1 ∥ grup 2 → grup 3 (butuh marketer) → 3b → 4 → 5.
4. Review diff + pytest + `vue-tsc` → merge ke `dev`. Migrasi DB/seed/restart hanya dengan persetujuan user.

## Progres

| Grup | Analisis | Kompleksitas | Workflow | Specs disetujui | Build | Merge dev |
|---|---|---|---|---|---|---|
| 1 (007) | SELESAI | Rendah | CRUD | K5 | SELESAI | ✅ `485a9b1` |
| 2 (008) | SELESAI | Sedang | CRUD + Approval | K3 | SELESAI | ✅ `ab64a90` |
| 3 (009) | SELESAI | Sedang | Approval (target) + 8 Report | K3 | SELESAI | ✅ `9a6d958` |
| 3b (010) | SELESAI | Rendah–Sedang | CRUD + Report + aksi massal | K5 | SELESAI | ✅ `f5785cb` |
| 4 (011) | SELESAI | Sedang | Approval (ADR-0002) | K2 | SELESAI | ✅ `8fdb710` |
| 5 (012) | SELESAI | Tinggi (penuh) / Sedang (Opsi A) | Custom | K4 Opsi A | SELESAI | ✅ `ae39ca1` |

## Temuan lintas grup

- **Kode role legacy** `PHP`, `SPVPHP`, `SPVADM`, `ADM` sudah dipakai di `role_menu` isf-app — semua grup menandainya AMBIGU.
- **Data dev**: `fund.marketer` & `fund.marketertarget` kosong; `transaction.marketerid` NULL di semua transaksi → laporan marketer (009 B7/B8) akan kosong di dev.
- **Konfirmasi Donasi yang sudah ada punya bug** (010): edit donatur rusak (kontrak FE↔BE), kwitansi 501, role `SPVFUND` tak selaras seed.
- **`DonorDetailView.vue`** file kosong 0 byte, tak di-route → hapus.
- **Gateway**: kredensial Zenziva/Gmail hard-coded di repo legacy → wajib dirotasi; email massal rusak di legacy; SMS notifikasi terakhir 2022.
- Approve otorisasi saat ini hanya digate `finance.monitoring.authorization` → SPVACC/SPVKEU bisa menyetujui entity fund bila tidak ada gate per-entity (011 D3).

## Keputusan user

Diambil 2026-12-04:

| # | Topik | Keputusan |
|---|---|---|
| K1 | Kode role seed menu fund baru | Pakai kode legacy `ADM`, `PHP`, `SPVPHP`, `SPVADM` (sama dengan seed donatur yang ada) |
| K2 | Simpan Donatur Individu/Korporat (011) | **Hybrid via otorisasi**: tambah/ubah lewat save-and-submit (`donor_individual`, `donor_corporate`), approver SPVPHP; aktif/nonaktif langsung + audit; gate approve per-entity |
| K3 | ZIS Account Manager & Target Penghimpunan (008, 009) | **Via otorisasi**: tambah/ubah marketer & ubah target lewat save-and-submit; aktif/nonaktif marketer langsung + audit |
| K4 | SMS & Email Gateway (012) | **Opsi A saja**: pengaturan template SMS/Email + SMS Log read-only, tanpa pengiriman |
| K5 | Keputusan terbuka lain di tiap `SUMMARY.md` | Ikuti opsi **rekomendasi** di `specs.md` masing-masing; builder mencatat pilihannya di laporan agen |
| K6 | Hak SPVPHP di menu Otorisasi finance | **Dicabut**: SPVPHP hanya menyetujui data fund (menu `fundraising.approval.master`); entity finance disetujui SPVACC/SPVKEU/ADM dst. Gate approve dua arah (allow-list/deny-list ditegakkan di transaksi) |

## Fase B — urutan build

Disesuaikan dengan ketergantungan teknis (marketer & target memakai pola otorisasi fund yang dibangun grup 4):

- **Gelombang 1 (paralel):** grup 1 (007), grup 4 (011, termasuk gate approve per-entity), grup 3b (010), grup 5 Opsi A (012)
- **Gelombang 2:** grup 2 (008) di atas pola otorisasi fund dari grup 4
- **Gelombang 3:** grup 3 (009) target + 8 laporan

## Apply DB (seed/migrasi)

| Urut | File | Target DB | Dari grup | Status |
|---|---|---|---|---|
| 1 | `infra/db/migrations/seed/menu-fundraising-notification.sql` | `isf_auth_zakat` | 012 | ✅ applied 2026-12-04 (dev) |
| 2 | `infra/db/migrations/seed/seed-menu-fundraising-parameter.sql` | `isf_auth_zakat` | 007 | ✅ applied 2026-12-04 (dev) |
| 3 | `infra/db/migrations/seed/seed-menu-fundraising-donor-extras.sql` | `isf_auth_zakat` | 010 | ✅ applied 2026-12-04 (dev) |
| 4 | `infra/db/migrations/seed/seed-entity-config-donor.sql` | `mziss_laz_dev` | 011 | ✅ applied 2026-12-04 (dev) |
| 5 | `infra/db/migrations/seed/seed-menu-fund-otorisasi.sql` | `isf_auth_zakat` | 011 | ✅ applied 2026-12-04 (dev) — **mencabut** edit/hapus/tambah/detail SPVPHP di `finance.monitoring.authorization` (K6) |
| 6 | `infra/db/migrations/seed/seed-entity-config-zisam.sql` | `mziss_laz_dev` | 008 | ✅ applied 2026-12-05 (dev) |
| 7 | `infra/db/migrations/seed/seed-menu-zis-account-manager.sql` | `isf_auth_zakat_dev` | 008 | ✅ applied 2026-12-05 (dev auth DB) |
| 8 | `infra/db/migrations/fund/V002__colltarget_sequence_unique.sql` | `mziss_laz_dev` | 009 | ✅ applied 2026-12-05 (dev) |
| 9 | `infra/db/migrations/seed/seed-collection-target-period-current-year.sql` (opsional) | `mziss_laz_dev` | 009 | ✅ applied 2026-12-05 (dev) |
| 10 | `infra/db/migrations/seed/seed-entity-config-collection-target.sql` | `mziss_laz_dev` | 009 | ✅ applied 2026-12-05 (dev) |
| 11 | DWH `infra/db/migrations/dwh/v_fund_*.sql`, `v_hc_*.sql` (8 view) + `verify-fund-reports.sql`; opsional index `transaction/014_fund_reports_indexes.sql` | `mziss_laz_dev` | 009 | ✅ applied 2026-12-05 (dev) |
| 12 | `infra/db/migrations/seed/seed-menu-fundraising-target.sql` + `seed-menu-fundraising-reports.sql` | `isf_auth_zakat_dev` | 009 | ✅ applied 2026-12-05 (dev auth DB) |

Catatan verifikasi: `docker exec isf-zakat-api-python pytest` gagal ±110 test (401 dari env auth internal container live — tidak terkait fitur). Verifikasi merge memakai `docker run --rm -v <tree>/apps_zakat/api-python:/app isf-zakat-api-python:dev python -m pytest`.

Merge gelombang 2/3 (2026-12-05): konflik hanya penambahan sejajar (registry otorisasi, `_ENTITY_MENU`/`_ENTITY_APPROVER_MENU`, payload renderer, `routes.ts`, `menu-keys.ts`) → digabung keduanya.
Hasil test pasca-merge: api-python 912 passed/16 skipped; report-api 194 passed; BFF 731 passed (77 error DNS DB, pre-existing); `vue-tsc` exit 0.
Entity otorisasi baru: `zisam_internal`, `zisam_external` (approver SPVPHP, `fundraising.approval.master`), `collection_target` (approver SPVADM, `fundraising.approval.target`).
Catatan: laporan 009 akan 500 sampai view DWH diapply; laporan marketer kosong di dev (`fund.marketer` kosong).

**DB auth dev terpisah (2026-12-05):** dev kini memakai `isf_auth_zakat_dev` (salinan `isf_auth_zakat`). Seed #1, #2, #3, #5 di atas
diterapkan **sebelum** pemisahan ke `isf_auth_zakat` — DB yang juga dipakai **produksi** (`isf-app_zakat-*`); termasuk pencabutan hak
SPVPHP di `finance.monitoring.authorization` (K6).

**Pemulihan produksi (2026-12-05, keputusan user opsi 1):** di `isf_auth_zakat` hak SPVPHP `detail,edit,hapus,tambah` pada
`finance.monitoring.authorization` **dikembalikan** (setara role SPV lain) + bump `menu_cache_version`. Baris menu baru seed #1/#2/#3/#5
dibiarkan (tanpa halaman di kode produksi). `isf_auth_zakat_dev` tetap K6 (SPVPHP hanya `view`).
**Saat rilis grup 011 ke produksi:** jalankan ulang `seed-menu-fund-otorisasi.sql` ke `isf_auth_zakat` (DELETE di dalamnya mencabut lagi hak tsb.) bersamaan deploy kode.
Migrasi V002 diperbaiki (`fce7193`): owner sequence disamakan dengan owner tabel `fund.colltarget`.

**Panduan operator (2026-12-05):** `docs/panduan/` (MkDocs) memuat panduan Penghimpunan grup 007–012 — branch `docs/userguide-fund`.

## E2E ke stack dev (2026-12-06)

User uji dev (hanya `isf_auth_zakat_dev` + `mziss_laz_dev`, cabang 001, akses single-branch, password uji standar dev):
`PHPTEST` (PHP), `SPVPHPTEST` (SPVPHP), `SPVADMTEST` (SPVADM), `ADMTEST` (ADM), `SPVACCTEST` (SPVACC), `NOACCTEST` (DIST, tanpa menu fund).

| Script | Hasil |
|---|---|
| `testing/api-e2e/e2e-fund-parameter-master.sh` | 32 PASS |
| `testing/api-e2e/e2e-fund-gateway-sms-email.sh` | 25 PASS (script diperbaiki: rentang log dihapus ≤366 hari) |
| `testing/api-e2e/e2e-fund-donor-extras.sh` | 9 PASS; kasus tulis (NPWZ, non aktivasi massal, ganti donatur) SKIP — butuh `WRITE_*`/ID uji |
| `testing/api-e2e/e2e-fund-otorisasi.sh` | 24 PASS |
| `testing/api-e2e/e2e-fund-zis-account-manager.sh` | 38 PASS, 2 SKIP (belum ada ZIS AM internal existing) — script diperbaiki: branch asing di body → 403 untuk user single-branch |
| `testing/api-e2e/e2e-fundraising-collection-target.sh` | 19 PASS (nilai target dikembalikan) |
| `testing/api-e2e/e2e-fundraising-reports.sh` | 31 PASS |
