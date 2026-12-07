# TSD HR / Kepegawaian — Index

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **HR / Kepegawaian** · untuk review DB & alur proses |
| Nama modul di kode | `hr` — FE `web-vue/src/modules/hr/`, BFF `bff-api/app/modules/hr/`, api-python `api-python/app/modules/hr/` |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) · konvensi cell = [TSD Finance §4](../finance/README.md#cara-membaca) (`A` = Front End, `B` = Back End) |
| Maker-checker | Tambah/ubah karyawan (`hr_employee`) dan penggajian (`hr_payroll_param`, `hr_salary_slip`) lewat [mesin otorisasi](../finance/00-authorization.md) (ADR 0003); fitur lain tulis langsung ke schema `personalia` |

> Dokumen **tidak untuk dieksekusi**. Sumber: kode branch `dev` + skema read-only `mziss_laz_dev`; belum diuji E2E, skema produksi belum dicek.
> Temuan rinci & bukti `file:baris` ada di bagian **Catatan review** tiap dokumen. ✅ = diverifikasi ulang langsung saat penyusunan index.

## 1. Daftar dokumen

| No | Dokumen | Fungsi | Otorisasi | Tabel utama yang ditulis |
|---|---|---|---|---|
| 01 | [01-employees.md](01-employees.md) | Data karyawan (+ keluarga, pendidikan, riwayat) & penempatan/karier | `hr_employee` | `personalia.individu`, `employee`, `careerhistory`, `rankhistory`, tabel riwayat |
| 02 | [02-organization-master.md](02-organization-master.md) | Unit kerja, jabatan, jabatan per unit | – | `personalia.workunit`, `position`, `workunitposition` |
| 03 | [03-parameter.md](03-parameter.md) | Kode absensi & jam kerja | – | `personalia.attendancesymbols`, `parameterglobal` |
| 04 | [04-attendance.md](04-attendance.md) | Kehadiran (clock-in/out, manual, import) | – | `personalia.attendance`, `attendance_import_preview` |
| 05 | [05-leave.md](05-leave.md) | Cuti (plafon, pengajuan, aktivasi, rollover) | – | `personalia.offwork*`, `offworkplafond` |
| 06 | [06-payroll.md](06-payroll.md) | Parameter gaji, skema, slip gaji | `hr_payroll_param`, `hr_salary_slip` | `personalia.salary*`, `salaryhistory` |
| 07 | [07-performance.md](07-performance.md) | Penilaian kinerja, parameter, bobot unit, target | – | `personalia.performance*`, `targetachievement` |
| 08 | [08-development-training-achievement.md](08-development-training-achievement.md) | EDP, pelatihan, prestasi | – | `personalia.employeedevelopmentprogram`, `training`, `achievement` |

## 2. Tabel yang ditulis (I = INSERT, U = UPDATE, D = DELETE, ○ = lewat otorisasi)

| Tabel | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 |
|---|---|---|---|---|---|---|---|---|
| `otorisasi.submission` / `approval_log` | ○ |  |  |  |  | ○ |  |  |
| `personalia.individu` / `employee` | IU |  |  |  |  | U | U | U |
| `personalia.careerhistory` / `rankhistory` | IUD |  |  |  |  |  |  |  |
| `personalia.contracthistory` / `employeeactivehistory` | I |  |  |  |  |  |  |  |
| Tabel riwayat (`family`, `education`, `workexperience`, `training`, …) | IUD |  |  |  |  |  |  |  |
| `personalia.workunit` / `position` |  | IU |  |  |  |  |  |  |
| `personalia.workunitposition` |  | ID |  |  |  |  |  |  |
| `personalia.attendancesymbols` |  |  | IUD |  |  |  |  |  |
| `personalia.parameterglobal` |  |  | IU |  |  | IUD |  |  |
| `personalia.attendance` |  |  |  | IU | I |  |  |  |
| `personalia.attendance_import_preview` |  |  |  | IUD |  |  |  |  |
| `personalia.offworkplafond` / `offwork` / `offworkregular` |  |  |  |  | IU |  |  |  |
| `personalia.offworkmaternity` / `offworkpermit` / `offwork_rollover_log` |  |  |  |  | I |  |  |  |
| `personalia.salaryitemparametergroup` / `salaryitemparameter` / `salaryscheme` / `salaryitemscheme` |  |  |  |  |  | IUD |  |  |
| `personalia.salaryhistory` / `salaryitemhistory` |  |  |  |  |  | I |  |  |
| `personalia.performanceparameter` / `performanceworkunitparameter` |  |  |  |  |  |  | IUD |  |
| `personalia.performanceappraisal` / `targetachievement` |  |  |  |  |  |  | IU |  |
| `personalia.performanceitem` |  |  |  |  |  |  | I |  |
| `personalia.employeedevelopmentprogram` |  |  |  |  |  |  |  | IU |
| `personalia.training` / `employeetraining` / `achievement` |  |  |  |  |  |  |  | IUD |
| Berkas di disk (`/data/hr-files`) | foto | jobdesk |  |  |  |  | dok PA | dok EDP |
| `isf_auth.audit_log` (via BFF) | I | I | I |  |  |  | I | I |

## 3. Ringkasan temuan review

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 06 | Edit grup parameter gaji dari UI selalu 422: FE PUT tanpa `parameter_group_id` yang diwajibkan BFF | ⚠ |
| 2 | 05 | HR (pii_tier full) tidak bisa mengajukan cuti (API wajib `employee_id`, form tidak mengirim); saldo cuti tidak memperhitungkan pengajuan pending; libur nasional tidak dikecualikan | ⚠ |
| 3 | 05 | Panjang field Pydantic (300) > kolom DB (200/100) → 500, bukan 422 | ⚠ |
| 4 | 01 | Aktivasi/foto/penempatan/grade/kontrak ditulis langsung tanpa maker-checker; `updated_by` tidak tersimpan di tabel bisnis; edit karyawan menghapus data anak "by omission" (form usang menimpa data yang sudah disetujui) | ⚠ |
| 5 | 07 | Pemilih karyawan di Form PA dijaga menu `hr.employees` tambah/edit yang tidak dimiliki MGR/GM/DIR/STAFF; skor PA memakai bobot default 1 bila bobot kosong | ⚠ |
| 6 | 07, 08 | Jejak aktor (`updated_by`) tidak pernah ditulis; upload PDF legal menimpa tanggal dokumen kerja (kolom tanggal dipakai bersama) | ⚠ |
| 7 | 06, 04 | Lembur OT1–OT5 selalu 0 (kehadiran tidak menulis overtime); dispatcher slip tidak menghitung ulang formula | ⚠ |
