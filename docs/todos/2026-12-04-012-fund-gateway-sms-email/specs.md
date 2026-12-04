# specs — Fund Gateway SMS & Email (studi kelayakan + arsitektur target)

**Tanggal:** 2026-12-04 · **Portal:** zakat · **Status:** USULAN — menunggu keputusan user (lihat SUMMARY.md)
**Sumber analisis:** [MIGRATION_ANALYSIS.md](MIGRATION_ANALYSIS.md)

## 1. Tujuan & prinsip

- Memindahkan fungsi gateway notifikasi donatur (template, generator, kirim, log) ke isf-app **tanpa** mewarisi desain legacy
  (kirim sinkron di request, kredensial hard-coded, tanpa antrean/idempotensi).
- **Pengiriman TIDAK pernah dari browser.** Alur: browser → BFF → api-python (menulis outbox) → **worker server-side** → provider.
- Provider dibungkus **adaptor** sehingga ganti Zenziva → WhatsApp/provider lain tanpa mengubah UI/generator.
- Kredensial provider hanya di env/secret store (`infra/.env`), tidak di DB / repo / log.
- Konsisten dengan CLAUDE.md: naming English (rule 11), menu_key terdaftar di registry (rule 8), async feedback (rule 9), report page tanpa auto-load (rule 7).

## 2. Yang sudah ada & bisa dipakai ulang

| Aset | Lokasi | Pemakaian |
|---|---|---|
| Modul donor (HP/email/tgl lahir, filter status, lookup) | `api-python/app/modules/fundraising/donors/{repo,service,schema,router}.py`, BFF `modules/fundraising/donors.py` | sumber penerima; **tambah query `recipients` di repo baru** (jangan ubah repo donor) |
| Pola BFF proxy + `require_menu` + `branch_scope` | `bff-api/app/modules/fundraising/donors.py` (`get_api_python/post_api_python`, `scoped_path`) | pola route BFF |
| Export xlsx | `api-python/app/shared/xlsx.py`, `modules/fundraising/export_service.py`, `export_router.py`; BFF `export.py` | export SMS Log |
| Sweeper/background loop | `api-python/app/main.py` `lifespan` (`run_sweeper_forever`, `run_batch_sweeper_forever`, `asyncio.create_task`) | pola mendaftarkan **worker outbox** & scheduler birthday |
| Heartbeat/klaim batch | `otorisasi.batch_processing` (README `infra/db/migrations/otorisasi/`) | pola klaim + stale-sweep (dipakai sebagai referensi, bukan dipakai langsung) |
| Actor wajib | `api-python/app/shared/actor.py::require_actor` | `created_by`/`inputer_id` |
| HC batch lookup | `finance/upload/hc_zis/` (HC ZIS upload) + tabel `transaction.humancapitalbatch(item)` | dropdown batch HC; **jangan duplikasi upload** |
| Registry & sidebar | `shared/constants/menu-keys.ts`, `modules/fundraising/{menu,routes}.ts` | tambah 13 key + 2 group |
| Komponen UI | `shared/components/{DateField,SearchSelect,TablePagination,Modal,Button,Input,Card,Alert}`, `useToast`, `useFetch` | semua halaman |
| **Belum ada** | tidak ada kode notifikasi (SMS/email/gateway) di `apps_zakat/` (grep: hanya OAuth/login) | seluruh modul `notification` baru |

## 3. Opsi arsitektur (keputusan user D1–D2 menentukan)

| Opsi | Cakupan | Estimasi | Kapan dipilih |
|---|---|---|---|
| **A — Minimal (read-only + template)** | Template (4), SMS Log (+xlsx), SMS Log Dihapus (read-only); **tanpa kirim** | S (±3 hr) | provider belum diputuskan / fitur mungkin tidak dipakai lagi; arsip riwayat tetap bisa dilihat |
| **B — Outbox + adaptor SMS (rekomendasi bila SMS masih dipakai)** | A + generator SMS (4), kirim tunggal, worker + `ZenzivaSmsProvider`, birthday scheduler (opsional flag) | M-L (±8–10 hr) | SMS notifikasi donasi/ulang tahun masih jadi kebutuhan |
| **C — B + Email SMTP** | B + pengaturan pengirim, generator email (2), `SmtpEmailProvider`, email birthday (baru) | L (+±3–4 hr) | bila email benar-benar dipakai (bukti saat ini: tidak) |

Rekomendasi: **mulai A sekarang (aman, nol risiko kirim)**, siapkan skema outbox + interface adaptor (B) setelah user memutuskan provider.
Email (C) **jangan dibangun** sebelum ada bukti pemakaian: legacy kirim email rusak (BUG #1) dan template tidak diubah sejak 2014.

## 4. Arsitektur target (Opsi B/C)

```mermaid
flowchart LR
  subgraph Browser
    UI[web-vue fundraising<br/>generator / template / log]
  end
  subgraph BFF[bff-api :7000]
    R[routes /api/fundraising/notification/*<br/>require_menu + branch_scope + inputer_id]
  end
  subgraph API[api-python :8000 — modul fundraising/notification]
    RT[router.py]
    SV[service.py<br/>render template, generate recipients,<br/>enqueue idempotent]
    RC[recipients repo<br/>donor + individual/corporate + HC batch]
    OB[(fund.notification_outbox)]
    WK[worker.py<br/>claim FOR UPDATE SKIP LOCKED<br/>retry + backoff + sweeper]
    SCH[scheduler.py<br/>birthday harian, advisory lock]
    subgraph Providers[adaptor]
      PS[SmsProvider protocol]
      ZS[ZenzivaSmsProvider]
      NS[NullSmsProvider / log-only]
      PE[EmailProvider protocol]
      SM[SmtpEmailProvider]
    end
  end
  EXT1((Zenziva HTTPS))
  EXT2((SMTP STARTTLS))
  TPL[(fund.emailbody<br/>jenisbody discriminator)]
  LEG[(fund.smslog / smslogdeleted<br/>riwayat legacy 437k)]

  UI -->|session cookie| R --> RT --> SV
  SV --> RC
  SV --> TPL
  SV -->|INSERT QUEUED| OB
  WK -->|claim batch| OB
  WK --> PS --> ZS --> EXT1
  WK --> PE --> SM --> EXT2
  WK -->|UPDATE SENT/FAILED + ext id| OB
  SCH -->|enqueue birthday| SV
  RT -->|log list| OB
  RT -->|log legacy| LEG
```

### 4.1 Alur generator → kirim (menggantikan Generate/Kirim legacy)

```mermaid
sequenceDiagram
  actor U as Operator
  participant FE as web-vue
  participant BFF
  participant API as api-python
  participant DB as Postgres
  participant W as Worker
  participant P as Provider
  U->>FE: isi filter (tanggal/status/batch HC), klik "Tampilkan"
  FE->>BFF: POST /generate/{kind} (preview)
  BFF->>API: + inputer_id, branch scope
  API->>DB: query penerima + render template (placeholder)
  API-->>FE: preview rows [recipient_ref, name, masked_phone, message, already_sent]
  U->>FE: centang baris, klik "Kirim (N)"
  FE->>BFF: POST /enqueue {kind, filter, selected_refs}
  BFF->>API: forward
  API->>DB: re-generate server-side dari filter+refs (TIDAK memakai nomor/pesan dari client)
  API->>DB: INSERT outbox (QUEUED, idempotency_key) ON CONFLICT DO NOTHING
  API-->>FE: 202 {batch_id, queued, skipped_duplicates}
  loop worker (interval 5 s)
    W->>DB: SELECT … FOR UPDATE SKIP LOCKED → status SENDING
    W->>P: send(to, message)  (timeout, verify TLS)
    P-->>W: ext_message_id / error
    W->>DB: SENT | FAILED(attempts<max→QUEUED+backoff) 
  end
  FE->>BFF: GET /outbox/batches/{id} (poll 5 s selama ada QUEUED/SENDING)
```

### 4.2 Status outbox
`QUEUED → SENDING → SENT` ; `SENDING → QUEUED` (retry, attempts < max, `next_attempt_at` eksponensial) ; `→ FAILED` (attempts habis / error permanen: nomor tidak valid, kredit habis); `QUEUED → CANCELLED` (operator).
Sweeper (seperti otorisasi): `SENDING` > 10 menit tanpa update → **tidak otomatis kirim ulang** (hasil tak diketahui, risiko ganda) → `UNKNOWN` + butuh cek manual / cek status ke provider (DLR). Menghindari kesalahan legacy #6 (rollback vs efek eksternal).

## 5. Model data

### 5.1 Dipakai ulang tanpa ALTER (legacy, nama kolom Indonesia → alias di SELECT)
- `fund.emailbody` — template (versioned append-only; `isactive='T'` satu per `jenisbody`). `subject varchar(30)` & `body varchar(2000)`: **validasi di service sesuai lebar kolom** (subject ≤30! → konfirmasi user D6).
- `fund.senderemail` — hanya **host, port, username, emailaddress**; kolom `password` **tidak dibaca/ditulis lagi** (Opsi C; password dari env `NOTIFICATION_SMTP_PASSWORD`). Data lama: rotasi password karena plaintext & ada di repo (D5).
- `fund.smslog`, `fund.smslogdeleted` — **riwayat legacy 437.420 + 58 baris, read-only** untuk menu "SMS Log"/"SMS Log Dihapus". Tidak ditulis lagi oleh sistem baru (hindari campur skema dengan outbox).
- `transaction.humancapitalbatch(item)`: `smslog_id/smslog_time` — untuk HC: tetap ditulis balik oleh worker (lihat 5.3) agar parity & idempotensi dengan data lama.

### 5.2 Migrasi baru (Opsi B) — usulan, **belum dibuat** (butuh persetujuan user; nuwis-db-migrator)
```sql
-- fund.notification_outbox (schema fund, portal zakat saja)
id              bigserial PK
batch_id        uuid NOT NULL            -- satu aksi "Kirim" = satu batch
channel         varchar(5)  NOT NULL     -- 'sms' | 'email'
kind            varchar(20) NOT NULL     -- 'donation' | 'donation_hc' | 'birthday' | 'bulk' | 'single'
legacy_type     smallint                 -- eSMSContent 1/2/3/4 (kompatibel laporan)
donor_id        integer                  -- nullable (nomor manual)
recipient       varchar(100) NOT NULL    -- phone (E.164) / email
subject         varchar(200)
body            text NOT NULL
status          varchar(10) NOT NULL DEFAULT 'QUEUED'  -- QUEUED|SENDING|SENT|FAILED|CANCELLED|UNKNOWN
attempts        smallint NOT NULL DEFAULT 0
next_attempt_at timestamptz NOT NULL DEFAULT now()
provider        varchar(20)              -- 'zenziva' | 'smtp' | 'null'
ext_message_id  varchar(60)
ext_status_code varchar(10)
ext_status_desc varchar(200)
error           varchar(500)
idempotency_key varchar(120) NOT NULL    -- UNIQUE; mis. 'sms:birthday:{donor_id}:{YYYY-MM-DD}', 'sms:hc:{batchitemid}', 'sms:donation:{donor_id}:{from}:{to}'
hc_batch_item_id integer                 -- link ke humancapitalbatchitem
created_by      varchar(50) NOT NULL     -- inputer_id atau 'SYSTEM' (scheduler)
branch_code     varchar(10)              -- bila scope cabang diterapkan (D4)
created_at      timestamptz NOT NULL DEFAULT now()
sent_at         timestamptz
deleted_at      timestamptz              -- soft delete log
deleted_by      varchar(50)
deleted_reason  varchar(200)
UNIQUE (idempotency_key); INDEX (status, next_attempt_at); INDEX (created_at); INDEX (donor_id)
```
Catatan: nomor/pesan disimpan penuh di DB (PII) — retensi & akses mengikuti RBAC; **jangan log** isi ke application log.

### 5.3 Pemetaan HC
Worker setelah `SENT` untuk `hc_batch_item_id`: `UPDATE transaction.humancapitalbatchitem SET smslog_id = <id referensi>, smslog_time = now()` — `smslog_id` legacy FK ke `smslog.log_id`; untuk baris baru gunakan **insert `fund.smslog` shadow row** (messagetype 1, ext*) agar kolom tetap bermakna dan UI HC "sudah terkirim" tetap benar. (D7: boleh juga tandai pakai `notification_outbox` saja & deprecate smslog — butuh keputusan.)

## 6. Placeholder & rendering (parity)
- `[NOMINAL]` → `Decimal` dibulatkan, format `#.###` (ribuan titik).
- `[PERIODE]` → SMS: `"Mei 26"` / `"Mei 26-Jun 26"`; Email: `"12 Des 26"` / `"1 Des 26 s/d 12 Des 26"`; bulan 3 huruf ID (`Jan Feb Mar Apr Mei Jun Jul Agt Sep Okt Nov Des`).
- `[NAMA]` → nama donor; dipotong sehingga `len(message) ≤ 160` (rumus legacy `160 - len(msg) + 6`).
- SMS dibatasi 160 karakter (1 segmen GSM-7); tolak karakter non-GSM atau beri peringatan segmen (D8).
- Render dilakukan **di server** (service.render_template) — preview & enqueue memakai fungsi yang sama.

## 7. Endpoint contract

Prefix api-python: `/api/fundraising/notification`. BFF meneruskan dengan `require_menu(<key>)`, menyuntik `inputer_id` dari session dan `branch scope` (jangan terima dari client).
Respons: `{data, meta}` / list `{data, pagination, meta}`; error `VALIDATION_ERROR` (422) dst. Semua JSON snake_case English.

### 7.1 Template (CRUD ringkas, Opsi A+)
| Method & path | Menu key (aksi) | Logika |
|---|---|---|
| `GET /templates/{kind}` | sms.template-donation / sms.template-birthday / email.template-donation / email.template-birthday (view) | `kind ∈ {sms_donation, sms_birthday, email_donation, email_birthday}` → `jenisbody` `SMS / SMSMILAD / Email / EmailMilad`, baris `isactive='T'`; 404→`{data:null}` |
| `PUT /templates/{kind}` | (edit) | validasi: body wajib; SMS ≤160; email subject wajib (≤30 sesuai kolom), body ≤2000. Transaksi: nonaktifkan lama (`isactive='F'`, `tanggalubah`, `userubah`) + INSERT baru `isactive='T'` (`tanggalinput`, `userinput=inputer_id`). Mengembalikan placeholder yang didukung per kind (`GET /templates/{kind}/placeholders`). |
| `GET /templates/{kind}/history` (opsional) | (view) | riwayat versi (paginated) |

### 7.2 Pengaturan pengirim email (Opsi C)
| `GET /email/sender` | email.sender-setting (view) | host, port, username, email_address, `password_set: bool` (tidak pernah mengembalikan password) |
| `PUT /email/sender` | (edit) | validasi host/port/email; password TIDAK diterima (dari env); audit log |
| `POST /email/sender/test` | (edit) | enqueue 1 email uji ke alamat operator (via outbox → worker) |

### 7.3 Generator / pengiriman (Opsi B/C)
| Method & path | Menu key | Logika |
|---|---|---|
| `GET /hc-batches?search=` | sms.generate-donation-hc | lookup `humancapitalbatch` (id, `batch_period_desc`) |
| `POST /generate/sms-donation` `{date_from,date_to,donor_status}` | sms.generate-donation | preview; SQL 5-JOIN legacy (parameter `$n`); HP donor individu/korporat per `donortype`; `date_from ≤ date_to` wajib; branch scope |
| `POST /generate/sms-donation-hc` `{batch_id}` | sms.generate-donation-hc | preview dari `humancapitalbatchitem` (HP tidak kosong, total>0), flag `already_sent` dari `smslog_id`; info total/terkirim/belum |
| `POST /generate/sms-bulk` `{message, donor_status}` | sms.generate-bulk | preview semua donor ber-HP (batas maks `NOTIFICATION_BULK_MAX`) |
| `POST /generate/sms-bulk/import` (multipart xlsx) | sms.generate-bulk | parse template `tplSMSdt` (kolom DonorId, Nama, Telepon, Pesan); validasi DonorId ada, telepon & pesan wajib, normalisasi nomor; batas ukuran/jumlah baris; mengembalikan preview (+ daftar error per baris) |
| `GET /templates/sms-bulk-import.xlsx` | sms.generate-bulk | unduh template Excel |
| `POST /generate/email-donation` / `POST /generate/email-bulk` | email.generate-donation / email.generate-bulk | analog; perbaiki join korporat (BUG #2); email butuh subjek/isi |
| `POST /sms/send` `{phone? , donor_id?, message}` | sms.send | kirim tunggal: **donor_id atau phone**; bila `donor_id` → nomor dari DB (bukan dari client); nomor manual → validasi format; enqueue (202) |
| `POST /outbox/enqueue` `{channel, kind, filter, selected_refs[]}` | key generator terkait (create) | re-generate server-side, `INSERT … ON CONFLICT (idempotency_key) DO NOTHING`; respons `{batch_id, queued, skipped_duplicates}`; batas per request & harian; audit |
| `GET /outbox/batches/{batch_id}` | key generator | ringkasan status per batch (poll) |
| `POST /outbox/batches/{batch_id}/cancel` | key generator (edit) | `QUEUED→CANCELLED` |

### 7.4 Log (laporan; tidak auto-load)
| Method & path | Menu key | Logika |
|---|---|---|
| `GET /sms/logs?date_from&date_to&type&status&page&limit` | sms.log (view) | gabungan: `fund.smslog` (legacy) `UNION ALL` `notification_outbox` (channel=sms, `deleted_at IS NULL`); kolom: tanggal, donor, nomor (masked kecuali permission), tipe (enum eSMSContent), pesan, status, message_id; urut `log_date,log_time`; default 25/halaman; tanggal ISO |
| `GET /sms/logs/export` (xlsx) | sms.log (view) | stream via BFF (`Content-Disposition`); **pemetaan status tanpa KeyError** (status tak dikenal → tampil apa adanya) |
| `DELETE /sms/logs` `{ids[], reason}` | sms.log (**delete**, hanya ADMIN) | soft-delete (`deleted_at/by/reason`) untuk baris outbox; baris legacy `smslog` → pindah ke `smslogdeleted` (`deleted_datetime`, `deleted_userid`) bila user memutuskan perilaku hapus legacy dipertahankan (D9) |
| `GET /sms/logs/deleted?...` + `/export` | sms.log-deleted (view) | `fund.smslogdeleted` + outbox `deleted_at IS NOT NULL` |

### 7.5 Scheduler birthday (flag `NOTIFICATION_BIRTHDAY_ENABLED`, default **false**)
- Loop di `lifespan` (pola sweeper) cek tiap menit; jalan sekali/hari ±09:00 WIB; **`pg_try_advisory_lock`** agar satu instance saja.
- Penerima: donor individu aktif, tgl lahir = hari ini, HP valid; `idempotency_key='sms:birthday:{donor_id}:{YYYY-MM-DD}'` (tidak bisa terkirim ganda walau job diulang).
- `created_by='SYSTEM'` eksplisit (sesuai `actor.py`).
- Email birthday: **tidak ada di legacy** → default tidak dibangun (D3).

## 8. Provider adaptor

```python
# kontrak (bukan implementasi) — api-python/app/modules/fundraising/notification/providers/base.py
class SendResult(NamedTuple):
    ok: bool; retryable: bool
    ext_message_id: str | None; status_code: str | None; status_desc: str | None

class SmsProvider(Protocol):
    name: str
    async def send(self, to: str, text: str, *, reference: str) -> SendResult: ...
class EmailProvider(Protocol):
    name: str
    async def send(self, to: str, subject: str, body: str, *, reference: str) -> SendResult: ...
```
- `ZenzivaSmsProvider` — HTTPS POST (`httpx`, timeout 30, **verifikasi TLS**), kredensial dari env (`NOTIFICATION_ZENZIVA_*`); interpretasi respons: `status==1` sukses; `99` kredit habis → **FAILED non-retryable + alert**; `0`/timeout → retryable.
- `NullSmsProvider` (default dev/test) — tidak mengirim, hanya menandai `SENT(provider=null)`; dipilih lewat `NOTIFICATION_SMS_PROVIDER=null|zenziva`. **Default null** supaya dev/E2E tidak mengirim SMS nyata.
- `SmtpEmailProvider` — `aiosmtplib` STARTTLS, kredensial env; satu koneksi per batch worker.
- Provider masa depan (WhatsApp Cloud API/Fonnte/dll.) cukup implement protocol + daftar di factory.
- **Opsi eksternal** bila user tidak mau worker di api-python: outbox yang sama dikonsumsi service terpisah — kontrak tabel tidak berubah.

## 9. Frontend (web-vue, `modules/fundraising/`)

Menu key baru (tambah ke `MENU_KEYS`, route `meta.menu_key`, seed): lihat MIGRATION_ANALYSIS › FITUR LIST.
Sidebar `fundraising/menu.ts`: tambah group `sms-gateway` ("SMS Gateway") & `email-gateway` ("Email Gateway") di bawah "Kegiatan" (urutan sama menu legacy).
Routes (English kebab-case):

| Route | View (folder `views/gateway/…`) |
|---|---|
| `/fundraising/sms/template-donation` , `/template-birthday` | `sms/SmsTemplateView.vue` (satu komponen, param `kind`) |
| `/fundraising/sms/generate-donation-hc` | `sms/SmsGenerateHcView.vue` |
| `/fundraising/sms/generate-donation` | `sms/SmsGenerateDonationView.vue` |
| `/fundraising/sms/generate-bulk` | `sms/SmsGenerateBulkView.vue` |
| `/fundraising/sms/send` | `sms/SmsSendView.vue` |
| `/fundraising/sms/log` , `/log-deleted` | `sms/SmsLogView.vue` (param `deleted`) |
| `/fundraising/email/sender-setting` | `email/EmailSenderSettingView.vue` |
| `/fundraising/email/template-donation` , `/template-birthday` | `email/EmailTemplateView.vue` |
| `/fundraising/email/generate-donation` , `/generate-bulk` | `email/EmailGenerateView.vue` |

Pola UI generator: toolbar filter → "Tampilkan" → tabel preview (Paginator **di atas**, 25/halaman) dengan checkbox, "Pilih semua/Batal semua", ringkasan (total / terpilih / sudah terkirim), tombol "Kirim (N)" dengan **konfirmasi Modal berisi jumlah penerima**; setelah enqueue tampilkan progres batch (poll 5 dtk) — loading/toast sukses/error wajib (rule 9). Nomor HP ditampilkan ter-mask (`0812****345`) di preview.
SMS Log: **tidak auto-load**; "Tampilkan" memuat; export disabled sampai ada data; tanggal `dmy()`; `DateField`.
Counter karakter live untuk SMS template/bulk (≤160); placeholder chip (klik menyisipkan `[NOMINAL]`/`[PERIODE]`/`[NAMA]`).
Role-based UI via `auth.menus[]` (rule 10); tombol hapus log hanya bila menu action `delete`.

## 10. Keamanan (checklist A–F diterapkan)
- A3/A11: otorisasi di BFF (`require_menu`) **dan** validasi ulang scope di api-python; endpoint hapus log hanya ADMIN.
- Branch: tentukan di D4; bila ya, generator hanya donor dalam cabang user (`'single'`), BFF mengunci `primary_branch`.
- Idempotensi (`idempotency_key`) mencegah SMS ganda (scheduler, klik ganda, retry).
- Server menurunkan nomor dari `donor_id` (bukan dari client); import Excel dibatasi (ukuran, baris, tipe file), nomor dinormalisasi.
- Batas: `NOTIFICATION_BULK_MAX` per request, `NOTIFICATION_DAILY_MAX` per hari; konfirmasi jumlah.
- Secrets hanya env; **rotasi kredensial Zenziva & SMTP & Gmail lama** (sudah tersebar di repo legacy); tidak ada secret di dokumen/log/E2E.
- Logging: tidak mencatat isi pesan/nomor lengkap di app log; `audit_log` mencatat siapa enqueue/hapus/ubah template/ubah pengirim (tanpa nilai secret).
- XSS: pesan email plain-text; di UI tampilkan dengan interpolasi `{{ }}` (tanpa `v-html`).
- SQL parametrik (asyncpg), `CAST(x AS type)`.

## 11. Risiko & mitigasi

| Risiko | Mitigasi |
|---|---|
| SMS massal tak sengaja ke ±14k donor | konfirmasi jumlah, batas, scope cabang, NullProvider default, flag env untuk produksi |
| Kredit Zenziva habis (terjadi 4.524×) | status `99` → FAILED + alert; halaman log menampilkan; jangan retry otomatis |
| Worker mati di tengah kirim | status `SENDING` + sweeper → `UNKNOWN` (tak auto-resend) |
| Kredensial lama bocor | rotasi + env-only |
| Data legacy besar (437k) | log legacy read-only + filter tanggal wajib + index `log_date` (cek `EXPLAIN`; jangan ALTER) |
| Provider berubah | adaptor + `NullSmsProvider` untuk test |
