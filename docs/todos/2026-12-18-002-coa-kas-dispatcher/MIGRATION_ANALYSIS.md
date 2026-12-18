# MIGRATION_ANALYSIS — Master COA & Kas (zakat) → dispatcher otorisasi

**==== MIGRATION_ANALYSIS ====**

- **MODUL:** docs/legacy-apps/core/
- **PORTAL:** zakat (wakaf di luar scope; entity belum ada di registry wakaf)
- **SCOPE:** Master COA (`coa`) + Master Kas (`kas`) → dispatcher `save-and-submit`
- **TANGGAL:** 2026-12-18

> Sumber legacy dibaca dari `/home/ubuntu/workshop/isf-app/docs/legacy-apps/core/` (folder tidak ikut worktree; gitignored).
> Semua path di bawah relatif ke `docs/legacy-apps/core/`. Skema DB = `mziss_laz_dev`, read-only.
> Rekomendasi model: **opus** (jurnal akuntansi + hierarki/instance akun + >5 dialog saling-linked).

---

## 0. Ringkasan eksekutif

1. **Legacy memakai otorisasi (maker-checker) untuk semua operasi COA & Kas** — `save` hanya menyimpan paket ke `enterprise api/otorisasi.storeDataPacket`
   (`id_peran="SPVADM"`); tulis ke tabel nyata baru terjadi di fungsi `authorize()` (lihat tabel kode entri §1.3). Jadi dispatcher = port dari `authorize()`.
2. **"Kas" di legacy = DUA entity berbeda**, bukan satu:
   `BranchCash` / Kas Besar-Cabang (`cashaccounttype='R'`, 1 per cabang×valuta) dan `PettyCash` / Kas Kecil (`cashaccounttype='P'`, banyak per cabang, punya pemegang & jenis dana).
   Form stub `kas` (code/name/holder) tidak cocok dengan keduanya; `CashListView.vue` bahkan **data mock hard-coded** (tidak memanggil API).
3. **Kas Kecil sudah ada modul sendiri (`master/petty_cash/`) tetapi menulis LANGSUNG tanpa otorisasi** (`POST /api/finance/master/petty-cash/accounts`) → melompati maker-checker yang diwajibkan legacy (TRANS026-028). Kas Besar belum punya implementasi apa pun.
4. **COA create harus menulis 4 hal, bukan 1**: `account` + `accounthierarchy` (rantai induk + baris self) + `accountinstance` (per cabang × valuta, hanya akun detail) + `fl_cpa_accountinstance`.
   Tanpa `accountinstance`, posting jurnal baru ditolak (`app/shared/accounting/account_instance.py` docstring: *"Tidak membuat accountinstance otomatis (Q8): instance hilang → posting ditolak"*).
5. **Tidak ada posting akuntansi / saldo awal** pada create COA & Kas (balance selalu 0). Risiko finansial rendah, risiko integritas data (hierarki/instance) sedang.
6. **Rekomendasi**: implement penuh, 3 dispatcher (`coa`, `cash_branch`, `petty_cash`), ubah Kas Kecil ke jalur otorisasi, hapus/ganti stub `kas`. Selama belum jadi, **nonaktifkan** form "Tambah" COA & Kas: submission yang ada sekarang akan di-approve menjadi `AUTHORIZED` **tanpa data tertulis** (silent success, lihat §7). Dev saat ini 0 submission `coa`/`kas`, jadi belum ada korban.

---

## 1. FITUR LIST

### 1.1 Menu legacy

| # | Caption | Menu (file:line) | AllowedGroups legacy | ROLES isf-app | Dialog |
|---|---|---|---|---|---|
| 1 | Daftar Rekening (Chart of Account) | `menus/Accounting.mnu:21-26` (`AC0002`, `StringTag='qryCOA'`, `OnClick=QueryStandardAccountingClick` → `menus/Accounting.py:84-90` → `master/qryCOA`) | `ADM;SPVKEU;KEU` | ADMIN, SPVKEU, KEU | `dialogs/master/qryCOA` (list) → `fAccount_New` / `fAccount_Edit` / `fAccount_Delete` / `fAccount_View` (`qryCOA_intr.py:7-40`) |
| 1b | Daftar COA (duplikat di menu Transaksi) | `menus/Transaksi.mnu:23-27` (`StringTag='master/qryCOA'`) | `SPVKEU;ADM;KEU;ACC;SPVADM` | ADMIN, SPVKEU, KEU, ACC, **SPVADM = AMBIGU** | dialog sama |
| 2 | Rekening kas besar | `menus/Transaksi.mnu:62-66` (`TR0007`, `parameter/fDaftarRekeningKasCabang`) | `SPVKEU;ADM;KEU;ACC;SPVADM` | ADMIN, SPVKEU, KEU, ACC, **SPVADM = AMBIGU** | `dialogs/Parameter/fDaftarRekeningKasCabang` → `fRekeningKasCabang` |
| 3 | Rekening kas kecil | `menus/Transaksi.mnu:68-72` (`TR0008`, `parameter/fDaftarRekeningKasKecil`) | idem | idem | `dialogs/Parameter/fDaftarRekeningKasKecil` → `fRekeningKasKecil` |
| (ref) | Rekening bank | `menus/Transaksi.mnu:56-60` | idem | — (sudah ada: entity `bank`) | `fDaftarRekeningBank` |

Catatan:
- `fRekeningKasBesar_*` di `dialogs/Parameter/` **tidak dirujuk menu manapun** (grep: hanya dirinya sendiri) dan memakai `ObjName='BranchCash'` tanpa otorisasi (`fRekeningKasBesar_data.py:SimpanData`) → **kode mati**, abaikan; yang hidup `fRekeningKasCabang`.
- Role `SPVADM` muncul di AllowedGroups kas/COA-Transaksi **dan** sebagai `id_peran` approver (semua kode entri) — tidak ada di tabel role isf-app → **AMBIGU, laporkan ke nuwis-architect** (lihat Q3).
- Popup `menus/popupmenus/parameter/pMasterCashAccount.py:3-5` mendefinisikan mode `NonAktif`, tetapi daftar kas (`fDaftarRekeningKas*_intr.py`) hanya memakai Edit/Delete (`ShowFormEditData`/`ShowFormDeleteData`) → **tidak ada fitur non-aktifkan** pada alur menu ini.

### 1.2 MENU_KEY kandidat

Sudah terdaftar di `menu-keys.ts`: `finance.coa`, `finance.cash`, `finance.petty_cash`, `finance.bank`. Entity→menu sudah ada di BFF `_ENTITY_MENU` (`bff-api/app/modules/finance/monitoring.py:20-22`).
Usulan sub-key aksi (pola `finance.parameter.budget_owner.{create,edit,delete}` pada wakaf / periode akuntansi):
`finance.coa.{create,edit,delete}`, `finance.cash_branch.*` (baru), `finance.petty_cash.*`.

### 1.3 Kode entri otorisasi legacy

| Operasi | COA (`nama_tabel='Account'`) | Kas Besar (`BranchCash`) | Kas Kecil (`PettyCash`) |
|---|---|---|---|
| Tambah | `TRANS011` (`fAccount_New_data.py:159`) | `TRANS021` (`fRekeningKasCabang_data.py:125`) | `TRANS026` (`fRekeningKasKecil_data.py:123`) |
| Ubah | `TRANS012` (`fAccount_Edit_data.py:101`) | `TRANS022` (`…KasCabang_data.py:138`) | `TRANS027` (`…KasKecil_data.py:127`) |
| Hapus | `TRANS013` (`fAccount_Delete_data.py:236`) | `TRANS023` (`…KasCabang_data.py:142`) | `TRANS028` (`…KasKecil_data.py:131`) |

Semua: `id_peran="SPVADM"`, `tipe_target=0`, `key_string` = account_code / accountno.

---

## 2. FORM FIELDS (legacy)

### 2.1 COA — `dialogs/master/fAccount_New` (`.svr`, `.dfr`, `_intr.py`)

| Field | Tipe | Wajib | Caption / aturan | Sumber |
|---|---|---|---|---|
| `account_code` | String(20) | Required | "Kode Rekening *"; unik (cek `GetObject('Account', kode)` saat save) | `fAccount_New_data.py:156-157`; `_intr.py:332` |
| `account_name` | String(100) | Required | "Nama Rekening *" | `_intr.py:336` |
| `account_type` | enum 1 char | Required (default `A`) | `A` Harta, `L` Hutang, `E` Modal, `I` Pendapatan, `X` Biaya, **`M` Administratif (off-balance)** | `fAccount_New.dfr:168-176`; default `_data.py:FormSetDataEx` |
| `ln_parent_account` | link Account | **Required** | "Rekening Induk *"; lookup dibatasi `account_type = :at and is_detail='F'` (induk harus satu kelompok & non-detail) | `.dfr:187-205`; `_intr.py:328` |
| `is_detail` | `T/F` (checkbox) | opsional, default `F` | "Detail" | `_intr.py:38,106` |
| `ln_CPA` (→ `fl_cpa_accountcode`) | link Account | **Required bila `account_type∈{I,X}` dan `is_detail='T'`** | "Keterhubungan CPA"; lookup: `account_type∈{L,E}` dan `is_detail='T'`; lookup hanya boleh dibuka untuk tipe I/X | `.dfr:211-219`; `_intr.py:268-275,340-346` |
| `isActivaOffBalanceSheet` | `T/F` | opsional (default `F`) | "Rekening Administratif Aktiva"; hanya aktif bila tipe `M` | `_intr.py:154-169` |
| `time_create` | timestamp | auto-ReadOnly | tanggal pembuatan (`config.Now()`) | `_data.py:FormSetDataEx` |
| (hidden/custom) `UserInput` | String | auto | `config.SecurityContext.UserId` → `userid_create` | `_data.py` |
| (grid) `uipAccountInstance` | child list | — | **tidak dipakai** pada alur aktif: instance di-generate server (lihat §4.1) | `_intr.py:119-152` (komentar) |

**Field yang TIDAK diisi dari form** tetapi ada di tabel: `account_level` (dihitung = level induk + 1, 0 bila root; `authorize()` baris 105-109), `is_system` (NULL pada akun buatan user; dev: `F` pada 417 baris), `balance`, `fl_lpa_accountcode`, `userid_last_modified`, `time_last_modified`, `isrpvaccount`, `isrpvrakreportshow`.

Edit (`fAccount_Edit_data.py:61-69`): `authorize()` **hanya** mengubah `account_name`. Field lain di form Edit tidak berpengaruh walau diubah.
Delete (`fAccount_Delete_data.py:90-104`): lihat §4.1.

### 2.2 Kas Besar — `dialogs/Parameter/fRekeningKasCabang` (`BranchCash`, `cashaccounttype='R'`)

| Field (legacy) | Tipe | Wajib | Catatan |
|---|---|---|---|
| `AccountNoID` / `AccountNo` | String(30) | auto | New: `<AUTOGENERATED>` → `BC.<BranchCode>.<CurrencyCode>` (`_data.py:76`) |
| `AccountName` | String(50) | Required | "Nama Rekening" (`_intr.py:111`) |
| `BranchCode` (`LBranch`) | String(5) | Required | "Cabang" — lookup bebas (**tanpa pembatasan ke cabang user**) |
| `CurrencyCode` (`LCurrency`) | String | Required | "Valuta" |
| `AccountInterface` (`LAccountInterface`) | String(20) | **Required** ("GL Interface") | lookup Account GL |
| `CashCode` | String(10) | Optional | "Kode Kas"; unik lintas semua `cashaccount` |
| `Status` | `A/N` | ReadOnly | default `A` |
| `Balance` | numeric | ReadOnly | 0 saat New |
| `OpeningDate` | date | ReadOnly | "Tgl Buka" = `config.Now()` |

### 2.3 Kas Kecil — `dialogs/Parameter/fRekeningKasKecil` (`PettyCash`, `cashaccounttype='P'`)

Semua field Kas Besar **ditambah**:

| Field | Tipe | Wajib | Catatan |
|---|---|---|---|
| `UserName` | String(30) | Optional (Hidden+ReadOnly di dfr:174-176, tapi tersimpan; "Nama User"/pemegang) | `LsFieldInput` memuat `UserName` (`_data.py:66-68`). Dev: kolom terisi (`SUYATIN`, `ULAN`) |
| `FundCategory` | String(1) | Optional | "Jenis Dana Default" (combo). Dev: `Z`, `A`. Himpunan nilai lengkap **tidak terbaca dari .dfr** → lihat Q6 |

AccountNo: `PC.<BranchCode>.<CurrencyCode>.<seq4>` memakai `seq_pettycashid` (`_data.py:72-74`) — **tidak** deterministik, boleh banyak per cabang.

### 2.4 Perbandingan dengan form stub saat ini

| Aspek | Stub COA (`CoaCreateView.vue`) | Legacy |
|---|---|---|
| `type_code` | opsi A,L,E,I,X; label **salah**: `E`="Saldo Dana", `X`="Penyaluran" | `E`=Modal (Equity), `X`=Biaya (Expense); **`M` hilang** (tidak ada di dev, 0 baris) |
| `parent` | **opsional** | **wajib** (root tidak bisa dibuat lewat form) |
| CPA | tidak ada | wajib untuk I/X detail (dev: 246 akun detail ber-CPA, semuanya X/I) |
| `is_detail` default | `true` | default `F` |
| off-balance | tidak ada | `isActivaOffBalanceSheet` (hanya tipe M) |
| payload key | `code,name,type_code,parent,is_detail` | perlu: `account_code,account_name,account_type,parent_account_code,is_detail,cpa_account_code,is_off_balance_asset` |

| Aspek | Stub Kas (`CashCreateView.vue`) | Legacy |
|---|---|---|
| entity | `kas` generik | dua entity: Kas Besar & Kas Kecil |
| `code` | "Kode Kas" | = `cashcode` (opsional, ≤10, unik) — **bukan** PK; PK `accountno` auto |
| `holder` | teks bebas | hanya Kas Kecil; = `username` (login user pemegang), bukan nama bebas |
| wajib tapi hilang | — | `branch_code`, `currency_code`, `account_interface` (GL), `account_name` |
| `action` | tidak dikirim | create/edit/delete (dispatcher bank memakai `payload.action`) |
| List | **mock hard-coded** (`CashListView.vue` `accounts` array) | harus baca `financialaccount ⨝ cashaccount` tipe `R`/`P` |

---

## 3. UI FLOW (legacy)

ON OPEN (COA New): default `account_type='A'`, `is_detail='F'`, `isActivaOffBalanceSheet='F'`, `time_create=now`; `MultiBranch`/`MultiCurrency` dari sysvar `OPTION` (`fAccount_New_data.py:FormSetDataEx`). Mode `NewChild` (dari baris induk di list) pre-fill induk + tipe + CPA induk (`_intr.py:95-104`). Ganti tipe → induk di-clear (`AccountTypeChange` `_intr.py:154-169`).

ON SAVE COA — validasi client (`IsRequiredComplete`, `_intr.py:325-356`):
1. induk wajib; 2. kode wajib; 3. nama wajib; 4. CPA wajib bila `I/X` + detail;
5. **soft warning**: bila awalan kode ≠ kode induk → konfirmasi "yakin lanjut?". Di data dev **430 dari 435 akun melanggar awalan** (mis. induk `100000`, anak `110000`) → *jangan* jadikan validasi keras.
Lalu `CallServerMethod('save')` (`_intr.py:373`) → pesan *"Data Berhasil Diproses. Silahkan diotorisasi"*. Tidak ada `ExecuteScript` pada alur aktif (`bSaveClick_` yang memanggil `master/account` adalah kode lama, tidak terpasang ke tombol).

ON SAVE Kas (`CheckInput` `fRekeningKasCabang_intr.py:108-131`, `fRekeningKasKecil_intr.py:110-133`): nama wajib, cabang wajib, valuta wajib, **GL Interface wajib** → `CallServerMethod('SimpanData')` → "Silahkan diotorisasi".

---

## 4. SAVE LOGIC — urut penulisan tabel

### 4.1 COA

**Server `save()` (maker)** `fAccount_New_data.py:145-175`: transaksi; tolak bila `Account` dengan kode itu sudah ada (`:157` *"Data Account kode %s sudah ada"*); simpan paket ke otorisasi. **Tidak ada tulis ke `account`.**

**`authorize()` CREATE** `fAccount_New_data.py:85-123` — urutan:
1. `INSERT transaction.account` (`account_code, account_name, account_type, isactivaoffbalancesheet, is_detail, fl_parent_account, time_create, userid_create=<maker>, fl_cpa_accountcode, account_level`).
   `account_level = 0` bila tanpa induk, else `induk.account_level + 1` (`:105-109`). `userid_create` = **maker** (`recData.UserInput`), bukan approver.
2. `INSERT transaction.accounthierarchy` rekursif untuk **setiap leluhur** (`CreateAccountHierarchy` `:125-143`): satu baris `(fl_parentaccountcode=leluhur, fl_childaccountcode=akun baru)` per leluhur.
3. `INSERT accounthierarchy` baris **self** `(akun, akun)` (`:115-118`). Verifikasi DB dev: `self_rows=435 = jumlah akun`, `total=1651 = Σ(level+1)` → invarian terpenuhi 100%.
4. Bila `is_detail='T'`: `GenerateAccountInstanceByAccount` (`script_modules/account.py:472-473` → `GenerateAccountInstance :481-539`):
   - `INSERT transaction.accountinstance (accountinstance_id=nextval(seq_accountinstance), account_code, branch_code=enterprise.cabang.kode_cabang, currency_code, balance=0.0)` untuk **setiap** `enterprise.cabang × currency` yang belum ada (dev: 5 cabang × IDR = 5 instance/akun; 368 detail × 5 + 5 = 1845 ✔).
   - `UPDATE accountinstance SET fl_cpa_accountinstance = <instance akun CPA di cabang & valuta sama>` bila akun punya `fl_cpa_accountcode` (`:521-545`).
   - `isbolehinput` **tidak** diisi generator (NULL; dev: 1029 NULL vs 811 `T`). Aplikasi baru tidak memfilter `isbolehinput` (grep `api-python/app`: 0 hit) → boleh NULL; **jangan** ditiru sebagai `'T'` tanpa keputusan (Q7).

**EDIT** (`fAccount_Edit_data.py:61-69`): `UPDATE account SET account_name` saja. (Dispatcher baru juga **tidak** boleh mengubah tipe/induk/detail/CPA — akan merusak hierarki & instance.) `userid_last_modified`/`time_last_modified` tidak diisi legacy; boleh diisi di versi baru.

**DELETE** `fAccount_Delete_data.py:90-199`; `CheckForDelete` dijalankan **dua kali**: saat maker submit (`:232`) dan saat approve (`:98`). Penolakan (semua `raise` ⇒ rollback):
| # | Cek | Tabel/kolom | file:line |
|---|---|---|---|
| a | tipe `E`/`L` masih jadi acuan CPA/LPA | `cpalpamapping.fl_cpa_accountcode / fl_lpa_accountcode` | `:108-121` |
| b | masih jadi induk (hanya bila `is_detail='F'`) | `account.fl_parent_account = kode` | `:123-125,158-175` |
| c | dipakai di jurnal | `journalitem.fl_account = kode` | `:128-135` |
| d | dipakai di parameter GL | `glinterface.accountcode = kode` | `:138-145` |
| e | dipakai sebagai GL Interface bank/kas | `cashaccount.accountinterface = kode` | `:148-155` |
Eksekusi: `DELETE accounthierarchy WHERE fl_childaccountcode = kode` (`:189-199`) → `DELETE account WHERE account_code = kode` (`:177-187`).
⚠ **Legacy TIDAK menghapus `accountinstance`** (baris `oAccount.Ls_AccountInstance.DeleteAllPObjs()` dikomentari, `:127`) → yatim. Dispatcher baru harus menghapus instance akun itu juga (dan menolak bila ada instance `balance <> 0`), mengikuti cek (c) via `journalitem.accountinstance_id`/`fl_account`.
⚠ Tidak ada FK di DB dev (hanya PK pada `account`, `accounthierarchy`, `accountinstance`, `financialaccount`, `cashaccount`; tanpa trigger; tanpa unique selain PK) → **semua integritas harus ditegakkan di dispatcher**, DB tidak akan menolak.

### 4.2 Kas Besar (`BranchCash`)

Maker `SimpanData` (`fRekeningKasCabang_data.py:114-169`): New → tolak bila sudah ada `BranchCash` dengan `(BranchCode, CurrencyCode)` sama: *"Untuk 1 Kode Cabang hanya diperbolehkan memiliki 1 Kas Besar per valuta"* (`:128-135`). **Tidak** ada cek di `authorize()` (race) → dispatcher baru wajib cek ulang.

`authorize()` (`:66-111`):
- New/Edit: bila `CashCode` terisi, tolak jika `COUNT(accountno) FROM cashaccount WHERE cashcode=:c AND accountno <> :noid > 0` (*"Kode Kas yang diinput telah digunakan"*, `:79-89`). Lalu `CreateOrEditDataObject('BranchCash', …)` memetakan field `AccountName, Status, BranchCode, CashCode, CurrencyCode, OpeningDate, AccountInterface`. New: `AccountNo = 'BC.<branch>.<cur>'` (`:75-76`), `Balance=0.0` (`:95-96`).
  Karena `BranchCash` & `FinancialAccount` di-map ke `FINANCIALACCOUNT` + `CASHACCOUNT` (`app.mdt:973,1068,1126`), satu objek ⇒ **dua INSERT**:
  1. `INSERT transaction.financialaccount (accountno, accountname, branchcode, currencycode, financialaccounttype='C', status='A', balance=0, balancedeposit=0, openingdate)` — `FinancialAccount.OnCreate` (`script_modules/FinancialAccount.py:13-17`) mengisi `Status='A'`, `Balance=0`, `BalanceDeposit=0`, `OpeningDate`.
  2. `INSERT transaction.cashaccount (accountno, cashaccounttype='R', accountinterface, cashcode)`.
- Delete (`:97-111`): `CashAccount.CheckForDelete()` (`FinancialAccount.py:93-103`): tolak bila `COUNT(*) FROM accounttransactionitem WHERE accountno=:no > 0` (*"Data tidak dapat dihapus karena menjadi referensi oleh data lain"*); lalu `DELETE financialaccount` → `DELETE cashaccount`.
- **Edit** memuat `BranchCode`/`CurrencyCode` di `LsFieldInput` (`:72-73`) ⇒ legacy memperbolehkan ubah cabang/valuta tanpa mengubah `AccountNo` (`BC.001.IDR` bisa jadi cabang 002). Rekomendasi: **kunci** cabang & valuta saat edit (selaras `petty_cash.update_petty_cash` yang sudah tak mengubah cabang).

### 4.3 Kas Kecil (`PettyCash`)

Sama dengan Kas Besar, bedanya (`fRekeningKasKecil_data.py:60-110`):
- AccountNo `PC.<branch>.<cur>.<nextval(seq_pettycashid) zfill 4>` (`:71-74`); `cashaccounttype='P'`; **tanpa** cek 1-per-cabang.
- Field tambahan `UserName`, `FundCategory` ikut `INSERT cashaccount` (`:66-68`).
- Cek `CashCode` unik, `CheckForDelete`, urutan delete: sama.
- Dev: `seq_pettycashid.last_value = 18`, kasus `PC.001.IDR.0015/0018` ⇒ seq dipakai bersama sejak 2013 (nomor tidak berurutan 1..N, itu wajar).

### 4.4 Tidak ada posting akuntansi
Tidak ada `CreateJournal`/`AccountTransactionItem` pada ketiganya; `balance`/`balancedeposit` selalu 0 saat New. Nilai `Balance` hanya berubah lewat transaksi (`CashAccount.UpdateBalance`, `FinancialAccount.py:67-74`).

---

## 5. SCHEMA DB (dev, terverifikasi)

| Entity (legacy class) | Tabel | Kolom penting | Catatan |
|---|---|---|---|
| `Account` | `transaction.account` | `account_code` PK varchar(20); `account_name` (100); `account_level` int; `is_detail` T/F; `account_type` A/L/E/I/X(/M); `is_system`; `fl_parent_account`; `fl_cpa_accountcode`; `fl_lpa_accountcode`; `isactivaoffbalancesheet`; `balance` float8; `userid_create`; `time_create` timestamp; `userid_last_modified`; `time_last_modified` | 435 baris dev; level 0..3 |
| `AccountHierarchy` | `transaction.accounthierarchy` | `accounthierarchy_id` PK (**tanpa default**, pakai `seq_accounthierarchy`, last=5641), `fl_parentaccountcode`, `fl_childaccountcode` | 1651 baris |
| `AccountInstance` | `transaction.accountinstance` | `accountinstance_id` PK (**tanpa default**, `seq_accountinstance`, last=3116), `account_code`, `branch_code`(5), `currency_code`, `balance` numeric, `fl_cpa_accountinstance`, `isbolehinput`, + kolom saldo harian/periode | 1845 baris |
| `FinancialAccount` | `transaction.financialaccount` | `accountno` PK(30), `accountname`(**50**), `branchcode`(5), `currencycode`(5), `financialaccounttype`, `status`, `balance`, `balancedeposit`, `openingdate` timestamp, `accountcode`(10; hanya 1 baris terisi — diabaikan legacy), `lastdaybalance`, `lastdailybalanceid` | tipe `C`=cash (46); `P` (474) & `R` (81) = jenis lain (produk/piutang; tidak diverifikasi) |
| `CashAccount`/`BranchCash`/`PettyCash`/`BankCash` | `transaction.cashaccount` | `accountno` PK, `cashaccounttype`, `accountinterface`(20), `cashcode`(10), `username`(30), `fundcategory`(1), `productid`, `isamilaccount`, `isreconaccount`, `bankname`, `bankaccountno`, `bankcode`, `accountcurrency`(5) | Dev: `A`=43, `R`=1, `P`=2 |

RELASI (logis — **tidak ada FK fisik** di dev):
- `account.fl_parent_account` → `account.account_code`; `fl_cpa_accountcode`/`fl_lpa_accountcode` → `account.account_code`.
- `accounthierarchy.fl_{parent,child}accountcode` → `account.account_code`.
- `accountinstance.account_code` → `account`; `branch_code` → `enterprise.cabang.kode_cabang`; `currency_code` → `transaction.currency` (dev: hanya `IDR`).
- `cashaccount.accountno` = `financialaccount.accountno` (1:1); `cashaccount.accountinterface` → `account.account_code` (akun detail); `cashaccount.username` → user aplikasi.
- Pemakai (untuk cek hapus): `transaction.journalitem.fl_account` / `accountinstance_id`, `transaction.glinterface.accountcode`, `transaction.cpalpamapping` (0 baris di dev), `transaction.accounttransactionitem.accountno`.

Contoh baris (tanpa PII): Kas Besar `BC.001.IDR | Rekening Kas Besar Cabang Pusat | 001 | IDR | R | gl=110101`; Kas Kecil `PC.001.IDR.0015 | Petty Cash Amil | gl=110102 | fundcategory=A | username=<ada>`; COA `110100 KAS DAN SETARA KAS L2 A F parent 110000`.

---

## 6. DISCRIMINATORS — KRITIS

| Kolom | Nilai | Arti |
|---|---|---|
| `financialaccount.financialaccounttype` | `'C'` | rekening kas/bank (cash) — **semua** Kas & Bank (`app.mdt:1115-1120` Inheritance `C`) |
| `cashaccount.cashaccounttype` | `'R'` | **Kas Besar / Kas Cabang** (`BranchCash`, `app.mdt:1126`) — *bukan* `K`* |
| `cashaccount.cashaccounttype` | `'P'` | **Kas Kecil** (`PettyCash`, `app.mdt:1179`) |
| `cashaccount.cashaccounttype` | `'A'` | Bank (`BankCash`) — sudah dipakai dispatcher `bank` |
| `account.account_type` | `A L E I X M` | Harta / Hutang / Modal / Pendapatan / Biaya / Administratif |
| `account.is_detail` | `'T'/'F'` | detail = punya `accountinstance` & boleh dijurnal; `F` = induk/header |
| `account.account_type` untuk CPA | CPA hanya untuk `I`,`X` (detail); target CPA harus `L`/`E` detail | `fAccount_New_intr.py:268-275`, `.dfr:211-219` |
| `account.is_system` | `'F'` / NULL | akun seed sistem; legacy tak melarang edit/hapus berdasar flag ini — **usulan**: tolak edit/hapus `is_system='T'` |
| `cashaccount.fundcategory` | `Z`,`A` (dev); `I/W/A/N/T` dari produk | jenis dana default Kas Kecil (lihat Q6) |
| `cashaccount.isamilaccount` | `'T'/'F'` | akun amil — hanya bank; Kas Kecil legacy **tidak** menyetel |

\* Brief tugas menyebut dugaan `'K'/'L'`; **terbantah** oleh `app.mdt` dan data dev (`R`/`P`/`A`).

Discriminator harus dipakai pada **setiap** query edit/delete (`WHERE accountno=$1 AND cashaccounttype=$2`) — lihat temuan G-3 di §8.

---

## 7. Perbandingan dengan implementasi saat ini

| Komponen | Status | Gap |
|---|---|---|
| Dispatcher `coa` | **tidak ada** (`service.py:_register_defaults` hanya `bank` …) | seluruh logika §4.1 |
| Dispatcher `kas` | **tidak ada** | + keputusan pecah jadi 2 entity |
| `entity_config` | `coa` & `kas` sudah di-seed (`menu_key=finance.monitoring.authorization`, level 1) | — |
| BFF `_ENTITY_MENU` | `coa→finance.coa`, `kas→finance.cash` (`monitoring.py:20-21`) | `petty_cash`/`cash_branch` belum |
| Efek **sekarang** bila user submit | `save-and-submit` menerima → PENDING. Saat approve, `service.py:335-352`: `dispatcher = _DISPATCHERS.get(entity_type)`; bila `None` cabang `if dispatcher:` dilewati → `authorize_tx` → status **`AUTHORIZED` (`needs_dispatch: False`) tanpa menulis apa pun**. **Silent success**: user & approver melihat "berhasil", data tidak pernah masuk (jalur bypass-limit `:697-715` juga sama: `AUTHORIZED` tanpa dispatch) | **HIGH, ada sekarang**: nonaktifkan form/tolak entity tanpa dispatcher, dan sebaiknya buat approve **fail-closed** untuk entity tanpa dispatcher |
| `master/coa` | hanya read/list/export | tidak ada tulis |
| `master/petty_cash` | CRUD **langsung** (`router.py:POST/PUT/DELETE`), BFF `require_menu(finance.petty_cash)` | (G-1) melompati maker-checker; (G-2) tidak menyimpan `username`/`fundcategory`; tidak cek `CheckForDelete`; `delete` tanpa cek referensi; update tak mengecek cabang kecuali via `scope_branch` router |
| Kas Besar | tidak ada modul/list/form | seluruhnya baru |
| `CashListView.vue` | **mock statis** | ganti ke API (union R+P) atau pisah ke dua halaman |

Perbandingan dispatcher `bank` sebagai acuan pola — **hal yang jangan disalin**:
- **G-3 (penting)** `bank_service.create_from_payload` edit/delete memakai `WHERE accountno=$n` **tanpa** `cashaccounttype='A'` (`bank/service.py:341-396`). Payload `bank` dengan `account_no` Kas Besar/Kas Kecil/akun produk akan meng-UPDATE/DELETE rekening itu. Dispatcher baru wajib filter tipe; sebaiknya bank diperbaiki juga (di luar scope dokumen ini).
- Tidak ada cek `CheckForDelete` (`accounttransactionitem`) pada delete bank → bisa menghapus rekening yang sudah bertransaksi.
- Tidak ada cek keunikan `cashcode`; edit/delete pada `accountno` yang tak ada diam-diam sukses (0 baris).
- `branch_code` diambil dari payload (`payload.get("branch_code", branch_code)`) — tidak dibandingkan dengan cabang/akses submitter.

---

## 8. Keamanan legacy (wajib dicatat)

| Kontrol | Legacy | Aplikasi baru wajib |
|---|---|---|
| Otorisasi maker-checker | **Ada**, semua operasi; approver `SPVADM` | pertahankan; **perbaiki petty_cash** (G-1) |
| Filter cabang | **Tidak ada** pada COA (global) maupun Kas (cabang dipilih bebas di lookup) | validasi `branch_code` ada & aktif; untuk user `branch_access='single'` paksa = `primary_branch` (checklist A3/A11); edit/delete: cabang record harus dalam scope submitter |
| Limit transaksi | tidak relevan (tanpa nominal) | `ENTITY_TRANSACTION_CODE` tak perlu; submission selalu PENDING (level_required=1) |
| Siapa boleh hapus | semua role pemegang menu + approver SPVADM; ada guard referensial | guard referensial wajib (dua kali: submit & dispatch); sub-key `…delete` terpisah |
| Kolom pelaku | `account.userid_create`=maker, `time_create`; kas: **tidak ada** kolom pelaku (history `CreateHistory` = no-op `return 1`, `S_HistoryAccess.py:7`) | isi `userid_create` dgn maker (parity); audit via `otorisasi.submission` (maker+checker) |
| Atomicity | `config.BeginTransaction/Commit` di `save`; `authorize` dalam transaksi otorisasi | satu `async with transaction()` per dispatch; semua INSERT/DELETE dalam satu transaksi |
| Hold/lock ganda | tidak ada | tambah `_HOLD_GUARD_PROVIDERS` (kunci per `account_code`/`accountno`, tolak 409 bila ada submission PENDING/PROCESSING pada objek sama) — terutama delete COA & create Kas Besar (1 per cabang×valuta) |
| Idempotensi dispatch | n/a | create harus tahan re-run (cek `account_code`/`accountno` sudah ada → error jelas, jangan INSERT ganda; sweeper §CLAUDE.md `PERLU_CEK_MANUAL`) |

---

## 9. Usulan payload & operasi (untuk nuwis-python-builder)

Semua entity: `payload.action ∈ {create, edit, delete}`; field JSON English snake_case. `user_id` = maker (parity `userid_create`).

**`coa`**
```
create: { action, account_code, account_name, account_type(A|L|E|I|X|M), parent_account_code (wajib),
          is_detail (bool, default false), cpa_account_code? (wajib bila type∈I,X & is_detail), is_off_balance_asset? (type M) }
edit:   { action, account_code, account_name }                       # hanya nama
delete: { action, account_code }
```
Dispatcher create (1 transaksi): (a) tolak bila kode sudah ada; (b) induk harus ada, `is_detail='F'`, `account_type` sama; (c) CPA (bila ada) harus `L/E` & `is_detail='T'`; (d) hitung level; (e) INSERT `account`; (f) INSERT `accounthierarchy` leluhur + self (id dari `seq_accounthierarchy`); (g) bila detail: INSERT `accountinstance` per `enterprise.cabang × currency` (id `seq_accountinstance`, balance 0) lalu set `fl_cpa_accountinstance`. Gunakan `CAST(x AS type)`, bukan `::`.
Validasi tambahan yang tidak ada di legacy tetapi aman: panjang kode ≤20, nama ≤100, tipe ∈ himpunan, kode tak boleh diawali spasi.

**`cash_branch`** (Kas Besar) & **`petty_cash`** (Kas Kecil) — atau satu entity `kas` dengan `kind` (lihat Q1):
```
create: { action, account_name(≤50), branch_code, currency_code, account_interface(GL detail), cash_code?(≤10),
          # petty_cash saja:
          holder_username?, fund_category? , opening_date? }
edit:   { action, account_no, account_name, account_interface, cash_code?, [holder_username, fund_category] }   # cabang/valuta dikunci
delete: { action, account_no }
```
Dispatcher: INSERT `financialaccount` (`'C'`, `'A'`, 0) lalu `cashaccount` (`'R'`/`'P'`); AccountNo `BC.<br>.<cur>` / `PC.<br>.<cur>.<seq4 dari transaction.seq_pettycashid>`; cek unik `cashcode` lintas `cashaccount`; cek 1-per-cabang×valuta untuk `R`; GL Interface harus akun `is_detail='T'`; delete: tolak bila ada `accounttransactionitem` (dan, usulan, bila `balance<>0`), hapus `cashaccount` lalu `financialaccount`; semua `WHERE … AND cashaccounttype=…`.

Penerima `result_entity_id` = `None` (pola bank; PK varchar).

---

## 10. KOMPLEKSITAS

LEVEL: **TINGGI** untuk COA (4 tabel + hierarki rekursif + instance lintas cabang + 5 cek hapus lintas 5 tabel + tanpa FK di DB); **SEDANG** untuk Kas Besar/Kecil (2 tabel, 3 cek).
WORKFLOW: **Approval** (maker-checker) di atas CRUD master.
JOIN: tidak ada query 5+ JOIN; cek hapus = 5 query `EXISTS` independen.

---

## 11. HANDOFF

→ nuwis-seed-gen: `finance.coa` sudah ada; usulan sub-key `finance.coa.{create,edit,delete}`, `finance.cash_branch` (+`.{create,edit,delete}`), `finance.petty_cash.{create,edit,delete}`. ROLES: ADMIN, SPVKEU, KEU, ACC (maker); approver `finance.monitoring.authorization` edit (SPVKEU/SPVACC…) — **SPVADM = AMBIGU**. Seed `otorisasi.entity_config` untuk `cash_branch`/`petty_cash` bila dipecah (`coa`,`kas` sudah ada). Hanya `isf_auth_zakat_dev` (bukan produksi).

→ nuwis-db-migrator: tidak butuh tabel baru. Opsional: index `cashaccount(cashcode)`, partial unique `(branchcode, currencycode) WHERE cashaccounttype='R'` pada `financialaccount ⨝ cashaccount` tidak mungkin langsung (beda tabel) → tegakkan di dispatcher + `FOR UPDATE`/advisory lock. DWH: tidak ada.

→ nuwis-python-builder: dispatcher `coa`, `cash_branch`, `petty_cash` (+ registrasi di `_register_defaults`, `_HOLD_GUARD_PROVIDERS`, display label di `display.py`); perbaiki `petty_cash` agar CRUD langsung dicabut / diarahkan lewat otorisasi; DISCRIMINATORS = §6.

→ nuwis-bff-builder: `_ENTITY_MENU` + RBAC sub-key per `payload.action`; paksa `branch_code` = `primary_branch` untuk `branch_access='single'`; hapus route tulis langsung petty-cash.

→ nuwis-ui-builder: PAGE_TYPE `form` ×3 + `list` ×2 (COA list sudah ada; Kas list ganti dari mock). FIELDS = §2; FILTERS Kas: cabang, valuta, jenis (Besar/Kecil), cari nama/kode.

**==== END MIGRATION_ANALYSIS ====**

---

## 12. Rekomendasi & pertanyaan terbuka

**Rekomendasi: implement penuh.** Urutan: (1) `coa` dispatcher+form (nilai tertinggi; blokir pembuatan akun untuk laporan/jurnal), (2) `petty_cash` pindah ke otorisasi, (3) `cash_branch` baru. **Segera / sementara** (sebelum dispatcher siap): sembunyikan tombol "Tambah" COA/Kas **dan** tolak entity tanpa dispatcher di `save-and-submit` (400 "belum didukung") — karena approve tanpa dispatcher menghasilkan `AUTHORIZED` palsu tanpa data (§7). Pertimbangkan membuat `approve` fail-closed untuk entity yang tidak punya dispatcher terdaftar.

| # | Pertanyaan keputusan pemilik |
|---|---|
| Q1 | Pecah entity `kas` jadi `cash_branch` + `petty_cash` (rekomendasi; `kas` generik dihapus dari `entity_config`/`_ENTITY_MENU`), atau satu `kas` dengan `kind`? Entity_type baru bukan istilah FROZEN. |
| Q2 | Kas Kecil yang sekarang tulis-langsung: boleh dipaksa ke maker-checker (mengubah perilaku operasional sekarang)? Atau dibiarkan sebagai pengecualian terdokumentasi? |
| Q3 | Approver: legacy `SPVADM`. Di isf-app tidak ada role ini. Siapa approver COA/Kas — `finance.monitoring.authorization` (SPVKEU/SPVACC) atau menu approver khusus (pola `fundraising.approval.*`)? |
| Q4 | Delete COA: ikuti legacy (guard referensial) **plus** hapus `accountinstance` yatim — setuju? Tolak `is_system='T'`? |
| Q5 | Kas Besar edit: kunci cabang & valuta (rekomendasi) vs izinkan seperti legacy (AccountNo jadi tak cocok)? |
| Q6 | Himpunan nilai `fundcategory` Kas Kecil (dev hanya `Z`,`A`; kode legacy mengenal `Z,I,W,A,N,T`) — daftar resmi untuk dropdown? |
| Q7 | `accountinstance.isbolehinput` untuk akun baru: NULL (parity generator) atau `'T'`? (aplikasi baru tidak memakainya; laporan/lookup legacy memakai `'T'`). |
| Q8 | COA: izinkan tipe `M` (Administratif/off-balance) dan akun root (tanpa induk)? Legacy form mewajibkan induk dan dev tidak punya `M`. |
| Q9 | Cakupan cabang untuk `accountinstance` COA baru: semua `enterprise.cabang` (parity) — termasuk cabang non-aktif? |
| Q10 | Perbaikan bank dispatcher (G-3: filter `cashaccounttype='A'`, cek referensi hapus) dikerjakan terpisah — setuju? |
