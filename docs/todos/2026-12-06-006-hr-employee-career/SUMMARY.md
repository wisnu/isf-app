# SUMMARY — Grup 5: Data Karyawan, Karier, Pelatihan & Prestasi (`hr`)

**Portal:** Zakat · **Domain Baru:** `hr` · **Tipe:** Master/CRUD + Otorisasi (`HR001`/`HR002`) + Sub-history + Laporan
**Kompleksitas:** TINGGI · **Mode:** Fase B IMPLEMENTASI SELESAI di kode (belum di-apply ke DB/container; lihat plan.md)
**Dokumen:** [MIGRATION_ANALYSIS.md](./MIGRATION_ANALYSIS.md) · [specs.md](./specs.md) · [plan.md](./plan.md)

## 1. Cakupan Legacy (`docs/legacy-apps/personalia/`)
- **Menu Utama (`personalia.mnu`) & Popup (`MnuPersonalEmployee`..`MnuCetakPelatihan`)**:
  - Data Karyawan (`fQueryPersonalEmployee`, `fAddPersonalEmployee` [`HR001`], `fEditPersonalEmlpoyee` [`HR002`], `fViewPersonalEmployee2`, `fActiveEmployee`, `fNonActiveEmployee`).
  - Riwayat Karier, Grade & Kontrak (`fAssignKruUnitKerja`/`fEditAssignKru`, `fGradeChanges`/`fEditGradeDate`, `fAddKontrak`).
  - Pelatihan & Prestasi (`fAddPelatihan`/`fEditPelatihan`, `fAddPrestasi`/`fEditPrestasi`, cetak `Pelatihan.py` & `KartuKaryawan.py`).
  - Laporan Daftar Karyawan (`Laporan/fDaftarKaryawan`).
- Di luar Grup 5 (hanya tampil sebagai tab baca di view detail legacy): Absensi, PA, PPK, Target, Gaji, Cuti.

## 2. Kondisi Aktual DB Dev (`mziss_laz_dev`)
- 16 tabel target HR (tanpa FK constraint & tanpa PK `DEFAULT`) terisi sebagian:
  - Aktif: `individu` (**55**), `employee` (**49**, 100% link `individu`), `careerhistory` (**54**), `rankhistory` (**58**), `contracthistory` (**4**), `employeeactivehistory` (**22**), `family` (**4**), `training` (**104**, semua `trainingtype='E'`), `employeetraining` (**109**), `achievement` (**3**), `formaleducation` (**3**).
  - Kosong (0 baris): `education`, `nonformaleducation`, `workexperience`, `organizationexperience`, `trainingseminar`.
- **Anomali**: 3 baris orphan `formaleducation` (parent `education` 0 baris), 5 baris orphan `employeetraining` (`109` vs `104`), `personalia.branch` kosong (0 baris), dan `personalia.id_gen` tertinggal dari `MAX(pk)` pada `INDIVIDU` (`48<55`), `CAREERHISTORY` (`86<204`), `RANKHISTORY` (`69<123`), `ACHIEVEMENT` (`11<14`), `FAMILY` (`147<148`).

## 3. Risiko Keamanan & Shared `personalia.individu`
- **Kebocoran PII oleh `STAFF` (HIGH)**: Pada legacy `fQueryPersonalEmployee_intr.py`, filter pembatasan role `STAFF` & `MGR/GM/DIR` **di-comment-out**, sehingga semua `STAFF` dapat melihat seluruh karyawan termasuk KTP, rekening, gaji pokok, HP pribadi, alamat, dan keluarga.
- **Role Legacy Hilang di `isf_auth`**: `MGR`, `GM`, `DIR`, `STAFF` belum ada di `enterprise.peran` maupun `isf_auth`.
- **Celah Lain**: `Aktifkan..` tanpa `AllowedGroups`, OQL/SQL injection, validasi kontrak/tanggal/aktif hanya di client, formula/RTF injection, serta `personalia.individu` dipakai bersama Grup 2 Hubungan Eksternal & `account_manager` (wajib proyeksi kolom eksplisit & guard relasi sebelum non-aktif/ubah).
- **Wajib di `isf-app`**: `require_menu` per aksi, `resolve_branch`/`branch_scope`, tier akses PII di BFF/API, `read_upload` foto, `safe_cell()` export `.xlsx`, `AuditWriter` tanpa PII.

## 4. Keputusan Terbuka (Butuh Konfirmasi Sebelum Fase B)
1. **D1 (Otorisasi Karyawan):** Tambah/ubah karyawan lewat `save-and-submit` (`HR001`/`HR002`, approver `SPVGA`, **rekomendasi parity**) vs CRUD langsung?
2. **D2 (Role `MGR`/`GM`/`DIR`/`STAFF` & PII):** Tambah role + aktifkan self-service/atasan dengan masking PII (**rekomendasi**) vs tunda ESS dan buka hanya untuk `ADM`/`ADMIN`/`GA`/`SPVGA`?
3. **D3 (Scope Cabang):** Filter `individu.branchcode` via `resolve_branch`/`branch_scope` (**rekomendasi**) vs HR global lintas cabang?
4. **D4 (Strategi ID):** `nextval('personalia.seq_*')` / `pg_advisory_xact_lock` tanpa DDL (**rekomendasi**) vs migration sinkronisasi `id_gen`?
5. **D5 (Anomali & Child Edit):** Toleransi 8 baris orphan legacy + izinkan hapus baris child di Edit (**rekomendasi**) vs bersihkan DB dev dulu?
6. **D6 (Cetak Kartu):** Export `.xlsx` Kartu Pelatihan + print HTML Kartu Karyawan (**rekomendasi**) vs PDF server-side / tunda?

## 5. Status Implementasi (2026-12-06)
- Keputusan terkunci: D1=A (save-and-submit `hr_employee`, approver SPVGA), D2=A (tier PII di api-python: full/supervisor/self via `logincorporate` + `employee.supervisorid`), D3=A, D4=A (`nextval seq_*` + sinkron MAX + advisory lock), D5=A, D6=A.
- Selesai: api-python (`hr/employees|career|training|achievement|lookups`, `access.py`, `ids.py`), report-api (`hr/report`), BFF (`modules/hr/*`), web-vue (9 route), DWH `v_hr_employee_list`, seed menu (sort 1111–1115) & `entity_config`, E2E `testing/api-e2e/e2e-hr-employee-career.sh`.
- Menunggu operator: apply seed/DWH ke dev, restart, E2E live, smoke browser. Pending legacy `HR002` di `enterprise.otorentri` (1 baris) tidak diproses.
