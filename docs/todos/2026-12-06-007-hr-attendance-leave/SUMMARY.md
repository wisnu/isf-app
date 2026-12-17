# SUMMARY — Kehadiran (Absensi) & Cuti Kerja (`hr`, Portal Zakat)

**Tanggal**: 2026-12-06 · **Status**: Fase B (implementasi selesai di branch `feat/hr-attendance-leave`; SQL 005 + seed BELUM di-apply; E2E belum dijalankan) · **Portal**: `zakat` (`mziss_laz`)
**Dokumen terkait**: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Tidak ada kode aplikasi, file legacy, atau DB yang diubah.

## 1. Cakupan & Kompleksitas
- **11 menu legacy** (+ popup & 16 dialog/sub-dialog) di `personalia.mnu` dimigrasikan ke domain baru **`hr`**:
  1. **Kehadiran (5)**: `Absensi Karyawan` (`fAddAttendance`, tanpa `AllowedGroups` di `.mnu`), `Absensi Manual HRD` (`fEditAttendance`), `Import Absensi Dari File` (`fImportAttendance`), `Peragaan` (`fPeragaanAttendance`), dan `Laporan Rekapitulasi Absensi` (`fLapRekapAbsensi`).
  2. **Cuti Kerja (6)**: `Plafond Cuti Karyawan` (`QryPlafondCuti`, `fAddPlafondCuti`, `fEditPlafondCuti`), `Ganti Tahun Plafond Cuti` (`fGantiTahunCuti`), `Pengajuan Cuti` (`fOffWorkNew` — 3 subtype: Regular, Maternity, Permit), `Tinjauan Pengajuan Cuti` (`QryUnApprovedOffWork`, `fViewOffWork`), `Aktivasi Cuti` (`QryApprovedOffWork`, `fAktifOffWork`), dan `History Cuti` (`QryHistoryOffWork`, `fLihatOffWork`).
- **Kompleksitas**: **TINGGI** — 3 subtype cuti (`R/M/P`), workflow 3-tahap + pemotongan saldo plafond + auto-insert `attendance`, parser Excel + rumus telat/lembur, pemisahan akses self-service `STAFF` vs atasan vs HR/GA, serta perbaikan beberapa bug legacy. Rekomendasi model implementasi/review: `inherit` / `pro`.

## 2. Kondisi DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- Tabel `personalia.*` sudah ada & sequence sinkron (`seq_attendance=7338`, `seq_offwork=55`): `attendance` (**5.060** baris, **0** duplikat `(employeeid, attendancedate)`), `offwork` (**26** — 20 `R` `S/A`, 4 `R` `S/B`, 2 `P` `S/A`), `offworkregular` (**24**), `offworkpermit` (**2**), `offworkmaternity` (**0**), `offworkplafond` (**30**, seluruhnya `currentyear='2020'`).
- Pendukung: `employee` (49 total, 27 aktif), `attendancesymbols` (49), `parameterglobal` (11), `logincorporate` (**2** baris). Seluruh 49 employee di dev ber-`individu.branchcode = '001'` (dari 5 cabang `001`–`005`). Tidak ada FK DB constraint antar tabel.
- Role di `enterprise.peran` / `isf_auth`: baru tersedia 15 role (`ADM`, `GA`, `SPVGA`, `QAC`, dst.); role legacy `STAFF`, `MGR`, `GM`, `DIR` **belum ada**.

## 3. Risiko Approval Cuti, Import Absensi & Bug Legacy
1. **Approval & Aktivasi Cuti**: legacy tidak melarang `maker == approver/activator`, mengizinkan reviewer mengedit jumlah hari saat review, hard-delete saat ditolak (`fViewOffWork`), punya jalur shortcut `Aktif` tanpa potong saldo, serta **tanpa `FOR UPDATE`** saat potong `offworkplafond` (rawan double-deduction).
2. **Import Absensi**: legacy menulis file ke path statis `absensi.xls` tanpa validasi ukuran/MIME/magic bytes, dan mempercayai baris preview kiriman client saat commit. Wajib pakai `read_upload()` + `preview_token` server-side.
3. **Isolasi Cabang & Self-Service**: legacy tidak memfilter `individu.branchcode` di seluruh query; `fAddAttendance` tidak punya `AllowedGroups` di `.mnu`; mapping `logincorporate` baru 2 baris; respon/log tidak boleh membocorkan PII (`accountno`, `identitynumber`, alamat cuti).
4. **Bug Kritis Legacy**: `fGantiTahunCuti_data.py:38` `UPDATE offworkplafond` **tanpa klausa `WHERE`** (menimpa seluruh tabel); `fLapRekapAbsensi_data.py:42` duplicate alias `Tanpa_Keterangan` menimpa `'A'` dengan total baris; `fAktifOffWork_data.py:103` salah pakai `HakCuti` saat limpahan tahun lalu; `fEditAttendance_data.py` salah hitung selisih jam lembur.

## 4. Keputusan Terbuka untuk User (Rincian di `specs.md §8`)
1. **O1**: Tambah role `STAFF` & `MGR` di `isf_auth`/`enterprise.peran` (**rekomendasi**) atau tunda self-service non-HR?
2. **O2**: Kelola mapping `isf_auth.users` ↔ `employeeid` di modul HR/Admin (**rekomendasi**) vs `logincorporate` manual?
3. **O3**: Pertahankan workflow 2 tahap (`Review` → `Aktivasi`) dengan larangan `maker == approver/activator` (**rekomendasi**), gabung 1 tahap, atau masuk `otorisasi` terpusat?
4. **O4**: Simpan status ditolak `'T'` + `rejection_reason` (**rekomendasi**) vs hard-delete seperti legacy?
5. **O5**: `STAFF` absen hari ini via jam server `NOW()` saja (**rekomendasi**) vs bebas pilih tanggal/status?
6. **O6**: Import Excel `.xls`/`.xlsx` format single-employee legacy + `preview_token` (**rekomendasi**) vs tambah format batch multi-karyawan?
7. **O7**: Pisahkan metrik jam lembur/makan malam dari nominal rupiah di `hr.attendance.list` (**rekomendasi**) vs tampilkan penuh?
8. **O8**: Perbaiki missing `WHERE` di `year-rollover` dan batasi per `scope_branch` (**rekomendasi**) vs `branch_access='all'` saja?
9. **O9**: Pertahankan akses `QAC` di `hr.report.attendance-recap` (**rekomendasi**) vs `ADM/GA/SPVGA` saja?
10. **O10**: Aktivasi cuti memakai `ON CONFLICT DO NOTHING` saat generate `attendance` (**rekomendasi**) vs overwrite (`UPSERT`)?

## 5. Status Fase B (2026-12-06)
- Keputusan O1–O10 terkunci (lihat AGENT-BRIEF). Layer 1–7 selesai: migrasi `personalia/005`, DWH `v_hr_attendance_recap`, seed `seed-menu-hr-attendance-leave.sql` (sort_order 1121–1130), api-python `hr/{attendance,leave}`, report-api `hr/attendance_recap`, BFF `hr/{attendance,leave,attendance_report}`, UI 9 halaman + modal, E2E `testing/api-e2e/e2e-hr-attendance-leave.sh`.
- Test: api-python 1324 passed/16 skipped, report-api 256 passed, bff (file HR) 71 passed, vue-tsc exit 0, codemod 0 pelanggaran.
- Security review: tanpa HIGH/MEDIUM; 2 LOW diperbaiki (rollover klaim, batas int32); 2 LOW dicatat (guard index unique 005 senyap, audit before/after plafond).
- Belum: apply 005 + seed ke dev, jalankan E2E, uji ESS dengan user STAFF/MGR termapping.
