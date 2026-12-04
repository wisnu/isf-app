==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/
PORTAL:  zakat (wakaf tidak punya domain fund)
SCOPE:   Kegiatan › SMS Gateway (8 menu) + Email Gateway (5 menu) — studi kelayakan
TANGGAL: 2026-12-04

> Rekomendasi model: **opus** layak dipertimbangkan untuk build (bukan analisis ini) — ada integrasi
> eksternal (provider SMS/SMTP), queue/worker, dan risiko kirim ganda. Analisis ini sendiri selesai di sonnet.
> Semua temuan menyertakan path file + fungsi. Tidak ada kredensial yang disalin (lihat bagian KEAMANAN).

## RINGKASAN TEMUAN KUNCI

1. **Pengiriman SMS** = HTTP POST langsung dari server DAF ke provider **Zenziva (masking API)**,
   `script_modules/ClassHelper.py → SMSHelper.SendSMS`. Sinkron di dalam request, di dalam transaksi DB,
   tanpa retry/queue. Jalur lama **Gammu** (`enterprise.outbox/sentitems/inbox`, `SendSMS_OBS`) sudah ditinggalkan
   (DB dev: `outbox` 0 baris, `sentitems` 0 baris, `inbox` terakhir 2019-11-12).
2. **Pengiriman Email** = SMTP STARTTLS langsung dari server DAF (`script_modules/DonaturModule.py → SenderEmail.Connect/SendToSingleRecipient`),
   kredensial di tabel `fund.senderemail` (**password plaintext**, VARCHAR(20)). **Tidak ada tabel log/antrean email.**
   Aksi "Kirim" di `fEmailNotificationGenerator_data.py::Kirim` dan `fEmailCustomGenerator_data.py::Kirim`
   **rusak di legacy** (lihat BUG LEGACY) — fitur kirim email massal praktis tidak pernah berfungsi.
3. **Birthday SMS** dijalankan proses terjadwal di luar app: `server_scripts/sms_milad_generator.py::main`
   (login `root` hard-coded, jalan harian ±09:00; terlihat di `fund.smslog.userid='root'`).
4. **Apakah masih dipakai (DB dev `mziss_laz_dev`, read-only SELECT)**: sebagian besar **sudah berhenti** — lihat tabel DATA PENGGUNAAN.
5. Template tidak punya tabel sendiri: semua jenis pesan disimpan di `fund.emailbody` (kolom `jenisbody` sebagai discriminator).

## DATA PENGGUNAAN (SELECT read-only, DB dev)

| Fitur | Bukti | Penilaian |
|---|---|---|
| SMS Notifikasi Donasi (type 1, generator by tanggal / HC) | `fund.smslog` type 1: puncak 2021 (46.507), terakhir **2022-01-03**; `humancapitalbatchitem.smslog_time` terakhir **2021-11-02** (52.114 dari 807.989 item punya `smslog_id`) | **Berhenti ±2022** |
| SMS Ulang Tahun (type 2) | ±9.5k/th 2021-2023, 2024: 3.281, 2025: 35 (terakhir **2025-01-02 09:00**, user `root`) | **Berhenti awal 2025** (scheduler mati / kredit habis?) |
| SMS Bebas Massal (type 3) | hanya 9 baris (2014-03) | Tidak dipakai |
| SMS Tunggal / custom (type 4) | 2022: 20.520, 2023: 17.616 (s.d. 2023-02), 2026: **1 baris** 2026-11-19 14:17 (user `ADM`, kemungkinan uji coba) | Hampir berhenti |
| SMS Balasan (type 5) | 51 baris, terakhir 2018 | Mati (inbox disabled/HIDDEN) |
| Provider | `extmessageid` terisi sejak **2020-02-08** (Zenziva). Status: 154.019 `Success`, 4.524 `Credit anda tidak mencukupi`, 1.764 `Send SMS failed`, 184 `Nomor tujuan tidak valid`; 276.929 tanpa status (era Gammu/2014-2019) | Zenziva dipakai 2020–2025; kredit pernah habis |
| Template aktif | `fund.emailbody`: SMS aktif (diubah **2026-02-23 17:42**), SMSMILAD aktif (2026-02-23 17:40), Email aktif (**2014-02-28**) | SMS template masih dirawat user (Feb 2026); Email template tidak disentuh sejak 2014 |
| Email | `fund.senderemail`: 1 baris aktif; **tidak ada log kirim** → pemakaian email tidak dapat diverifikasi; template email tidak diubah sejak 2014 | Kemungkinan besar tidak dipakai |
| SMS Log Dihapus | `fund.smslogdeleted` 58 baris (2014–2019) | Praktis tidak dipakai |
| Data penerima | 14.180 donor individu punya HP; 1.375 punya email; 13.293 punya tgl lahir | Email sangat sedikit |

Catatan: DB dev adalah salinan; 1 baris 2026 bisa uji coba. **Keputusan "masih dipakai?" tetap di user.**

## FITUR LIST (non-HIDDEN)

Sumber: `menus/Penghimpunan.mnu` (Kegiatan › SMS Gateway / Email Gateway). Parent `Kegiatan` = `AllowedGroups='ADM;PHP;SPVPHP'`
(`Penghimpunan.mnu` baris ±174); item tanpa AllowedGroups mewarisi parent. `Email Gateway` parent = `ADM;PHP;SPVPHP`.
Dikecualikan HIDDEN: SMS Pending (`fSMSPendingList`), SMS Inbox (`fSMSInbox`), SMS Inbox Dihapus (`fSMSInboxDeleted`).

ROLE: **ADM → ADMIN**. **PHP, SPVPHP, SPVADM tidak ada di tabel mapping → AMBIGU** (lapor ke nuwis-architect;
kemungkinan setara FUND/UPZ/SPV penghimpunan di isf-app — perlu keputusan). Efektif semua menu: `ADM;PHP;SPVPHP`.

| # | Caption | OnClick | StringTag / Dialog | MENU_KEY kandidat |
|---|---|---|---|---|
| 1 | Pengaturan Pesan SMS Notifikasi | ShowQueryClick | `Gateway/fSMSMessageSetting` | `fundraising.sms.template-donation` |
| 2 | Pengaturan Pesan SMS Ulang Tahun | ShowQueryClick | `Gateway/fSMSMiladMessageSetting` | `fundraising.sms.template-birthday` |
| 3 | Generate SMS Notifikasi Donasi Rutin (HC) | ShowQueryClick | `Gateway/fSMSDonationHCNotif` | `fundraising.sms.generate-donation-hc` |
| 4 | Generate SMS Notifikasi Donasi | ShowQueryClick | `Gateway/fSMSNotificationGenerator` | `fundraising.sms.generate-donation` |
| 5 | Generate SMS Massal | ShowQueryClick | `Gateway/fSMSCustomGenerator` | `fundraising.sms.generate-bulk` |
| 6 | Kirim SMS | ShowFormClick | `Gateway/fSMSSender` | `fundraising.sms.send` |
| 7 | SMS Log | ShowFormClick | `Gateway/fSMSLogList` | `fundraising.sms.log` |
| 8 | SMS Log Dihapus | ShowFormClick | `Gateway/fSMSLogDeleted` | `fundraising.sms.log-deleted` |
| 9 | Pengaturan Pengirim Email | ShowQueryClick | `Gateway/fSenderEmailSetting` | `fundraising.email.sender-setting` |
| 10 | Pengaturan Pesan Email Notifikasi | ShowQueryClick | `Gateway/fEmailContentSetting` | `fundraising.email.template-donation` |
| 11 | Pengaturan Pesan Email Ulang Tahun | ShowQueryClick | `Gateway/fEmailMiladMessageSetting` | `fundraising.email.template-birthday` |
| 12 | Generate Email Notifikasi Donasi | ShowQueryClick | `Gateway/fEmailNotificationGenerator` | `fundraising.email.generate-donation` |
| 13 | Generate Email | ShowQueryClick | `Gateway/fEmailCustomGenerator` | `fundraising.email.generate-bulk` |

(Semua dialog di `docs/legacy-apps/fund/dialogs/Gateway/`.)

Catatan: ada dialog yatim di folder Gateway yang TIDAK ada di menu: `fEmailBody`, `fEmailSender`, `fEmailgateway(2)`, `EmailGateway`, `fAddSenderEmail`,
`fSMSgateway`, `fQEmailBody` — `fEmailBody` dipakai popup `menus/popupmenus/parameter/pEmailBody.py` (tambah/ubah/lihat body). Di luar scope.

## FORM FIELDS (per dialog)

### 1–2, 10–11. Template (fSMSMessageSetting, fSMSMiladMessageSetting, fEmailContentSetting, fEmailMiladMessageSetting)
Entity UI: `EmailBody` (`*.svr` `uipEB`; Loaded: JenisBody;Subject;Body;EmailBodyId).
FIELDS:
  - Body : String [Required] — Isi Pesan. SMS: **maks 160 karakter** (`_intr.py::CekInput`: "Isi Pesan tidak boleh lebih dari 160 karakter"); counter karakter live (`MessageOnChange`).
  - Subject : String [Required, hanya Email] — Subjek (kolom DB VARCHAR(30)!; `Body` VARCHAR(2000))
  - JenisBody : String [hidden/fixed] — discriminator, tidak diinput user (lihat DISCRIMINATORS)
SECTIONS:  satu panel pesan (`pMessage` untuk SMS, `pData` untuk Email) — single form, tidak ada tab.
READ_ONLY: JenisBody. HIDDEN: EmailBodyId.
PLACEHOLDER (tidak ditampilkan di UI sebagai bantuan; hanya diketahui dari kode generator): lihat bagian PLACEHOLDER.
Catatan: `fSMSMiladMessageSetting_intr.py` class name masih `fSMSMessageSetting` (copy-paste, tidak berdampak).

### 9. fSenderEmailSetting
Entity UI: `SenderEmail` (`fund.senderemail`).
FIELDS:
  - EmailAddress : String [Optional] — Alamat email pengirim (VARCHAR 100)
  - UserName : String [Optional] — Username SMTP (VARCHAR 30) — **dipakai juga sebagai From:** (`SendToSingleRecipient`: `msg['From'] = self.UserName`)
  - Password : String [Optional] — Password SMTP (VARCHAR 20, **plaintext**)
  - Host : String [Optional] — SMTP host (VARCHAR 30)
  - Port : Integer [Optional] — SMTP port (STARTTLS, default praktis 587)
  - IdSenderEmail : Integer [hidden]
Tidak ada validasi client sama sekali (`fSenderEmailSetting_intr.py::bSimpanClick`).
ON OPEN (`_data.py::FormSetDataEx`): `GetObjectByNames('SenderEmail',{'IsActive':'T'})`; bila null → **membuat baris baru** (insert saat dialog dibuka).
ON SAVE (`Simpan`): UPDATE UserName/EmailAddress/Password/Host/Port + DateEdit + UserEdit. Catatan bug: `SE.DateEdit = int(config.Now())`.

### 4. fSMSNotificationGenerator
Filter (`uipFilter`): TanggalAwal : Date, TanggalAkhir : Date (default hari ini), DonorStatus : String(1) (default `'S'`= semua; selain itu filter `d.Status`).
Grid (`uipGrid`, multi-row): no, donatur, telepon, message(160), IsSendSMS(T/F, default T), DonorId.
Tombol: Generate, Pilih Semua / Batal Semua (`SetAllSendStatus`), Kirim.

### 3. fSMSDonationHCNotif (HC = Human Capital)
Filter: LHumanCapitalBatch (lookup `transaction@lookupBatchHC`, field BatchId;BatchPeriodDesc), messagetpl (read-only, tampil template SMS aktif),
InfoTotalData/InfoTotalSent/InfoTotalUnsent (hitung di client).
Grid: no, donatur, telepon, message, IsSMSSent(T/F dari `smslog_id`), DonorId, smslog_time, batchitemid.
Validasi client: batch wajib dipilih ("Anda belum memilih batch upload HC…"); grid tidak boleh kosong saat kirim.
(Bug UI: `SetAllSendStatus` menulis `IsSendSMS` padahal kolom grid `IsSMSSent`.)

### 5. fSMSCustomGenerator
Filter: Message : String(160) [Required], DonorStatus (default 'S'), filename (import Excel), SourceData.
Grid: no, donatur, telepon, message, IsSendSMS, DonorId.
Dua sumber penerima: (a) semua donor ber-HP (`Generate`), (b) impor Excel `HCTrans.xls` template `tplSMSdt` (`browsedata`, baris data mulai row 5, kolom 1=DonorId,2=nama,3=telepon,4=pesan; validasi: DonorId (jika ≠0) harus ada di `Donor`, telepon & pesan wajib). `GetTemplate` = unduh template Excel.
Validasi client: pesan tidak kosong & ≤160.

### 6. fSMSSender
Entity UI `uipSMS`: NumberSource(1=donor/0=manual; kode `ItemIndex==1` → cari donor), PhoneNumber(20), DonorId, DonorNo, DonorName, DonorEmployeeNumber; pesan di kontrol `eSMS` (≤160, counter).
Pencarian donor: dialog `Donatur/fSearchDonorPhone` (HP donor individu: `MobilePhone`; korporat: `CPMobileNumber`).
Validasi client: nomor HP wajib, isi wajib, ≤160. ON SAVE: `SendSMS` → `SMSHelper.SendSMS(phone,msg,DonorId,4)`.
Nomor manual dapat dikirim tanpa DonorId (DonorId=0).

### 7–8. fSMSLogList / fSMSLogDeleted
Filter: TanggalAwal, TanggalAkhir (default hari ini). Kolom: no, messagedate(log_date), donorname, phonenumber, smstype (enum `eSMSContent`), message, status (=`ExtMsgStatusDesc`), MessageId (=`ExtMessageId`), isdelete (checkbox T/F), log_id, outbox_id.
Aksi: Tampilkan, Pilih/Batal hapus semua, **Hapus** (konfirmasi), **Excel** (`GenerateFile`, template `tplSMSLog` / `tplSMSLogDeleted`, "Tidak ada data" bila kosong).
`fSMSLogList_data.py::MapStatus` (kode Gammu → label) masih dipakai di Excel export (`MapStatus[resSQL.status]` — **KeyError bila status = teks Zenziva**; lihat BUG LEGACY).

### 12. fEmailNotificationGenerator  /  13. fEmailCustomGenerator
Filter: (12) TanggalAwal/TanggalAkhir (validasi client: keduanya wajib, awal ≤ akhir), DonorStatus; (13) Subject [Required], EmailBody [Required] (kontrol `edEmailBody`), DonorStatus.
Grid: no, IsSendEmail(T/F), donatur, email, subject, message, DonorId.

## UI FLOW

ON OPEN: semua generator/setting `FormSetDataEx` hanya mengisi default filter (tanggal = `config.Now()`, DonorStatus='S'); template dialogs memuat baris `emailbody` aktif per `jenisbody`; `fSMSDonationHCNotif` memuat template SMS aktif (`getMessageTemplate`, error bila tidak ada template). SMS Log: default 1 hari.
ON SAVE / GENERATE / KIRIM:
  - Pola 2 langkah: **Generate** (server menghitung penerima + render pesan, kembalikan dataset `isian`; TIDAK disimpan) → user centang `IsSend*` → **Kirim** (client mengirim ulang seluruh grid (nomor, pesan) ke server; server mengirim apa adanya).
  - ExecuteScript/CallServerMethod: dialog memakai `FormObject.CallServerMethod(...)` (bukan ExecuteScript `X.Y`) → method di `*_data.py`:
    `Simpan`, `Generate`, `Kirim`, `SendSMS`, `browsedata`, `GetTemplate`, `GenerateFile`, `ProcessDelete`. Satu-satunya script backend: `scripts/services/send_smsdonation.py::DAFScriptMain` (layanan, dataset PhoneNumber/SMSMessage/DonorId → SendSMS type 1; tidak ada pemanggil di menu).

## SAVE LOGIC

ENTRY (template): `dialogs/Gateway/fSMSMessageSetting_data.py::Simpan` (+ `fSMSMiladMessageSetting_data.py`, `fEmailContentSetting_data.py`, `fEmailMiladMessageSetting_data.py`)
ALUR (versioning template — sama untuk 4 dialog):
  1. Validasi client (lihat FORM FIELDS).
  2. `BeginTransaction`; bila ada `EmailBodyId>0`: baris lama `IsActive='F'`, `TanggalUbah=Now`, `UserUbah=InitUser`.
  3. `CreatePObject('EmailBody')` baris baru: `JenisBody` (konstan per dialog), `Body`, `Subject`(email), `IsActive='T'`, `TanggalInput`, `UserInput`. **Append-only: riwayat template tersimpan** (57 baris di DB dev).
  4. `Commit` / `Rollback` + `status.Err`.
ENTRY (kirim SMS — semua jalur): `script_modules/ClassHelper.py → SMSHelper.SendSMS(PhoneNumber, Message, DonorId, MessageType, InboxId=None, CreatorId=None)`
  1. `CreatePObject('SMSLog')` (`Message, PhoneNumber, DonorId, MessageType, CreatorId='LOG'+Log_Id, UserId=SecurityContext.UserId, Reply_InboxId`) — `Log_Date/Log_Time` default (DB).
  2. `requests.post(` Zenziva masking `/api/sendsms/`, form `userkey, passkey, nohp, pesan`, `timeout=30`, **`verify=False`** `)`.
  3. Isi `ExtMessageId`, `ExtMsgStatusCode`, `ExtMsgStatusDesc` dari JSON respons. **Tidak pernah memeriksa sukses/gagal** → baris log tetap ada walau `Credit anda tidak mencukupi`/`failed`. Tidak ada retry, tidak ada delivery report (DLR) callback.
  4. Pemanggil membungkus dalam satu `BeginTransaction` untuk seluruh grid: bila SMS ke-N melempar exception (timeout/JSON error), **rollback menghapus log SMS 1..N-1 padahal SMS-nya sudah terkirim** → pengiriman ulang = SMS ganda ke donor, dan log hilang.
MessageType: 1=Notifikasi Donasi (generator tanggal, HC, `send_smsdonation`), 2=Ulang Tahun (`sms_milad_generator.py`), 3=Massal (enum ada tapi `fSMSCustomGenerator.Kirim` memakai **4**), 4=Tunggal/Custom (`fSMSSender`, `fSMSCustomGenerator`), 5=Balasan (inbox, HIDDEN). Enum di `fund.enum_int` (`enum_name='eSMSContent'`).

ENTRY (HC): `fSMSDonationHCNotif_data.py::SendSMS` — query `getSQL(config, BatchId)` (join `HumanCapitalBatch` ⨝ `HumanCapitalBatchItem` ⨝ `Donor`, filter HP tidak kosong); untuk item `smslog_id` null dan `TotalDonasi>0`: render template → `SendSMS(...,1)` → set `HumanCapitalBatchItem.SMSLog_Id/SMSLog_Time` → **`config.Commit()` per baris** (idempoten: baris sudah ber-`smslog_id` dilewati → aman diulang). Ini satu-satunya jalur yang idempoten.
  Render: `[NOMINAL]` = total (Zakat+Infaq+AnakAsuh+AnakYatim+Wakaf+Qurban) format `#,##0` dengan `,`→`.`; `[NAMA]` dipotong agar total ≤160 (`sisaLengthMax = 160 - len(message) + 6`).
ENTRY (generator tanggal): `fSMSNotificationGenerator_data.py::Generate` + `Kirim`.
  SQL (5 JOIN: `transaction ⨝ transactionitem ⨝ accounttransactionitem ⨝ donor ⟕ individualdonor ⟕ corporatedonor`) `sum(ti.amount)` per donor di `t.actualdate ∈ [awal, akhir+1)`; HP = `CASE donortype='C' → corporatedonor.cpmobilenumber ELSE individualdonor.mobilephone`.
  Render: `[NOMINAL]`, `[PERIODE]` (`"Mei 26"` bila bulan/tahun sama, else `"Mei 26-Jun 26"`; nama bulan 3 huruf Indonesia), lalu `[:160]`. `[NAMA]` TIDAK diganti di generator ini.
  Kirim: untuk grid dengan `IsSendSMS='T'` → `SendSMS(telepon,message,DonorId,1)`.
ENTRY (massal/custom): `fSMSCustomGenerator_data.py::Generate/Kirim/browsedata/GetTemplate` — Kirim memakai MessageType **4**.
ENTRY (tunggal): `fSMSSender_data.py::SendSMS` → type 4.
ENTRY (ulang tahun, terjadwal): `server_scripts/sms_milad_generator.py::main` — template `SMSMILAD` aktif; donor individu dengan `extract(day/month from BirthDate)=hari ini` & HP tidak kosong; `[NAMA]` diganti; `'` di-escape; `SendSMS(...,2)`. Tidak ada cek "sudah terkirim hari ini" → bila job jalan 2× = SMS ganda. Tidak ada cek donor aktif/nonaktif.
ENTRY (hapus log): `fSMSLogList_data.py::ProcessDelete` (dan salinan identik di `fSMSLogDeleted_data.py::ProcessDelete`): per baris centang → `SMSHelper.DeleteOutbox(outbox_id)` + `DeleteSentItems(outbox_id)` (arsip ke `enterprise.outboxdeleted/sentitemsdeleted` lalu hapus; era Gammu — no-op sekarang) → `oSMSLog.Delete()`. Arsip ke `fund.smslogdeleted` (kolom `deleted_datetime`, `deleted_userid`) diduga via trigger DB/OnDelete di `app.mdt`/DDL — **perlu verifikasi** (tidak ditemukan di `ClassHelper.py`; kolom tersedia di tabel).
ENTRY (email): `fEmailNotificationGenerator_data.py::Generate/Kirim`, `fEmailCustomGenerator_data.py::Generate/Kirim`:
  - `Kirim`: ambil `SenderEmail` aktif (error bila tidak ada) → `oSE.Connect()` (smtplib STARTTLS + login) → loop `SendToSingleRecipient(email, subject, body)` (`MIMEText` plain, `From=UserName`, `time.sleep(1)` antar email) → `Disconnect()`. **Tanpa transaksi, tanpa log, tanpa status per penerima.**
  - Render notifikasi: `[NOMINAL]`, `[PERIODE]` (format `"12 Des 26"` / `"1 Des 26 s/d 12 Des 26"`), `Subject` dari template.

## PLACEHOLDER TEMPLATE

| Tag | Dipakai di | Nilai |
|---|---|---|
| `[NOMINAL]` | SMS notifikasi (tanggal & HC), Email notifikasi | total donasi, format ribuan titik (`1.250.000`) |
| `[PERIODE]` | SMS notifikasi (tanggal), Email notifikasi | lihat format di atas (beda SMS vs email) |
| `[NAMA]` | SMS HC, SMS ulang tahun | `donorname`/`BI.Name` (HC), dipotong ke sisa 160 karakter |
Email ulang tahun: template tersimpan (`EmailMilad`) tapi **tidak ada generator/pengirim email ulang tahun** di legacy (hanya setting).
SMS Massal & Email Generate: pesan literal, tanpa placeholder.
Batas 160 karakter ditegakkan di setting (UI) & `[:160]` di render (SMS 1 segmen; tidak mendukung Unicode/segment ganda).

## SCHEMA DB

ENTITIES (verifikasi `information_schema` DB dev, schema `fund` kecuali disebut):
  - `EmailBody` → `fund.emailbody`: emailbodyid, jenisbody varchar(10), subject varchar(30), body varchar(2000), isactive varchar(1), userinput, userubah, tanggalinput, tanggalubah
    (`script_modules/DonaturModule.py::EmailBody`; `app.mdt` TypeName='EmailBody')
  - `SenderEmail` → `fund.senderemail`: idsenderemail, username varchar(30), password varchar(20) **plaintext**, host varchar(30), port, emailaddress varchar(100), userinput, useredit, dateinput, dateedit, isactive varchar(1)
  - `SMSLog` → `fund.smslog`: log_id, donorid, phonenumber varchar(30), outbox_id (legacy Gammu), message varchar(300), messagetype int, iscanceled, log_date, log_time, creatorid, userid, reply_inboxid, extmessageid varchar(30), extmsgstatuscode varchar(5), extmsgstatusdesc varchar(50)
  - `SMSLogDeleted` → `fund.smslogdeleted`: kolom smslog (tanpa ext*) + deleted_datetime, deleted_userid
  - `HumanCapitalBatch` → `transaction.humancapitalbatch` (batchid, batchperioddesc, uploaddate, uploaduserid, transactiondate, namafile); `HumanCapitalBatchItem` → `transaction.humancapitalbatchitem` (… donorid, mobilephone, amountzakat/infaq/anakyatim/anakasuh/wakaf/qurban, **smslog_id, smslog_time**)
  - Gammu (legacy, kosong/ditinggalkan): `enterprise.outbox`, `sentitems`, `inbox`, `outboxdeleted`, `inboxdeletedsms`, `sentitemsdeleted`
  - Sumber penerima: `fund.donor`, `individualdonor` (mobilephone, email, birthdate), `corporatedonor` (cpmobilenumber, cpemail); transaksi: `transaction.transaction/transactionitem/accounttransactionitem`
  - enum: `fund.enum_int` (`enum_name='eSMSContent'`: 1..5)
RELASI:
  - SMSLog.DonorId → Donor (FK logis, `LDonor`); SMSLog.Outbox_Id → enterprise.outbox.ID (legacy); SMSLog.Reply_InboxId → enterprise.inbox.ID
  - HumanCapitalBatchItem.SMSLog_Id → SMSLog.Log_Id; HumanCapitalBatchItem.BatchId → HumanCapitalBatch; .DonorId → Donor

## DISCRIMINATORS (KRITIS)

  - `fund.emailbody.jenisbody` = `'SMS'` → template SMS Notifikasi Donasi
  - `jenisbody` = `'SMSMILAD'` → template SMS Ulang Tahun
  - `jenisbody` = `'Email'` → template Email Notifikasi Donasi (punya Subject)
  - `jenisbody` = `'EmailMilad'` → template Email Ulang Tahun
  - `fund.emailbody.isactive` = `'T'` → versi aktif (tepat satu per jenis); `'F'` → riwayat. (DB dev: 5 baris SMS dengan isactive NULL = data lama; jangan diperlakukan aktif)
  - `fund.senderemail.isactive` = `'T'` → pengirim aktif (satu)
  - `fund.smslog.messagetype` = 1 notifikasi donasi, 2 ulang tahun, 3 massal (jarang), 4 tunggal/custom (**Generate SMS Massal memakai 4**), 5 balasan
  - `donor.status` filter generator: `'S'` = semua (bukan nilai kolom; bila lain → `d.Status = <nilai>`) — nilai status donor lain perlu dicek di modul donor
  - `donor.donortype` = `'C'` → HP dari `corporatedonor.cpmobilenumber`/email `cpemail`, selain itu (`'I'`) → `individualdonor.mobilephone`/`email`
  - Status Zenziva: `extmsgstatuscode='1'`+`'Success'` = diterima provider; `'99'` kredit habis; `'0'` gagal. (Status kode Gammu legacy di `MapStatus`: SendingOK, DeliveryOK, dst — hanya data 2014–2019.)
  - `humancapitalbatchitem.smslog_id` NOT NULL → item sudah di-SMS (kunci idempotensi HC)

## KEAMANAN LEGACY (wajib dicatat; implementasi baru WAJIB menambahkan)

| Aspek | Legacy | Yang harus ada di isf-app |
|---|---|---|
| Kredensial provider | `userkey/passkey` Zenziva **hard-coded** di `ClassHelper.py::SendSMS`; kredensial SMTP **plaintext** di `fund.senderemail.password`; contoh kredensial Gmail hard-coded di `dialogs/Gateway/fEmailSender_data.py` (dialog yatim); login `root/root` hard-coded di `server_scripts/sms_milad_generator.py` (**tidak disalin ke dokumen ini**) | Kredensial hanya di `infra/.env`/secret store; DB hanya menyimpan host/port/username/from; password write-only/terenkripsi; rotasi kunci lama (sudah bocor di repo) |
| TLS | `verify=False` ke Zenziva | verifikasi sertifikat wajib |
| Otorisasi | hanya `AllowedGroups` di menu (ADM;PHP;SPVPHP); tidak ada cek di server | `require_menu` per menu_key (BFF) + cek lagi di api-python (checklist A3/A11) |
| Filter cabang | **tidak ada** (donor semua cabang, SMS ke seluruh donor) | Tentukan scope cabang (`_resolve_branch`/`scope.py`) untuk generator & log; user `single` tidak boleh generate ke donor cabang lain — **keputusan user** |
| Limit/rate | tidak ada limit jumlah SMS per aksi/hari; "SMS Massal" bisa ke seluruh donor (±14k) | batas per request, batas harian, konfirmasi jumlah penerima, audit |
| Kolom pelaku | `SMSLog.UserId` (SecurityContext.UserId), `EmailBody.UserInput/UserUbah` (InitUser), `SenderEmail.UserEdit`; email: **tidak ada** | `created_by` dari session BFF → `inputer_id` payload (`require_actor`); log email pun wajib mencatat pelaku |
| Hapus log | siapa saja dengan akses menu bisa menghapus log (hard delete + arsip tak terverifikasi) | hapus = soft-delete/arsip, hanya ADMIN, tercatat di `audit_log` (alasan wajib) |
| Input tak tepercaya | server mengirim `telepon`/`message` dari grid client apa adanya; nomor manual & Excel bebas | server hitung ulang penerima+pesan dari kriteria (jangan percaya nomor dari client); validasi E.164 / `08…`; escape |
| SQL | string-format SQL (`%s`, `.format`) dengan nilai dari form (`DonorStatus`, `SendSMS` INSERT outbox) | parameter asyncpg (`$1`), CAST bukan `::` |
| PII | nomor HP/email/nama donor di grid & log; Excel log | jangan log isi pesan/nomor lengkap di application log; mask di log teknis |

## BUG LEGACY (jangan direplikasi; catat sebagai gap perilaku)

1. `fEmailNotificationGenerator_data.py::Kirim` & `fEmailCustomGenerator_data.py::Kirim`: `oItem` dipakai (`oItem.IsSendEmail`) **sebelum** di-assign di loop → `NameError`/UnboundLocalError ditangkap `except` → `status.Err` terisi → email **tidak pernah terkirim**; atribut `Email` vs `email` case; blok `except` tak rollback.
2. `fEmailNotificationGenerator_data.py::Generate`: `left join CorporateDonor dc on (d.donorid = di.donorid)` — join salah (harusnya `dc.donorid = d.donorid`) → email donor korporat tidak ikut; pesan error menunjuk "Pengaturan Pesan SMS Notifikasi" (salah menu).
3. `fEmailCustomGenerator_data.py::Generate`: membaca `recParam.EmailSubject`, sementara client mengirim `EmailSubject` — OK; tetapi `.svr` field bernama `Subject` (kontrak tidak konsisten).
4. `fSMSLogList_data.py::GenerateFile`: `MapStatus[resSQL.status]` → KeyError untuk status Zenziva (mis. `Success`) → export Excel gagal (error ditangkap, tampil pesan error).
5. `fSMSLogDeleted_data.py::ProcessDelete`: salinan dari SMSLogList — memanggil `GetObject('SMSLog', log_id)` pada log yang sudah di `SMSLogDeleted`; tombol Hapus di "SMS Log Dihapus" tidak bermakna/bisa error.
6. `SMSHelper.SendSMS`: respons provider tidak dicek (gagal tercatat sebagai "terkirim"); rollback massal vs efek eksternal (lihat SAVE LOGIC).
7. `fSMSDonationHCNotif_intr.py::SetAllSendStatus` menulis kolom `IsSendSMS` (tidak ada di grid HC, harusnya `IsSMSSent`).
8. `SMSMessageSetting`: tidak ada deteksi karakter non-GSM; `sms_milad_generator.py` tanpa idempotensi.
9. `fSenderEmailSetting_data.py::FormSetDataEx` menulis (insert baris kosong) saat dialog dibuka; skema `password varchar(20)` membatasi password.

## KOMPLEKSITAS

LEVEL:    **TINGGI** (bila seluruhnya dimigrasi dengan sender nyata) / SEDANG (bila hanya template + log read-only)
ALASAN:   13 menu, ~16 dialog; 5 entity (+ HC batch); 2 integrasi eksternal (Zenziva HTTP, SMTP) + 1 job terjadwal (birthday); generator query 5 JOIN (tanggal) & kerja massal (±14k penerima);
          risiko kirim ganda & kredensial bocor; perlu worker/outbox baru (tidak ada di legacy); keputusan produk (provider, masih dipakai) belum ada.
WORKFLOW: **Custom** — gabungan CRUD (template/sender), Laporan (SMS Log + xlsx), Custom (generate → preview → enqueue → worker). Bukan Approval (legacy tanpa otorisasi; maker-checker tidak ada pada gateway).

## HANDOFF

→ nuwis-seed-gen:
  MENU_KEY (13 baris, 3-segmen mengikuti `fundraising.donor.*`): lihat tabel FITUR LIST kolom MENU_KEY.
  ROLES: ADMIN (dari ADM) + **AMBIGU: PHP, SPVPHP** (tunggu keputusan nuwis-architect/user). Grup menu baru di sidebar fundraising: "SMS Gateway", "Email Gateway".
  Tambah aksi per key: view/create/edit/delete (delete hanya `fundraising.sms.log`/`log-deleted`).

→ nuwis-db-migrator:
  DWH_VIEWS: tidak ada (bukan laporan DWH). SMS Log = query transaksional langsung.
  MIGRATIONS: (jika Opsi B/C di specs.md) tabel baru `fund.notification_outbox` (+ `fund.notification_sender_config` opsional); index `(status, scheduled_at)`, unik `(idempotency_key)`. Tabel legacy `emailbody/senderemail/smslog/smslogdeleted` dipakai ulang tanpa ALTER (kolom `subject varchar(30)` & `password varchar(20)` terlalu sempit — jangan ALTER; password email pindah ke env).

→ nuwis-python-builder:
  ENDPOINTS: lihat specs.md bagian "Endpoint contract".
  DISCRIMINATORS: salin bagian DISCRIMINATORS (jenisbody 4 nilai, isactive 'T', messagetype 1/2/4, donortype 'C', smslog_id idempotensi HC).

→ nuwis-ui-builder:
  PAGE_TYPE: template/sender = form; generator = form + tabel pilih-kirim (preview, centang, kirim); SMS Log = laporan/list (filter tanggal, tombol Tampilkan, **tanpa auto-load**, export xlsx disabled sampai ada data) ; kirim tunggal = form.
  FIELDS: lihat FORM FIELDS di atas.
  FILTERS: tanggal awal/akhir (DateField), status donor, batch HC (SearchSelect), tipe SMS, status kirim.

==== END MIGRATION_ANALYSIS ====
