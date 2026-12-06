# SUMMARY — ga-external-relations (Hubungan Eksternal)

**Portal:** zakat · **Domain:** `generalaffair` · **Tipe:** Master/CRUD (Master–Detail) · **Kompleksitas:** SEDANG
**Dokumen:** `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (DOCS ONLY — tanpa ubah kode/DB).

## Cakupan Legacy (`docs/legacy-apps/personalia/`)
- Menu `personalia.mnu` › **Hubungan Eksternal** (`ADM;GA;SPVGA`) mencakup 3 submodul:
  1. **Perwakilan BPZIS & Kanwil** (`QKanwil`, `MnuKanwil` → `fRegionArea`, `fViewWilayah`, `fRegionRepresentation`, `MnuAnggota`/`fEditAnggotaIslam`)
  2. **BAZNAS, FOZ & FORSIMTA** (`QIslamOrg`, `MnuOrgExt` → `fAddOrgExt`, `fViewAnggotaIslam`, `fIslamOrgContactPerson`)
  3. **Kantor Berita** (`QWartawan`, `MnuWartawan` → `fAddWartawan`, `fViewAnggotaWartawan`, `fJournalist`)
- Dialog `MnuKanwil2`, `fAddKanwil`, `fKanwil`, `fAddAnggotaIslam`, `fAddAnggotaWartawan` adalah duplikat/orphan tidak aktif (sebagian mengandung typo SQL `"DELET"`).

## Kondisi Aktual DB Dev (`mziss_laz_dev`)
- Data tersimpan dengan pola Single Table Inheritance (`personalia.mdt`) pada 5 tabel aktif:
  - `personalia.regionarea` (4 baris), `personalia.regionrepresentation` (2 baris, **PK typo `regionrepresentionid`**)
  - `personalia.externalorganization` (6 baris: 3 `extorgtype='I'`, 3 `extorgtype='N'`)
  - `personalia.externalcontact` (4 baris: `extcontacttype='O'`, `extorgcontacttype='J'`)
  - `personalia.individu` (55 baris total — tabel bersama HR `personalia.employee`; 6 baris terkait Hubungan Eksternal ber-`branchcode='001'`)
- 4 tabel (`islamorganization`, `islamorgcontactperson`, `newsagency`, `journalist`) **kosong (0 baris)** dan tidak dipakai ORM legacy.
- `personalia.seq_*` sinkron dengan `MAX(pk)`, sedangkan `personalia.id_gen` (`INDIVIDU=48` < `MAX=55`) tertinggal dan belum mencakup 4 tabel lain.

## Risiko Keamanan & PII Utama
- **PII Kontak & Tabel Bersama**: Kontak memakai `personalia.individu` (memuat nama, alamat, no. HP serta kolom sensitif HR seperti KTP/rekening). Wajib **proyeksi kolom eksplisit** (larang `SELECT *`).
- **Sanitasi Log & `audit_log`**: Dilarang menulis nama/alamat/no. HP kontak ke log aplikasi maupun `isf_auth.audit_log` (catat metadata ID & aksi saja).
- **Guard Hapus `individu`**: Legacy langsung menghapus `Individu` tanpa cek relasi HR (`personalia.employee`). Baru harus memvalidasi relasi sebelum hapus `individu`.
- **Celah Legacy Lain**: SQL injection (OQL & `%d`), tidak ada pemisahan aksi `view` vs `tambah`/`edit`/`hapus`, dan bug lookup `GetObject` pada edit `fAddOrgExt`/`fAddWartawan`.

## Rekomendasi Implementasi
- 3 halaman Vue (`views/external-relations/{RegionArea,IslamicOrg,NewsAgency}ListView.vue`), BFF `/api/generalaffair/external-relations/*` dengan `require_menu` per aksi, `api-python` modul `generalaffair/external_relations` dengan discriminator STI hardcoded (`extorgtype`, `extcontacttype`, `extorgcontacttype`), tanpa migration tabel baru.

## Keputusan Terbuka (Butuh Konfirmasi)
1. **D1 (Strategi ID):** `nextval('personalia.seq_*')` / advisory lock `MAX+1` (rekomendasi, tanpa DDL) vs migration sinkronisasi `personalia.id_gen`?
2. **D2 (Hak Aksi Role):** `ADM`, `GA`, `SPVGA` penuh `view`/`tambah`/`edit`/`hapus` (rekomendasi parity) atau batasi `hapus` (mis. `ADM`/`SPVGA`), serta ikutkan `ADMIN`?
3. **D3 (Scope Cabang):** Master global lintas cabang (rekomendasi parity; tabel tanpa `branchcode`) vs tambah kolom `branchcode`?
4. **D4 (Hapus Master & `individu`):** Tolak hapus Wilayah/Org bila masih ada kontak (`409 IN_USE`) + hanya hapus link jika `individu` dipakai HR (rekomendasi) vs cascade?
5. **D5 (Validasi Unik):** Tolak duplikat kode/nama wilayah & wajibkan nama kontak (rekomendasi ya) vs parity longgar legacy?
