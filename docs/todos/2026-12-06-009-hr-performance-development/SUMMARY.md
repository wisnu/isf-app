# SUMMARY — Grup 8: Penilaian Kinerja (PA), PPK & Sasaran Kerja (`hr`, Portal Zakat)

**Tanggal:** 2026-12-06 · **Status:** Fase A (DOCS ONLY — selesai) · **Portal:** `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Dokumen:** [MIGRATION_ANALYSIS.md](./MIGRATION_ANALYSIS.md) · [specs.md](./specs.md) · [plan.md](./plan.md)

## 1. Cakupan & Kompleksitas
- **11 menu legacy** (+ popup `pMnuQPerformanceParameter`, `pMnuQParamUnitKerja`, `MnuPA`, `MnuPPK`, `MnuGS`, serta 17+ dialog/script) dimigrasikan ke domain baru **`hr`**:
  1. **Ukuran Kinerja & Bobot Unit (3):** `QryPerformanceParameter`, `fPerformanceParameterNew/Edit/View`, `QParamUnitKerja` + `fParameterUnitKerjaAssign`.
  2. **Sasaran & Pencapaian Kerja (4):** `fDownloadTarget` (`DownloadTarget.py`), `fTargetAchivment`, `fDownloadAchievement`, `fWorkAchievemen2`.
  3. **Program Pengembangan Karyawan / PPK (1):** `fPPK` (`tplPPK.xls`).
  4. **Penilaian Kinerja / PA (3):** `fPerformanceAppraisalNew`, `fPerformanceAppraisalApproval`/`View` (`CetakPA.py`), `fUploadFilePA`.
- **Kompleksitas:** **TINGGI** — kalkulasi agregasi pohon skor PA 3-level (`KR/CK/BA/BS`), 8 slot upload/download file Office & PDF, kontrol hierarki penilai–dinilai, serta perbaikan celah keamanan kritis legacy.

## 2. Kondisi DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- 6 tabel `personalia.*` sudah tersedia (hanya PK, tanpa FK constraint maupun `DEFAULT` sequence):
  - `performanceparameter`: **44** baris (4 level-0, 13 level-1, 27 level-2).
  - `performanceworkunitparameter`: **464** baris (38 `workunitid`; **384** baris `workunitid` orphan).
  - `performanceappraisal`: **0** baris (`id_gen=4`), sedangkan `performanceitem`: **238** baris (seluruhnya orphan `pa_id` 3..11; `id_gen=109`).
  - `targetachievement`: **8** baris (terdapat **3 pasang duplikat** `(employeeid, periodyear)`, `id_gen=2`).
  - `employeedevelopmentprogram`: **3** baris (`id_gen=9`).
- Role legacy `STAFF`, `MGR`, `GM`, `DIR` belum ada di `enterprise.peran` / `isf_auth` (baru 15 role standar).

## 3. Risiko Upload, Approval PA & Bug Legacy
1. **Upload/Download Rentan Path Traversal & Arbitrary File Read (HIGH):** `fTargetAchivment`, `fWorkAchievemen2`, `fPPK`, `fUploadFilePA` menyusun path dari `EmpId`/`PeriodYear` tanpa sanitasi, dan `DLFile` (`fViewPersonalEmployee2_data.py:116`) menerima `FileName` mentah dari client tanpa cek path kanonik, ukuran, maupun magic bytes. Wajib `read_upload()`, nama file terkanonik, dan `Path.resolve()`.
2. **Approval & Input PA Tidak Terkontrol di Server (HIGH):** `fPerformanceAppraisalApproval_data.py` meng-comment-out lookup `logincorporate` sehingga siapa pun bisa menimpa `EmployeeOpinion` milik orang lain; `fPerformanceAppraisalNew_data.py` tidak memblokir self-appraisal maupun cek supervisor di server. Wajib blokir self-appraisal (`403`), cek hierarki penilai, dan `UPDATE ... WHERE employeeopinion IS NULL RETURNING` eksklusif untuk karyawan dinilai.
3. **Bug Kritis Kalkulasi Skor PA (`fPerformanceAppraisalNew_data.py:203`):** `CekAnak` query `performanceworkunitparameter` **tanpa filter `workunitid`**, sehingga bobot unit kerja lain bisa terpakai; selain itu `TambahInduk` tidak atomik (multi-transaksi).
4. **Celah Lain:** SQL string interpolation di semua `_data.py`, `QryPerformanceParameter_data.py:15` mengecek `workunit` saat hapus parameter, duplikat baris `TOTAL NILAI` di loop `fPerformanceAppraisalApproval_data.py`, typo `'SVPGA'`, popup menu tanpa `AllowedGroups`, HTML/XLS injection pada cetak, serta eksposur PII `last_salary` & skor PA.

## 4. Keputusan Terbuka (Butuh Konfirmasi Sebelum Fase B)
1. **O1 (Hierarki Penilai PA):** Atasan langsung/berjenjang atau HR Admin, tolak self-appraisal (**rekomendasi Opsi B**) vs hanya atasan langsung?
2. **O2 (Aktor Approval PA):** Eksklusif karyawan yang dinilai 1x final (**rekomendasi Opsi A**) vs HR Admin boleh input sebagai fallback?
3. **O3 (Format Dokumen):** Upload terima `.doc/.docx/.xls/.xlsx` + `.pdf`, template download `.xlsx` (`safe_cell()`) (**rekomendasi**) vs `.xls/.xlsx` saja?
4. **O4 (Storage File):** Volume lokal `HR_FILES_REPO_DIR` + `Path.resolve()` (**rekomendasi**) vs S3 / `BYTEA`?
5. **O5 (Anomali DB Dev):** Cleanup 238 orphan `performanceitem` & duplikat `targetachievement` + sequence/unique key (**rekomendasi**) vs biarkan tanpa DDL?
6. **O6 (Cetak PA):** Export `.xlsx` (`safe_cell()`) + print HTML Vue aman (**rekomendasi**) vs PDF server-side?
7. **O7 (Role `STAFF/MGR/GM/DIR`):** Tambah 4 role di `enterprise.peran` & `isf_auth` (**rekomendasi**) vs role eksisting saja?
8. **O8 (`last_salary` di Target/PA):** Hapus dari tampilan Target/PA (**rekomendasi**) vs tampilkan khusus HR & pemilik?

## 5. Status Fase B (2026-12-06) — IMPLEMENTASI SELESAI, BELUM DI-APPLY
Keputusan O1–O8 dikunci (README Grup 0 §10): O1 atasan langsung/berjenjang atau HR + tolak self-appraisal; O2=K5 persetujuan karyawan 1× final (HR tidak boleh atas nama); O3 whitelist doc/docx/xls/xlsx/pdf; O4=K8 `/data/hr-files/performance/`; O5=K9 cleanup dengan backup; O6=K10; O7 role ada; O8 `last_salary` dihapus.
- DB: `personalia/007_hr_performance_development.sql` (backup `zz_bak_20261206_*` + cleanup + UNIQUE + index + kolom audit), `dwh/v_hr_performance_appraisal.sql`, seed `seed-menu-hr-performance.sql` (sort_order 1161–1167). **Belum diapply.**
- api-python: `hr/performance/{parameters,unit_weights,targets,appraisals,scoring}`, `hr/development/plans`, `core/uploads.py` diperluas kompatibel.
- BFF: `hr/performance.py`, `hr/development.py`. UI: 10 route + 7 menu grup "Kinerja & Pengembangan".
- Deviasi: upload file per-slot (`PUT .../files/{slot}`) bukan multipart multi-file; upload tambah method `PUT` di `shared/api/client.ts` (`uploadPut`). Integrasi tab PA/PPK/Target di Detail Karyawan belum dibuat (gap).
- Security review: 0 HIGH/MEDIUM; catatan: slot `*_legal` Target/PPK bisa diunggah ulang STAFF/MGR (keputusan produk), `.doc/.xls` tanpa scan macro, backup migrasi tidak disegarkan pada re-run.
