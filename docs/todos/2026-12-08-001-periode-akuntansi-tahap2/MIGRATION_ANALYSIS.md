# MIGRATION_ANALYSIS — Periode Akuntansi Tahap 2 (aksi tulis)

```
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/core/   (dibaca dari checkout utama /home/ubuntu/workshop/isf-app/docs/legacy-apps/core;
                                    folder legacy tidak ada di worktree — untracked)
PORTAL:  zakat
SCOPE:   Periode Akuntansi — buat tahun, tutup buku (tutup hari), backdate, koreksi bulan/hari (hari libur),
         hapus tahun; dampak ke dailybalance / accountinstance / laporan
TANGGAL: 2026-12-08
PENYUSUN: nuwis-legacy-reader (model opus — modul > 5 dialog saling terhubung + logika saldo akuntansi;
          analisis lanjutan juga disarankan memakai opus)
```

> Konvensi rujukan: `L:` = `docs/legacy-apps/core/` ; `A:` = `apps_zakat/` ; `I:` = `infra/db/`.
> Semua angka dari `mziss_laz_dev` diambil dengan SELECT read-only (session `default_transaction_read_only=on`) pada 2026-12-08.

---

## 0. Ringkasan eksekutif (baca dulu)

1. **Jalur "tutup periode" yang benar-benar dipakai legacy BUKAN tombol di layar Periode Akuntansi.**
   Tombol `Tutup Periode Aktif`, `Refresh Periode Aktif`, `Hapus Tahun Terakhir` di
   `L:dialogs/master/AccountingYear_query.dfr:110-144` semuanya `Visible=false` (juga di `.cln`), dan tidak ada
   kode yang menyalakannya. Jalur nyata = menu **Transaksi → Tutup Buku → "Tutup Buku"** (`TR0037`,
   `AllowedGroups='ADM;SPVACC'`, `L:menus/Transaksi.mnu:331-334`) → `tools/fCloseDay` →
   `scripts/Tools/L_CloseDay.py` → skenario batch `CLOSEDAY` (tabel `transaction.bpscenario*`) →
   **`scripts/BatchProcess/CloseDay.py:DoProcessCloseDay`** (set-based, bisa menutup **rentang** hari sekaligus).
   `CloseActive.py` / `CloseActive2.py` / `CloseCurrent.py` / `ClosingYear.py` / `AccountingYear.CloseActivePeriode`
   = kode mati atau darurat (detail §3).
2. **Inti tutup buku = membangkitkan `transaction.dailybalance`** (+ baris CPA ke akun "Saldo Dana" 310xxx),
   menyinkronkan saldo `transaction.accountinstance` lewat `snapshot_accountinstance`, lalu memindah hari aktif
   (`PeriodHelper.SetActiveDay`). Tidak ada jurnal yang dibuat. Tidak ada `periodebalance` (0 baris di dev).
3. **Aplikasi baru SANGAT bergantung pada `dailybalance`**: report-api Trial Balance, Neraca, Arus Kas (saldo kas
   awal), Buku Besar (saldo awal) membaca `transaction.dailybalance`. Di dev `dailybalance` berhenti di
   **2025-12-31** sementara jurnal ada sampai **2026-11-25** → Neraca/Buku Besar/TB tahun 2026 saat ini **salah/basi**.
   Jadi "Tutup Buku" adalah **fitur wajib parity**, bukan kosmetik.
4. **Risiko kritis sebelum boleh menjalankan tutup buku di data yang memuat posting aplikasi baru:**
   semua jalur posting api-python (kecuali `generalaffair/assets/gl_posting.py`) meng-INSERT
   `transaction.journalitem` **tanpa `accountinstance_id` dan tanpa `nilai_kurs`**. Algoritma dailybalance legacy
   (dan juga fallback jurnal di Trial Balance report-api) meng-JOIN lewat `journalitem.accountinstance_id` →
   jurnal aplikasi baru **akan hilang dari saldo** (saldo rusak diam-diam). Di dev saat ini 0 baris NULL
   (data 2026 di dev berasal dari legacy), tetapi ini harus diperbaiki/di-backfill dulu (§5.4).
5. **Risiko hitung ganda di Trial Balance**: `trial_balance()` (`A:report-api/app/modules/finance/reports/service.py:599-626`)
   menambahkan mutasi `journalitem [begin,end]` di atas mutasi `dailybalance [begin,end]` bila `end >= today`.
   Begitu hari-hari ditutup (dailybalance terisi), TB dengan `end >= today` akan **menghitung dua kali**. Harus
   diubah menjadi "jurnal hanya untuk tanggal > tanggal tutup terakhir" **sebelum/bersamaan** dengan rilis tutup buku.
6. **ClosingYear (jurnal CPA→LPA) TIDAK relevan untuk zakat**: `transaction.accountinterface` kosong (0 baris),
   `transaction.cpalpamapping` kosong, tabel `accountingbalance` tidak ada. Model ZISWAF memakai
   `accountinstance.fl_cpa_accountinstance` (semua akun I/X → akun 310xxx "Saldo Dana ...") yang diakumulasi
   **harian** oleh langkah CPA dailybalance. Saldo I/X tidak pernah di-reset per tahun (terverifikasi di dev). → **Jangan dimigrasi.**
7. **Otorisasi legacy untuk Buat Tahun TIDAK aktif**: `save()` memanggil `authorize()` langsung; blok
   `otorisasi.storeDataPacket` / `kode_entri='TRANS001'` / `id_peran='SPVADM'` dikomentari
   (`L:dialogs/master/AccountingYear_new_data.py:102-127`). Tutup Buku legacy juga tanpa otorisasi.
   Implementasi baru tetap **wajib** maker-checker (§6).

---

## 1. Peta menu, layar, dan peran

| # | Caption (legacy) | Sumber | AllowedGroups legacy | Target | Status legacy |
|---|---|---|---|---|---|
| 1 | Parameter → Periode Akuntansi | `L:menus/Transaksi.mnu:14-17` | `SPVKEU;ADM;KEU;ACC;SPVADM` | `master/AccountingYear_query` (ShowQueryClick) | aktif (sudah tahap 1) |
| 1b | Data Master → Periode Akuntansi (AC0001) | `L:menus/Accounting.mnu:15-18`, handler `L:menus/Accounting.py:93-102` (`GetAccess` → `S_Form.GetCredentials`) | `ADM;SPVKEU;KEU` | sama | menu alternatif (modul Accounting) |
| 2 | popup "Buat Baru..." | `L:menus/popupmenus/master/pAccountingYear_query.mnu:10-14` → `.py:NewClick` | `ADM` | `master/AccountingYear_new` | aktif |
| 3 | popup "Detail Periode Bulan" | `.mnu:18-21` → `.py:DetailClick` | (semua yg bisa buka layar) | `master/AccountingPeriode` | aktif (tahap 1) |
| 4 | Buat Tahun Berikut/Sebelumnya | `.py:NewFutureClick/NewPastClick` (19-61) | — | `AccountingYear_new_future/_past` | **tidak terpasang di .mnu** (tak terjangkau) |
| 5 | popup bulan "Koreksi..." | `L:menus/popupmenus/master/pAccountingPeriode.mnu` | `ADM` | `master/AccountingPeriode_Edit` | aktif |
| 6 | popup bulan "Detil Periode Tanggal" | idem | — | `master/AccountingDay` | aktif (tahap 1) |
| 7 | popup hari "Koreksi..." | `L:menus/popupmenus/master/pAccountingDay.mnu:10-15` | `ADM` | `master/AccountingDay_Edit` (tandai libur/kerja) | aktif |
| 8 | popup hari "Buka && Aktifkan" | `pAccountingDay.mnu:19-21` → `.py:ActivateClick` (64-97) → `scripts/master/Activate.py` | **tidak dibatasi** | ubah hari aktif mundur + hapus saldo | aktif di menu tetapi **rusak di PostgreSQL** (§3.7) |
| 9 | tombol Tutup Periode Aktif / Refresh / Hapus Tahun Terakhir | `AccountingYear_query.dfr:110-144` | — | `CloseActive`, `RefreshDate`, `delete accyear` | **Visible=false** (tak terjangkau) |
| 10 | Tutup Buku → **Tutup Buku** (TR0037) | `L:menus/Transaksi.mnu:331-334`, `L:menus/Transaksi.py:276-279` | `ADM;SPVACC` | `tools/fCloseDay` | **jalur tutup periode yang dipakai** |
| 11 | Tutup Buku → **BackDate** | `L:menus/Transaksi.mnu:336-338`, `Transaksi.py:288-291` | `ADM;SPVACC` | `tools/fBackdate` | aktif (buka ulang hari) |
| 12 | Tutup Buku → Generate Daily Balance | `L:menus/Transaksi.mnu:340-344` | `HIDDEN` | `tools/fGenerateDailyBalance` | tersembunyi |

Catatan peran:
- `SPVACC` dan `SPVADM` tidak ada di tabel mapping agent, **tetapi** keduanya sudah ada sebagai `role_id` di
  `isf_auth_zakat_dev.isf_auth.role_menu_permission` (SPVACC 181 baris, SPVADM 126 baris) dan seed tahap 1 sudah
  memakai `SPVADM` → dipakai apa adanya (bukan AMBIGU di praktik). Tetap konfirmasi ke nuwis-architect:
  mapping tabel agent menulis `ADM → ADMIN`, padahal seed isf-app memakai `ADM` (keduanya ada di auth DB).
- Legacy tidak punya pemisahan maker/checker untuk aksi apa pun di modul ini.

---

## 2. FORM FIELDS per dialog (aksi tulis)

### DIALOG: `master/AccountingYear_new` (Buat Tahun — varian yang terpasang)
`.svr`: `L:dialogs/master/AccountingYear_new.svr:10-51`, `_data.py`, `_intr.py`
FIELDS:
  - periode_code : String(4) [Required, praktis] — Tahun Akuntansi (default `max(periode_code)+1`, atau tahun berjalan jika kosong; `_data.py:31-39`)
  - description : String(100) [Optional] — Keterangan
  - lastperiode : Integer [hidden/prefill] — bulan akhir tahun, default parameter `EndOfYear` (dev = 12) (`_data.py:27`)
  - lastday : Integer [hidden/prefill] — hari akhir bulan, default parameter `EndOfMonth` (dev = 31) (`_data.py:26`)
  - HariLibur1 : Integer — default 5 (Sabtu, `calendar.weekday`) (`_data.py:28`)
  - HariLibur2 : Integer — default 6 (Minggu) (`_data.py:29`)
  - uipNoData (multi-row): Tanggal : Integer, Bulan : Integer — daftar hari libur tambahan
SAVE: `_intr.py:22-37 btnOKClick` → `CallServerMethod('save')` → `_data.py:102 save` → `authorize()` langsung.

### DIALOG: `master/AccountingYear_new_future` / `_past` (multi-tahun) — **tidak terjangkau dari menu**
FIELDS: StartYear, EndYear (String 4), lastperiode, lastday, HariLibur1/2, description, uipNoData(Bulan,Tanggal)
(`AccountingYear_new_future.svr:10-69`). Validasi klien: maks 5 tahun sekaligus (`_intr.py:3,20-22`), EndYear ≥ StartYear (`:24-26`).
SAVE: `ExecuteScript('master/ProcessNewMultiAccountingYear')` (`_intr.py:28`).

### DIALOG: `master/AccountingYear_edit` — tidak terjangkau dari popup
StoredFieldList hanya `description` (`AccountingYear_edit.svr`); `_intr.py`/`_data.py` kosong.

### DIALOG: `master/AccountingPeriode_Edit` (Koreksi bulan, ADM)
FIELDS (`AccountingPeriode_Edit.svr`, `.dfr`):
  - fl_accountingyear : String — Tahun [ReadOnly]
  - periode_code : Integer — Bulan [Enabled=false]
  - periode_status : String — Status [Enabled=false] (ada di StoredFieldList tapi tak bisa diubah)
  - is_lastyearperiode : String T/F — Akhir Tahun [editable]
  - description : String(100) — Keterangan [editable]
  - was_lastyearperiode : hidden (nilai awal)
VALIDASI klien (`_intr.py:7-24`): ganti akhir tahun → konfirmasi; tidak boleh mematikan satu-satunya akhir tahun
("Harus ada akhir tahun untuk setiap tahun.").
SAVE server (`_data.py:1-16 uipAccountingPeriodeApplyRow`): jika F→T, `UPDATE AccountingPeriode SET is_lastyearperiode='F'
WHERE fl_accountingyear=? AND periode_code<>? AND is_lastyearperiode='T'`, lalu PostResult menyimpan baris.

### DIALOG: `master/AccountingDay_Edit` (Koreksi hari / **tandai libur**, ADM)
FIELDS (`AccountingDay_Edit.svr`, `.dfr`):
  - fl_accountingyear, fl_accountingperiode, Periode_Code [ReadOnly]
  - Periode_Status [Enabled=false, tetapi diubah server]
  - isLastPeriod : T/F — Akhir Periode [Enabled=false di .dfr → praktis tidak bisa diubah]
  - isWorkDay : T/F — Hari Kerja [editable] ← aksi "tandai libur"
  - Description : String(100) [editable]
  - wasLastPeriod, wasWorkDay, Bulan : hidden helper
SAVE server (`L:dialogs/master/AccountingDay_Edit_data.py:11-76 uipAccountingDayApplyRow`):
  1. `isWorkDay T→F`: tolak jika status `A`/`C` ("Tidak boleh mengganti status kerja hari yang berstatus Aktif ataupun Tutup!",
     `:15-17`); tolak jika ada jurnal dengan `journal_date` atau `journal_date_posting` di `[tgl, tgl+1]` (`:39-56`,
     catatan: batas atas inklusif → ikut menangkap jurnal tgl+1 00:00); lalu set `Periode_Status='C'` (`:59`).
  2. `isWorkDay F→T`: set `Periode_Status='O'` **tanpa cek tanggal** (`:61-63`) → bisa membuka ulang hari lampau (bug, lihat §7).
  3. `isLastPeriod F→T`: UPDATE hari lain `isLastPeriod='F'` (`:65-76`) — SQL mengandung kutip liar `(isLastPeriod = 'T')'` → error sintaks di PG (bug, tapi field tidak bisa diubah dari UI).

### DIALOG: `master/AccountingDay_New`, `master/AccountingPeriode_New` — tidak terjangkau
Popup `NewClick` ada di `.py` tetapi tidak di `.mnu`; `_data.py` kosong. `pAccountingDay.py:NewClick` bahkan memakai
variabel `fl_accountingperiode` yang tak terdefinisi (`:37`). → jangan dimigrasi.

### DIALOG: `tools/fCloseDay` (**Tutup Buku**, ADM;SPVACC)
FIELDS (`L:dialogs/tools/fCloseDay.dfr`, `.svr`):
  - LastCloseDate : timestamp — "Tgl Tutup Buku Terakhir" [ReadOnly] = `hari aktif − 1 hari kalender`
    (`fCloseDay_data.py:15-19` → `ClassHelper.GetLastCloseDate` `L:script_modules/ClassHelper.py:216-220`)
  - ProcessDate : timestamp — "Tgl Proses Tutup Buku" [editable], default `LastCloseDate + 1` (= hari aktif)
ON SAVE (`fCloseDay_intr.py:28-45`): wajib isi ProcessDate; konfirmasi "Anda yakin akan melakukan proses tutup buku ?";
`ExecuteScript("Tools/L_CloseDay", packet)`; tampil `Is_Err/Err_Message`.

### DIALOG: `tools/fBackdate` (**BackDate**, ADM;SPVACC)
FIELDS identik fCloseDay (`fBackdate_data.py:4-11`). ON SAVE: `ExecuteScript("Tools/L_BackDate")` (`fBackdate_intr.py:20-31`).

---

## 3. SAVE LOGIC per aksi

### 3.1 Buat Tahun (varian terpasang) — `AccountingYear_new_data.py:authorize` (46-100)
ENTRY: `CallServerMethod('save')` → `save()` (`:102-136`) → `BeginTransaction` → `authorize()` → `Commit` / `Rollback` +
`Is_Error/Error_Message`.
ALUR:
1. INSERT `accountingyear(periode_code, description, periode_status='O')` (`:52-55`). **Tidak ada cek duplikat** — andalkan
   PK `accountingyear_pkey(periode_code)`. Tidak ada cek bahwa tahun = max+1 (bisa buat tahun bolong).
2. `accountingapi.AccountingYear.AfterApplyNewRow(lastperiode,lastday,dayoff1,dayoff2)`
   (`L:script_modules/accountingapi.py:836-943`):
   - `accountingyear.periode_status='O'` (`:844`)
   - 12× INSERT `accountingperiode`: `periode_code=i+1`, `fl_accountingyear`, `description='{NamaBulan} {Tahun}'`
     (mis. "Januari 2026"), `periode_status='O'`, `is_lastyearperiode = 'T' jika periode_code == lastperiode else 'F'` (`:851-865`)
   - per bulan, INSERT `accountingday` untuk setiap tanggal kalender (28/29/30/31, `isleap`) :
     `fl_accountingyear`, `fl_accountingperiode`, `periode_code=j+1`, `periode_status='O'`,
     `description='{tgl} {NamaBulan} {Tahun}'`, `datevalue=EncodeDate(y,m,d)` (timestamp 00:00),
     `islastperiod='T'` bila tgl == lastday **atau** tgl == jumlah hari bulan < lastday, selain itu `'F'` (`:892-911`),
     `isworkday='T'`; **jika `weekday(...) in (dayoff1, dayoff2)` → `isworkday='F'` dan `periode_status='C'`** (`:913-916`).
   - `AccountingPeriode.SetStartEndPeriodLimit()` (`:1132-1168`): `pcode_accday_end = EndOfMonth (31, juga utk Feb)`,
     `pcode_accday_start=1`, `fl_accountingperiode_start = periode_code` (atau dari tahun sebelumnya bila Jan dan tahun
     sebelumnya punya hari > lastday), `fl_accountingyear_start = tahun`.
   - `SetStartEndYearLimit()` (`:819-834`): `pcode_accper_end = EndOfYear (12)`, `pcode_accper_start = 1`,
     `fl_accountingyear_start = tahun` (kecuali tahun sebelumnya punya bulan > is_lastyearperiode).
   - `fl_current_periode` **tidak pernah diisi** (dev: NULL di semua tahun).
3. Hari libur tambahan (`uipNoData`): per baris → `accountingday.isworkday='F'`, `periode_status='C'`; error
   "Tanggal d-m-yyyy tidak tersedia." bila tidak ada (`:65-84`).
4. Buat `BudgetPeriod` (`:86-100`): tahun `PeriodValue=tahun, IsOpen='T', PeriodName=str(tahun)`; 12 anak
   `ParentPeriodId = PeriodId tahun, IsOpen='T'`.
   **BUG #1**: `MonthPeriodValue = i + 1` memakai `i` sisa loop hari libur (`:95`) → semua 12 bulan bernilai sama
   (= jumlah hari libur + 1). **Terverifikasi di dev**: `transaction.budgetperiod` tahun 2025/2026/2027 masing-masing
   punya 12 anak dengan `periodvalue = 1`. **BUG #2**: `oPeriodYear.PeriodName = "%s - %s"` (`:100`) menimpa nama tahun,
   bukan nama bulan → `periodname` anak kosong (dev: NULL). Implementasi baru harus memakai `idx + 1` dan mengisi
   nama bulan; data lama perlu keputusan perbaikan (lihat Pertanyaan Terbuka).
5. Commit. Otorisasi legacy (`kode_entri='TRANS001'`, `id_peran='SPVADM'`, `tipe_key=1`, `key_string=periode_code`,
   `nama_tabel='AccountingYear'`) **dikomentari** (`:109-127`) → tidak ada maker-checker.

Fakta dev: semua `accountingday` 2023–2028 `isworkday='T'` (0 hari libur, padahal 104–106 Sabtu/Minggu per tahun) →
tahun-tahun ini dibuat dengan HariLibur bukan 5/6 atau lewat jalur lain (migrasi). Hari libur nasional tak pernah ditandai.

### 3.2 Buat Tahun multi (future/past) — `scripts/master/ProcessNewMultiAccountingYear.py` (tidak terjangkau)
Loop StartYear..EndYear, sama seperti 3.1 langkah 1-3 (tanpa BudgetPeriod), lalu `UpdateYearFirstPeriod()` bila ada
tahun berikutnya (`:56-58`) — fungsi itu sendiri rusak (`startPeriodeCandidate` belum didefinisikan,
`accountingapi.py:991-1012`). Script mengimpor dari path `ibank/accounting/...` (`:2-4`) → kemungkinan tidak jalan di
deploy ini. **Jangan dimigrasi sebagai aksi terpisah**; cukup izinkan Buat Tahun satu per satu (+ opsional "tahun sebelumnya").

### 3.3 TUTUP BUKU (jalur nyata) — `Tools/L_CloseDay` → `BatchProcess.CloseDay`
ENTRY: `L:scripts/Tools/L_CloseDay.py:24-38 DAFScriptMain` (satu transaksi DB) → `Main` (`:8-22`):
- Validasi: `LastCloseDate >= ProcessDate` → "Tanggal proses harus lebih besar dari tanggal tutup buku terakhir" (`:12-13`);
  `ProcessDate > Now()` → "Tanggal proses tidak boleh lebih besar dari tanggal hari ini" (`:15-16`).
- `BPHelper.DoExecute("CLOSEDAY", {param_date: ProcessDate})` (`L:script_modules/BatchProcess.py:19-30`) → jalankan langkah
  `bpscenariostep` aktif berurutan (`:39-55`). **Dev**: step 1 `BatchProcess.Depreciation` `isenabled='F'`,
  step 2 `BatchProcess.CloseDay` `isenabled='T'`. (Catatan: `GetObject('BPScenarioStep', resSQL.BPScriptId)` memakai
  id script sebagai id step — kebetulan cocok.)
- `L:scripts/BatchProcess/CloseDay.py:16-18 DoProcess` → `DoProcessCloseDay(config, ProcessDate)` (`:27-71`):

| Urut | Fungsi (file:baris) | SQL / efek persis |
|---|---|---|
| 0 | `PeriodHelper.GetToday()` (`accounting_period.py:15-33`) | `oToday` = accountingday `periode_status='A'` (hari aktif = awal rentang) ; `oProcessDate` = accountingday tanggal proses (akhir rentang, inklusif) |
| 1 | `prepareAccountInstance` (`:77-94`) | `UPDATE accountinstance SET balance_sign=-1` utk akun tipe A/X yang `balance_sign IS NULL`; `=1` utk L/E/I |
| 2 | `checkJournalPosted` (`:96-134`) | (a) `count(*) journal WHERE journal_date = oToday AND is_posted<>'T'` > 0 → "journal post status checking failed" (**hanya hari pertama**, bukan seluruh rentang); (b) transaksi `actualdate ∈ [oToday, ProcessDate]`, `coalesce(flag_omit_journal,'F')<>'T'` yang tidak punya jurnal di rentang → "Masih ada transaksi yg belum berhasil dijurnal, cek di menu 'List Transaksi Gagal Jurnal'" |
| 3 | `checkCPAParticipant` (`:136-153`) | jurnal tgl `oToday` (hanya hari pertama) dgn akun tipe I/X yang `accountinstance.fl_cpa_accountinstance IS NULL` → "cpa participant checking failed" |
| 4 | `insertDailyBalance` (`:174-227`) | INSERT `dailybalance` per `(journalitem.accountinstance_id, journal_date)` utk `journal_date ∈ [oToday, ProcessDate]`: `dailybalance_id=nextval(seq_dailybalance)`, `fl_accountingyear/fl_accountingperiode/periode_code` dari accountingday, `debit=Σamount_debit`, `debit_ekuiv=Σamount_debit*nilai_kurs`, `credit…`, `balance = Σ(credit−debit)*balance_sign`, `balance_ekuiv` idem ×nilai_kurs, **`balancecumulative = accountinstance.balance + SUM(balance) OVER (PARTITION BY ai ORDER BY date)`**, `balance_ratarata=0`, `balance_harilalu=0`, `trial_balance=balance`. JOIN **INNER** ke accountinstance via `journalitem.accountinstance_id`. Tidak menyaring `is_posted`. |
| 5 | `updateDailyBalance` (`:228-249`) | `UPDATE dailybalance SET trial_balance=balancecumulative, balance_harilalu=balancecumulative−balance (+ekuiv) WHERE datevalue ∈ [oToday, ProcessDate]` |
| 6 | `insertCPADailyBalance` (`:251-328`) | INSERT `dailybalance` utk `ai.fl_cpa_accountinstance` (akun Saldo Dana 310xxx) per tanggal: `balance = Σ(d1.balance × ai.balance_sign)` dari baris I/X hari itu, `balancecumulative = aicpa.balance + SUM OVER`, lalu UPDATE trial_balance/harilalu seperti langkah 5. **Bug laten**: bila akun CPA juga punya jurnal langsung di tanggal yang sama → dua baris `(ai,date)`, kumulatif keduanya salah. Dev: 0 jurnal langsung ke akun CPA sejak 2024 → aman saat ini, tapi implementasi baru harus menggabungkan. |
| 7 | `updateAccountInstance(oProcessDate)` (`:422-512`) | `DELETE FROM snapshot_accountinstance`; INSERT snapshot dari dailybalance terakhir `<= ProcessDate` per accountinstance (LEFT JOIN, null→0); `UPDATE accountinstance SET dailybalance_id, dailyprojectbalance_id=NULL, periodebalance_id=NULL, periodeprojectbalance_id=NULL, balance=balancecumulative, balance_ekuiv, balance_harilalu(+ekuiv), balance_ratarata(+ekuiv), trial_balance(+ekuiv)` |
| 8 | `periodHelper.SetActiveDay(oProcessDate.NextWorkDay().GetDate())` (`accounting_period.py:62-129`, `NextDay/NextWorkDay` `:194-225`) | hari kerja berikutnya setelah ProcessDate (raise "Tidak ada hari berikutnya!" bila tahun berikut belum dibuat; raise "Tanggal yang dipilih bukan hari kerja" bila isworkday='F'). Lalu: `accountingday SET 'C' WHERE datevalue < today'`; `SET 'O' WHERE datevalue > today' AND isworkday='T'` (hari libur masa depan tidak disentuh); `SET 'A' WHERE datevalue = today'`; `accountingperiode SET 'C'` utk `tahun*12+bulan < X`, `'O'` utk `> X`, `'A'` utk bulan aktif; `accountingyear SET 'C'` utk `< tahun`, `'O'` utk `> tahun`, `'A'` utk tahun aktif |

- Pergantian bulan/tahun **otomatis** lewat langkah 8 (tidak ada proses tutup bulan/tahun terpisah, tidak ada `periodebalance`).
- `dailyprojectbalance` tidak dibuat (`createProjectDailyBalance` dikomentari, `:60`). Dev: tabel kosong.
- Saldo rata-rata (`balance_ratarata`) **tidak dihitung** (selalu 0) di jalur ini.
- Tidak ada penguncian terhadap proses paralel; tidak ada log audit selain console.
- Satu transaksi DB untuk seluruh rentang (bisa ratusan hari).

### 3.4 BackDate (buka ulang hari) — `Tools/L_BackDate` → `BatchProcess.BackDate` → `scripts/accounting/BackDate.py:doProcess`
Validasi (`L:scripts/Tools/L_BackDate.py:8-11`): `ProcessDate <= LastCloseDate` ("Tanggal buka harus lebih kecil atau sama
dengan tanggal tutup buku terakhir"), `ProcessDate <= Now()`. Langkah (`BackDate.py:95-174`), snapshot = ProcessDate − 1:
1. `DELETE snapshot_accountinstance`; INSERT snapshot dari dailybalance terakhir `<= ProcessDate−1`; UPDATE accountinstance (sama seperti 3.3 langkah 7).
2. `DELETE dailybalance WHERE datevalue > ProcessDate−1`; `DELETE dailyprojectbalance` idem.
3. `accountingday SET 'O' WHERE ((status='C' AND isworkday='T') OR status='A') AND datevalue > ProcessDate`; `SET 'A' WHERE datevalue = ProcessDate`.
4. `accountingperiode SET 'O'` bulan setelahnya / tahun > ; `'A'` bulan proses. `accountingyear SET 'O' > tahun`, `'A' = tahun`.
   (Bulan/tahun **sebelum** ProcessDate tidak disentuh.)
Tidak menyentuh jurnal. Tidak ada cek hari kerja pada ProcessDate.

### 3.5 "Buka && Aktifkan" hari — `scripts/master/Activate.py` (terpasang, tanpa AllowedGroups)
Cek `AccountingDay.CheckReadyToActivate` (`accountingapi.py:1402-1408`): harus ≤ hari aktif sekarang, belum aktif,
hari kerja, tidak ada hari aktif sebelumnya. Lalu (`Activate.py:255-328`) set rentang hari `O`, hari target `A`,
tutup hari sebelumnya, buka/aktifkan bulan & tahun, hapus periodebalance/dailybalance/project ≥ tanggal, set ulang
pointer accountinstance. **Memakai sintaks MSSQL** (`delete periodebalance from ...` `:135-141`, `select top 1` `:172-205`)
dan `UPDATE accountingperiode ... FROM accountingperiode, accountingday` (`:96-132`, di PG = self-join tak berkorelasi →
mengubah SEMUA baris) → di PostgreSQL gagal dan rollback. Fungsinya duplikat BackDate. **Jangan dimigrasi** (pakai BackDate).

### 3.6 Refresh Periode Aktif — `scripts/master/RefreshDate.py`
`SELECT DateValue FROM AccountingDay WHERE Periode_Status='A'`, kembalikan `-1` bila tidak ada. Read-only. Sudah tercakup
tahap 1 (`get_active_day`). Tidak perlu aksi tulis.

### 3.7 Hapus Tahun Terakhir — `scripts/master/delete accyear.py` (tombol tersembunyi; juga `pAccountingYear_query.py:DeleteClick` yang tidak ada di .mnu)
1. `max(periode_code)` dari AccountingYear; tidak ada → "Tahun terakhir tidak ditemukan." (`:6-12`)
2. Status `A` → "Tahun terakhir berstatus aktif." (`:18-19`) (tahun `C` lolos — tidak dicek)
3. `count(journal_no) FROM Journal WHERE fl_accountingyear = tahun` > 0 → "Tahun telah digunakan oleh salah satu jurnal." (`:24-31`)
   (catatan: jurnal aplikasi baru tidak mengisi `fl_accountingyear` → cek ini **bolong** untuk data baru; harus cek `journal_date` juga.)
4. `DELETE accountingday`, `DELETE accountingperiode`, `DELETE accountingyear` untuk tahun tsb (`:33-39`). **BudgetPeriod tidak dihapus** (yatim).

### 3.8 Hapus hari — `scripts/master/delete accday.py` (tidak ada di .mnu) — tolak status `A`, lalu DELETE. Jangan dimigrasi.

### 3.9 Kode mati / darurat (dokumentasi saja)
| Script | Kenapa tidak dipakai |
|---|---|
| `scripts/master/CloseActive.py` (DAFScriptMain `:751-936`) | Dipanggil hanya dari tombol `bClose` (Visible=false) dan `scripts/BP/L_DayClosing.py` (tidak terdaftar di `bpscript`). Satu hari per jalan, ORM per baris, CheckAccountingPeriode/Year dikomentari (`:878-891`), memakai file `sqlscripts\*.sql` dengan path Windows. Return `returndate='akhir tahun'` memicu Buat Tahun + ClosingYear di UI. |
| `scripts/master/CloseActive2.py` | "DAILY CLOSING DARURAT, HANYA DIGUNAKAN UNTUK KOREKSI DATA AKUNTING" (`:4`), memproses hari berstatus **`B`** (status koreksi), dipanggil `scripts/BP/L_DayClosing2.py`. Tidak ada di bpscenario. |
| `scripts/master/CloseCurrent.py` | Dipanggil `pAccountingDay.py:CloseClick`, yang tidak ada di `.mnu`. |
| `scripts/master/ClosingYear.py` | Dari tombol tersembunyi; impor dari path `ibank/...` (`:2-8`); butuh `periodebalance` (0 baris) dan `cpalpamapping` (0 baris); jurnal `journal_type='GL'`, `description='Proses menjurnal tutup akhir tahun'`, cabang = cabang user, tanggal = hari aktif; cek balance dinonaktifkan (`:199-208`) → bila tak balance hanya `journal_state='I'`. |
| `accountingapi.AccountingYear.CloseActivePeriode` (`:1072-1093`) / `__ActivateNextPeriode` (`:1028-1061`) | Hanya dari `scripts/accounting/S_CloseActivePeriode.py` (tidak dirujuk di menu/dialog). Butuh `fl_current_periode` (NULL di dev), tabel `AccountingBalance` (tidak ada), `accountinterface` CPA/LPA (kosong). Bug: `obj.periode_status='C'` lalu `='A'` pada objek yang sama (`:1047-1048`). `rePostAccount` memindah `journalitem.fl_posting_account` CPA→LPA. |
| `AccumulateLPABal/ResetCPABal/AdjustCPA_LPA_Bal` (`:297-339`) | Tak ada pemanggil; tabel `AccountingInstance` (typo). |

---

## 4. SCHEMA DB (tabel aktif, schema `transaction`)

ENTITIES (struktur dari `\d` di dev):
- `accountingyear` PK(`periode_code` varchar4) — `description`, `periode_status`, `fl_current_periode` int (selalu NULL),
  `pcode_accper_end` int (=12), `pcode_accper_start` int (=1), `fl_accountingyear_start` varchar4 (=tahun).
- `accountingperiode` PK(`fl_accountingyear`, `periode_code`) — `description` ("Januari 2026"), `periode_status`,
  `is_lastyearperiode` T/F, `pcode_accday_end` (=31 utk semua bulan), `pcode_accday_start` (=1),
  `fl_accountingperiode_start` (= periode_code), `fl_accountingyear_start` (= tahun).
- `accountingday` PK(`periode_code`, `fl_accountingperiode`, `fl_accountingyear`) — `description` ("1 Januari 2026"),
  `periode_status`, `islastperiod` T/F, `datevalue` timestamp(6) 00:00, `isworkday` T/F. **Tanpa index pada `datevalue`/`periode_status`.**
- `dailybalance` — `dailybalance_id` (seq `seq_dailybalance`), `accountinstance_id`, `datevalue`, `fl_accountingyear`,
  `fl_accountingperiode`, `periode_code`, `debit(_ekuiv)`, `credit(_ekuiv)`, `balance(_ekuiv)`, `balancecumulative(_ekuiv)`,
  `balance_ratarata(_ekuiv)`, `balance_harilalu(_ekuiv)`, `trial_balance(_ekuiv)`.
  Dev: 27.009 baris, 2023 (1 hari, 52 baris), 2024 (366 hari), 2025 (365 hari); `max(datevalue)=2025-12-31`; tidak ada duplikat `(ai,date)`.
- `accountinstance` — `balance(_ekuiv)`, `balance_harilalu`, `balance_ratarata`, `trial_balance`, `balance_sign`,
  `dailybalance_id`, `periodebalance_id`, `dailyprojectbalance_id`, `periodeprojectbalance_id`, `fl_cpa_accountinstance`.
  Dev: 1.845 instance; `balance` = `balancecumulative` dailybalance terakhir untuk semua (0 selisih); `balance_sign` terisi semua.
- `snapshot_accountinstance` (1.845 baris, tabel kerja), `periodebalance` (0 baris), `dailyprojectbalance` (kosong),
  `bpscenario/bpscenariostep/bpscript` (konfigurasi batch), `budgetperiod`, `parameter` (`EndOfMonth=31`, `EndOfYear=12`,
  `Back Date Limit=365`), `accountinterface` (0 baris), `cpalpamapping` (0 baris).

RELASI:
- `accountingperiode.fl_accountingyear → accountingyear.periode_code`
- `accountingday.(fl_accountingyear, fl_accountingperiode) → accountingperiode`
- `dailybalance.accountinstance_id → accountinstance`; `dailybalance.(fl_accountingyear, fl_accountingperiode, periode_code) → accountingday`
- `accountinstance.fl_cpa_accountinstance → accountinstance` (I/X → Saldo Dana). Dev: semua 135 akun I dan 1.095 akun X
  punya CPA; target CPA: 310101 Zakat Maal, 310102 Zakat Fitrah, 310103 Zakat Profesi, 310104 Zakat Perusahaan,
  310201 Infaq Terikat, 310202 Infaq Tidak Terikat, 310301 Saldo Dana Amil.
- `journalitem.accountinstance_id → accountinstance` (kunci agregasi dailybalance).
- `budgetperiod.parentperiodid → budgetperiod.periodid` (dibuat saat Buat Tahun).

---

## 5. PEMETAAN KE APLIKASI BARU (paling penting)

### 5.1 Siapa membaca / menulis apa

| Objek | Ditulis aplikasi baru? | Dibaca aplikasi baru? |
|---|---|---|
| `accountingyear/periode/day` | Tidak (tahap 1 read-only `A:api-python/app/modules/finance/master/accounting_period/service.py`). Hanya `finance/upload/hc_zis/commit.py:491-495` meng-UPDATE `journal.fl_accountingperiode/fl_accountingyear` saat ganti tanggal. | `generalaffair/assets/repo.py:755-779` (hari aktif + tahun) untuk `gl_posting.py`; tahap-1 halaman Periode Akuntansi. |
| `dailybalance` | **Tidak ada penulis** di apps_zakat/infra. | report-api: Trial Balance (`service.py:514-597`), Neraca (`:695-717`), Arus Kas saldo awal `_balancesum_balance` (`:829-854`), Buku Besar saldo awal `_gl_opening` (`:961-984`); view `I:migrations/dwh/v_daily_balance.sql`. |
| `accountinstance.balance*` | Tidak. | Tidak langsung (report pakai dailybalance). |
| `periodebalance`, `dailyprojectbalance`, `snapshot_accountinstance` | Tidak. | Tidak. |
| `financialaccount.balance` (saldo rekening kas/bank) | **Ya, real-time** saat posting (`fund_collection/service.py:167,202`, `fund_distribution/service.py:165,199`, dll.) | Laporan kas memakai `dwh.v_cash_mutation` (transaksi) — **tidak** bergantung tutup buku. |
| Laporan berbasis jurnal langsung (Jurnal Harian, Perubahan Dana, Penghimpunan/Penyaluran, Buku Besar mutasi) | — | `journal`/`journalitem` langsung, tidak bergantung tutup buku. |

### 5.2 Pengecekan periode saat posting di aplikasi baru
- **Hanya** `A:api-python/app/modules/generalaffair/assets/gl_posting.py:9-41 validate_period`:
  tolak bila `tx_date <= hari_aktif − 1` ("Periode tanggal ... sudah tutup buku"), bila tahun tidak ada, bila tahun `C`.
  Bedanya dengan legacy `PeriodHelper.CheckDatePermit` (`L:script_modules/accounting_period.py:35-46`): legacy menolak
  tanggal yang tidak ada di `accountingday` **dan** hari berstatus selain A/O (mis. hari libur `C` di masa depan);
  gl_posting mengizinkan hari libur dan tanggal masa depan tanpa cek accountingday. Juga `gl_posting` mengisi
  `journal.periode_code/fl_accountingperiode/fl_accountingyear` dari **hari aktif**, bukan dari `tx_date` (`:202-231`) → salah bila tx_date ≠ hari aktif.
- **Semua posting keuangan lain** (`finance/transaction/{fund_collection,fund_distribution,general,amil_income,
  amil_expense,cash_advance_settlement,inter_account_transfer,receivable}`, `_shared/commit.py`,
  `upload/{zis_multi_bank,hc_zis}`, `inquiry/transaction_history`) **tidak mengecek periode sama sekali**, dan tidak
  mengisi `journal.fl_accountingyear/periode`. Legacy memanggil `CheckDatePermit` di `Transaction.GetBatchUser`
  (`L:script_modules/Transaction.py:68-69`), `transaction_handler.py:90`, `Transaction/Batch.py:81`, upload penghimpunan.

### 5.3 Data dev saat ini
- Hari aktif 2026-01-01 (A); 2023–2025 C; 2026 sisa O; 2027–2028 O; 0 hari libur.
- `dailybalance` s.d. 2025-12-31; jurnal 2026: 172.271 item (Jan–Okt ±8–13 rb jurnal/bln, Nov 24 jurnal), semuanya
  `is_posted='T'`, `accountinstance_id` & `nilai_kurs` terisi (berasal dari legacy), 0 akun I/X tanpa CPA.
- 62 transaksi 2026 (`flag_omit_journal<>'T'`) tanpa `journalno` → cek legacy langkah 2(b) **akan menolak** tutup
  buku sampai diselesaikan/ditandai omit.
- Submission otorisasi terbuka: 3 PENDING (`donor_corporate`, `ga_asset_depreciation`, `ga_asset_mutation`).
- `batchupload` semua `A`.

### 5.4 Langkah CloseDay: masih perlu vs tidak relevan

| Langkah legacy | Keputusan | Alasan |
|---|---|---|
| `prepareAccountInstance` (isi balance_sign NULL) | **Perlu** (idempoten, murah) | dailybalance & report memakai `balance_sign`. Akun/instance baru dari aplikasi baru bisa NULL. |
| `checkJournalPosted` (a) jurnal belum posting | **Perlu, untuk seluruh rentang** (legacy hanya hari pertama) | aplikasi baru selalu `is_posted='T'`, tapi jaga-jaga. |
| `checkJournalPosted` (b) transaksi tanpa jurnal | **Perlu** | 62 kasus di dev. |
| `checkCPAParticipant` | **Perlu, seluruh rentang** | akun I/X baru tanpa CPA → saldo dana tak terakumulasi. |
| **Baru**: cek `journalitem.accountinstance_id IS NULL` / `nilai_kurs IS NULL` di rentang | **WAJIB ditambah** | posting aplikasi baru tidak mengisinya (§0.4). Tanpa ini saldo hilang diam-diam. Pilihan: (1) perbaiki semua INSERT journalitem agar mengisi `accountinstance_id` (lookup `accountinstance` by `account_code, branch_code, currency_code='IDR'`) dan `nilai_kurs=1`, + backfill; atau (2) close-day me-resolve accountinstance via `fl_account + branch_code` (lebih rapuh). Rekomendasi: (1). |
| **Baru**: cek submission otorisasi `PENDING/PROCESSING` & batch upload `P/Q` bertanggal ≤ ProcessDate | **WAJIB ditambah** | aplikasi baru memposting saat approve; bila hari sudah ditutup, jurnal masuk ke hari tertutup → dailybalance basi. |
| `insertDailyBalance` + `updateDailyBalance` | **Perlu** (port SQL set-based, `CAST` bukan `::`) | sumber TB/Neraca/Arus Kas/Buku Besar. |
| `insertCPADailyBalance` | **Perlu**, perbaiki agar menggabung dengan jurnal langsung ke akun CPA (hindari duplikat `(ai,date)`) | Saldo Dana 310xxx di Neraca. |
| `updateAccountInstance` (snapshot → accountinstance) | **Perlu** | `insertDailyBalance` berikutnya memakai `accountinstance.balance` sebagai saldo pembuka. Bisa diganti CTE langsung tanpa tabel snapshot, tetapi hasil kolom harus sama. |
| `SetActiveDay(NextWorkDay)` | **Perlu** | status A/O/C dipakai `gl_posting.validate_period` dan halaman tahap 1. |
| Depresiasi (step 1 bpscenario, `isenabled='F'`) | **Tidak** | dinonaktifkan; depresiasi aset sudah di modul `generalaffair/assets`. |
| `dailyprojectbalance`, `periodebalance`, saldo rata-rata | **Tidak relevan** | tidak dibuat legacy aktif / tidak dibaca report baru. |
| ClosingYear / CPA→LPA / CloseActivePeriode | **Tidak relevan** | lihat §0.6, §3.9. |
| BPScenario framework | **Tidak dimigrasi** | ganti dengan service Python biasa. |

### 5.5 Risiko bila hari dev "dikejar" 2026-01-01 → hari ini (≈341 hari)

| Risiko | Kondisi pemicu | Dampak | Mitigasi |
|---|---|---|---|
| **Saldo hilang** | ada `journalitem` aplikasi baru (accountinstance_id NULL) di rentang | dailybalance & accountinstance kurang; Neraca tidak balance | precheck NULL (gagal keras) + perbaiki posting/backfill dulu |
| **Hitung ganda TB** | TB `end >= today` setelah dailybalance terisi | debit/kredit & saldo akhir dobel utk tanggal yang sudah ditutup (sudah terjadi sekarang utk rentang yang menyentuh ≤ 2025-12-31) | ubah `trial_balance`: fallback jurnal hanya utk `journal_date > last_closed_date` (= max dailybalance atau hari aktif −1), dan mutasi dailybalance hanya s.d. last_closed_date |
| **Posting ganda dailybalance** | dua proses tutup buku berjalan bersamaan / retry setelah sukses parsial | baris `(ai,date)` ganda, kumulatif salah | advisory lock (`pg_advisory_xact_lock`), precheck "belum ada dailybalance di rentang", transaksi per chunk + guard `datevalue > max(datevalue)` |
| Posting ke hari yang sudah ditutup | posting baru tidak cek periode (§5.2) / submission PENDING di-approve belakangan | jurnal tidak masuk dailybalance → Neraca/TB salah | tambahkan cek periode ala `CheckDatePermit` di semua posting (atau di `_shared` commit) **sebelum** tutup buku diaktifkan; precheck submission |
| Transaksi tanpa jurnal | 62 baris di dev | tutup buku ditolak (parity) | sediakan laporan daftar transaksi gagal jurnal / keputusan user |
| Hari libur tak pernah ditandai | semua `isworkday='T'` | hari aktif bisa jatuh di Sabtu/Minggu; tidak salah secara saldo | opsional: aksi tandai libur sebelum mengejar |
| Ukuran transaksi | ±172 rb journalitem, ±40 baris dailybalance/hari (2025: 14.085/365) → ±14 rb baris baru | ringan untuk SQL set-based, tapi transaksi tunggal 341 hari menahan lock lama | proses per **bulan** (chunk) di BackgroundTask, tiap chunk satu transaksi, progres tercatat |
| Lintas tahun | menutup s.d. 31-12 → NextWorkDay di tahun berikut | gagal bila tahun berikut belum dibuat | precheck tahun berikut ada (2027 ada) |
| Zona waktu | `ProcessDate <= today` | server UTC vs WIB bisa salah 1 hari | pakai `Asia/Jakarta` |
| ekuiv NULL | `nilai_kurs` NULL | `*_ekuiv` NULL → Buku Besar saldo awal (pakai `balancecumulative_ekuiv`) & Arus Kas saldo awal salah | `COALESCE(nilai_kurs,1)` + perbaikan posting |

---

## 6. DESAIN tahap 2 (usulan) — maker-checker via `otorisasi.submission`

### 6.1 Entity type baru
| entity_type | Aksi | Dispatcher (usulan) | result_entity_id |
|---|---|---|---|
| `accounting_year_create` | Buat tahun (+ hari libur awal, + BudgetPeriod yang benar) | `accounting_period/service.create_year_from_payload` | `int(periode_code)` |
| `accounting_day_update` | Tandai libur / hari kerja + keterangan (hanya hari > hari aktif) | `update_day_from_payload` | id run / `yyyymmdd` |
| `accounting_period_update` | Ganti akhir tahun (`is_lastyearperiode`) + keterangan | `update_period_from_payload` | `yyyy*100+mm` |
| `accounting_close_day` | Tutup buku rentang `[hari_aktif, process_date]` | `close_days_from_payload` (BackgroundTasks, chunk per bulan) | id baris `accounting_close_run` |
| `accounting_backdate` *(tahap ditunda, lihat §6.3)* | Buka ulang ke tanggal X | `backdate_from_payload` | id run |
| `accounting_year_delete` *(opsional)* | Hapus tahun terakhir (status O, tanpa jurnal by `journal_date` maupun `fl_accountingyear`, tanpa anggaran terpakai) | `delete_year_from_payload` | `int(periode_code)` |

Daftarkan di `A:api-python/app/modules/finance/monitoring/authorization/service.py:_register_defaults()`, seed
`otorisasi.entity_config` (mziss_laz[_dev]) **tanpa limit nominal** (selalu PENDING; jangan auto-AUTHORIZED walau ≤ limit),
renderer payload di `web-vue/.../components/authorization/payload/`, dan `_ENTITY_MENU` BFF.
RBAC: submit = sub-key `finance.parameter.accounting_period.{create_year,edit_day,edit_period,close_day}`
(peran: buat/edit = `ADM`; tutup buku = `ADM;SPVACC` sesuai legacy); approve = `finance.monitoring.authorization` edit,
dengan aturan **approver ≠ maker** (legacy tidak punya kontrol ini — wajib ditambah, checklist A3/B6).

### 6.2 Tutup buku: batch + BackgroundTasks + idempotensi
- Payload: `{ "from_date": hari_aktif (ISO), "process_date": ISO, "expected_active_date": ISO }` — dispatcher menolak bila
  hari aktif saat eksekusi ≠ `expected_active_date` (mencegah approve basi / approve dua kali).
- Tabel baru `transaction.accounting_close_run` (atau `otorisasi`-side): `id`, `submission_id UNIQUE`, `from_date`,
  `process_date`, `last_done_date`, `status (RUNNING/DONE/FAILED)`, `error`, `started_at`, `heartbeat_at`, `inputer_id`,
  `approver_id`. Migrasi via nuwis-db-migrator.
- Eksekusi: `pg_advisory_xact_lock(<konstanta close-day>)` per chunk; chunk = satu bulan kalender (atau ≤ 31 hari);
  tiap chunk: precheck (§5.4) → INSERT dailybalance (guard `NOT EXISTS (ai,date)` & `datevalue > last_done_date`) → CPA →
  sinkron accountinstance → update `last_done_date` (+ `SetActiveDay` hanya di chunk terakhir, atau per chunk agar
  bisa dilanjutkan). Gagal di tengah → run `FAILED`, submission kembali `PENDING` + `dispatch_error`; approve ulang
  **melanjutkan** dari `last_done_date+1` (pola sama dengan batch upload `'F'`).
- Untuk satu hari biasa jalur sama (rentang 1 hari) — tidak perlu dua implementasi.

### 6.3 Klasifikasi cakupan
**(a) Wajib parity**
1. Tutup Buku rentang (jalur `BatchProcess/CloseDay.py`) + semua precheck §5.4 (termasuk yang baru) + `SetActiveDay`.
2. Perbaikan report-api Trial Balance (anti hitung ganda) — rilis bersamaan.
3. Perbaikan posting agar `journalitem.accountinstance_id` + `nilai_kurs` terisi (+ backfill) — **prasyarat** (1).
4. Cek periode pada semua posting keuangan (`CheckDatePermit` setara) — prasyarat agar hari tertutup benar-benar terkunci.
5. Buat Tahun (satu tahun, default `max+1`; HariLibur default Sabtu/Minggu **dapat dimatikan** karena data existing tidak
   memakainya; daftar hari libur tambahan; BudgetPeriod 12 bulan **dengan nilai bulan benar**; field persis §8).
6. Koreksi hari: tandai libur / hari kerja + keterangan, hanya untuk hari **> hari aktif** dan tanpa jurnal di tanggal itu.

**(b) Bisa ditunda**
- BackDate (buka ulang) — berisiko tinggi (menghapus dailybalance, mengubah saldo accountinstance); butuh SPVACC + otorisasi
  + audit; tunda sampai tutup buku stabil.
- Koreksi bulan (`is_lastyearperiode`) — tidak pernah dipakai (semua akhir tahun = Des); dapat ditunda.
- Hapus tahun terakhir (tombol legacy tersembunyi).
- Halaman progres run tutup buku / riwayat run.
- Perbaikan data BudgetPeriod lama (`periodvalue=1`) — keputusan user.

**(c) Jangan dimigrasi**
- `CloseActive.py`, `CloseActive2.py` (status `B`), `CloseCurrent.py`, `ClosingYear.py`, `CloseActivePeriode`,
  `AccumulateLPABal/ResetCPABal`, `Activate.py` ("Buka && Aktifkan", rusak di PG), Buat Tahun multi future/past,
  `AccountingDay_New`, `AccountingPeriode_New`, `delete accday`, BPScenario framework, Generate Daily Balance (HIDDEN),
  `periodebalance`/`dailyprojectbalance`/saldo rata-rata.

---

## 7. DISCRIMINATORS & nilai status (KRITIS)

| Kolom | Nilai | Arti |
|---|---|---|
| `accountingyear/accountingperiode/accountingday.periode_status` | `'O'` | Open / tersedia (masa depan; posting diizinkan legacy `CheckDatePermit`) |
| | `'A'` | Aktif — tepat **satu** hari, **satu** bulan, **satu** tahun |
| | `'C'` | Closed — sudah tutup buku, **atau hari libur** (AfterApplyNewRow & tandai libur menaruh `C` pada hari libur masa depan) |
| | `'B'` | Status koreksi darurat (hanya `CloseActive2.py`); tidak ada di dev — jangan dipakai |
| `accountingday.isworkday` | `'T'`/`'F'` | Hari kerja / libur. Hari aktif harus `'T'` (`SetActiveDay` raise). `NextWorkDay` melewati `'F'`. `SetActiveDay` membuka (`O`) hanya hari `'T'` masa depan. |
| `accountingday.islastperiod` | `'T'` | hari terakhir bulan (tgl == EndOfMonth, atau tgl terakhir kalender bila < EndOfMonth). `NextDay` pakai ini untuk loncat bulan. |
| `accountingperiode.is_lastyearperiode` | `'T'` | bulan akhir tahun (= EndOfYear, 12). `NextDay` pakai untuk loncat tahun. Tepat satu per tahun. |
| `account.account_type` | `A,X` → `balance_sign=-1`; `L,E,I` → `+1` | arah saldo (`CloseDay.py:77-94`); dailybalance `balance=(credit−debit)*balance_sign` |
| `account.account_type in ('I','X')` | wajib `accountinstance.fl_cpa_accountinstance` | target CPA = akun 310xxx Saldo Dana |
| `journal.is_posted` | `'T'` | syarat tutup buku |
| `transaction.flag_omit_journal` | `'T'` | transaksi dikecualikan dari cek "belum dijurnal" |
| `bpscenario.bpscenariocode` | `'CLOSEDAY'`, `'BACKDATE'` | legacy batch (tidak dimigrasi) |
| `parameter.parametercode` | `EndOfMonth=31`, `EndOfYear=12`, `Back Date Limit=365` | dipakai Buat Tahun / backdate check (CheckBackDate tidak aktif) |

---

## 8. Field yang WAJIB diisi saat INSERT tahun baru (parity dengan data dev)

`transaction.accountingyear`:
| kolom | nilai |
|---|---|
| periode_code | `'YYYY'` |
| description | input user (boleh NULL; dev kosong) |
| periode_status | `'O'` |
| fl_current_periode | NULL (legacy tidak pernah mengisi) |
| pcode_accper_start | `1` |
| pcode_accper_end | `EndOfYear` (12) |
| fl_accountingyear_start | `'YYYY'` |

`transaction.accountingperiode` (12 baris):
| kolom | nilai |
|---|---|
| fl_accountingyear | `'YYYY'` |
| periode_code | 1..12 |
| description | `'{Januari..Desember} YYYY'` (nama Indonesia) |
| periode_status | `'O'` |
| is_lastyearperiode | `'T'` jika periode_code = EndOfYear, else `'F'` |
| pcode_accday_start | `1` |
| pcode_accday_end | `EndOfMonth` (31) — **juga untuk Feb/30-hari** (parity dev) |
| fl_accountingperiode_start | = periode_code |
| fl_accountingyear_start | `'YYYY'` |

`transaction.accountingday` (365/366 baris):
| kolom | nilai |
|---|---|
| fl_accountingyear / fl_accountingperiode / periode_code | tahun / bulan / tanggal |
| datevalue | `YYYY-MM-DD 00:00:00` |
| description | `'{d} {NamaBulan} YYYY'` (tanpa nol di depan) |
| periode_status | `'O'`; hari libur → `'C'` |
| isworkday | `'T'`; hari libur (dayoff/daftar libur) → `'F'` |
| islastperiod | `'T'` bila tgl = EndOfMonth atau tgl terakhir kalender (< EndOfMonth); else `'F'` |

`transaction.budgetperiod`: 1 baris tahun (`periodvalue=YYYY`, `periodname='YYYY'`, `isopen='T'`, `parentperiodid NULL`) +
12 anak (`periodvalue=1..12` ← **perbaiki bug legacy**, `periodname='{m} - YYYY'`, `isopen='T'`, `parentperiodid`=id tahun).
Cek dulu skema & pemakai `budgetperiod` di modul anggaran (commit 903f9b11 "Periode Anggaran ... jumlah bulan tidak tampil")
sebelum menentukan format `periodname` — **jangan tebak**, konfirmasi dengan modul Periode Anggaran.

Validasi baru (legacy tidak punya): tahun belum ada; tahun = `max+1` (atau `min−1` bila "tahun sebelumnya" diizinkan); tahun
tidak terlalu jauh (mis. ≤ tahun berjalan + 2).

---

## 9. KEAMANAN (checklist nuwis-skill-security-review)

| Kontrol | Legacy | Wajib di implementasi baru |
|---|---|---|
| Filter cabang | **Tidak ada** — periode akuntansi & tutup buku bersifat global seluruh cabang | Aksi global → batasi ke peran pusat; BFF tidak boleh menerima `branch_code` dari body; user `branch_access='single'` tidak boleh menjalankan tutup buku (keputusan user) |
| Otorisasi supervisor | Tidak ada (blok TRANS001 dikomentari) | maker-checker `otorisasi.submission`, approver ≠ maker |
| Peran | Buat tahun/koreksi: ADM; tutup buku/backdate: ADM;SPVACC; "Buka && Aktifkan": **semua** pembuka layar | sub-key menu per aksi + `require_menu` di BFF + cek ulang di api-python |
| Limit transaksi | — (non-nominal) | entity_config tanpa auto-approve |
| Siapa boleh hapus/batal | `delete accyear` hanya cek status A & jurnal `fl_accountingyear` | cek juga `journal_date` dalam tahun, anggaran terpakai, budgetperiod |
| Kolom pelaku | Tidak ada di tabel periode; tidak ada audit | simpan `inputer_id/approver_id` di `accounting_close_run` + `audit_log`; jangan log payload saldo sensitif berlebihan |
| Idempotensi | Tidak ada (retry = duplikat dailybalance) | advisory lock + guard rentang + `expected_active_date` |
| SQL injection | legacy string-format SQL di mana-mana | parameterized asyncpg, `CAST(x AS type)` |

---

## 10. KOMPLEKSITAS

LEVEL:    **TINGGI**
ALASAN:   >5 dialog saling terhubung; logika saldo akuntansi (dailybalance kumulatif window function + CPA + sinkron
          accountinstance); dampak lintas modul (semua posting keuangan + 4 laporan report-api); prasyarat perbaikan
          data journalitem; proses batch ratusan hari.
WORKFLOW: Approval (maker-checker) + Custom batch (BackgroundTasks)

---

## 11. HANDOFF

→ nuwis-seed-gen:
  MENU_KEY: `finance.parameter.accounting_period` (sudah ada, view) — tambah aksi/sub-key:
  `finance.parameter.accounting_period.create_year` / LABEL "Buat Tahun Akuntansi" / ROLES: ADM
  `finance.parameter.accounting_period.edit_day` / "Koreksi Hari (Libur)" / ROLES: ADM
  `finance.parameter.accounting_period.close_day` / "Tutup Buku" / ROLES: ADM, SPVACC
  (tunda: `.backdate` ADM,SPVACC; `.edit_period` ADM; `.delete_year` ADM)
  Seed `otorisasi.entity_config` untuk entity_type §6.1 (mziss_laz_dev dulu, bukan isf_auth_zakat produksi).

→ nuwis-db-migrator:
  DWH_VIEWS: tidak ada view baru; (opsional) index `transaction.dailybalance(accountinstance_id, datevalue)` &
  `transaction.accountingday(datevalue)`, `(periode_status)` — cek dulu index existing.
  MIGRATIONS: `transaction.accounting_close_run` (§6.2). Backfill `journalitem.accountinstance_id` & `nilai_kurs` untuk
  jurnal aplikasi baru (setelah python-builder memperbaiki INSERT) — script terpisah, dry-run dulu.

→ nuwis-python-builder:
  ENDPOINTS (api-python `finance/master/accounting_period/`):
  - `POST /finance/master/accounting-period/years/save-and-submit` → submission `accounting_year_create`
  - `POST /finance/master/accounting-period/days/{date}/save-and-submit` → `accounting_day_update` (isworkday, description)
  - `GET  /finance/master/accounting-period/close-day/preview?process_date=` → precheck read-only (jumlah hari, jurnal
    unposted, transaksi tanpa jurnal, journalitem tanpa accountinstance/kurs, I/X tanpa CPA, submission PENDING/PROCESSING,
    batch P/Q, tahun berikut ada) — dipakai UI sebelum submit
  - `POST /finance/master/accounting-period/close-day/save-and-submit` → `accounting_close_day`
  - Dispatcher §6.1 + `close_days_from_payload` (chunk per bulan, advisory lock, resume)
  - Perbaikan: semua INSERT `transaction.journalitem` isi `accountinstance_id` & `nilai_kurs`; helper cek periode
    (`check_date_permit`) dipanggil di semua posting; `gl_posting` isi periode dari `tx_date`.
  - report-api `trial_balance`: fallback jurnal hanya untuk tanggal > tanggal tutup terakhir.
  DISCRIMINATORS: lihat §7 (status O/A/C, isworkday, islastperiod, is_lastyearperiode, balance_sign, fl_cpa_accountinstance).

→ nuwis-ui-builder:
  PAGE_TYPE: form + approval (di halaman Periode Akuntansi yang sudah ada)
  FIELDS:
  - Buat Tahun: periode_code (Input, default max+1), description, hari libur mingguan (checkbox Sabtu/Minggu, default
    **off** — konfirmasi), daftar hari libur tambahan (DateField multi) 
  - Koreksi Hari: isworkday (Checkbox), description — hanya baris hari > hari aktif
  - Tutup Buku: last_close_date (read-only = hari aktif − 1, `dmy()`), process_date (DateField, default = hari aktif,
    maks = hari ini WIB), panel hasil precheck, tombol "Ajukan Tutup Buku"; status run (PROCESSING) dari otorisasi
  FILTERS: tidak ada (tahun/bulan sudah dari tahap 1)

==== END MIGRATION_ANALYSIS ====
```

---

## Lampiran A — Pertanyaan terbuka (untuk user / nuwis-architect)
1. Apakah legacy produksi **masih** menjalankan Tutup Buku pada DB yang sama dengan isf-app produksi? Jika ya, dua penulis
   `dailybalance` = risiko posting ganda; tahap 2 harus menunggu cut-over.
2. Apakah posting aplikasi baru sudah berjalan di produksi `mziss_laz`? Jika ya, berapa journalitem dengan
   `accountinstance_id IS NULL` (perlu backfill sebelum tutup buku pertama).
3. Hari libur: apakah tetap "semua hari kerja" (seperti data sekarang) atau mulai menandai Sabtu/Minggu + libur nasional?
   Ini menentukan default HariLibur di Buat Tahun.
4. Siapa yang boleh menjalankan tutup buku: tetap ADM;SPVACC? Approver siapa (SPVACC/SPVKEU)? Bolehkan user single-branch?
5. Data BudgetPeriod lama (`periodvalue=1` untuk semua bulan 2025–2027) — perbaiki lewat migrasi data atau biarkan?
6. Pengejaran 341 hari di dev: dilakukan via fitur baru (setelah prasyarat), atau via skrip satu-kali yang diaudit?
7. Perlu BackDate di tahap 2, atau cukup di tahap 3?
