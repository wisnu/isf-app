==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/
PORTAL:  zakat (tabel `fund.*` hanya ada di mziss_laz; wakaf tidak punya modul fund)
SCOPE:   Parameter Penghimpunan — master "Kantor Wilayah Bank Mandiri" (WorkArea) & "Bidang Pekerjaan Donatur" (FieldOfWork)
TANGGAL: 2026-12-04

> Analisis read-only. Sumber: `menus/Penghimpunan.mnu`, `menus/popupmenus/parameter/{pWorkArea,fMnuFWork}.{mnu,py}`,
> `dialogs/Parameter/*`, `script_modules/{Parameter,DonaturModule}.py`, `app.mdt`, `DDL.sql`, + SELECT read-only ke `mziss_laz_dev`.

── FITUR LIST ──────────────────────────────────────────────────
  1. Kantor Wilayah Bank Mandiri
     ROLES (lihat menu):  ADM, PHP, SPVPHP, SPVADM  (menu Penghimpunan.mnu → item & parent "Parameter")
     ROLES (tulis/CRUD):  ADM saja (popup `pWorkArea.mnu`, AllowedGroups='ADM' untuk Tambah/Ubah/Hapus)
     DIALOG:          dialogs/Parameter/qWorkArea.* (daftar), dialogs/Parameter/fWorkArea.* (tambah+ubah, satu form, mode New/Edit)
     MENU_KEY_KANDIDAT: fundraising.parameter.work-area
  2. Bidang Pekerjaan Donatur
     ROLES (lihat menu):  ADM, PHP, SPVPHP, SPVADM
     ROLES (tulis/CRUD):  ADM saja (popup `fMnuFWork.mnu`, AllowedGroups='ADM')
     DIALOG:          dialogs/Parameter/qFieldOfWork.* (daftar), fFieldOfWorkAdd.* (tambah), fFieldOfWorkUppdate.* (ubah)
     MENU_KEY_KANDIDAT: fundraising.parameter.field-of-work

  Sumber menu: `menus/Penghimpunan.mnu` baris 11–23 (OnClick='ShowQueryClick', StringTag='Parameter/qWorkArea' / 'Parameter/qFieldOfWork').
  Role code ADM/PHP/SPVPHP/SPVADM semuanya ADA di `isf_auth.role_menu_permission` (zakat) → tidak ada AMBIGU.
  Catatan: PHP/SPVPHP BUKAN di tabel mapping role standar prompt, tapi sudah dipakai fitur fundraising lain (donor.individual dst) → pakai apa adanya.

── POPUP MENU (aksi CRUD) ──────────────────────────────────────
  pWorkArea.mnu    : Tambah Kantor Wilayah… (TambahClick) / Ubah Data Kantor Wilayah… (EditClick) / Hapus Data Kantor Wilayah… (DeleteClick) — semua AllowedGroups='ADM'
  fMnuFWork.mnu    : Tambah Bidang Pekerjaan… / Ubah Data Bidang Pekerjaan… / Hapus Data Bidang Pekerjaan… — semua AllowedGroups='ADM'
  Handler: `menus/popupmenus/parameter/pWorkArea.py`, `fMnuFWork.py` (TambahClick/EditClick → `app.CreateForm(...)`; DeleteClick → `pyFormObject.HapusData()`).
  Akibat: PHP/SPVPHP/SPVADM hanya BISA MELIHAT daftar (menu terlihat, popup CRUD disembunyikan) — hanya ADM yang bisa tambah/ubah/hapus.

── FORM FIELDS (per dialog) ────────────────────────────────────
DIALOG: Parameter/qWorkArea (LIST)  — OQL `select from WorkArea (WorkAreaCode, WorkAreaName, self) then order by WorkAreaName`
FIELDS (kolom grid):
  - WorkArea.WorkAreaCode : String(10) [-] — Kode Kantor Wilayah  (Hidden=true di grid)
  - WorkArea.WorkAreaName : String(100) [-] — Nama Kantor Wilayah (tampil, urut ASC)
SECTIONS: dualsplit: header "Daftar Kantor Wilayah" + query1 (WindowSize=20) + tombol Tutup. Context menu = pWorkArea.
READ_ONLY: -
HIDDEN: WorkAreaCode

DIALOG: Parameter/fWorkArea (TAMBAH/UBAH, satu form; qWorkArea_intr `Show(mode)` set header 'Tambah Data Kantor Wilayah' / 'Ubah Data Kantor Wilayah')
FIELDS:
  - WorkAreaName : String(100) [Required] — Nama Kantor Wilayah   (validasi client `fWorkArea_intr.py:bSimpanClick`: strip() kosong → 'PERINGATAN. Nama Kantor Wilayah Harus Diisi !!')
  - WorkAreaId   : Integer [hidden/auto] — PK (di-load saat Edit via `formSetDataEx` → `uideflist.SetData('uipart', key)`)
  - mode         : varchar(20) [hidden, custom field] — 'New' | 'Edit'
  (WorkAreaCode TIDAK ada di form → tidak pernah diisi dari UI; lihat "Temuan")
SECTIONS: panel1 tunggal (DBEdit WorkAreaName + tombol Simpan/Batal)
READ_ONLY: -
HIDDEN: WorkAreaId, mode

DIALOG: Parameter/qFieldOfWork (LIST) — OQL `select from FieldOfWork (FWorkName, FNPWZCode, self)` (TANPA order by)
FIELDS (kolom grid):
  - FieldOfWork.FWorkName : String(60) [-] — Nama Bidang Pekerjaan (tampil)
  - FieldOfWork.FNPWZCode : String(3)  [-] — Kode NPWZ (Hidden=true)
SECTIONS: dualsplit header "Daftar Bidang Pekerjaan Donatur" + query1 + tombol Tutup. Context menu = fMnuFWork.

DIALOG: Parameter/fFieldOfWorkAdd (TAMBAH) & fFieldOfWorkUppdate (UBAH — nama file memang typo "Uppdate")
FIELDS:
  - FWorkName : String(60) [Required] — Bidang Pekerjaan (validasi client: strip() kosong → 'PERINGATAN. Nama Bidang Pekerjaan Harus Diisi !!')
  - FNPWZCode : String(3)  [Optional, HIDDEN] — Kode NPWZ (Hidden=true di .dfr; kode yang meng-set DIKOMENTARI di _data.py)
  - FWorkId   : Integer [hidden] — PK (hanya di Update; di-load `formSetDataEx` → `SetData('uipart', Parameter.FirstRecord.key)`)
READ_ONLY: -
HIDDEN: FNPWZCode, FWorkId

DIALOG: Parameter/fFieldOfWork (fFieldOfWork_intr/_data: Hapus/Proses) — HANYA dipanggil dari `menus/BCK/Transaksi.py:545` (menu backup, lihat bagian Propinsi). TIDAK dipakai di menu aktif → diabaikan.

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN (list):
  - Query langsung jalan (DirectDisplay=true), tanpa filter/pencarian; WindowSize=20.
  - WorkArea diurut WorkAreaName; FieldOfWork tanpa order by (urutan fisik/PK).
ON OPEN (form Edit):
  - formSetDataEx memuat record by key. Tidak ada dropdown, tidak ada pre-fill dari session.
ON SAVE:
  - Validasi client: nama tidak boleh kosong (trim). Tidak ada validasi panjang, duplikat, atau karakter.
  - ExecuteScript: TIDAK ADA. Hanya `CallServerMethod("Simpan", packet)` ke `_data.py` dialog sendiri.
  - Error server → `ShowMessage('PROSES SIMPAN GAGAL. <msg>')`.
ON DELETE:
  - `ConfirmDialog('Yakin akan menghapus data\nKantor Wilayah : <nama> \n?')` / `'...Bidang Pekerjaan : <nama> \n?'`
  - `CallServerMethod('ProsesHapus', key)` → sukses → `qData.DeleteRow()`.

── SAVE LOGIC ──────────────────────────────────────────────────
ENTRY (WorkArea, simpan):  dialogs/Parameter/fWorkArea_data.py → Simpan(config, parameter, returnpacket)
ALUR:
  1. `config.BeginTransaction()`
  2. mode=='New' → `helper.CreatePObject('WorkArea')`; mode=='Edit' → `helper.GetObject('WorkArea', recParam.WorkAreaId)`
  3. HANYA set `oWorkArea.WorkAreaName = recParam.WorkAreaName` (WorkAreaCode tidak disentuh → NULL pada baris baru, tidak berubah pada edit)
  4. PK `WorkAreaId` = AutoPrimaryKey (id generator DAF; lihat Temuan #1 soal id ke Postgres)
  5. `config.Commit()`; `except` → `config.Rollback()` + `IsErr=1, ErrMessage=str(exc)`
  Tidak ada CreateJournal, tidak ada otorisasi, tidak ada audit/inputer.
ENTRY (WorkArea, hapus):   dialogs/Parameter/qWorkArea_data.py → ProsesHapus(config, params, returns)
  - `config.AccessPObject(key)` → `GetObjectByInstance('WorkArea')` → `.Delete()` → Commit / Rollback
  - Hook `WorkArea.OnDelete` (script_modules/DonaturModule.py:195-205): `select count(*) from IndividualDonor where WorkAreaId = %d`;
    >0 → raise 'Data bidang kantor wilayah \'%s\'tidak dapat dihapus,\nkarena telah digunakan oleh data donatur individu'
    (HANYA kolom WorkAreaId; `WorkAreaIdInitial` TIDAK dicek — lihat Temuan #3)

ENTRY (FieldOfWork tambah): dialogs/Parameter/fFieldOfWorkAdd_data.py → Simpan
  1. BeginTransaction  2. `CreatePObject('FieldOfWork')`  3. `FWorkName = recParam.FWorkName` (FNPWZCode & FWorkCode TIDAK di-set — baris di-komentari)  4. Commit/Rollback
ENTRY (FieldOfWork ubah):   dialogs/Parameter/fFieldOfWorkUppdate_data.py → Simpan
  1. BeginTransaction  2. `GetObject('FieldOfWork', recParam.FWorkId)`  3. `FWorkName = ...` (FNPWZCode tidak diubah — dikomentari)  4. Commit/Rollback
ENTRY (FieldOfWork hapus):  dialogs/Parameter/qFieldOfWork_data.py → ProsesHapus
  - Hook `FieldOfWork.OnDelete` (script_modules/Parameter.py, class FieldOfWork): `select count(*) from IndividualDonor where FWorkId = %d`;
    >0 → raise "Data bidang pekerjaan '%s'tidak dapat dihapus,\nkarena telah digunakan oleh data donatur individu"

── SCHEMA DB ───────────────────────────────────────────────────
ENTITIES (app.mdt `ClassTypeDecl`, DDL.sql, diverifikasi di mziss_laz_dev):
  - WorkArea   → tabel: fund.workarea (app.mdt:1960; ClassID {3A2255A4-…})
      kolom: workareaid INTEGER PK NOT NULL (tanpa default), workareacode VARCHAR(10) NULL, workareaname VARCHAR(100) NULL
      data dev: 13 baris, max id 13 (kode '0001' Kantor Pusat, '1001'…'1012' Wilayah I–XII)
  - FieldOfWork → tabel: fund.fieldofwork (app.mdt:1502; ClassID {F3C5DA98-…})
      kolom: fworkid INTEGER PK NOT NULL (tanpa default), fworkcode VARCHAR(10) NULL, fworkname VARCHAR(60) NULL, fnpwzcode VARCHAR(3) NULL
      data dev: 11 baris, max id 15; fnpwzcode terisi '04' (PNS) / '03' (Dokter, Guru, Polisi, Nelayan, Supir, Pengacara) / kosong (Bankir, Karyawan Swasta, Wiraswasta, TNI-AD)
  - Tabel kembar di schema `transaction` (transaction.workarea 4 baris, transaction.fieldofwork 7 baris) = sisa/legacy schema lain; TIDAK dipakai kode fundraising isf-app (service pakai `fund.*`) → abaikan.
  - Sequence tersedia: fund.seq_workarea (last_value 12 ≠ max id 13 ⚠), fund.seq_fieldofwork (15 = max id) ; `fund.id_gen` row 'FIELDOFWORK' last_id=12 (≠ max 15, stale), tidak ada row 'WORKAREA'.
RELASI (logis; TIDAK ada FK constraint di DB — `pg_constraint` kosong untuk kedua tabel):
  - IndividualDonor.WorkAreaId        → WorkArea.WorkAreaId   (fund.individualdonor.workareaid;        app.mdt:531-554; dev: 6310 baris terisi ≠0, 764 baris = 0)
  - IndividualDonor.WorkAreaIdInitial → WorkArea.WorkAreaId   (fund.individualdonor.workareaidinitial; app.mdt:571-583; dev: 5701 baris terisi ≠0)
  - IndividualDonor.FWorkId           → FieldOfWork.FWorkId   (fund.individualdonor.fworkid;        app.mdt:510-519; dev: 39 baris terisi ≠0, 3314 baris = 0)
  - Catatan: nilai 0 dipakai sebagai "kosong" (bukan NULL) di data donor → data orphan (workareaid=0, tidak ada di fund.workarea) NORMAL.
  - program.individualdonor.fworkid ada tapi 0 baris terpakai di dev & itu entitas Penyaluran (program) → TIDAK dicek legacy; opsional.
  - fund.tmp_area.workareaid = tabel temp, abaikan.

── DISCRIMINATORS ──────────────────────────────────────────────
  - Tidak ada kolom discriminator (tipe/status) pada kedua tabel.
  - IndividualDonor.workareaid/fworkid = 0 → "tidak dipilih" (bukan referensi valid; jangan dihitung sbg 'dipakai' & jangan di-FK-kan).
  - fnpwzcode '03'/'04' → kode NPWZ (BAZNAS) per bidang pekerjaan; dipakai lookup `/lookup/field-of-work`. Form legacy TIDAK mengeditnya → pertahankan nilainya saat UPDATE (jangan di-NULL-kan).
  - Skema `fund.*` bukan `transaction.*` / `program.worksector` (lihat pembeda di bawah).

── PEMBEDA DENGAN distribution WorkSectorView ─────────────────
  - distribution "Bidang Pekerjaan" = `program.worksector` (workid, workcode, workname, statusaktif) — master PENYALURAN, route `/distribution/parameter/work-sector`, key `distribution.parameter.work-sector`, roles DIST/SPVDIST/ADM/SPVADM.
  - Master ini = `fund.fieldofwork` (fworkid/fworkcode/fworkname/fnpwzcode) — master DONATUR. TABEL BERBEDA, kolom berbeda (tidak ada statusaktif). JANGAN digabung / di-reuse endpoint-nya.
  - Yang bisa dicontek hanya POLA (router/service/BFF/view) — lihat specs.md.

── OTORISASI (maker-checker) ──────────────────────────────────
  - Legacy: TIDAK ADA. Kedua master ditulis langsung (BeginTransaction → Commit), tanpa `storeDataPacket`/kode_entri. Berbeda dgn donor (FUND005–FUND008).
  - `otorisasi.entity_config` zakat (18 entity) tidak memuat work_area/field_of_work. → Implementasi baru: JANGAN pakai maker-checker (parity). Tulis langsung + audit_log.

── PROPINSI (fPropinsi / fTbhPropinsi / fEditPropinsi) ────────
  - TIDAK terpanggil dari menu non-hidden. `menus/Penghimpunan.mnu` (aktif) tidak memuat 'Propinsi'.
  - Satu-satunya pemanggil: `menus/BCK/Transaksi.mnu:149` (Caption='Propinsi', OnClick='ProvinsiClick', AllowedGroups 'SPVMKT;ADM') → `menus/BCK/Transaksi.py:536` — folder BCK = backup/arsip menu lama (Transaksi.mnu bukan menu Penghimpunan aktif).
  - Popup `pMnuProvinsi.mnu/.py` (membuka fTbhPropinsi/fEditPropinsi) hanya terhubung dari fPropinsi.
  - Begitu juga `fFieldOfWork` (Transaksi.py:545) milik menu BCK, bukan Parameter aktif.
  - KESIMPULAN: cukup dicatat, TIDAK dimigrasi. Lookup provinsi read-only sudah ada (`/lookup/provinces`, donors/router.py:41).

── TEMUAN & KONTROL KEAMANAN LEGACY ───────────────────────────
  1. ID generator: `workareaid`/`fworkid` tidak punya DEFAULT/serial di Postgres. Legacy memakai AutoPrimaryKey DAF (id_gen). State dev TIDAK sinkron:
     seq_workarea last_value=12 vs MAX(id)=13 → `nextval` berikutnya = 13 = TABRAKAN PK; id_gen FIELDOFWORK=12 vs MAX=15 (nextval fieldofwork 16 aman, tapi id_gen basi).
     Pola donor (`_next_id_gen`, donors/service.py:41) juga kadang pakai id_gen. → Implementasi harus aman-tabrakan (lihat specs.md §ID).
  2. Tidak ada validasi panjang (DB: name 100/60) maupun duplikat nama → legacy bisa membuat nama ganda; error panjang muncul sbg pesan DB mentah.
  3. Cek hapus hanya `workareaid` (bukan `workareaidinitial`) dan hanya fund.individualdonor. Karena tidak ada FK DB, hapus Kantor Wilayah yang masih dirujuk `workareaidinitial` lolos di legacy → orphan. Rekomendasi: cek KEDUANYA (lebih ketat dari legacy; lihat keputusan).
  4. Tidak ada filter cabang (tabel global tanpa branch_id) → tidak relevan; master global. BFF tetap wajib `require_menu` + aksi.
  5. Tidak ada kolom pelaku (userinput/userpengubah) & tidak ada audit → implementasi baru WAJIB audit_log (tandai: legacy TIDAK punya kontrol ini).
  6. Otorisasi aksi: hanya level menu/popup (ADM) — tidak ada supervisor/limit. Baru: pakai role_menu_permission per aksi (view/tambah/edit/hapus) dgn PHP/SPVPHP/SPVADM hanya `view` (parity popup ADM-only). Tiap endpoint tulis di BFF `require_menu(key)` (aksi otomatis dari HTTP method).
  7. Pesan error hapus legacy typo "kantor wilayah" disebut "bidang kantor wilayah"; spasi kurang sebelum "tidak". Perbaiki redaksi, makna tetap.
  8. Pesan kegagalan hapus legacy berbunyi 'PROSES SIMPAN GAGAL' — perbaiki jadi 'hapus'.

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    RENDAH
ALASAN:   2 entity sederhana (2-3 kolom), tanpa JOIN, tanpa jurnal, tanpa otorisasi, tanpa ExecuteScript. Satu-satunya kerumitan: ID generation (tanpa serial) & cek "in-use" saat hapus.
WORKFLOW: CRUD (2 halaman list + modal tambah/ubah; tanpa approval)

── HANDOFF ─────────────────────────────────────────────────────
→ nuwis-seed-gen:
  MENU_KEY: fundraising.parameter.work-area      / LABEL: Kantor Wilayah Bank Mandiri / ROLES: view: ADM, PHP, SPVPHP, SPVADM; tambah/edit/hapus: ADM
  MENU_KEY: fundraising.parameter.field-of-work  / LABEL: Bidang Pekerjaan Donatur    / ROLES: view: ADM, PHP, SPVPHP, SPVADM; tambah/edit/hapus: ADM
  (group_label 'Penghimpunan'; sort_order setelah donor/bsz; `detail` action tidak dipakai)

→ nuwis-db-migrator:
  DWH_VIEWS: tidak ada
  MIGRATIONS: tidak wajib. Opsional (jika user memilih jalur sequence): `setval` fund.seq_workarea/seq_fieldofwork ke GREATEST(MAX(id),last_value). Tidak ada tabel/kolom baru; tidak ada ALTER.

→ nuwis-python-builder:
  ENDPOINTS (api-python, prefix /api/fundraising/parameter):
    GET    /work-areas            list + search + paging (urut workareaname)
    GET    /work-areas/{id}       detail
    POST   /work-areas            create {name} → INSERT fund.workarea
    PUT    /work-areas/{id}       update {name} → UPDATE workareaname (code tdk diubah)
    DELETE /work-areas/{id}       hapus; tolak 409/400 bila dipakai fund.individualdonor (workareaid ATAU workareaidinitial)
    GET/POST/PUT/DELETE /field-of-work[...] sama; kolom fworkname (max 60); update TIDAK menyentuh fnpwzcode/fworkcode; hapus cek fund.individualdonor.fworkid
  DISCRIMINATORS: tidak ada kolom discriminator; nilai 0 pada individualdonor.{workareaid,workareaidinitial,fworkid} = "kosong" (abaikan di cek in-use); pertahankan fnpwzcode saat update; tabel `fund.*` (bukan transaction.* / program.worksector)

→ nuwis-ui-builder:
  PAGE_TYPE: list + modal form (2 halaman)
  FIELDS: WorkArea{name:str(100) required, code:str read-only tampil}; FieldOfWork{name:str(60) required, npwz_code:str read-only tampil}
  FILTERS: search teks nama (baru; legacy tak punya filter); pagination 25 di atas tabel

==== END MIGRATION_ANALYSIS ====
