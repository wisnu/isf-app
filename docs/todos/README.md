# Feature Todos — isf-app ZISWAF

Status setiap fitur tercatat di `README.md` masing-masing folder.

## Aktif

| Folder | Fitur | Status |
|--------|-------|--------|
| [2026-12-21-002-pwa-approval](2026-12-21-002-pwa-approval/) | PWA untuk approval Otorisasi & dashboard dari HP: installable, shell HP, approval mobile, dashboard, Web Push, login mulus (#17–#21, #32, #33) | #18, #32, #19, #33 di dev Zakat; prod & Wakaf belum; berikutnya #20/#21 |
| [2026-12-21-001-distribution-list-consistency](2026-12-21-001-distribution-list-consistency/) | Program/Penyaluran: list kosong, filter tanggal 2 bulan, konsistensi layout (#7–#16) | SELESAI di dev (pushed); prod belum; issue #7–#16 ditutup |
| [2026-12-20-001-auth-hardening](2026-12-20-001-auth-hardening/) | Hardening autentikasi FastAPI, server-side session dan MFA (Zakat/Wakaf) | AKTIF — ADR-0006 diterima; rencana implementasi siap |
| [2026-12-06-001-personalia-legacy-gap](2026-12-06-001-personalia-legacy-gap/) | Gap migrasi legacy `personalia` (`generalaffair` + `hr`) — induk grup 002–010 | FASE B GEL. 1 (Grup 1, 2, 9) di `dev` (SQL belum apply); Gel. 2 (Grup 3, 4) siap — [CHECKPOINT](2026-12-06-001-personalia-legacy-gap/CHECKPOINT.md) |
| [2026-12-04-013-fund-legacy-gap](2026-12-04-013-fund-legacy-gap/) | Gap migrasi legacy `fund` (Penghimpunan) — induk grup 007–012 | SEMUA GRUP di dev + DB dev; prod belum |
| [2026-12-04-005-dashboard-consolidation](2026-12-04-005-dashboard-consolidation/) | Dashboard per cabang + menu Dashboard Konsolidasi (zakat) | SELESAI di dev; prod belum; mirror wakaf berjalan |
| [2026-12-04-006-wakaf-budget-owner-maker-checker](2026-12-04-006-wakaf-budget-owner-maker-checker/) | Maker-checker budget owner wakaf (port otorisasi generik) | Kode di dev; aktivasi DB wakaf berjalan |
| [2026-12-04-002-security-audit-full](2026-12-04-002-security-audit-full/) | Perbaikan hasil security audit penuh (H1–H5, M1–M7) | SELESAI di dev; prod belum |
| [2026-12-04-001-security-hardening](2026-12-04-001-security-hardening/) | Security hardening lanjutan (S1–S16): scoping branch, session, rate limit, upload, auth antar-service | FASE 0 SELESAI (dev) |
| [2026-11-08-001-fix-dispatcher-coa-kas](2026-11-08-001-fix-dispatcher-coa-kas/) | Bug: dispatcher otorisasi `coa`/`kas` belum terdaftar — submission stuck | BELUM |

## Selesai

| Folder | Fitur | Selesai |
|--------|-------|---------|
| [2026-06-20-002-pengeluaran-amil](2026-06-20-002-pengeluaran-amil/) | Pengeluaran Amil (CO / fCashOut) | 2026-06-21 |
| [2026-06-20-001-penerimaan-amil](2026-06-20-001-penerimaan-amil/) | Penerimaan Amil (CI / fCashIn) | 2026-06-20 |
| [2026-06-19-001-vue-audit-fixes](2026-06-19-001-vue-audit-fixes/) | Vue audit & UX fixes | 2026-06-19 |
| [2026-06-17-002-transaksi-umum-extended](2026-06-17-002-transaksi-umum-extended/) | Transaksi Umum extended (reference design) | 2026-06-17 |
| [2026-06-17-001-transaksi-umum](2026-06-17-001-transaksi-umum/) | Transaksi Umum (migrasi awal) | 2026-06-17 |
| [2026-06-15-003-uang-muka-penyerahan](2026-06-15-003-uang-muka-penyerahan/) | Uang Muka Penyerahan (Cash Advance) | 2026-06-15 |
| [2026-06-15-002-upload-zis-rutin](2026-06-15-002-upload-zis-rutin/) | Upload ZIS Rutin (batch penghimpunan) | 2026-06-15 |
| [2026-06-15-001-buat-anggaran-baru](2026-06-15-001-buat-anggaran-baru/) | Buat Anggaran Baru (budget) | 2026-06-15 |
| [2026-06-11-001-analyze-pemilik-anggaran](2026-06-11-001-analyze-pemilik-anggaran/) | Analisis Pemilik Anggaran | 2026-06-11 |
| [2026-06-08-007-otorisasi-async-dispatch](2026-06-08-007-otorisasi-async-dispatch/) | Otorisasi Async Dispatch (BackgroundTasks) | 2026-06-08 |
| [2026-06-08-006-rekening-kas-kecil](2026-06-08-006-rekening-kas-kecil/) | Rekening Kas Kecil CRUD | 2026-06-08 |
| [2026-06-08-005-rekening-bank-crud](2026-06-08-005-rekening-bank-crud/) | Rekening Bank CRUD | 2026-06-08 |
| [2026-06-08-004-rekening-bank](2026-06-08-004-rekening-bank/) | Rekening Bank (analisis awal) | 2026-06-08 |
| [2026-06-08-003-limit-transaksi](2026-06-08-003-limit-transaksi/) | Limit Transaksi (auto-approve) | 2026-06-08 |
| [2026-06-08-002-otorisasi](2026-06-08-002-otorisasi/) | Otorisasi Terpusat (maker-checker) | 2026-06-08 |
| [2026-06-08-001-penghimpunan-dana](2026-06-08-001-penghimpunan-dana/) | Penghimpunan Dana (Fund Collection) | 2026-06-08 |

## Ditunda

| Folder | Fitur | Status |
|--------|-------|--------|
| [2026-12-19-001-auth-security-better-auth](2026-12-19-001-auth-security-better-auth/) | Evaluasi Better Auth | DITUNDA — opsi hardening FastAPI dipilih; rekomendasi audit dibawa ke rencana aktif |
