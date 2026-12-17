# TSD Fund / Penghimpunan — Notifikasi SMS & Email (fund.emailbody · tulis langsung, tanpa pengiriman)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | Mengelola **template pesan** (SMS & Email, notifikasi donasi & ulang tahun), melihat **alamat pengirim email** (read-only), dan melihat **SMS Log** + **SMS Log Dihapus** (read-only). **Tidak ada pengiriman** SMS/email, generator, worker, atau scheduler (Opsi A / K4) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | Template: `fundraising.sms.template-donation`, `fundraising.sms.template-birthday`, `fundraising.email.template-donation`, `fundraising.email.template-birthday` (aksi `view`/`edit`) · Pengirim: `fundraising.email.sender-setting` (`view`) · Log: `fundraising.sms.log`, `fundraising.sms.log-deleted` (`view`) — `menu-keys.ts:116-122` |
| entity_type | – (**tanpa otorisasi**; tulis langsung ke `fund.emailbody`) |
| Kode transaksi | – |
| Tabel yang ditulis | `fund.emailbody` (U nonaktif versi lama + I versi baru), `fund.id_gen` (U/I `EmailBody`); audit `isf_auth.audit_log` (DB auth). Dibaca: `fund.senderemail`, `fund.smslog`, `fund.smslogdeleted`, `fund.donor`, `fund.enum_int` |
| File acuan FE | `web-vue/src/modules/fundraising/views/notification/{NotificationTemplateView,EmailSenderView,SmsLogView}.vue`, `types/notification.ts`, `routes.ts:96-141` |
| File acuan BFF | `bff-api/app/modules/fundraising/notification.py` |
| File acuan api-python | `api-python/app/modules/fundraising/notification/{router,service,repo,schema}.py`; helper `app/shared/actor.py` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Modul ini **tidak** lewat maker-checker
> ([../finance/00-authorization.md](../finance/00-authorization.md) tidak berlaku); Cell B4 = "Transaksi DB & urutan tulis".

Ringkasan:

1. Empat jenis template (`kind`): `sms-donation`, `sms-birthday`, `email-donation`, `email-birthday` — satu halaman (`NotificationTemplateView`) dipakai empat route, dibedakan prop `kind` dan `meta.menu_key`.
2. Simpan template = **versioning append-only (parity legacy)**: semua versi aktif jenis itu di-`UPDATE isactive='F'`, lalu `INSERT` versi baru `isactive='T'` — dalam satu transaksi di bawah advisory lock. Bila isi (dan subjek) tidak berubah → tidak ada penulisan (`changed=false`).
3. Batas panjang ditegakkan di service sesuai kolom legacy (tanpa ALTER): SMS ≤ 160 karakter, email body ≤ 2000, subjek email ≤ 30.
4. Halaman Pengirim Email hanya menampilkan `emailaddress` pengirim aktif; kolom `password/host/username` **tidak pernah** di-SELECT. Tidak ada endpoint ubah pengirim.
5. SMS Log / Log Dihapus adalah laporan: **tidak auto-load**; data hanya diambil saat tombol "Tampilkan"; nomor HP dimasker server-side; rentang tanggal ≤ 366 hari; difilter cabang lewat cabang donatur.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/notification/{sms|email}/…"]
        A2["A2 Template · Pengirim · SMS Log"]
        A3["A3 GET template · GET sender"]
        A4["A4 Simpan template (PUT)"]
        A5["A5 SMS Log (Tampilkan) · SMS Log Dihapus"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 _template_guard(kind→menu) · require_menu<br/>inputer_id dari session · audit notification_template_update"]
    end
    subgraph API["api-python"]
        B2["B2 TemplateUpdateBody"]
        B3["B3 validate_template · require_actor"]
        B4["B4 update_template — 1 transaksi + advisory lock"]
        B5["B5 get_sender · list_sms_logs (baca)"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        E[("fund.emailbody · fund.id_gen")]
        L[("fund.smslog · smslogdeleted · senderemail · donor · enum_int")]
    end
    A2 --> A3 -. GET .-> E
    A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> E
    A5 --> B1 --> B5 -. SELECT .-> L
    A3 -. GET sender .-> B5
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan template | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | SMS Log / Log Dihapus / Pengirim | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (B4.1–B4.4) | SIMPAN | B3 | B6 |
| [B5](#cell-b5) | Query baca (template, pengirim, SMS log) | Referensi | A3, A5 | – |
| [B6](#cell-b6) | Hasil & error | HASIL | B3–B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen · props | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/notification/sms/template-donation` | `fundraising-notification-sms-template-donation` | `NotificationTemplateView` · `kind='sms-donation'` | `fundraising.sms.template-donation` |
| `/fundraising/notification/sms/template-birthday` | `…-sms-template-birthday` | idem · `kind='sms-birthday'` | `fundraising.sms.template-birthday` |
| `/fundraising/notification/email/template-donation` | `…-email-template-donation` | idem · `kind='email-donation'` | `fundraising.email.template-donation` |
| `/fundraising/notification/email/template-birthday` | `…-email-template-birthday` | idem · `kind='email-birthday'` | `fundraising.email.template-birthday` |
| `/fundraising/notification/email/sender` | `fundraising-notification-email-sender` | `EmailSenderView` | `fundraising.email.sender-setting` |
| `/fundraising/notification/sms/log` | `fundraising-notification-sms-log` | `SmsLogView` | `fundraising.sms.log` |
| `/fundraising/notification/sms/log-deleted` | `fundraising-notification-sms-log-deleted` | `SmsLogView` · `deleted=true` | `fundraising.sms.log-deleted` |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:96-141`; sidebar `menu.ts:41-52`.

- `NotificationTemplateView` membaca menu key dari `route.meta.menu_key` (`:21`): `perm = usePermission(menu_key)`. Textarea `readonly` dan tombol Simpan/penanda disembunyikan/dinonaktifkan tanpa `edit`; teks "Anda hanya memiliki akses lihat." (`:151`).
- Guard router kosmetik; BFF tetap 403 `MENU_DENIED`. Aksi BFF diturunkan dari method: GET→`view`, PUT→`edit`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**Template** (`NotificationTemplateView.vue`):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Subjek *(email saja)* | `subject` | string | ya (email) | tidak kosong; `≤ max_subject_length` (dari server, default 30) | `Input` |
| Isi Pesan | `body` | string | ya | tidak kosong; `≤ max_body_length` (SMS 160 / email 2000, dari server) | `<textarea>` |
| Penanda (`[NOMINAL]`, `[PERIODE]`, `[NAMA]`) | – | tombol | – | menambahkan teks ke akhir `body` | `button` |

`canSave = canEdit && dirty && !overLimit && !saving && body.trim() !== '' && (!isEmail || subject.trim() !== '')` (`:37-39`). Penghitung karakter `n/max`. Info "Terakhir diubah <dmy> HH:MM oleh <user>" dari versi aktif. Bila belum ada template aktif: "Belum ada template aktif untuk jenis pesan ini."

**Pengirim** (`EmailSenderView.vue`): hanya menampilkan `email_address` dan `configured` (read-only).

**SMS Log** (`SmsLogView.vue`): filter `date_from`/`date_to` (`DateField`, default hari ini), `message_type` (`Select`: Semua, 1 SMS Notifikasi Donasi, 2 Ulang Tahun, 3 SMS Bebas Massal, 4 SMS Bebas Tunggal, 5 SMS Balasan), tombol **Tampilkan**; pagination di atas tabel (`LIMIT=25`), "Menampilkan X–Y dari Z catatan".

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| mount `NotificationTemplateView` (`load`, `:52-62`) | `GET /api/fundraising/notification/templates/{kind}` | label, channel, batas panjang, penanda, template aktif |
| mount `EmailSenderView` (`load`, `:13`) | `GET /api/fundraising/notification/email/sender` | alamat pengirim |
| **tidak** ada auto-load di `SmsLogView` | – | prompt kosong sampai "Tampilkan" |

<a id="cell-a4"></a>
### Cell A4 · Simpan template

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def save():                                              # NotificationTemplateView.vue:64-79
    if not canSave: return
    saving = True
    try:
        res = PUT /api/fundraising/notification/templates/{kind}  {body, subject: subject if isEmail else None}
        apply(res)                                              # perbarui info + teks
        toast.success('Tidak ada perubahan pada template' if res.changed is False else 'Template berhasil disimpan')
    except ApiError as e: toast.error(e.message or 'Gagal menyimpan template')
    finally: saving = False
```

```json
{ "body": "Assalamu'alaikum [NAMA], terima kasih donasi [NOMINAL] periode [PERIODE].", "subject": null }
```

Email: `{ "body": "…", "subject": "Terima kasih donasi Anda" }`. Error: 401 → login; 403 `MENU_DENIED`; 404 `NOT_FOUND` "Jenis template tidak dikenal"; 422 `VALIDATION_ERROR` (pesan di toast).

<a id="cell-a5"></a>
### Cell A5 · SMS Log / Log Dihapus

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

```python
async def load():                                              # SmsLogView.vue:38-70
    if not date_from or not date_to: toast.warning('Tanggal awal dan akhir wajib diisi'); return
    if date_from > date_to: toast.warning('Tanggal awal tidak boleh lebih besar dari tanggal akhir'); return
    loading = True
    try:
        res = GET /api/fundraising/notification/sms/logs[/deleted]  ?date_from&date_to&page&limit=25[&message_type]
        rows, totalPages, total = res.rows, res.pagination.total_pages, res.pagination.total
        loaded = True
    except ApiError as e: errorMsg = e.message; toast.error(...); rows = []
    finally: loading = False
```

`show()` mereset `page=1` lalu `load()`; prev/next memanggil `load()` ulang. Kolom Status/ID Pesan hanya pada log biasa; "Dihapus (waktu, oleh)" hanya pada arsip. Nomor HP sudah ter-mask dari server.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B3](#cell-b3)

Prefix `/api/fundraising/notification` (`notification.py:31`). `_TEMPLATE_MENU` (`:22-27`): `kind` → menu key; `kind` tak dikenal → 404 `NOT_FOUND` "Jenis template tidak dikenal" (`_template_guard`, `:34-39`).

| Method · path | Gate | Target api-python |
|---|---|---|
| `GET /templates/{kind}` | `require_menu(menu(kind))` → `view` | `GET /templates/{kind}` |
| `PUT /templates/{kind}` | `require_menu(menu(kind))` → `edit` | `PUT /templates/{kind}` body `{body, subject, inputer_id}` |
| `GET /email/sender` | `require_menu('fundraising.email.sender-setting')` | `GET /email/sender` |
| `GET /sms/logs` | `require_menu('fundraising.sms.log')`; `date_from/date_to` wajib pola `^\d{4}-\d{2}-\d{2}$`; `message_type` 1–5; `limit` ≤ 200 | `GET /sms/logs` + `scope_branch` |
| `GET /sms/logs/deleted` | `require_menu('fundraising.sms.log-deleted')`; parameter sama | `GET /sms/logs/deleted` + `scope_branch` |

```python
async def put_template(request, kind):                                  # notification.py:48-66
    body = await session_json(request, identity=('inputer_id',), branch_field=None)   # inputer_id SELALU = user session
    downstream = PUT /api/fundraising/notification/templates/{kind}  json={k: body.get(k) for k in ('body','subject','inputer_id')}
    if downstream.status_code == 200 and audit:
        audit.log('notification_template_update', user_id=session_user_id, payload={'kind': kind, 'changed': bool(data.changed)})   # tanpa isi template
    return downstream
```

`branch_scope(request)` dikirim sebagai `scope_branch` hanya untuk log (`_logs`, `:75-82`); template bersifat global (tanpa cabang).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`notification/schema.py` — `TemplateUpdateBody`:

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `body` | str | ya | – | `max_length=5000` (pydantic; batas kasar) |
| `subject` | `str\|None` | – | `None` | `max_length=500` (batas kasar) |
| `inputer_id` | `str\|None` | – | `None` | diisi BFF dari session; kosong → `MissingIdentityError` |

Batas sebenarnya ditegakkan service ([B3](#cell-b3)). Query log: `date_from`/`date_to` `datetime.date`, `message_type` 1–5, `page ≥ 1`, `limit` 1–200 (`router.py:77-87`).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
KINDS = {                                                               # service.py:40-45 (jenisbody = discriminator fund.emailbody.jenisbody — JANGAN diubah)
  'sms-donation':   ('SMS',      'sms'),   'sms-birthday':   ('SMSMILAD',  'sms'),
  'email-donation': ('Email',    'email'), 'email-birthday': ('EmailMilad','email')}
SMS_MAX, BODY_MAX, SUBJECT_MAX, MAX_LOG_RANGE_DAYS = 160, 2000, 30, 366

def validate_template(kind, body, subject):                             # service.py:52-66
    body_clean = (body or '').strip()
    if not body_clean: raise ValueError('Isi pesan wajib diisi')
    if len(body_clean) > kind.body_max: raise ValueError(f'Isi pesan tidak boleh lebih dari {kind.body_max} karakter')   # sms 160 / email 2000
    if kind.channel == 'email':
        subject_clean = (subject or '').strip()
        if not subject_clean: raise ValueError('Subjek wajib diisi')
        if len(subject_clean) > 30: raise ValueError('Subjek tidak boleh lebih dari 30 karakter')
        return body_clean, subject_clean
    return body_clean, None                                             # SMS: tanpa subjek

actor = require_actor(inputer_id, 'inputer_id')                         # kosong → MissingIdentityError → 400 VALIDATION_ERROR (handler global)
```

Router: `ValueError` → **422** `VALIDATION_ERROR` (`router.py:58-63`); exception lain → 500 `INTERNAL_ERROR` (`safe_error`). Validasi log: `validate_log_range` — `date_from > date_to` → "Tanggal awal tidak boleh lebih besar dari tanggal akhir"; `(date_to − date_from).days ≥ 366` → "Rentang tanggal maksimal 366 hari" (422).
Penanda `[NAMA]`, `[NOMINAL]`, `[PERIODE]` hanya **informasi** (render oleh generator legacy); isi tidak divalidasi terhadap daftar penanda.

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B6](#cell-b6)

`update_template` (`service.py:95-121`):

```python
async def update_template(kind, body, subject, inputer_id):
    actor = require_actor(inputer_id, 'inputer_id')
    body_clean, subject_clean = validate_template(kind, body, subject)
    async with transaction() as conn:                                   # ← batas transaksi DB
        sql("B4.1")                                                     # advisory lock global untuk SEMUA jenis template
        current = sql("B4.2")                                           # versi aktif terbaru, FOR UPDATE
        if current and current.body == body_clean and (current.subject or None) == subject_clean:
            return payload(current, changed=False)                      # tidak ada penulisan
        sql("B4.3")                                                     # nonaktifkan semua versi aktif jenis ini
        new_id = next_template_id(conn)                                 # B4.4 (fund.id_gen 'EmailBody')
        sql("B4.5")                                                     # INSERT versi baru aktif
        row = sql("B4.2'")                                              # baca ulang versi aktif (tanpa FOR UPDATE)
    return payload(row, changed=True)
```

```sql
-- B4.1  serialisasi penomoran emailbodyid   service.py:107   ($1 = 'fund.emailbody.template')
SELECT pg_advisory_xact_lock(hashtext($1));

-- B4.2  repo.get_active_template(for_update=True)   repo.py:23-35   ($1 = jenisbody)
SELECT emailbodyid AS id, jenisbody, subject, body, userinput AS updated_by,
       to_char(tanggalinput, 'YYYY-MM-DD HH24:MI:SS') AS updated_at
FROM fund.emailbody WHERE jenisbody = $1 AND isactive = 'T'
ORDER BY emailbodyid DESC LIMIT 1 FOR UPDATE;

-- B4.3  repo.deactivate_templates   repo.py:38-47   ($1 = jenisbody, $2 = actor)
UPDATE fund.emailbody SET isactive = 'F', tanggalubah = LOCALTIMESTAMP, userubah = $2
WHERE jenisbody = $1 AND isactive = 'T';

-- B4.4  repo.next_template_id   repo.py:49-60
SELECT last_id FROM fund.id_gen WHERE id_code = 'EmailBody' FOR UPDATE;
UPDATE fund.id_gen SET last_id = $1 WHERE id_code = 'EmailBody';              -- $1 = last_id+1
-- (fallback bila baris belum ada)
SELECT COALESCE(MAX(emailbodyid), 0) + 1 FROM fund.emailbody;
INSERT INTO fund.id_gen(id_code, last_id, locked) VALUES('EmailBody', $1, 'F');

-- B4.5  repo.insert_template   repo.py:63-74   ($1=id, $2=jenisbody, $3=subject, $4=body, $5=actor)
INSERT INTO fund.emailbody (emailbodyid, jenisbody, subject, body, isactive, userinput, tanggalinput)
VALUES ($1, $2, $3, $4, 'T', $5, LOCALTIMESTAMP);
```

Tabel kolom → sumber nilai (B4.3 + B4.5):

| Tabel · kolom | Nilai | Asal |
|---|---|---|
| `fund.emailbody.isactive` (versi lama) | `'F'` | konstanta |
| `fund.emailbody.userubah` / `tanggalubah` (versi lama) | `actor` / `LOCALTIMESTAMP` | session user / waktu DB |
| `fund.emailbody.emailbodyid` (baru) | `new_id` | `fund.id_gen` `EmailBody` (B4.4; PK tanpa default) |
| `fund.emailbody.jenisbody` | `SMS` / `SMSMILAD` / `Email` / `EmailMilad` | konstanta dari `kind` |
| `fund.emailbody.subject` | `subject_clean` (email) / `NULL` (SMS) | payload |
| `fund.emailbody.body` | `body_clean` | payload (strip) |
| `fund.emailbody.isactive` (baru) | `'T'` | konstanta |
| `fund.emailbody.userinput` / `tanggalinput` | `actor` / `LOCALTIMESTAMP` | session user (`inputer_id`) / waktu DB |

Struktur (DB dev): `jenisbody varchar(10)`, `subject varchar(30)`, `body varchar(2000)`, `isactive varchar(1)`, `userinput/userubah varchar(50)`, `tanggalinput/tanggalubah timestamp`. Distribusi data dev: `SMS` T=1/F=37/NULL=5, `SMSMILAD` T=1/F=4, `Email` T=1/F=8, **`EmailMilad` belum punya baris**.

> Output: 1 `UPDATE` (≥ 0 baris nonaktif) + 1 `INSERT` baris `fund.emailbody` aktif + 1 update counter `fund.id_gen`. Versi lama **tidak dihapus** (riwayat). Isi sama → 0 penulisan.

<a id="cell-b5"></a>
### Cell B5 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

```sql
-- B5.a  template aktif (GET)   repo.py:23-35 (tanpa FOR UPDATE)   -- $1 = jenisbody  (sama dengan B4.2)

-- B5.b  alamat pengirim (HANYA emailaddress)   repo.py:14-20
SELECT emailaddress AS email_address FROM fund.senderemail WHERE isactive = 'T' ORDER BY idsenderemail DESC LIMIT 1;

-- B5.c  SMS Log (deleted=False)   repo.py:80-107,110-139   ($1=date_from, $2=date_to, [$3=message_type], [$n=scope_branch])
SELECT l.log_id, l.donorid AS donor_id, d.donorname AS donor_name, l.phonenumber AS phone_number,
       l.messagetype AS message_type, e.enum_description AS message_type_label, l.message,
       to_char(l.log_date,'YYYY-MM-DD') AS log_date, to_char(l.log_time,'HH24:MI:SS') AS log_time,
       l.userid AS user_id, l.extmsgstatusdesc AS status, l.extmessageid AS message_id,
       CAST(NULL AS varchar) AS deleted_at, CAST(NULL AS varchar) AS deleted_by
FROM fund.smslog l
LEFT JOIN fund.donor d ON d.donorid = l.donorid
LEFT JOIN fund.enum_int e ON e.enum_name = 'eSMSContent' AND e.enum_value = l.messagetype
WHERE l.log_date >= CAST($1 AS date) AND l.log_date < CAST($2 AS date) + 1
  [AND l.messagetype = $3] [AND d.branchcode = $n]
ORDER BY l.log_date DESC, l.log_time DESC, l.log_id DESC LIMIT {limit} OFFSET {offset};
-- COUNT(*) dengan FROM/JOIN/WHERE yang sama.
-- B5.d  SMS Log Dihapus: FROM fund.smslogdeleted l (kolom status/message_id = NULL; deleted_at = to_char(l.deleted_datetime), deleted_by = l.deleted_userid)
```

Pasca-query: `phone_number` di-mask `mask_phone` (`service.py:130-137`): `0812*****890` (4 digit awal + 3 akhir; < 8 karakter ditutup penuh). `limit`/`offset` diinterpolasi sebagai `int(...)` (bukan bind) — aman karena sudah dipaksa integer.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B5

| Kondisi | HTTP / kode | Data DB |
|---|---|---|
| `kind` tak dikenal | 404 `NOT_FOUND` "Jenis template tidak dikenal" | – |
| Tanpa menu/aksi | 403 `MENU_DENIED` (BFF) | – |
| DB down | 503 `DB_UNAVAILABLE` | – |
| `inputer_id` kosong | 400 `VALIDATION_ERROR` "Identitas pengguna (inputer_id) wajib diisi" | – |
| Isi/subjek kosong atau melebihi batas | 422 `VALIDATION_ERROR` | – |
| Isi sama dengan versi aktif | 200 `{… , changed:false}` | – (tanpa tulis) |
| Simpan sukses | 200 `{… , changed:true, template:{id, subject, body, updated_by, updated_at}}` | B4.3 + B4.5 + counter; audit BFF |
| Rentang log tidak valid / > 366 hari | 422 `VALIDATION_ERROR` | – |
| Log kosong | 200 `rows: []`, `pagination.total=0` | – |

---

## Matriks skenario → data terbentuk

| Skenario | `fund.emailbody` | `fund.id_gen` (`EmailBody`) | `isf_auth.audit_log` |
|---|---|---|---|
| Ubah template (isi berbeda), ada versi aktif | U (versi aktif → `'F'`) + I (versi baru `'T'`) | U | 1 I (`changed:true`) |
| Ubah template, belum ada versi aktif (mis. `EmailMilad`) | I saja | U | 1 I (`changed:true`) |
| Simpan dengan isi sama | – | – | 1 I (`changed:false`) |
| Isi kosong / > batas / subjek kosong (email) | – (422) | – | – |
| Lihat template / pengirim / SMS log / log dihapus | – (baca) | – | – |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Muat template | A3 | `NotificationTemplateView.vue:52-62` | B5.a |
| Simpan template | A4 | `NotificationTemplateView.vue:64-79` | – |
| BFF guard & PUT + audit | B1 | `bff-api/…/notification.py:34-66` | – |
| Validasi | B3 | `notification/service.py:52-66`, `router.py:37-51` | – |
| Versioning template | B4 | `notification/service.py:95-121`, `repo.py:23-74` | B4.1–B4.5 |
| Pengirim | B5 | `service.py:124-127`, `repo.py:14-20` | B5.b |
| SMS log (+ mask) | B5 | `service.py:130-170`, `repo.py:80-139` | B5.c, B5.d |
| E2E | – | `/testing/api-e2e/e2e-fund-gateway-sms-email.sh` | – |

## Catatan review

1. ⚠ **Tidak ada pengiriman** (Opsi A/K4): perubahan template tidak berefek pada pesan nyata sampai generator legacy membacanya. Template hanya diedit; tidak ada tombol uji kirim. Dokumentasikan agar operator tidak mengira pesan terkirim dari sistem ini.
2. ⚠ **Menu `fundraising.email.sender-setting` bernama "Pengaturan Pengirim Email" tetapi hanya baca**: tidak ada endpoint ubah (`senderemail` ditulis legacy). Kolom `password` tidak pernah dibaca (`repo.py:13` komentar) — baik; tetapi data kredensial tetap ada di tabel.
3. ⚠ **Batas SMS 160 dihitung pada template berisi penanda** (`[NAMA]`, `[NOMINAL]`, `[PERIODE]`), bukan pada pesan yang dirender; hasil render dapat melebihi 160 karakter (segmen ganda). `fund.smslog.message` sendiri `varchar(300)`.
4. ⚠ **Penanda tidak divalidasi**: penanda salah ketik (mis. `[NAMAA]`) tersimpan apa adanya; hanya tombol bantu yang menambahkan penanda valid. `email-birthday` tidak punya daftar penanda sama sekali.
5. ⚠ **Satu advisory lock untuk semua jenis** (`hashtext('fund.emailbody.template')`) → simpan template jenis berbeda saling serialisasi (aman, tapi throughput rendah). Counter `id_gen` `EmailBody` dipakai bersama dan **hanya aman** karena lock ini (komentar `repo.py:50`); jalur legacy yang menulis `emailbody` tanpa lock bisa bentrok.
6. ⚠ **`userinput`/`userubah` diisi `actor` apa adanya** = `str(session.user_id)` (`session_ctx.py:49-54`, tanpa normalisasi huruf besar). Transaksi finance menyimpan inputer `upper()` (lihat 01 di folder finance); di sini kapitalisasi mengikuti isi session — konsistensi dengan data legacy tidak diverifikasi.
7. ⚠ **Baris legacy `isactive IS NULL`** (5 baris `SMS` di DB dev) tidak tersentuh `deactivate_templates` (`WHERE isactive='T'`) dan tidak pernah dibaca `get_active_template`; aman, tapi menunjukkan data historis tak konsisten.
8. ⚠ **Audit dicatat meski `changed=false`** (`notification.py:58-64` mengaudit semua respons 200).
9. ⚠ **Filter cabang SMS Log lewat cabang donatur**: log tanpa donor (`donorid` NULL / donor tak ada) **hilang** bagi user single-branch (`repo.py` komentar `add_branch_filter … d.branchcode`), sedangkan user all-access melihatnya. `smslog` tidak punya kolom cabang.
10. ⚠ **Jumlah rentang**: `(date_to − date_from).days ≥ 366` ditolak → rentang inklusif maksimum 366 hari (selisih 365). Pesan "maksimal 366 hari" konsisten, tetapi FE tidak membatasi rentang (hanya `from ≤ to`) sehingga pelanggaran baru muncul sebagai 422.
11. Template/log bersifat **global per DB** (tidak ada kolom cabang di `fund.emailbody`): semua cabang berbagi template yang sama; pembeda hak hanya per menu.
