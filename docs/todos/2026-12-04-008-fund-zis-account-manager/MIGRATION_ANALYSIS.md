==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/
PORTAL:  zakat (menu legacy `Penghimpunan.mnu`; tabel `fund.*` hanya ada di mziss_laz)
SCOPE:   Penghimpunan › Kegiatan › Data ZIS Account Manager (Internal & Independen) — tambah, lihat, ubah, aktif/nonaktif
TANGGAL: 2026-12-04

> Fase analisis saja (read-only). Tidak ada file legacy / kode aplikasi / DB yang diubah.
> Model rekomendasi: `sonnet` cukup (2 entity, ≤ 2 tabel, tanpa jurnal, tanpa JOIN ≥ 5). Satu-satunya bagian
> "berat" adalah alur otorisasi legacy (OtorEntri) — sudah ditelusuri di bawah.

---------------------------------------------------------------------------------------------------

── FITUR LIST ──────────────────────────────────────────────────

Sumber: `menus/Penghimpunan.mnu` › Kegiatan › "ZIS Account Manager" (item parent AllowedGroups='ADM;PHP;SPVPHP').
Handler: `menus/Penghimpunan.py` → `MarketerClick`, `ZISAMIndependen`.

  1. Data ZIS Account Manager Internal       (OnClick='MarketerClick')
     ROLES (menu):    ADM, PHP, SPVPHP   (AllowedGroups item = 'ADM;PHP;SPVPHP')
     ROLES (popup aksi): ADM, PHP        (MnuMarketerInternal.mnu — SPVPHP TIDAK ada di popup; lihat catatan R1)
     DIALOG:          dialogs/Marketer/fMarketer.*  (list)  → CreateForm('Marketer/fMarketer')
                      dialogs/Marketer/fTInMarketer.* (tambah), fEInMarketer.* (ubah), fVInMarketer.* (lihat)
     POPUP:           menus/popupmenus/marketer/MnuMarketerInternal.mnu (+ .py)
     MENU_KEY_KANDIDAT: fundraising.account-manager.internal

  2. Data ZIS Account Manager Independen     (OnClick='ZISAMIndependen')
     ROLES (menu):    ADM, PHP, SPVPHP
     ROLES (popup aksi): ADM, PHP
     DIALOG:          dialogs/Marketer/fZISAMIndependen.* (list) → CreateForm('Marketer/fZISAMIndependen')
                      dialogs/Marketer/fTExtMarketer.* (tambah), fEExtMarketer.* (ubah), fVExtMarketer.* (lihat)
     POPUP:           menus/popupmenus/marketer/MnuMarketerIndependen.mnu (+ .py)
     MENU_KEY_KANDIDAT: fundraising.account-manager.external

Aksi popup (per baris list) — sumber `MnuMarketerInternal.mnu` / `MnuMarketerIndependen.mnu`:

  | Caption popup                            | OnClick                                  | AllowedGroups item | Mekanisme |
  |------------------------------------------|------------------------------------------|--------------------|-----------|
  | Tambah ZIS Account Manager (Baru)...     | TambahInMarketerClick / TambahExtMarketerClick | ADM;PHP       | OTORISASI (FUND001 / FUND003) |
  | Tampilkan Data ZIS Account Manager...    | viewClick → fVIn/fVExtMarketer           | ADM;PHP            | read-only |
  | Ubah Data ZIS Account Manager...         | EditClick → fEIn/fEExtMarketer           | ADM;PHP            | OTORISASI (FUND002 / FUND004) |
  | Aktifkan Data ZIS Account Manager...     | AktifkanClick → pyFormObject.Aktif       | (kosong → ikut menu) | LANGSUNG, tanpa otorisasi |
  | Non Aktifkan Data ZIS Account Manager... | NonAktifkanClick → pyFormObject.NonAktif | ADM;PHP            | LANGSUNG, tanpa otorisasi |

  Menu terkait di folder yang sama (BUKAN lingkup, tapi bergantung pada data ini):
  - `Laporan/fLapTargetMarketer` "Laporan Target ZIS Account Manager" (Laporan group, `ADM;PHP;SPVPHP`) → grup report.
  - `Donatur/fHistDonasiPerMarketer`, `scripts/Donor/S_DonorPerMarketer.py` → histori donasi per marketer.
  - `MenuAlamat.mnu` (di folder marketer/) = SALINAN popup Alamat Donor (fTAlamatP/C, fEAlamatP/C) — **bukan** bagian marketer, tidak dipakai
    oleh fMarketer/fZISAMIndependen (ContextMenuName mereka menunjuk `MnuMarketer*`). Tidak perlu dimigrasi dalam fitur ini.

Catatan R1 (ROLES / AMBIGU):
  - Kode `PHP` dan `SPVPHP` TIDAK ada di tabel mapping role nuwis. → **AMBIGU, laporkan ke nuwis-architect.**
    Fakta pendukung (bukan tebakan): `isf_auth.role_menu_permission` dev sudah memuat role_id `PHP`, `SPVPHP`, `ADM` dan
    `seed-menu-data-donatur.sql` (menu donor, folder & AllowedGroups sama) memakai `ADM/PHP/SPVPHP` apa adanya.
    Dev DB juga punya `ADMIN` terpisah dari `ADM`. Usulan: ikuti preseden seed donatur (ADM, PHP, SPVPHP) — butuh konfirmasi.
  - Legacy: SPVPHP bisa MELIHAT menu list tetapi TIDAK ada di popup aksi; SPVPHP justru adalah `id_peran` pengotorisasi (FUND001–004).
    Jadi di legacy SPVPHP hanya mengotorisasi (via modul Otorisasi), tidak menginput. Di seed baru: SPVPHP = `view` (+ hak approve via menu otorisasi).
  - Parent menu AllowedGroups 'ADM;PHP;SPVPHP'; item "Aktifkan" tanpa AllowedGroups sendiri (mewarisi grup popup 'ADM;PHP').

---------------------------------------------------------------------------------------------------

── FORM FIELDS (per dialog) ────────────────────────────────────

Tabel dasar: `fund.marketer` (kelas induk `Marketer`; subkelas `MarketerInternal` classifier `marketertype='I'`,
`MarketerIndependen` classifier `marketertype='E'`) + anak `fund.marketertarget` (`MarketerTarget`). Sumber: `app.mdt` ClassTypeDecl.

■ DIALOG: dialogs/Marketer/fMarketer  (LIST Internal) — svr/dfr/intr/data
FIELDS (kolom grid, OQL `select from Marketer [MarketerType='I'] ... then order by MarketerName`):
  - MarketerCode        : String   — Kode Marketer
  - MarketerName        : String   — Nama
  - MarketerMobilePhone : String   — Nomor HP
  - MarketerAddress     : String   — Alamat
  - LSupervisior.MarketerName AS NamaSupervisor : String — Supervisor
  - Status              : String(enum eStatus A/N) — Status
  - MarketerType        : (Hidden=true) — Tipe Marketer
  - MarketerId, self    : key (tak ditampilkan)
FILTER:   `keyword` (varchar 30, uppercase) → `MarketerName LIKE '%kw%'` (bCariClick); tidak ada filter status/cabang.
SECTIONS: dualsplit: pFilter (header "Data ZIS Account Manager Internal" + Keyword + tombol Cari) + qMarketer (WindowSize=20).
Catatan: query TIDAK memfilter `Status` → baris nonaktif tetap tampil; TIDAK memfilter cabang (semua cabang terlihat).

■ DIALOG: dialogs/Marketer/fZISAMIndependen  (LIST Independen)
Sama dengan fMarketer, beda: `MarketerType='E'`, ada kolom `JenisMarketer` (Hidden=true; caption "Jenis Marketer Eksternal"),
pFilter lebih pendek. Caption form "Data ZIS Account Manager Independen". FormClassName='fMarketer' (kelas _intr dipakai bersama).
Bug minor legacy: `fZISAMIndependen.dfr` UIParts memakai `ClassTypeName='MarketerInternal'` (copy-paste) — tidak berdampak (uipart tidak dipakai untuk simpan).

■ DIALOG: dialogs/Marketer/fTInMarketer  (TAMBAH Internal) — "Tambah ZIS Account Manager Internal Baru"
FIELDS (uipart = MarketerInternal; StoredFieldList='LEmployee;MarketerName;MarketerAddress;MarketerMobilePhone;CPName;LSupervisior;JoinDate'):
  - LEmployee (→ personalia.Employee)  : Link/lookup [Required (client: 'Silahkan Pilih Karyawan Terlebih Dahulu')] — Pilih Karyawan
        lookup menampilkan `LEmployee.LIndividu.IndividuName`; setelah pilih → AfterLookup (lihat UI FLOW)
  - MarketerName         : String(40 di app.mdt; kolom DB varchar(50)) [ReadOnly, auto-isi dari Employee→Individu.IndividuName] — Nama Marketer
  - MarketerAddress      : String(200) [ReadOnly, auto-isi dari Individu.AddressStreet] — Alamat
  - MarketerMobilePhone  : String(14) [Required (client: 'No HP/Telpn Tidak Boleh Kosong'); ReadOnly, auto dari Individu.MobileNumberPersonal] — No Telpn / HP
  - CPName               : String(200) [Optional, **Hidden=true** tetapi ikut StoredFieldList] — Nama CP
  - LSupervisior (→ Marketer)  : Link/lookup [Optional] — Nama SPV   (lookup `LSupervisior.MarketerName`; semua tipe marketer)
  - JoinDate             : Date(timestamp) [Optional] — Tanggal Gabung
  uipGrid (MarketerTarget; grid `gridMT` caption "List Target Penghimpunan"):
  - Year                 : Integer [Required (client: 'Tahun Tidak Boleh Kosong')] — Tahun
  - TargetAmount         : Currency(double; DB numeric(30,2)) [Required (client: 'Target Tidak Boleh Kosong')] — Target
  - RealizationAmount    : Currency [kolom grid Hidden=true; tidak diinput di form ini] — (Realisasi)
SECTIONS:     pData (data marketer, header lblHeader "Tambah Data Marketer Internal"), gridMT (target), pAction (Simpan / Batal)
READ_ONLY:    MarketerName, MarketerAddress, MarketerMobilePhone (auto-fill dari Employee/Individu — bukan dari session)
HIDDEN:       CPName (Hidden=true, tersimpan); RealizationAmount (kolom grid Hidden)
SERVER-SET (tidak ada di form): MarketerCode, MarketerType='I', Status='A', BranchCode, MarketerId (lihat SAVE LOGIC).

■ DIALOG: dialogs/Marketer/fEInMarketer  (UBAH Internal) — LoadedFieldList + `StatusEdit`
FIELDS: sama dengan fTInMarketer + `MarketerId` (key), `StatusEdit` (enum FTBoolean T/F, tidak tampil, penanda "sedang diotorisasi").
  Grid target ditambah `TargetId` (key baris). Client TIDAK punya validasi wajib (bSimpanClick langsung save).
  Nama/Alamat/HP di E-form: ReadOnlyControl=false di dfr (bisa diubah manual) — **AMBIGU** apakah dfr menyetel DBEdit.Enabled=false seperti T-form; dianggap bisa diedit (lihat Q-lain).
  `Show()` memblok jika `StatusEdit=='T'`: 'Data pernah diubah dan belum diotorisasi oleh pihak yang berwenang'.

■ DIALOG: dialogs/Marketer/fVInMarketer  (LIHAT Internal): read-only, LoadedFieldList = LEmployee.*, MarketerName, MarketerAddress,
  MarketerMobilePhone, CPName, LSupervisior.MarketerName, JoinDate + grid target (Year, TargetAmount, RealizationAmount, TargetId).
  `fVInMarketer_data.formSetDataEx` memuat `SELECT * FROM fund.MarketerTarget WHERE MarketerId=%s` (string-format, key dari klien).

■ DIALOG: dialogs/Marketer/fTExtMarketer  (TAMBAH Independen) — "Tambah Data ZIS Account Manager Eksternal"
FIELDS (uipart = MarketerIndependen; StoredFieldList='JenisMarketer;MarketerName;MarketerAddress;MarketerMobilePhone;LSupervisior;CPName;CPPhoneNumber;JoinDate'):
  - JenisMarketer        : String(1) enum {C=Korporat, P=Personal} [default 'P' di Show(); Required implisit] — Jenis Marketer
  - MarketerName         : String [Required ('Nama Tidak Boleh Kosong')] — Nama
  - MarketerAddress      : String(200) [Required ('Alamat Tidak Boleh Kosong')] — Alamat
  - MarketerMobilePhone  : String(14) [Required ('No HP/Telpn Tidak Boleh Kosong')] — Nomor Telp / HP
  - LSupervisior         : Link→Marketer [Optional] — Supervisor
  - CPName               : String(200) [tampil hanya bila JenisMarketer='C'] — Nama CP
  - CPPhoneNumber        : String(20)  [tampil hanya bila JenisMarketer='C'] — No Telepon CP
  - JoinDate             : Date [Optional] — Tanggal Bergabung
  uipGrid: Year [Required], TargetAmount [Required], RealizationAmount [hidden] — sama seperti Internal.
UI RULE: `ChangeJenis`: ItemIndex 1 (=P) → sembunyikan CPName & CPPhoneNumber; ItemIndex 0 (=C) → tampilkan.
SECTIONS: panel1 (data), gridMT (target), pAction.
READ_ONLY: tidak ada.  HIDDEN: RealizationAmount (kolom grid). 

■ DIALOG: dialogs/Marketer/fEExtMarketer  (UBAH Independen)
FIELDS: sama dgn fTExtMarketer + MarketerId, MarketerCode (read), TargetId per baris. Client hanya cek `MarketerName` wajib
  ('Nama Harus Diisi!!'). `Show()` memanggil `ChangeJenis` (tidak ada blok StatusEdit — Independen TIDAK punya penanda StatusEdit/hold).
■ DIALOG: dialogs/Marketer/fVExtMarketer (LIHAT Independen): read-only; LoadedFieldList=MarketerCode;JenisMarketer;MarketerName;MarketerAddress;
  MarketerMobilePhone;LSupervisior.*;CPName;CPPhoneNumber;JoinDate + grid target.

---------------------------------------------------------------------------------------------------

── UI FLOW ─────────────────────────────────────────────────────

ON OPEN (list fMarketer / fZISAMIndependen):
  - Query DirectDisplay=true: langsung memuat semua marketer tipe I / E, urut `MarketerName`, WindowSize 20, tanpa filter apa pun.
  - Tidak ada dropdown yang di-load; filter hanya `keyword` (uppercase) → LIKE pada MarketerName saja (bukan kode/HP).
ON OPEN (fTInMarketer / fTExtMarketer):
  - `FormSetDataEx` hanya memanggil `otorisasi.loadDataOtorisasi(...)` (mode otorisasi: muat paket yang tersimpan). Mode normal: form kosong.
  - fTExtMarketer.Show(): `JenisMarketer='P'` default, lalu ChangeJenis.
ON OPEN (fEIn/fEExt/fVIn/fVExt):
  - `UIDefList.SetData('uipart', key)` (key = 'Marketer...=<MarketerId>' hasil replace "Marketer"→"MarketerInternal"/"MarketerIndependen" di popup .py),
    + grid target dari `SELECT * FROM fund.MarketerTarget WHERE MarketerId=<id>` (Year, TargetAmount, RealizationAmount, TargetId).
  - Pemilihan form Ubah/Lihat bergantung `Marketer.MarketerType` baris terpilih ('Internal'|'Eksternal' = enum eMarketerType I/E).
  - Edit Internal diblok bila `StatusEdit=='T'`.
ON SAVE (T-Internal) — `fTInMarketer_intr.bSimpanClick`:
  - Validasi client: karyawan terpilih; HP tidak kosong; Year tidak kosong; TargetAmount tidak kosong.
  - Cek duplikat karyawan (`AfterLookup` → `CallServerMethod('cek')`): bila `fund.marketer.EmployeeId` sudah ada → pesan
    "Karyawan <nama> Sudah Terdaftar" dan Nama/Alamat/HP dikosongkan; bila lolos → Nama/Alamat/HP diisi dari
    `LEmployee.LIndividu.IndividuName / AddressStreet / MobileNumberPersonal`.
  - `CallServerMethod('save', packet)` → bila `Is_Error==1` pesan "PROSES SIMPAN GAGAL : <msg>". Sukses: "Data Berhasil Disimpan. Silahkan diotorisasi".
ON SAVE (T-Independen) — `fTExtMarketer_intr.bSimpanClick`: Nama, Alamat, HP, Year, TargetAmount wajib (urutan itu) → `save`. Pesan sukses sama.
ON SAVE (E-Internal) — `fEInMarketer_intr.bSimpanClick`: tanpa validasi client → `save`.
ON SAVE (E-Independen) — `fEExtMarketer_intr.bSimpanClick`: hanya Nama wajib → `save`.
ON AKTIF/NONAKTIF — `fMarketer_intr.Aktif/NonAktif`: tanpa konfirmasi → `CallServerMethod('Aktif'|'NonAktif', key)` → ShowMessage(status.Pesan)
  ('Status Marketer Menjadi Aktif' / 'Status Marketer Menjadi Tidak Aktif').
ON HAPUS — `Hapus()` ada di _intr (+ `DeleteMarketer` di _data + `CheckForDelete` di script_modules) tetapi TIDAK ADA item popup "Hapus"
  di kedua .mnu → **tidak dapat dicapai user di legacy**; di luar lingkup (user: tambah/lihat/ubah/aktif-nonaktif).

ExecuteScript / CallServerMethod / rexecscript yang ditemukan (tiap yang berstatus "endpoint baru" dicantumkan di HANDOFF):
  | Panggilan                                       | Lokasi                         | Fungsi |
  |-------------------------------------------------|--------------------------------|--------|
  | CallServerMethod('cek')                         | fTInMarketer_data.cek          | cek duplikat EmployeeId (SQL string-format) |
  | CallServerMethod('save')                        | fT/fE In/Ext _data.save        | menyimpan paket ke antrian otorisasi (BUKAN ke tabel marketer) |
  | app.rexecscript("enterprise","api/otorisasi.storeDataPacket") | semua save   | enqueue OtorEntri |
  | CallServerMethod('NonAktif'/'Aktif')            | fMarketer_data / fZISAMIndependen_data | UPDATE Status langsung |
  | CallServerMethod('DeleteMarketer')              | fMarketer_data                 | tidak terjangkau menu |
  | (callback framework) authorize()/reject()       | fT/fE In/Ext _data             | dieksekusi saat SPVPHP mengotorisasi/menolak |
  (Tidak ada `ExecuteScript('X.Y')` ke `scripts/` — semua logika ada di `dialogs/*_data.py` + `script_modules/Marketer.py`.)

---------------------------------------------------------------------------------------------------

── SAVE LOGIC ──────────────────────────────────────────────────

ENTRY: tidak ada `scripts/X/Y.py` khusus. Entry = `dialogs/Marketer/{fTIn,fEIn,fTExt,fEExt}Marketer_data.py` → `save()` (enqueue) dan
       `authorize()` / `reject()` (dieksekusi oleh framework otorisasi — `enterprise/script_modules/otorisasi.py` OtorEntri.__Process).
       Aktif/NonAktif: `fMarketer_data.py` & `fZISAMIndependen_data.py` → `Aktif()`/`NonAktif()`.

ALUR OTORISASI LEGACY (persis):

  [A] Tahap 1 — SIMPAN (`<form>_data.save`) — tidak menulis ke `fund.marketer` (kecuali penanda StatusEdit pada edit Internal)
    1. `config.BeginTransaction()`; ambil `recData = params.uipart.GetRecord(0)`.
    2. `recOtor = otorisasi.prepareParameterOtorisasi(params)` (util `com.ihsan.util.otorisasi`; paket `__info`).
    3. Isi parameter otorisasi:
         | Form | kode_entri | keterangan | key_string | tipe_key |
         | fTInMarketer  | FUND001 | 'Registrasi ZIS Account Manager Internal %s' % MarketerName  | MarketerName        | 1 (string) |
         | fEInMarketer  | FUND002 | 'Edit ZIS Account Manager Internal %s'      % MarketerName  | str(MarketerId)     | 1 |
         | fTExtMarketer | FUND003 | 'Registrasi ZIS Account Manager Eksternal %s' % MarketerName | MarketerName        | 1 |
         | fEExtMarketer | FUND004 | 'Edit ZIS Account Manager Eksternal %s'     % MarketerName  | str(MarketerId)     | 1 |
       Sama untuk keempatnya: `info1=MarketerName`, `info2=None`, `tipe_target=0` (0 = ke PERAN), `id_peran="SPVPHP"`, `nama_tabel='Marketer'`.
    4. Khusus fEInMarketer.save: sebelum enqueue → `MarketerInternal.StatusEdit='T'` (UPDATE langsung di tabel marketer, DALAM transaksi yang sama).
    5. `app.rexecscript("enterprise","api/otorisasi.storeDataPacket", ph)` — `enterprise/scripts/api/otorisasi.py::storeDataPacket`:
         - `CheckExistList()`: ambil `OtorParameter(kode_entri)`; bila tidak terdaftar → error "Kode Entri '…' tidak terdaftar dalam parameter otorisasi".
         - **Guard "hold" legacy**: SELECT dari `otorentri`⨝`otorparameter` WHERE `nama_tabel='Marketer'` AND `key_string=<key_string>` AND
           `subsystem_code=<subsystem kode_entri>` → bila ada baris → error
           "Proses Tidak Dapat Dilanjutkan, data sedang dalam proses otorisasi. Nama Proses Otorisasi: <keterangan>".
           ⇒ Tambah: dua entri dengan NAMA sama (Internal vs Eksternal pun, karena `nama_tabel` & `key_string` sama) tidak bisa antre bersamaan;
           Edit: satu perubahan tertunda per MarketerId. (String-format SQL → rawan injection pada key_string=nama.)
         - Paket data (dataset uipart + uipGrid) diserialisasi ke `OtorData`; dibuat `OtorEntri` (user_input, tgl_input, terminal_input, kode_cabang
           = cabang user penginput `@User:#userid->kode_cabang`).
    6. `config.Commit()` → `Is_Error=0`; exception → `Rollback()` + `Is_Error=1, Error_Message=str(exc)`.

  [B] Tahap 2 — OTORISASI (supervisor peran SPVPHP lewat modul Otorisasi; framework `OtorEntri.Authorize()`):
    - Membuka paket tersimpan di form via `defineAuthorizeOperation` (semua kontrol read-only, `pAction.Visible=False`).
    - Memanggil `dialogs#<remote_form_id>_data.<method_id_save>` = `authorize(config, packet, ...)`; setelah itu OtorEntri dipindah ke
      `OtorEntriHistori` (status_otorisasi 'T') & dihapus dari antrian. Level: **satu level** (tipe_target=0, id_peran SPVPHP).
    - Tolak: `<method_id_reject>` = `reject()` → histori status 'F'.
    - TIDAK terlihat di kode fund: larangan maker=checker. (Mungkin ada di framework enterprise; tidak diverifikasi — jangan diasumsikan.)

    authorize() per form:
    **fTInMarketer.authorize** (FUND001):
       - `tambah = CreatePObject('MarketerInternal')` → `OnCreate` (script_modules/Marketer.py):
            * `MarketerCode = 'I' + str(id).zfill(7)` dari `customidgenAPI.custom_idgen(config).PrepareGetID('MARKETER','I')` (per prefix I;
              GetLastID → Commit; gagal → Cancel & raise).
            * `Marketer.OnCreate`: `BranchCode = config.SecurityContext.GetUserInfo()[4]` ← **cabang user yang MENGOTORISASI** (konteks authorize),
              BUKAN cabang penginput; `Status='A'`. (MarketerType='I' via classifier inheritance; MarketerId auto PK.)
       - set: `EmployeeId=LEmployee.EmployeeId`, `MarketerName`, `MarketerAddress`, `MarketerMobilePhone`, `CPName`, `SupervisiorId=LSupervisior.MarketerId`,
         `JoinDate`, `Status='A'`.
       - Per baris grid: `CreatePObject('MarketerTarget')` → `MarketerId=tambah.MarketerId`, `Year`, `TargetAmount`, `RealizationAmount`.
    **fTExtMarketer.authorize** (FUND003): `CreatePObject('MarketerIndependen')` → `MarketerCode='E'+zfill(7)` (`custom_idgen('MARKETER','E')`),
       set MarketerName, MarketerAddress, MarketerMobilePhone, SupervisiorId, JenisMarketer, JoinDate, Status='A'; bila JenisMarketer=='C' → CPPhoneNumber & CPName.
       Grid → MarketerTarget (sama).
    **fEInMarketer.authorize** (FUND002): `GetObject('MarketerInternal', id)`; set EmployeeId, MarketerName, MarketerAddress, MarketerMobilePhone,
       SupervisiorId, CPName; **`edit.StatusEdit == 'F'` (perbandingan, BUKAN assignment → no-op bug)** ⇒ StatusEdit tetap 'T' setelah otorisasi sukses.
       Grid: untuk tiap baris `GetObject('MarketerTarget', rec.TargetId)` → update Year/TargetAmount/RealizationAmount.
       `JoinDate` TIDAK di-update (dikirim di StoredFieldList tapi tidak di-assign) — kemungkinan bug; juga baris target BARU (TargetId kosong) tidak ditangani,
       baris yang dihapus dari grid tidak dihapus di DB.
    **fEExtMarketer.authorize** (FUND004): `GetObject('MarketerIndependen', id)`; set Name, Address, Phone, SupervisiorId, JenisMarketer;
       C → CPPhoneNumber/CPName diisi; P → keduanya dikosongkan (''); JoinDate di-set. Grid sama (update per TargetId saja).
    **reject()**: fTInMarketer/fTExtMarketer/fEExtMarketer = `pass` (tidak ada efek). **fEInMarketer.reject: `StatusEdit='F'`** (membuka blokir edit).

  [C] Aktif / NonAktif (`fMarketer_data.Aktif/NonAktif`, identik di `fZISAMIndependen_data`) — TANPA OTORISASI:
    1. Ambil `MarketerID = key.split('=')[1]` dari parameter klien.
    2. `BeginTransaction`; `config.CreatePObjImplProxy('Marketer')`; `.key=MarketerID`; `.Status='N'` (nonaktif) / `'A'` (aktif); `Commit`.
    3. Error → Rollback + `IsErr=1`. Tidak ada: cek cabang, cek otorisasi supervisor, cek referensi (donor aktif), log pelaku.
    ⇒ Tidak ada kolom `userinput/userpengubah` di tabel marketer — **tidak ada audit pelaku** di legacy untuk perubahan apa pun.

  [D] Hapus (tidak terjangkau menu) — `DeleteMarketer` → `Marketer.CheckForDelete()`: `SELECT count(*) FROM transaction WHERE marketerid=%d`;
      >0 → raise 'Data Marketer ini tidak dapat dihapus karena menjadi referensi untuk data lain'; `OnDelete` → `LsMarketerTarget.DeleteAllPObjs()`.
      (Tidak mengecek `fund.donor.marketerid` — di dev 3.316 donor merujuk marketerid.) Tidak diimplementasikan.

KEAMANAN LEGACY (dicatat sesuai Ketentuan Keamanan — implementasi baru WAJIB menambahkan yang tidak ada):
  | Kontrol | Legacy | Implementasi baru |
  |---------|--------|-------------------|
  | Filter cabang (`branch_id`/`branchcode`) | List/lookup TANPA filter cabang; `BranchCode` diisi dari cabang pengotorisasi | Simpan `branchcode` = cabang inputer (dari BFF session, bukan body); list/get ikut scope cabang (checklist A3/A11) — lihat Q3 |
  | Otorisasi/supervisor | Tambah/Ubah via OtorEntri (peran SPVPHP, 1 level); Aktif/NonAktif TANPA otorisasi | Tambah/Ubah via `otorisasi.submission`; maker≠checker sudah di `start_approve`; Aktif/NonAktif lihat Q2 |
  | Limit transaksi | Tidak ada (bukan transaksi uang) | Tidak ada mapping `ENTITY_TRANSACTION_CODE` → limit 0 → tidak pernah auto-approve (sesuai legacy: selalu butuh supervisor) |
  | Siapa boleh hapus/batal | Hapus tak terjangkau; batalkan antrian = fitur modul otorisasi | Tidak ada hapus; reject via otorisasi |
  | Kolom pelaku | Tidak ada di `fund.marketer` (OtorEntri menyimpan user_input; Aktif/NonAktif tidak mencatat siapa) | `otorisasi.submission.submitted_by` + `approval_log`; Aktif/NonAktif → `audit_log`/log pelaku (lihat specs) |
  | Validasi input | Client-only (Python 2 string-format SQL di `cek` & loader target) | Validasi server (Pydantic) + query ter-parameter |
  | Authz lookup Employee | Lookup karyawan menampilkan semua karyawan | Endpoint lookup karyawan wajib `require_menu` + (opsional) scope cabang |

---------------------------------------------------------------------------------------------------

── SCHEMA DB ───────────────────────────────────────────────────

Diverifikasi di DB dev `mziss_laz_dev` (read-only `\d`/SELECT; DSN tidak ditampilkan) & `docs/legacy-apps/fund/app.mdt`, `DDL.sql`.

ENTITIES:
  - Marketer / MarketerInternal / MarketerIndependen → tabel: `fund.marketer`  (PK `marketerid` integer, TANPA default/sequence)
    kolom (dev): marketername varchar(50), marketertype varchar(1) [I|E — classifier], marketercode varchar(20),
                 marketerid integer NOT NULL, marketeraddress varchar(200), marketermobilephone varchar(14), branchcode varchar(10),
                 cpname varchar(200), supervisiorid integer, cpphonenumber varchar(20), jenismarketer varchar(1) [C|P; hanya Independen],
                 joindate timestamp, employeeid **varchar(20)** (di DDL.sql legacy integer, di dev varchar(20) → ikuti dev; cocok `personalia.employee.employeeid varchar(20)`),
                 status varchar(1) [A|N; enum eStatus], statusedit varchar(1) [T|F; enum FTBoolean; hanya dipakai Internal-edit].
    Catatan: `app.mdt` menulis MarketerName DataLength=40 sedangkan DB varchar(50) → validasi maks 40 (konservatif, sesuai app.mdt) atau 50 (DB) — Q-lain.
    MarketerInternal.EmployeeId: LinkMember `LEmployee` Optional → `personalia.Employee`. (Link ke `VEmployee` di script_modules hanya kelas view tanpa logika.)
  - MarketerTarget → tabel: `fund.marketertarget`  (PK `targetid` integer, tanpa default)
    kolom: targetid, marketerid (FK logis → fund.marketer; TIDAK ada constraint FK di DB dev), year integer, targetamount numeric(30,2), realizationamount numeric(30,2).
  - Pembangkit ID (dev): `fund.id_gen` (id_code 'MARKETER' last_id=43 → MarketerId; 'MARKETERTARGET' TIDAK ada di dev → dispatcher harus membuat baris id_gen / memakai pola `_next_id_gen` yang auto-seed dari MAX(targetid)), `fund.custom_idgen`
    (idname='MARKETER', idcode 'I' last_id=1, 'E' last_id=1 → MarketerCode). Pola yang sudah ada: `donors/service.py::_next_id_gen(conn, id_code, table, pk_col)` (SELECT … FOR UPDATE → +1).
    Perhatian: dev `fund.marketer` KOSONG (0 baris), tetapi `fund.donor.marketerid` terisi di 3.316 donor (semua tanpa padanan di `transaction.marketer`/`fund.marketer`)
    dan `id_gen.MARKETER=43` ⇒ data marketer produksi belum termigrasi ke dev (lihat Q6). Tabel lama `transaction.marketer` ada, juga kosong.
  - `personalia.employee` (employeeid varchar(20) PK, individuid FK logis → `personalia.individu`; 49 baris dev) & `personalia.individu`
    (individuname varchar(50), addressstreet varchar(200), mobilenumberpersonal varchar(40)) — sumber lookup karyawan + auto-fill nama/alamat/HP.
    **Risiko truncasi**: `mobilenumberpersonal` varchar(40) → `marketermobilephone` varchar(14).
  - Otorisasi (target integrasi): `otorisasi.submission`, `otorisasi.approval_log`, `otorisasi.entity_config` (entity_type, module, level_required, label, menu_key).
    `entity_config` dev berisi 18 entity (belum ada marketer).

RELASI:
  - Marketer.SupervisiorId → Marketer.MarketerId (self-FK logis; tanpa constraint; lookup mencakup semua tipe & status)
  - MarketerInternal.EmployeeId → personalia.employee.employeeid
  - MarketerTarget.MarketerId → Marketer.MarketerId (1:N; `LsMarketerTarget`)
  - fund.donor.marketerid → Marketer.MarketerId (dipakai halaman Donatur; `lookup_marketers` yang sudah ada)
  - transaction.transaction.marketerid → Marketer (dipakai `CheckForDelete`; kolom ada di `transaction.transaction`, `dwh.v_collection`, `transaction.accounttransactionitem`)

---------------------------------------------------------------------------------------------------

── DISCRIMINATORS ──────────────────────────────────────────────
KRITIS — jangan hilangkan saat implementasi:
  - `marketertype` = 'I' → ZIS Account Manager Internal (karyawan; `employeeid` terisi; kode 'I'+7 digit)
  - `marketertype` = 'E' → ZIS Account Manager Independen/Eksternal (`jenismarketer` terisi; kode 'E'+7 digit)
      (Daftar Internal WAJIB filter `marketertype='I'`, Independen `='E'` — `fMarketer.dfr`/`fZISAMIndependen.dfr` OQLText.)
  - `jenismarketer` = 'C' → Korporat (CP name/phone dipakai); 'P' → Personal (CP name/phone dikosongkan saat edit)
  - `status` = 'A' → Aktif (default saat dibuat via authorize); 'N' → Nonaktif
  - `statusedit` = 'T' → ada perubahan Internal menunggu otorisasi (hold); 'F' → tidak ada. (Di baru: digantikan hold-guard submission, bukan kolom — lihat specs.)
  - Prefix kode: 'I' / 'E' + `zfill(7)` dari `custom_idgen('MARKETER', 'I'|'E')`
  - kode_entri otorisasi legacy: FUND001 (tambah Internal), FUND002 (ubah Internal), FUND003 (tambah Independen), FUND004 (ubah Independen);
    id_peran 'SPVPHP'; nama_tabel 'Marketer'. (Peta ke entity_type baru di specs.)
  - Konsumen hilir yang mengandalkan kolom ini: dropdown marketer di Donatur (`/lookup/marketers`), Laporan Target Marketer, Histori Donasi per Marketer.

---------------------------------------------------------------------------------------------------

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    SEDANG
ALASAN:   2 entity fisik (fund.marketer + fund.marketertarget) + lookup personalia.employee/individu; tanpa jurnal & tanpa JOIN ≥5
          (list = 1 self-join supervisor; detail = + employee/individu). Kompleksitas ada di (a) maker-checker 4 kode entri (dapat disatukan jadi
          2 entity_type × action create/edit), (b) pembangkit ID dua tingkat (id + kode I/E), (c) grid target tahunan dengan semantik edit
          yang tidak jelas di legacy, (d) bug legacy yang tidak boleh ditiru.
WORKFLOW: Approval (CRUD + maker-checker) — list/detail = CRUD; tambah/ubah = Approval via otorisasi.submission; aktif/nonaktif = CRUD langsung (atau Approval, lihat Q2).

TEMUAN / BUG LEGACY (tidak boleh direplikasi — masuk plan.md):
  B1. `fEInMarketer_data.authorize`: `edit.StatusEdit == 'F'` (no-op) → setelah otorisasi sukses Internal tetap `StatusEdit='T'` ⇒ `Show()` memblok edit berikutnya selamanya
      ('Data pernah diubah dan belum diotorisasi…'). Hanya reject() yang membuka. Baru: pakai hold-guard berbasis submission PENDING, bukan flag.
  B2. `fEInMarketer.authorize` tidak meng-update `JoinDate` (dikirim tapi tidak di-assign); Independen meng-update. Baru: update JoinDate untuk keduanya.
  B3. Authorize Edit untuk grid target hanya `GetObject('MarketerTarget', rec.TargetId)` → baris baru (tanpa TargetId) gagal/tak tersimpan; baris dihapus tak dihapus. Baru: semantik replace-set (upsert per tahun + hapus yg tak ada) — Q4.
  B4. `Marketer.OnCreate` → `BranchCode` = cabang pengotorisasi. Baru: cabang inputer dari session BFF (submission.branch_code).
  B5. Cek duplikat karyawan hanya client-time (`cek`), tidak diulang di authorize (race: dua entri untuk karyawan sama bisa lolos). Baru: cek ulang + unique-guard di dispatcher.
  B6. Guard antrian berdasarkan `key_string=MarketerName` (create) → dua marketer berbeda dengan nama sama (mis. Internal & Independen "AHMAD") saling memblok; sementara tidak ada cek unik nama di tabel. Baru: hold per `employee_id` (Internal) / tidak per nama; unik-nama = Q5.
  B7. SQL string-format di `cek`, `formSetDataEx` (MarketerTarget) & guard otorisasi → injection. Baru: parameterized asyncpg.
  B8. List tidak menyaring Status & cabang; keyword LIKE hanya di MarketerName. Baru: filter status + search (nama/kode/HP) + scope cabang (Q3).
  B9. Aktif/NonAktif tanpa otorisasi/log/cek cabang (R-lain). Baru: RBAC `edit` + cabang + audit.
  B10. `Hapus` ada tapi tak terjangkau dan hanya cek `transaction` (tidak cek `fund.donor`) — tidak diimplementasikan (nonaktif = jalur resmi).
  B11. `fZISAMIndependen.dfr` UIParts salah ClassTypeName (cosmetic). `MenuAlamat.mnu` tersalin di folder marketer (tak dipakai).

---------------------------------------------------------------------------------------------------

── HANDOFF ─────────────────────────────────────────────────────
→ nuwis-seed-gen:
  MENU_KEY: fundraising.account-manager.internal / LABEL: Data ZIS Account Manager Internal / GROUP: Penghimpunan / Kegiatan / ROUTE: /fundraising/account-managers/internal
  MENU_KEY: fundraising.account-manager.external / LABEL: Data ZIS Account Manager Independen / GROUP: Penghimpunan / Kegiatan / ROUTE: /fundraising/account-managers/external
  ROLES: ADM, PHP, SPVPHP  (AMBIGU — preseden seed-menu-data-donatur.sql; konfirmasi nuwis-architect)
  ACTIONS (preseden donor): view, tambah, edit, detail (tanpa hapus). ADM/PHP: view+detail+tambah+edit; SPVPHP: view+detail (+hak approve via menu otorisasi). Aktif/NonAktif memakai aksi `edit`.
  ENTITY_CONFIG (otorisasi.entity_config, mziss_laz[_dev]): `zisam_internal` & `zisam_external`, module (usulan) 'penghimpunan', level_required=1,
     label 'ZIS Account Manager Internal' / 'ZIS Account Manager Independen', menu_key = menu otorisasi (`finance.monitoring.authorization`, sesuai entity lain).
  ⚠ SPVPHP perlu hak `finance.monitoring.authorization` (view/edit) agar dapat meng-approve — cek seed-menu-otorisasi.sql; ketergantungan lintas grup.

→ nuwis-db-migrator:
  DWH_VIEWS: tidak ada (bukan laporan). Konsumen laporan target = grup report lain (jika perlu `dwh.v_marketer_target`).
  MIGRATIONS (infra/db/migrations/fund/V00x__*.sql — lihat plan.md untuk keputusan):
    - Opsional/disarankan: (tanpa migrasi bila memakai `_next_id_gen` yang auto-seed `fund.id_gen` dari MAX(pk) — preseden donors; alternatif: sequence `fund.seq_marketer`/`seq_marketertarget`); unique partial index `fund.marketer(employeeid) WHERE marketertype='I'` (hati-hati data prod — Q5/Q6).
    - Opsional: `fund.marketer.updated_by/updated_at`? (hanya bila Q2 = langsung & butuh pelaku; alternatif audit_log).
    - JANGAN rename/ALTER kolom legacy; `statusedit` dibiarkan (tidak dipakai baru).
    - Seed `otorisasi.entity_config` (2 baris) → file seed (nuwis-seed-gen), bukan migrasi skema.

→ nuwis-python-builder:
  ENDPOINTS (api-python, modul baru `app/modules/fundraising/account_manager/`; detail & kontrak di specs.md):
    GET  /api/fundraising/account-managers/{kind}                 — list (kind=internal|external); filter search,status,page,page_size; marketertype diskriminasi
    GET  /api/fundraising/account-managers/{kind}/{id}            — detail + targets[]
    POST /api/fundraising/account-managers/{kind}                 — validasi + save-and-submit (entity zisam_{kind}, action=create)
    PUT  /api/fundraising/account-managers/{kind}/{id}            — validasi + save-and-submit (action=edit), hold-guard
    PATCH /api/fundraising/account-managers/{kind}/{id}/status    — aktif/nonaktif langsung (A|N) [atau via submission, Q2]
    GET  /api/fundraising/account-managers/lookup/employees       — karyawan aktif belum terdaftar (+ nama/alamat/HP dari individu)  [ganti `cek`]
    GET  /api/fundraising/account-managers/lookup/supervisors     — marketer sebagai supervisor (A saja, exclude diri)  [reuse `/fundraising/donors/lookup/marketers` bila cukup]
    dispatcher: `register_dispatcher('zisam_internal'|'zisam_external', service.create_from_payload)` (action create|edit)
  DISCRIMINATORS: (salin dari bagian DISCRIMINATORS di atas) marketertype 'I'|'E'; jenismarketer 'C'|'P'; status 'A'|'N'; prefix kode I/E+zfill(7);
    id via fund.id_gen 'MARKETER' & kode via fund.custom_idgen('MARKETER', 'I'|'E'); BranchCode = cabang inputer.

→ nuwis-bff-builder:
  Route `/api/fundraising/account-managers/...` (proxy, `require_menu('fundraising.account-manager.{internal|external}', action=...)`, branch dari session via
  `resolve_branch`/`branch_scope`, tidak menerima branch dari body). Tambah `_ENTITY_MENU['zisam_internal'|'zisam_external']` di `finance/monitoring.py` agar approve/reject lolos cek menu.

→ nuwis-ui-builder:
  PAGE_TYPE: list + form (create/edit/view dalam satu FormView per jenis) + aksi aktif/nonaktif (konfirmasi) — status submission tampil sebagai toast/badge "Menunggu otorisasi"
  FIELDS: lihat FORM FIELDS (Internal: employee_id [SearchSelect lookup], name/address/phone [ReadOnly auto-fill], supervisor_id [SearchSelect], join_date [DateField], targets[]; Independen: marketer_kind C|P, name, address, phone, supervisor_id, cp_name+cp_phone (hanya C), join_date, targets[])
  FILTERS: search (nama/kode/HP), status (Semua/Aktif/Nonaktif — default Aktif+Nonaktif sesuai legacy), (cabang bila branch_access=all)

==== END MIGRATION_ANALYSIS ====
