==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (Portal Zakat; DB bisnis `mziss_laz_dev` / `mziss_laz`, auth `isf_auth_zakat_dev` / `isf_auth_zakat`)
SCOPE:   Hubungan Eksternal (`generalaffair`) — Perwakilan BPZIS & Kanwil, BAZNAS/FOZ/FORSIMTA, Kantor Berita
TANGGAL: 2026-12-06

── FITUR LIST ──────────────────────────────────────────────────
Menu induk: `menus/personalia.mnu` (L367-386) → `Hubungan Eksternal` (`AllowedGroups='ADM;GA;SPVGA'`).
Semua item memakai `OnClick='ShowClick'` (`menus/personalia.py:21-26`).

  1. Perwakilan BPZIS & Kanwil
     ROLES:              ADM, GA, SPVGA
     DIALOG:             dialogs/hubunganeksternal/QKanwil.* (grid utama + popup `MnuKanwil`)
                         Sub-dialog aktif: `fRegionArea.*`, `fViewWilayah.*`, `fRegionRepresentation.*`
                         Popup pada `fViewWilayah`: `MnuAnggota` → `fEditAnggotaIslam.*`
     MENU_KEY_KANDIDAT:  generalaffair.external-relations.region

  2. BAZNAS, FOZ & FORSIMTA
     ROLES:              ADM, GA, SPVGA
     DIALOG:             dialogs/hubunganeksternal/QIslamOrg.* (grid utama + popup `MnuOrgExt`)
                         Sub-dialog aktif: `fAddOrgExt.*`, `fViewAnggotaIslam.*`, `fIslamOrgContactPerson.*`
     MENU_KEY_KANDIDAT:  generalaffair.external-relations.islamic-org

  3. Kantor Berita
     ROLES:              ADM, GA, SPVGA
     DIALOG:             dialogs/hubunganeksternal/QWartawan.* (grid utama + popup `MnuWartawan`)
                         Sub-dialog aktif: `fAddWartawan.*`, `fViewAnggotaWartawan.*`, `fJournalist.*`
     MENU_KEY_KANDIDAT:  generalaffair.external-relations.news-agency

Dialog orphan / duplikat di `dialogs/hubunganeksternal/` (tidak dipanggil dari menu/popup utama):
  - `MnuKanwil2.*` (`fEditKanwil.*`, `HapusClick` tanpa item di `.mnu`), `fAddKanwil.*`, `fKanwil.*`,
    `fAddAnggotaIslam.*`, `fAddAnggotaWartawan.*`.
  - Catatan: `fEditAnggotaIslam.*` dipanggil oleh `MnuAnggota.py:EditClick` dari grid `fViewWilayah`
    (meski nama form-nya `fEditAnggotaIslam`). `fAddKanwil`, `fAddAnggotaIslam`, `fAddAnggotaWartawan`,
    dan `fViewWilayah` mengandung SQL rusak `"DELET from individu..."`.

── FORM FIELDS (per dialog aktif) ──────────────────────────────

DIALOG: dialogs/hubunganeksternal/QKanwil.{svr,dfr}
FIELDS:
  - keyword : String(20) [Optional] — Keyword (filter `RegionAreaName`)
SECTIONS: pFilter, qKanwil (Query OQL: `RegionAreaCode` [Kode Wilayah], `RegionAreaName` [Nama Wilayah])
READ_ONLY: —
HIDDEN:    —

DIALOG: dialogs/hubunganeksternal/fRegionArea.{svr,dfr}
FIELDS:
  - RegionAreaCode : String(10) [Required di client] — Kode Wilayah (ecUpperCase)
  - RegionAreaName : String(100) [Required di client] — Nama Wilayah (ecUpperCase)
SECTIONS: pData, pAction
READ_ONLY: Mode `'V'` menonaktifkan kedua field
HIDDEN:
  - RegionAreaId : Integer — PK `personalia.regionarea`
  - pilihan      : String(20) — Mode form (`'T'`=Tambah, `'E'`=Ubah, `'V'`=View)

DIALOG: dialogs/hubunganeksternal/fViewWilayah.{svr,dfr}
FIELDS:
  - RegionAreaCode : String(10) [ReadOnly] — Kode Wilayah
  - RegionAreaName : String(100) [ReadOnly] — Nama Wilayah
  - Grid kontak (`uipGrid`, context menu `MnuAnggota`):
    - nama       : String [ReadOnly] — Nama
    - alamat     : String [ReadOnly] — Alamat
    - kota       : String [ReadOnly] — Kota
    - hp         : String [ReadOnly] — No HP
SECTIONS: pData, grid1 (`List Kontak`), pAction
READ_ONLY: Semua field panel & grid
HIDDEN:    `RegionAreaId`, `individuid` (grid), field sisa `LIslam.*`/`Name`/`AlamatJalan`/`kota`/`Ket`

DIALOG: dialogs/hubunganeksternal/fRegionRepresentation.{svr,dfr}
FIELDS:
  - Header (`uipRA`): `RegionAreaCode` [Kode Wilayah], `RegionAreaName` [Nama Wilayah] (ReadOnly)
  - Grid MultiRow (`uipIndividu`, editable inline):
    - IndividuName  : String(50) [Optional di .svr] — Nama
    - AddressStreet : String(200) [Optional] — Alamat
    - AddressCity   : String(50) [Optional] — Kota
    - PhoneNumber   : String [Optional] — No. HP/Telp
SECTIONS: pData, gIndividu, pAction
READ_ONLY: `RegionAreaCode`, `RegionAreaName`, `IndividuId`
HIDDEN:    `RegionAreaId`, `DeletedItem`, `IndividuId`, `RegionRepresentionId`

DIALOG: dialogs/hubunganeksternal/fEditAnggotaIslam.{svr,dfr} (dipanggil `MnuAnggota` dari `fViewWilayah`)
FIELDS:
  - IndividuName     : String(50) — Nama
  - AddressStreet    : String(200) — Alamat Jalan
  - AddressKecamatan : String(50) — Kecamatan
  - AddressKelurahan : String(50) — Kelurahan
  - AddressCity      : String(50) — Kota
  - PhoneNumber      : String — No. HP/Telp
HIDDEN:    `IndividuId`

DIALOG: dialogs/hubunganeksternal/QIslamOrg.{svr,dfr}
FIELDS:
  - keyword : String(20) [Optional] — keyword (filter `ExtOrgName`)
SECTIONS: pFilter, qIslam (Query OQL `IslamOrganization`: `ExtOrgCode`, `ExtOrgName`, `ExtOrgDescription`, `ExtOrgAddress`, `ExtOrgCity`)

DIALOG: dialogs/hubunganeksternal/fAddOrgExt.{svr,dfr}
FIELDS:
  - ExtOrgCode        : String(20) [Optional] — Kode
  - ExtOrgName        : String(150) [Required di client] — Nama
  - ExtOrgAddress     : String(100) [Optional] — Alamat
  - ExtOrgCity        : String(100) [Optional] — Kota
  - ExtOrgDescription : String(200) [Optional] — Keterangan
SECTIONS: pData, pAction
HIDDEN:   `ExtOrgId`, `pilihan`

DIALOG: dialogs/hubunganeksternal/fViewAnggotaIslam.{svr,dfr}
FIELDS:
  - Header (`uipExtOrganization`, ReadOnly): `ExtOrgCode`, `ExtOrgName`, `ExtOrgDescription`
  - Grid (`uipExternalContact`, ReadOnly): `nama`, `alamat`, `kota`, `hp`
HIDDEN: `ExtOrgId`, `individuid`

DIALOG: dialogs/hubunganeksternal/fIslamOrgContactPerson.{svr,dfr}
FIELDS:
  - Header (`uipExtOrganization`, ReadOnly): `ExtOrgCode`, `ExtOrgName`
  - Grid MultiRow (`uipIndividu`, editable inline): `IndividuName`, `AddressStreet`, `AddressCity`, `PhoneNumber`
HIDDEN: `ExtOrgId`, `DeletedItem`, `IndividuId`, `ExtContactId`

DIALOG: dialogs/hubunganeksternal/QWartawan.{svr,dfr}
FIELDS:
  - keyword : String(20) [Optional] — keyword (filter `ExtOrgName`)
SECTIONS: pFilter, qJournilist (Query OQL `NewsAgency`: `ExtOrgCode`, `ExtOrgName`, `ExtOrgAddress`, `ExtOrgCity`, `ExtOrgDescription`)

DIALOG: dialogs/hubunganeksternal/fAddWartawan.{svr,dfr}
FIELDS: Identik dengan `fAddOrgExt` (untuk `NewsAgency`: `ExtOrgCode`, `ExtOrgName`, `ExtOrgAddress`, `ExtOrgCity`, `ExtOrgDescription`; hidden `ExtOrgId`, `pilihan`).

DIALOG: dialogs/hubunganeksternal/fViewAnggotaWartawan.{svr,dfr}
FIELDS: Identik dengan `fViewAnggotaIslam` (untuk `NewsAgency`: header `ExtOrgCode`, `ExtOrgName`, `ExtOrgDescription` + grid wartawan `nama`, `alamat`, `kota`, `hp`).

DIALOG: dialogs/hubunganeksternal/fJournalist.{svr,dfr}
FIELDS: Identik dengan `fIslamOrgContactPerson` (untuk `NewsAgency` / `Journalist`: header `ExtOrgCode`, `ExtOrgName` + grid MultiRow `IndividuName`, `AddressStreet`, `AddressCity`, `PhoneNumber`; hidden `DeletedItem`, `IndividuId`, `ExtContactId`).

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN:
  - `QKanwil`, `QIslamOrg`, `QWartawan`: langsung `DirectDisplay=true` menjalankan OQL list semua record (tanpa pagination eksplisit di query).
  - Popup klik kanan baris membuka dialog Tambah (`pil='T'`), Ubah (`pil='E'`), Tampilkan (`pil='V'` / `fView*`), atau Kelola Kontak (`fRegionRepresentation` / `fIslamOrgContactPerson` / `fJournalist`).
  - `FormSetDataEx` memuat header (`uipRA` / `uipExtOrganization`) lalu loop SQL daftar kontak dari `regionrepresentation` atau `ExternalContact` dan lookup objek `Individu` satu per satu (N+1 query).
ON SAVE:
  - Tidak memakai `ExecuteScript`; semua dialog memakai `CallServerMethod`:
    - `fRegionArea_intr.py:bSimpanClick` → cek `RegionAreaCode` & `RegionAreaName` tidak kosong → `CallServerMethod('Simpan', ph)`
    - `fRegionRepresentation_intr.py:bSimpanClick` → gabung `LsDeleted` ke `DeletedItem` → `CallServerMethod('Simpan', ph)`
    - `fAddOrgExt_intr.py:bSimpanClick` → cek `ExtOrgName` tidak kosong → `CallServerMethod('Simpan', ph)`
    - `fIslamOrgContactPerson_intr.py:bSimpanClick` → gabung `LsDeleted` ke `DeletedItem` → `CallServerMethod('Simpan', ph)`
    - `fAddWartawan_intr.py:bSimpanClick` → cek `ExtOrgName` tidak kosong → `CallServerMethod('Simpan', ph)`
    - `fJournalist_intr.py:bSimpanClick` → gabung `LsDeleted` ke `DeletedItem` → `CallServerMethod('Simpan', ph)`
    - `fEditAnggotaIslam_intr.py:bProsesClick` → `CallServerMethod('Proses', ph)`

── SAVE LOGIC ──────────────────────────────────────────────────
Semua kelas PObject didefinisikan di `script_modules/HubunganEks.py` dan dipetakan di `default.mcf` (`[liblist] mhubungan=HubunganEks`, `[classlist]` L69-77) + `personalia.mdt` (L3662-3926).

1. Wilayah (`fRegionArea_data.py:Simpan`):
   - Mode `'T'`: `helper.CreatePObject('RegionArea')`; Mode `'E'`: `helper.GetObject('RegionArea', rec.RegionAreaId)`.
   - Set `RegionAreaCode`, `RegionAreaName` → `config.Commit()`. (Tidak ada endpoint hapus wilayah di `MnuKanwil`).
2. Kontak Perwakilan Kanwil (`fRegionRepresentation_data.py:Simpan`):
   - Loop `uipIndividu`: jika `IndividuId` kosong → `CreatePObject('Individu')` + `CreatePObject('RegionRepresentation')` (`RegionAreaId`, `IndividuId`); jika ada → `GetObject('Individu', IndividuId)`. Update `IndividuName`, `AddressCity`, `AddressStreet`, `PhoneNumber`.
   - Loop `recRA.DeletedItem.split(',')`: `GetObject('RegionRepresentation', id)` → `oRepresentation.Delete()` & `oIndividu.Delete()`.
3. Organisasi Islam (`fAddOrgExt_data.py:Simpan`):
   - Mode `'T'`: `CreatePObject('IslamOrganization')` (menulis ke `EXTERNALORGANIZATION` dengan classifier `ExtOrgType='I'`).
   - Mode `'E'`: `GetObject('IslamOrganization', rec.ExtOrgId)`. Set `ExtOrgCode`, `ExtOrgName`, `ExtOrgDescription`, `ExtOrgAddress`, `ExtOrgCity`.
   - Bug legacy pada `fAddOrgExt_data.py:FormSetDataEx` (L14, L29): memanggil `helper.GetObject('IslamOrgContactPerson', RAID)` padahal `RAID` adalah `ExtOrgId`!
4. Contact Person Organisasi Islam (`fIslamOrgContactPerson_data.py:Simpan`):
   - Loop `uipIndividu`: baru → `CreatePObject('Individu')` + `CreatePObject('IslamOrgContactPerson')` (`ExtOrgId`, `IndividuId`; menulis ke `EXTERNALCONTACT` dengan `ExtContactType='O'`, `ExtOrgContactType='I'`); lama → update `Individu`.
   - Loop `DeletedItem`: `GetObject('IslamOrgContactPerson', id)` → `oExtContact.Delete()` & `oIndividu.Delete()`.
5. Kantor Berita (`fAddWartawan_data.py:Simpan`):
   - Mode `'T'`: `CreatePObject('NewsAgency')` (menulis ke `EXTERNALORGANIZATION` dengan classifier `ExtOrgType='N'`).
   - Mode `'E'`: `GetObject('NewsAgency', rec.ExtOrgId)`. Set `ExtOrgCode`, `ExtOrgName`, `ExtOrgDescription`, `ExtOrgAddress`, `ExtOrgCity`.
   - Bug legacy pada `fAddWartawan_data.py:FormSetDataEx` (L14, L30): memanggil `helper.GetObject('Journalist', RAID)` dengan `ExtOrgId`!
6. Wartawan (`fJournalist_data.py:Simpan`):
   - Loop `uipIndividu`: baru → `CreatePObject('Individu')` + `CreatePObject('Journalist')` (`ExtOrgId`, `IndividuId`; menulis ke `EXTERNALCONTACT` dengan `ExtContactType='O'`, `ExtOrgContactType='J'`); lama → update `Individu`.
   - Loop `DeletedItem`: `GetObject('Journalist', id)` → `oExtContact.Delete()` & `oIndividu.Delete()`.
7. Edit Kontak dari Grid View (`fEditAnggotaIslam_data.py:Proses`):
   - `GetObject('Individu', recParam.IndividuId)` → update `IndividuName`, `AddressCity`, `AddressKecamatan`, `AddressKelurahan`, `AddressStreet`, `PhoneNumber`.

── SCHEMA DB (Inspeksi Aktual `mziss_laz_dev`) ────────────────
ENTITIES (tabel aktif yang digunakan):
  - `RegionArea` → `personalia.regionarea` (4 baris; `seq_regionarea.last_value=4`):
    kolom: `regionareaid` (int4 PK, no default), `regionareacode` (varchar), `regionareaname` (varchar)
  - `RegionRepresentation` → `personalia.regionrepresentation` (2 baris; `seq_regionrepresentation.last_value=2`):
    kolom: `regionrepresentionid` (int4 PK, **typo legacy: `representionid`**, no default), `individuid` (int4), `regionareaid` (int4)
  - `ExternalOrganization` (`IslamOrganization`, `NewsAgency`) → `personalia.externalorganization` (6 baris: 3 `'I'`, 3 `'N'`; `seq_externalorganization.last_value=6`):
    kolom: `extorgid` (int4 PK, no default), `extorgcode`, `extorgname`, `extorgdescription`, `extorgaddress`, `extorgcity`, `extorgtype` (varchar(1))
  - `ExternalContact` (`ExternalOrganizationContact`, `IslamOrgContactPerson`, `Journalist`) → `personalia.externalcontact` (4 baris: `extcontacttype='O'`, `extorgcontacttype='J'`; `seq_externalcontact.last_value=4`):
    kolom: `extcontactid` (int4 PK, no default), `individuid` (int4), `extcontacttype` (varchar(1)), `extorgid` (int4), `extorgcontacttype` (varchar(1))
  - `Individu` → `personalia.individu` (55 baris total — dipakai bersama `personalia.employee`; 6 baris terkait Hubungan Eksternal memiliki `branchcode='001'`, `individutype=NULL`, `individustatus=NULL`; `seq_individu.last_value=55`):
    kolom terkait: `individuid` (int4 PK), `individuname`, `addressstreet`, `addresskecamatan`, `addresskelurahan`, `addresscity`, `phonenumber`, `branchcode`, dll. (32 kolom total termasuk PII sensitif: `identitynumber`, `birthdate`, `mobilenumberpersonal`, `emailpersonal`, `accountno`).

TABEL KOSONG (0 baris di `mziss_laz_dev`, JANGAN dipakai — sisa DDL yang digantikan STI di `personalia.mdt`):
  - `personalia.islamorganization` (1 kolom PK `extorgid`), `personalia.islamorgcontactperson` (1 kolom PK `extcontactid`), `personalia.newsagency` (1 kolom PK `extorgid`), `personalia.journalist` (1 kolom PK `extcontactid`).

ANOMALI `id_gen`:
  - `personalia.id_gen` hanya mencatat `INDIVIDU` dengan `last_id = 48` (< `MAX(individuid) = 55`) dan belum memiliki entry untuk 4 tabel Hubungan Eksternal lain. Sebaliknya, `personalia.seq_*` sudah sinkron dengan `MAX(pk)`.

RELASI (tidak ada FK constraint di PostgreSQL, hanya relasi logis di `personalia.mdt`):
  - `regionrepresentation.regionareaid` → `regionarea.regionareaid`
  - `regionrepresentation.individuid` → `individu.individuid`
  - `externalcontact.extorgid` → `externalorganization.extorgid`
  - `externalcontact.individuid` → `individu.individuid`

── DISCRIMINATORS ──────────────────────────────────────────────
Single Table Inheritance (`personalia.mdt` L3662-3926) — KRITIS, wajib dipertahankan di query & insert:
  - `personalia.externalorganization.extorgtype = 'I'` → `IslamOrganization` (BAZNAS, FOZ & FORSIMTA)
  - `personalia.externalorganization.extorgtype = 'N'` → `NewsAgency` (Kantor Berita)
  - `personalia.externalcontact.extcontacttype = 'O'` → `ExternalOrganizationContact` (semua kontak organisasi eksternal)
  - `personalia.externalcontact.extorgcontacttype = 'I'` → `IslamOrgContactPerson` (contact person Organisasi Islam)
  - `personalia.externalcontact.extorgcontacttype = 'J'` → `Journalist` (wartawan Kantor Berita)
  - Catatan: `fViewAnggotaIslam_data.py:17`, `fViewAnggotaWartawan_data.py:17`, `fIslamOrgContactPerson_data.py:25`, `fJournalist_data.py:16` hanya memfilter `WHERE ExtOrgId = ...` saat SELECT, namun di implementasi baru filter diskriminator wajib disertakan agar konsisten dan aman terhadap ID lintas tipe.

── TEMUAN KEAMANAN LEGACY ──────────────────────────────────────
1. **Otorisasi & RBAC (Checklist A1, A2)**: Menu membatasi `ADM;GA;SPVGA`, tetapi tidak ada pemisahan aksi (`view` vs `tambah`/`edit`/`hapus`) di level dialog/server method.
2. **Branch isolation (A3, A4, A11)**: `regionarea` dan `externalorganization` tidak memiliki kolom `branchcode`; `individu` memiliki `branchcode` namun tidak pernah diisi atau difilter oleh form legacy (`Simpan`).
3. **Maker-checker & audit trail (B5, B6, F4)**: Legacy tidak memakai `otorisasi` dan tabel target tidak memiliki kolom pelaku (`userinput`/`userpengubah`). Di implementasi baru, mutasi dicatat lewat `AuditWriter` BFF dengan payload metadata ID saja (tanpa PII).
4. **SQL Injection legacy (B1)**:
   - OQL interpolation di `QKanwil_intr.py:22`, `QIslamOrg_intr.py:22`, `QWartawan_intr.py:22` (`Like '%s'`).
   - Raw SQL `%d` di `fAddOrgExt_data.py:15,31`, `fAddWartawan_data.py:16,32`, `fRegionRepresentation_data.py:25`, `fIslamOrgContactPerson_data.py:25`, `fJournalist_data.py:16`, `fViewWilayah_data.py:27`, `fViewAnggotaIslam_data.py:17`, `fViewAnggotaWartawan_data.py:17`.
5. **PII kontak & risiko `SELECT *` (F3, F4, F6)**: Kontak menyimpan PII (`individuname`, `addressstreet`, `addresskecamatan`, `addresskelurahan`, `addresscity`, `phonenumber`) di `personalia.individu` yang juga menyimpan NIK/KTP, tanggal lahir, rekening bank karyawan. Wajib proyeksi kolom eksplisit (larang `SELECT *`) dan sanitasi PII dari log/audit_log.
6. **Hard delete tabel bersama `personalia.individu` (B14/integritas data)**: `fRegionRepresentation_data.py:135`, `fIslamOrgContactPerson_data.py:86`, `fJournalist_data.py:77` langsung menghapus baris `Individu` tanpa memeriksa apakah `individuid` dipakai di `personalia.employee` atau relasi lain. Implementasi baru wajib cek relasi sebelum hapus `individu` (atau hanya hapus link `regionrepresentation`/`externalcontact` jika `individu` dipakai entitas lain).
7. **Validasi input & bug legacy**: Tidak ada batas panjang/trim di server; `fAddOrgExt_data.py` & `fAddWartawan_data.py` salah memanggil `GetObject` kelas kontak untuk `ExtOrgId`; 4 dialog orphan mengandung typo SQL `"DELET"`.

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    SEDANG
ALASAN:   3 submodul master-detail (Wilayah + Perwakilan, Organisasi Islam + Contact Person, Kantor Berita + Wartawan), 5 tabel aktif dengan Single Table Inheritance (`extorgtype`, `extcontacttype`, `extorgcontacttype`), relasi ke tabel bersama `personalia.individu` (butuh delete guard & proteksi PII), dan tanpa jurnal akuntansi/approval bertingkat. Model `pro`/`opus` tidak diperlukan untuk implementasi; cukup `inherit`/`flash`.
WORKFLOW: Master / CRUD (3 halaman list + modal master + drawer/sub-halaman kelola kontak)

── HANDOFF ─────────────────────────────────────────────────────
→ nuwis-seed-gen:
  MENU_KEYS & LABEL & ROLES (3-way sync):
    - `generalaffair.external-relations.region`      | Perwakilan BPZIS & Kanwil | ADM, GA, SPVGA
    - `generalaffair.external-relations.islamic-org` | BAZNAS, FOZ & FORSIMTA    | ADM, GA, SPVGA
    - `generalaffair.external-relations.news-agency` | Kantor Berita             | ADM, GA, SPVGA
  Group: `Hubungan Eksternal` (di modul `generalaffair`, `sort_order` 1006–1008).

→ nuwis-db-migrator:
  MIGRATIONS: Tidak ada tabel/kolom baru (pakai 5 tabel `personalia.*` yang ada). Opsional/tergantung keputusan D1: sinkronisasi `personalia.id_gen` atau tetap gunakan `personalia.seq_*` + `advisory_lock`.
  DWH_VIEWS:  Tidak ada (bukan modul laporan).

→ nuwis-python-builder:
  PREFIX: `/generalaffair/external-relations` (didaftarkan di `main.py` dengan `prefix="/api"`)
  ENDPOINTS:
    - Regions + Representatives (`GET/POST/PUT/DELETE /regions`, `GET/POST/PUT/DELETE /regions/{region_id}/representatives`)
    - Islamic Orgs + Contacts (`GET/POST/PUT/DELETE /islamic-organizations`, `GET/POST/PUT/DELETE /islamic-organizations/{org_id}/contacts`)
    - News Agencies + Journalists (`GET/POST/PUT/DELETE /news-agencies`, `GET/POST/PUT/DELETE /news-agencies/{agency_id}/journalists`)
  DISCRIMINATORS:
    - `externalorganization.extorgtype = 'I'` (Islamic Organization) / `'N'` (News Agency)
    - `externalcontact.extcontacttype = 'O'` + `extorgcontacttype = 'I'` (Islamic Org Contact) / `'J'` (Journalist)
  GUARDS:
    - Proyeksi kolom eksplisit pada `personalia.individu` (jangan `SELECT *`).
    - Delete guard pada `regionarea` & `externalorganization` (tolak 409 jika masih punya kontak, atau dokumentasikan opsi cascade).
    - Delete guard pada `personalia.individu` (jangan hapus jika dipakai `personalia.employee` / relasi lain).

→ nuwis-bff-builder:
  FILE: `apps_zakat/bff-api/app/modules/generalaffair/external_relations.py`
  GUARDS: `require_menu(menu_key)` per aksi (`view`/`tambah`/`edit`/`hapus`), `current_user_id_or_401`, audit log mutasi **tanpa PII**.

→ nuwis-ui-builder:
  PAGE_TYPE: list + modal form + drawer/panel kelola kontak per record (atau tab detail)
  VIEWS: `apps_zakat/web-vue/src/modules/generalaffair/views/external-relations/{RegionAreaListView,IslamicOrgListView,NewsAgencyListView}.vue`
  FIELDS & FILTERS: `search` keyword; paginator di atas (default 25); tombol `v-if` via `auth.hasMenu(...)`.

==== END MIGRATION_ANALYSIS ====
