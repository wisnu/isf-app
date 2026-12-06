# SUMMARY — Parameter Organisasi & Master HR (`hr`, Portal Zakat)

**Tanggal**: 2026-12-06 · **Status**: Fase A (docs — selesai) · Fase B (implementasi kode — selesai, belum di-apply ke DB/container) · **Portal**: `zakat` (`mziss_laz`, `isf_auth_zakat`)
**Dokumen terkait**: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Fase B: kode api-python/BFF/web-vue + migrasi/seed ditulis di branch `feat/hr-org-master` (lihat "Catatan Implementasi" di `plan.md`); SQL belum di-apply.

## 1. Cakupan & Kompleksitas
- **6 sub-modul legacy** di `docs/legacy-apps/personalia/menus/personalia.mnu`:
  1. `Parameter › Bidang Kerja` (`QryUnitKerja`, `fUnitKerjaNew/Edit/View`, `fNonaktifkan`)
  2. `Parameter › Level Jabatan` (`QryPosition`, `fPositionNew/Edit/View`, `fNonaktifkanJabatan` + upload/download Job Desk)
  3. `Parameter › Level Jabatan Bidang Kerja` (`QryPosUnitKerja`, `fPosUnitKerjaNew/Edit/View` + Job Desk khusus)
  4. `Parameter › Jam Kerja` (`fWaktuKehadiran2` → `BEGINTIME` & `ENDTIME`)
  5. `Parameter › Kode Absensi` (`QKodeAbsensi`, `fKodeAbsensi` + `OnDelete` guard)
  6. `Parameter › Pengelolaan Pemetaan Login Karyawan` (`fPeragaanLogin`, `fLoginCorpAssign`)
- **Kompleksitas**: **SEDANG** (6 tabel `personalia.*` tanpa posting GL/otorisasi keuangan, tetapi mencakup inisiasi domain baru `hr` di FE/BFF/API, upload/download file Job Desk aman, serta integrasi pemetaan `employee ↔ isf_auth.users`). Rekomendasi builder: `flash` (`nuwis-python/bff/ui/seed-gen`) setelah gate O1–O7.

## 2. Kondisi DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- Tabel eksisting di `personalia.*` siap dipakai: `workunit` (28 baris: 22 `'A'`, 6 `'N'`, 8 ber-`parentid`), `position` (2 `'A'`, 0 file Job Desk), `workunitposition` (9 pasang valid, 0 orphan), `parameterglobal` (11 baris; `BEGINTIME='08.00'`, `ENDTIME='17.00'`), `attendancesymbols` (49 kode terpakai di 4.789 baris `attendance`), `employee` (49 karyawan, 27 aktif `'T'`, seluruhnya valid di `workunitposition`).
- **Anomali dev pada `personalia.logincorporate`**: hanya 2 baris dan **0** cocok ke `personalia.employee` (yatim), serta hanya 1 cocok ke `enterprise.userapp` (88 user). Belum ada FK DB di `workunit.parentid`, `workunitposition`, maupun `logincorporate`.
- `isf_auth_zakat_dev`: `isf_auth.users` berisi 92 user (41 aktif, semua `id` uppercase `VARCHAR(20)`); role `ADM`, `GA`, `SPVGA`, `SPVADM` tersedia.

## 3. Integrasi Login-Employee & Temuan Keamanan Legacy
- **Cara kerja legacy**: 15+ dialog HR (cuti, absensi, PA, reimburse, slip gaji) memanggil `SELECT employeeid FROM logincorporate WHERE upper(login)=...`, sementara autentikasi `Corporate.py` (socket port 2190) sudah digantikan `isf_auth` + session BFF.
- **Celah & bug kritis legacy**:
  1. `personalia.mnu` (`fPeragaanLogin`/`fLoginCorpAssign`), `pMnuLogin.mnu`, `pMnuQPosUnitKerja.mnu`, dan `pMnuKehadiran.mnu` **tidak punya `AllowedGroups`** — membuka celah akses & eskalasi identitas karyawan oleh non-admin.
  2. `fLoginCorpAssign_data.py:10` & `fLoginCorpAssign2_data.py:10` rusak karena `raise Exception` sisa debugging + variabel `update` undefined; `QKodeAbsensi.dfr`/`_data.py` mengandung copy-paste `InventoryUnit`.
  3. SQL string interpolation di 5+ file (`QryPosUnitKerja_data.py`, `Personal.py:71`, `fLoginCorpAssign_data.py`, OQL filter); upload/download Job Desk tanpa sanitasi path (`../`) atau batas ukuran/magic-bytes; beberapa `_data.py` swallow exception saat rollback.
- **Desain aman baru**: wajib `require_menu` per aksi, guard **C3/C7** pada pemetaan login (tolak self-change & non-`ADM` mengubah akun `ADM`, validasi user & employee aktif, catat `audit_log`), `read_upload` + `Path.resolve()` untuk Job Desk, serta query asyncpg `$n` + `CAST()`.

## 4. Keputusan Terbuka untuk User (Rincian di `specs.md §7`)
1. **O1**: Penempatan `fLoginCorpAssign` — gabungkan ke `appadmin/users` (**rekomendasi**: field opsional `employee_id` tetap sinkron ke `personalia.logincorporate`), pisah di `/hr/master/login-mappings`, atau hybrid?
2. **O2**: Role pemetaan login & assignment jabatan — batasi mutasi ke `ADM` saja (**rekomendasi**, tutup celah `AllowedGroups` kosong) atau buka juga ke `GA`/`SPVGA`?
3. **O3**: Storage file Job Desk — simpan di disk `JOBDESK_REPO_DIR` (`.doc`/`.docx`/`.pdf` max 10 MB via `read_upload` — **rekomendasi**) atau `BYTEA`/S3?
4. **O4**: Nonaktif `WorkUnit`/`Position` — wajib blokir (409) bila masih punya child/employee aktif (**rekomendasi**) atau langsung nonaktif seperti legacy?
5. **O5**: Daftarkan domain baru `hr` (`HR & Kepegawaian`) langsung di `AppDomainRail` (**rekomendasi**) atau titipkan sementara di `generalaffair`?
6. **O6**: Format Jam Kerja (`BEGINTIME`/`ENDTIME`) — input `<input type="time">` disimpan `HH.MM` demi kompatibilitas parser legacy (**rekomendasi**) atau migrasi ke `HH:MM`?
7. **O7**: `SyncWorkUnitPosition` (cartesian `WorkUnit × Position`) — nonaktif/manual eksplisit (**rekomendasi**) atau sediakan tombol sync otomatis?
