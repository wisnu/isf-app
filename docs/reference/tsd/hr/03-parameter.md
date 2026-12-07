# TSD HR / Kepegawaian — Parameter HR (Kode Absensi & Jam Kerja)

| Item | Nilai |
|---|---|
| Dokumen | TSD · modul HR · review DB & alur proses |
| Fungsi | (1) CRUD kode absensi `personalia.attendancesymbols`; (2) ubah jam kerja global (`BEGINTIME`/`ENDTIME`) di `personalia.parameterglobal`. **Tulis langsung — tanpa maker-checker** |
| Portal Zakat | `apps_zakat/*`, DB `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.parameter.attendance-codes` (`view`/`detail`/`tambah`/`edit`/`hapus`), `hr.parameter.work-hours` (`view`/`edit`) |
| entity_type | – (tidak memakai `otorisasi.submission`) |
| Kode transaksi | – |
| File acuan FE | `web-vue/src/modules/hr/views/parameter/{AttendanceCodeListView,WorkHoursView}.vue`, `routes.ts`, `menu.ts` |
| File acuan BFF | `bff-api/app/modules/hr/parameter.py`, `hr/_common.py` (`SymbolQuery`, `audit_hr`, `relay`) |
| File acuan api-python | `api-python/app/modules/hr/parameter/attendance_codes/{router,schema,service}.py`, `hr/parameter/work_hours/{router,schema,service}.py` |
| ADR | [`docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md) |

> Path `file:baris` relatif ke `apps_zakat/`. Tidak ada fase ② (tanpa otorisasi); rujukan maker-checker hanya konteks:
> [../finance/00-authorization.md](../finance/00-authorization.md) ([#cell-b3](../finance/00-authorization.md#cell-b3), [#cell-b5](../finance/00-authorization.md#cell-b5), [#cell-b6](../finance/00-authorization.md#cell-b6), [#cell-b10](../finance/00-authorization.md#cell-b10)).

Ringkasan:

1. **Kode absensi**: master simbol (PK `attendancesymbol` varchar(10)) beserta deskripsi dan status (`H` Hadir, `I` Izin, `A` Alpa, `C` Cuti, `T` Terlambat, `S` Sakit). Create/update/delete memakai advisory lock 8_004_005 + `FOR UPDATE`; delete diblok bila simbol sudah dipakai `personalia.attendance`.
2. **Jam kerja**: dua baris `parameterglobal` (`BEGINTIME`, `ENDTIME`, `tipe_parameter='H'`) di-*upsert* dalam satu transaksi; disimpan sebagai string `HH.MM`, ditampilkan `HH:MM`. Dibaca modul absensi (`hr/attendance/repo.py:62-77`) untuk menghitung keterlambatan.
3. Hak seed (`seed-menu-hr-org-master.sql`): kode absensi — `ADM`, `GA`, `SPVGA` penuh; jam kerja — `ADM`, `GA`, `SPVGA`, `SPVADM` `view`/`detail`/`edit`.
4. Tidak ada kolom aktor di kedua tabel; jejak hanya `audit_hr` BFF (best-effort).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · views/parameter"]
        A2["A2 AttendanceCodeListView · WorkHoursView"]
        A4["A4 Simpan"]
    end
    subgraph BFF["BFF · hr/parameter.py"]
        B1["B1 require_menu(key, aksi) · audit_hr"]
    end
    subgraph API["api-python · hr/parameter/*"]
        B3["B3 validasi + lock"]
        B4["B4 transaksi tulis langsung"]
    end
    subgraph DB["PostgreSQL · personalia"]
        S[("attendancesymbols")]
        G[("parameterglobal BEGINTIME/ENDTIME")]
        AT[("attendance (dibaca: cek IN_USE)")]
    end
    A2 --> A4 --> B1 --> B3 --> B4 --> S & G
    B3 -. cek pakai .-> AT
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (kode absensi & jam kerja) | FE → SIMPAN | A2 | B1 |
| [A5](#cell-a5) | Ubah / hapus kode absensi | FE → SIMPAN | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (B4.1–B4.2) | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Hasil & error | HASIL | B4 | – |
| [B6](#cell-b6) | Query baca | Referensi | A2 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route name | Komponen | `meta.menu_key` |
|---|---|---|
| `hr-parameter-work-hours` | `WorkHoursView.vue` | `hr.parameter.work-hours` |
| `hr-parameter-attendance-codes` | `AttendanceCodeListView.vue` | `hr.parameter.attendance-codes` |

Rujukan: `web-vue/src/modules/hr/routes.ts`, `menu.ts` (grup "Parameter HR"), `shared/constants/menu-keys.ts`. Gating: `usePermission` — Tambah `canAdd`, Edit `canEdit`, Hapus `canDelete`; di `WorkHoursView` tombol Simpan `canEdit`. BFF tetap menegakkan (403 `MENU_DENIED`).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**Kode Absensi** (`AttendanceCodeListView.vue`): daftar dengan pagination **di atas** tabel (default 25), pencarian (debounce 300 ms), filter status; modal tambah/ubah.

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Key payload |
|---|---|---|---|---|---|---|
| Kode | `form.symbol` | string ≤10; disabled saat edit | ya | tidak kosong | `Input` | `symbol` |
| Keterangan | `form.description` | string ≤100 | ya | tidak kosong | `Input` | `description` |
| Status | `form.status` | `H,I,A,C,T,S` (label: Hadir, Izin, Alpa, Cuti, Terlambat, Sakit) | ya | – | `Select` | `status` |

**Jam Kerja** (`WorkHoursView.vue`):

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Key payload |
|---|---|---|---|---|---|---|
| Jam Masuk | `startTime` | `HH:MM` | ya | regex `TIME_RE` | `<input type="time">` | `start_time` |
| Jam Pulang | `endTime` | `HH:MM` | ya | `end > start` | `<input type="time">` | `end_time` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| Mount `WorkHoursView` (`:36`) | `GET /api/hr/parameter/work-hours` | mengisi `startTime`/`endTime` |
| Mount/filter `AttendanceCodeListView` | `GET /api/hr/parameter/attendance-codes?page&page_size&search&status` | isi tabel |

FE tidak memanggil `GET /attendance-codes/detail` (tak ada konsumen). Error → toast.

<a id="cell-a4"></a>
### Cell A4 · Simpan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

```python
async def save():                                    # WorkHoursView.vue:51
    if not TIME_RE.match(start) or not TIME_RE.match(end) or end <= start: error = '...'; return
    saving = True
    try:
        api.put('/api/hr/parameter/work-hours', {'start_time': start, 'end_time': end})
        toast.success('Jam kerja disimpan')
    except Exception as e: toast.error(e.message)
    finally: saving = False

async def createCode():                              # AttendanceCodeListView.vue:59
    api.post('/api/hr/parameter/attendance-codes', {'symbol': 'I/PC', 'description': 'Izin Pribadi', 'status': 'I'})
```

Contoh payload jam kerja: `{"start_time":"08:00","end_time":"17:00"}`. Respons: `{"data":{"start_time":"08:00","end_time":"17:00"}}`. Contoh create kode: `{"symbol":"IC","description":"Izin Cuti Khusus","status":"I"}` (HTTP 201).
Error: 401 → login; 403 `MENU_DENIED`; 409 `DUPLICATE`; 422 `VALIDATION_ERROR`; 404 `NOT_FOUND`. `saving` mengunci tombol, `finally` mereset.

<a id="cell-a5"></a>
### Cell A5 · Ubah / hapus kode absensi

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

Simbol bisa memuat `/`, `,`, spasi (mis. `I/PC`, `H, I/DT`), sehingga dikirim lewat **query param** `symbol`, bukan path:

| Aksi | Request | Payload |
|---|---|---|
| Ubah | `PUT /api/hr/parameter/attendance-codes/detail?symbol=<kode>` | `{"description":"…","status":"I"}` (kode tidak dapat diubah) |
| Hapus | `DELETE /api/hr/parameter/attendance-codes/detail?symbol=<kode>` | – (konfirmasi modal) |

Error khas hapus: 409 `IN_USE` ("Kode absensi sudah pernah dipakai pada data kehadiran; tidak dapat dihapus.").

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B3](#cell-b3)

Prefix `/api/hr/parameter` (`bff-api/app/modules/hr/parameter.py`); `_HOURS='hr.parameter.work-hours'`, `_CODES='hr.parameter.attendance-codes'`. Global (tanpa branch scope). `updated_by` dari session.

| Method + path | Guard | Target api-python | Audit |
|---|---|---|---|
| `GET /work-hours` (`:35`) | `_HOURS`, `view` | `GET /api/hr/parameter/work-hours` | – |
| `PUT /work-hours` (`:40`) | `_HOURS`, `edit` | `PUT` | `hr_work_hours_updated {menu_key}` |
| `GET /attendance-codes` (`:52`) | `_CODES`, `view` | `GET` | – |
| `GET /attendance-codes/detail` (`:67`) | `_CODES`, `detail` | `GET …?symbol=` | – |
| `POST /attendance-codes` (`:72`) | `_CODES`, `tambah` | `POST` | `hr_attendance_code_created {menu_key, symbol}` |
| `PUT /attendance-codes/detail` (`:84`) | `_CODES`, `edit` | `PUT` | `hr_attendance_code_updated` |
| `DELETE /attendance-codes/detail` (`:98`) | `_CODES`, `hapus` | `DELETE` | `hr_attendance_code_deleted` |

`SymbolQuery` memvalidasi query param simbol; audit hanya berisi `menu_key` dan simbol (tanpa PII), best-effort (`_common.py:45-53`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

| Model | Field | Tipe | Wajib | Validator |
|---|---|---|---|---|
| `AttendanceCodeCreate` (`attendance_codes/schema.py:27-`) | `symbol` | str ≤10 | ya | strip; UPPER; regex `^[A-Z0-9_.*?/, -]{1,10}$` (`:10,37`) |
| | `description` | str 1–100 | ya | tidak kosong (`:13-16`) |
| | `status` | str | ya | salah satu `H,I,A,C,T,S` (`:20-23`) |
| | `updated_by` | str | – | `require_actor` |
| `AttendanceCodeUpdate` (`:53`) | `description`, `status`, `updated_by` | idem | | |
| `WorkHoursBody` (`work_hours/schema.py`) | `start_time`, `end_time` | str | ya | regex `^([01]\d|2[0-3]):([0-5]\d)$` (`:7,19`) |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# Kode absensi — create (attendance_codes/service.py:68-87)
lock(8_004_005)
if exists(upper(attendancesymbol) == body.symbol): raise 409 DUPLICATE "Kode absensi '…' sudah ada."
# update (:89-107): SELECT … FOR UPDATE (tanpa advisory lock); 404 bila tidak ada
# delete (:110-128): lock; SELECT … FOR UPDATE; 404; IN_USE 409 bila ada baris personalia.attendance dgn simbol tsb
# Jam kerja (work_hours/service.py:34-36)
if body.end_time <= body.start_time: raise 422 "Jam pulang harus lebih besar dari jam masuk."   # perbandingan string HH:MM
```

```sql
-- B3.a  attendance_codes/service.py:71-76
SELECT 1 AS x FROM personalia.attendancesymbols WHERE upper(attendancesymbol) = $1;
-- B3.b  :92-96 (update) / :114-118 (delete)
SELECT 1 AS x FROM personalia.attendancesymbols WHERE attendancesymbol = $1 FOR UPDATE;
-- B3.c  :121-124
SELECT EXISTS (SELECT 1 FROM personalia.attendance WHERE attendancesymbol = $1) AS used;
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Satu transaksi per request; tanpa sequence (PK = simbol teks). Create berulang → 409 `DUPLICATE`; upsert jam kerja idempoten.

<a id="cell-b4-1"></a>
#### B4.1 · `personalia.attendancesymbols`

```sql
-- create  attendance_codes/service.py:78-86
INSERT INTO personalia.attendancesymbols (attendancesymbol, symboldescription, attendancestatus) VALUES ($1, $2, $3);
-- update  :99-106
UPDATE personalia.attendancesymbols SET symboldescription = $1, attendancestatus = $2 WHERE attendancesymbol = $3;
-- delete  :128
DELETE FROM personalia.attendancesymbols WHERE attendancesymbol = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `attendancesymbol` | `body.symbol` (UPPER) | payload (create) / query `symbol` (update, delete) |
| `symboldescription` | `body.description` | payload |
| `attendancestatus` | `body.status` (`H/I/A/C/T/S`) | payload |

<a id="cell-b4-2"></a>
#### B4.2 · `personalia.parameterglobal` (jam kerja)

```python
async def update_work_hours(body):                  # work_hours/service.py:34-53
    if body.end_time <= body.start_time: raise 422
    values = {'BEGINTIME': body.start_time, 'ENDTIME': body.end_time}
    async with transaction() as conn:               # 2 upsert atomik
        for code in ('BEGINTIME', 'ENDTIME'):
            execute(UPSERT, code, desc[code], values[code].replace(':', '.'))
```

```sql
-- B4.2  work_hours/service.py:41-47 (dua kali: BEGINTIME lalu ENDTIME)
INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, deskripsi, nilai_parameter_string)
VALUES ($1, 'H', $2, $3)
ON CONFLICT (kode_parameter) DO UPDATE SET nilai_parameter_string = EXCLUDED.nilai_parameter_string;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `kode_parameter` | `'BEGINTIME'` / `'ENDTIME'` | konstanta |
| `tipe_parameter` | `'H'` (hanya pada INSERT) | konstanta |
| `deskripsi` | `'Jam mulai kerja'` / `'Jam pulang kerja'` (hanya pada INSERT) | konstanta |
| `nilai_parameter_string` | `start_time`/`end_time` dengan `:` → `.` (mis. `08.00`) | payload |

Nilai dev saat ini: `BEGINTIME`=`08.00`, `ENDTIME`=`17.00`. Kolom varchar: `kode_parameter` (10), `nilai_parameter_string` (30). Pembaca: `GET /work-hours` (`:25-31`, `_to_display` menerima `8.00`/`08.00`/`08:00`) dan modul absensi `hr/attendance/repo.py:62-77` (juga membaca `Lembur1`; parameter hilang → 422 `PARAMETER_MISSING`).

<a id="cell-b5"></a>
### Cell B5 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4)

| Kondisi | Data DB | Respons / HTTP |
|---|---|---|
| Create kode valid | +1 `attendancesymbols` | 201 `{symbol, …}` |
| Kode sudah ada | tidak ada | 409 `DUPLICATE` |
| Format kode/status/jam salah | tidak ada | 422 `VALIDATION_ERROR` |
| Update/delete simbol tak ada | tidak ada | 404 `NOT_FOUND` |
| Delete simbol yang dipakai `attendance` | tidak ada | 409 `IN_USE` |
| Update jam kerja valid | 2 baris `parameterglobal` ter-upsert | 200 `{start_time, end_time}` |
| Jam pulang ≤ jam masuk | tidak ada | 422 "Jam pulang harus lebih besar dari jam masuk." |
| `updated_by` kosong | tidak ada | 400 `VALIDATION_ERROR` |

<a id="cell-b6"></a>
### Cell B6 · Query baca

> 🧭 Tahap: Referensi · Dari: [A2](#cell-a2)

| Query | Rujukan | Catatan |
|---|---|---|
| Daftar kode | `attendance_codes/service.py:23-53` | status divalidasi (422 `Status absensi tidak valid.`); search `ILIKE %term%` **tanpa escape**; `ORDER BY attendancesymbol`; `LIMIT/OFFSET`; `COUNT(*)` terpisah |
| Detail kode | `:56-65` | menambah `usage_count` dari `personalia.attendance` |
| Jam kerja | `work_hours/service.py:25-31` | `SELECT kode_parameter, nilai_parameter_string FROM personalia.parameterglobal WHERE tipe_parameter='H' AND kode_parameter IN ('BEGINTIME','ENDTIME')` |

---

## Matriks skenario → data terbentuk

| Skenario | `attendancesymbols` | `parameterglobal` | `attendance` |
|---|---|---|---|
| Tambah kode | +1 | – | – |
| Ubah kode (deskripsi/status) | UPDATE | – | **tidak diubah** (⚠ 1) |
| Hapus kode belum terpakai | −1 | – | – |
| Hapus kode terpakai | – (409 `IN_USE`) | – | – |
| Simpan jam kerja | – | UPSERT `BEGINTIME`, `ENDTIME` | – |

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| FE simpan jam | A4 | `web-vue/src/modules/hr/views/parameter/WorkHoursView.vue:51` | – |
| FE kode absensi | A4/A5 | `…/AttendanceCodeListView.vue:59` | – |
| BFF | B1 | `bff-api/app/modules/hr/parameter.py:35-107` | – |
| Validasi kode | B3 | `api-python/app/modules/hr/parameter/attendance_codes/service.py:68-128` | B3.a–B3.c |
| Tulis kode | B4.1 | `…/attendance_codes/service.py:79,100,128` | B4.1 |
| Validasi & tulis jam | B3/B4.2 | `…/work_hours/service.py:34-53` | B4.2 |

<a id="catatan-review"></a>
## Catatan review

1. ⚠ **Ubah status kode tidak memengaruhi data lama.** `update_code` mengganti `attendancestatus` tanpa memeriksa pemakaian (hanya `delete` yang dijaga `IN_USE`). Karena status/simbol disalin ke baris `personalia.attendance`, perubahan makna kode tidak mengubah riwayat tetapi mengubah perilaku untuk data baru (fakta dari kode; dampak ke laporan perlu dikonfirmasi).
2. ⚠ **Jam kerja tanpa riwayat & aktor.** Upsert menimpa nilai lama (`ON CONFLICT … DO UPDATE`), tanpa tabel riwayat atau kolom aktor; perubahan langsung memengaruhi perhitungan absensi berikutnya (`attendance/repo.py:62-77`). Jejak hanya `audit_hr` (best-effort).
3. ⚠ **Shift lintas hari tidak mungkin.** `end_time <= start_time` ditolak (`work_hours/service.py:35`); nilai disimpan sebagai string `HH.MM`.
4. ⚠ **Kode huruf kecil tak terjangkau.** Simbol di-`UPPER` di schema dan query memakai `attendancesymbol = $1`; baris legacy bersimbol huruf kecil tidak dapat diubah/dihapus lewat API (dev: tidak ada baris demikian, 49 kode).
5. ⚠ **Pencarian tanpa escape** `%`/`_` pada daftar kode (berbeda dengan daftar karyawan).
6. ⚠ **Update tanpa advisory lock** (hanya `FOR UPDATE`, `attendance_codes/service.py:92-96`), berbeda dengan create/delete (lock 8_004_005); aman untuk baris yang sama, tetapi tidak diserialkan terhadap delete yang membaca `IN_USE`.
7. ⚠ **Endpoint tanpa konsumen FE:** `GET /attendance-codes/detail` (termasuk `usage_count`) tidak dipanggil layar manapun.
8. ⚠ **Tak ada FK** (hanya PK; dicek di dev): `attendance.attendancesymbol` → `attendancesymbols` hanya dijaga oleh pemeriksaan aplikasi.
