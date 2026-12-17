# TSD Fund / Penghimpunan — Bukti Setor Zakat / BSZ (fund.bsz · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | Membuat, melihat/mencetak, dan menghapus **Bukti Setor Zakat** (BSZ) per donatur dan periode, menautkan item transaksi donasi ke objek zakat |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `fundraising.donation.bsz` (aksi `view` / `tambah` / `hapus`) — `menu-keys.ts:112` |
| entity_type | – (**tanpa otorisasi**; tulis langsung ke `fund.*`) |
| Kode transaksi | – (tidak menulis `transaction.*`; hanya membaca `transaction.transaction/transactionitem/accounttransactionitem`) |
| Tabel yang ditulis | `fund.bsz` (I/D), `fund.bszdetail` (I/D), `fund.bsztransaction` (I/D), `fund.id_gen` (U/I), `fund.custom_idgen` (U/I) |
| File acuan FE | `web-vue/src/modules/fundraising/views/bsz/{BszListPage,BszFormPage,BszPrintPage}.vue`, `routes.ts:64-81` |
| File acuan BFF | `bff-api/app/modules/fundraising/bsz.py` |
| File acuan api-python | `api-python/app/modules/fundraising/bsz/{router,service,schema}.py`; `modules/distribution/scope_guard.py` (guard cabang) |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Modul ini **tidak** lewat maker-checker
> ([../finance/00-authorization.md](../finance/00-authorization.md) tidak berlaku); Cell B4 memuat "Transaksi DB & urutan tulis".

Ringkasan:

1. Operator memilih donatur (pencarian ≥ 2 karakter) + periode (`DateField`), menekan **Muat Transaksi** → daftar item donasi donatur itu dalam periode yang **belum** tertaut BSZ lain.
2. FE mengelompokkan nominal per **objek zakat** (`fund.zakahobject`), menghitung `basic_value = zakat / 2,5%`, dan hanya mengizinkan simpan bila Σ detail = Σ transaksi.
3. `POST /api/fundraising/bsz` → api-python `create_bsz`: satu `conn.transaction()` menulis `fund.bsz` + `fund.bszdetail` (baris dengan `zakah_value ≠ 0`) + `fund.bsztransaction` (satu per item transaksi). Nomor BSZ `NNN/<ROMAWI-bulan>/BPZIS/<tahun>` dari `fund.custom_idgen`.
4. Halaman cetak (`/fundraising/bsz/:id/print`) memuat detail lalu `window.print()`. Hapus BSZ = 3 `DELETE` dalam satu transaksi.
5. Tidak ada kolom pelaku/otorisasi di `fund.bsz*`; tidak ada update/edit BSZ (hanya buat & hapus).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/bsz[/create|/:id/print]"]
        A2["A2 List · Form · Cetak"]
        A3["A3 lookup donor · zakat-objects · available-transactions"]
        A4["A4 Simpan BSZ (POST)"]
        A5["A5 Daftar/filter · cetak · hapus"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(fundraising.donation.bsz)<br/>GET→view · POST→tambah · DELETE→hapus<br/>branch_scope → scope_branch"]
    end
    subgraph API["api-python"]
        B2["B2 CreateBszBody"]
        B3["B3 in_scope(DONOR, TRANSACTION_ITEM) · items/transactions tidak kosong"]
        B4["B4 create_bsz — 1 conn.transaction()"]
        B5["B5 delete_bsz — 1 conn.transaction()"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T[("fund.bsz · bszdetail · bsztransaction")]
        G[("fund.id_gen · fund.custom_idgen")]
        R[("transaction.* (baca) · fund.donor · fund.zakahobject")]
    end
    A2 --> A3 -. GET .-> R
    A3 --> A4 --> B1 --> B2 --> B3 --> B4
    B4 --> G
    B4 --> T
    A5 --> B1 --> B5 --> T
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan BSZ | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, cetak, hapus | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (B4.1–B4.5) | SIMPAN | B3 | B7 |
| [B5](#cell-b5) | Hapus BSZ | HAPUS | A5 | B7 |
| [B6](#cell-b6) | Query baca | Referensi | A3, A5 | – |
| [B7](#cell-b7) | Hasil & error | HASIL | B3–B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/bsz` | `fundraising-bsz-list` | `BszListPage.vue` | `fundraising.donation.bsz` |
| `/fundraising/bsz/create` | `fundraising-bsz-create` | `BszFormPage.vue` | idem |
| `/fundraising/bsz/:id/print` | `fundraising-bsz-print` | `BszPrintPage.vue` | idem |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:64-81`; sidebar "Cetak Bukti Setor Zakat" `menu.ts:20`.

- Gating tombol (`BszListPage.vue:42`, `usePermission`): "Buat" `perm.canAdd` (`tambah`), Hapus `perm.canDelete` (`hapus`, `:271`); Cetak untuk semua yang bisa membuka halaman.
- Guard router kosmetik; BFF tetap menolak 403 `MENU_DENIED`. Route `create` tidak menyaring `canAdd` di sisi router — penolakan datang dari BFF saat POST.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**List** (`BszListPage.vue`): filter donatur (pencarian ≥ 2 char), rentang tanggal BSZ (`DateField`), pagination di atas tabel (`TablePagination`, `limit=25` tetap — `:93`), kolom nomor BSZ, donatur, tanggal `dmy()`, periode, total, aksi Cetak/Hapus. Modal konfirmasi hapus.

**Form** (`BszFormPage.vue`) — tiga kartu:

| Label | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Cari Donatur | `donorSearch` → `selectedDonor` | `DonorOption{donor_id,donor_no,donor_name}` | ya | `save()`: "Donatur belum dipilih" | `Input` + dropdown hasil |
| Periode awal / akhir | `periodBegin` / `periodEnd` (ISO) | string | ya | "Periode belum diisi"; tombol Muat Transaksi disabled bila kosong | `DateField` |
| Objek zakat tiap transaksi | `t.zakah_object` | string (kode objek) | – | mengubah → `buildDetailItems()` ulang | `Select` |
| Tahun tiap objek | `d.year` | number (2000–2099) | – | atribut `min/max` saja | `Input type=number` |
| Ringkasan | `totalTransactions`, `totalDetail`, `totalMatch` | – | `|Σtransaksi − Σdetail| < 0.01` | "Total detail tidak sama dengan total transaksi" | – |

`save()` menolak bila `transactions` kosong ("Belum ada transaksi yang dimuat"). Persentase tetap `2.5`; `basic_value = Math.round(zakah_value / 0.025)` bila `zakah_value > 0`.

**Cetak** (`BszPrintPage.vue`): kop + detail + daftar transaksi; tombol "Cetak" → `window.print()` (`:70-72`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| Ketik ≥ 2 karakter di "Cari Donatur" (`BszFormPage.vue:41-44`, list `:69`) | `GET /api/fundraising/bsz/lookup/donor?q=` | opsi donatur aktif (maks 30) |
| Saat modul form dimuat (`loadZakatObjects()`, `:75-78`) | `GET /api/fundraising/bsz/zakat-objects` | 7+ objek zakat untuk baris detail & `Select` |
| Klik **Muat Transaksi** (`loadTransactions`, `:92-110`) | `GET /api/fundraising/bsz/available-transactions?donor_id=&begin_date=&end_date=` | item donasi donatur dalam periode yang belum tertaut BSZ |
| Mount halaman cetak (`:57-69`) | `GET /api/fundraising/bsz/{id}` | header + detail + transaksi |
| Mount list (`loadData`, `:88-110`) | `GET /api/fundraising/bsz?page=&limit=25&donor_id=&begin_date=&end_date=` | daftar BSZ (auto-load) |

<a id="cell-a4"></a>
### Cell A4 · Simpan BSZ

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def save():                                              # BszFormPage.vue (fungsi save)
    if not selectedDonor:        toast.error('Donatur belum dipilih'); return
    if not periodBegin or not periodEnd: toast.error('Periode belum diisi'); return
    if not transactions:         toast.error('Belum ada transaksi yang dimuat'); return
    if not totalMatch:           toast.error('Total detail tidak sama dengan total transaksi'); return
    saving = True
    try:
        result = POST /api/fundraising/bsz  body        # items hanya yang zakah_value > 0
        toast.success(f'BSZ {result.data.bsz_number} berhasil dibuat')
        router.push(bsz-print, id=result.data.bsz_id)
    except ApiError as e: toast.error(e.message)
    finally: saving = False
```

```json
{
  "donor_id": 1042,
  "period_begin": "2026-01-01",
  "period_end": "2026-12-31",
  "items": [
    { "item": 1, "year": 2026, "percentage": 2.5, "basic_value": 40000000, "zakah_value": 1000000 }
  ],
  "transactions": [
    { "transaction_item_id": 88123, "zakah_object": "1" },
    { "transaction_item_id": 88190, "zakah_object": "1" }
  ]
}
```

Error: 401 → login; 403 `MENU_DENIED`; 404 "Donatur tidak ditemukan"/"Transaksi tidak ditemukan" (di luar cabang single-branch); 400 `VALIDATION_ERROR` (items/transaksi kosong); 500 `INTERNAL_ERROR`. FE hanya menampilkan `e.message` lewat toast.

<a id="cell-a5"></a>
### Cell A5 · Daftar, cetak, hapus

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

- Filter list memanggil ulang `loadData()` (halaman direset ke 1). Prev/next memakai `page` + `totalPages` dari server.
- **Hapus**: ikon → modal ringkasan (nomor, donatur, tanggal, total) → `DELETE /api/fundraising/bsz/{id}` (`BszListPage.vue:128-140`) → `toast.success('BSZ berhasil dihapus')` → muat ulang; error → toast. `loading` direset di `finally`.
- Tidak ada edit BSZ; revisi = hapus lalu buat ulang.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B3](#cell-b3)

Prefix `/api/fundraising/bsz`, `_MENU='fundraising.donation.bsz'` (`bsz.py:14-19`). `require_menu(_MENU)` **tanpa** `action` → diturunkan dari method (`auth.py:106-119`: GET→`view`, POST→`tambah`, DELETE→`hapus`). Setiap route juga memanggil `current_user_id_or_401`.

| Method · path | Aksi | Parameter ke api-python |
|---|---|---|
| `GET /lookup/donor` | view | `scope_branch` (`branch_scope`), `q` |
| `GET /zakat-objects` | view | – |
| `GET /available-transactions` | view | `scope_branch`, `donor_id`, `begin_date`, `end_date` |
| `GET ""` | view | `scope_branch`, `page`, `limit`, `donor_id?`, `begin_date?`, `end_date?` |
| `GET /{bsz_id}` | view | `scope_branch` |
| `POST ""` | tambah | body = `session_json(request)` apa adanya (+ `scope_branch`) |
| `DELETE /{bsz_id}` | hapus | `scoped_path(request, …)` (menambah `scope_branch`) |

`branch_scope(request)` (`session_ctx.py:138`): single-branch → `{"scope_branch": primary_branch}`; all-access → `{}`. Body POST tidak membawa identitas pelaku/cabang (`CreateBszBody` tak punya field itu; kunci asing diabaikan pydantic) — BSZ **tidak mencatat siapa pembuatnya**.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`bsz/schema.py:81-99` (`CreateBszBody`):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `donor_id` | int | ya | – | tipe saja |
| `period_begin` | str (ISO) | ya | – | `date.fromisoformat` di service (ValueError bila salah format) |
| `period_end` | str (ISO) | ya | – | idem |
| `items[]` (`CreateBszDetailItem`) | `item:int, year:int, percentage:float, basic_value:float, zakah_value:float` | ya (list) | – | tipe saja |
| `transactions[]` (`CreateBszTransactionItem`) | `transaction_item_id:int, zakah_object:str` | ya (list) | – | tipe saja; **`zakah_object` tidak dipakai saat INSERT** |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
async def create_bsz_endpoint(body, scope_branch):                  # router.py:105-121
    if not ping(): return 503 DB_UNAVAILABLE
    if not in_scope(DONOR, body.donor_id, scope_branch): return 404 'Donatur tidak ditemukan'
    for tran in body.transactions:
        if not in_scope(TRANSACTION_ITEM, tran.transaction_item_id, scope_branch): return 404 'Transaksi tidak ditemukan'
    try: return ok(create_bsz(body))
    except ValueError as e: return 400 VALIDATION_ERROR(safe_error(e))
    except Exception as e:  return 500 INTERNAL_ERROR
```

`in_scope` (`scope_guard.py:107-113`): **bila `scope_branch` kosong (all-access) selalu `True` tanpa query** — keberadaan donatur/item tidak diperiksa. Untuk single-branch menjalankan:

```sql
-- B3.a  DONOR   scope_guard.py:74-77   ($1 = donor_id, $2 = scope_branch)
SELECT 1 FROM fund.donor d WHERE d.donorid = $1 AND d.branchcode = $2;
-- B3.b  TRANSACTION_ITEM   :87-92   ($1 = transaction_item_id, $2 = scope_branch) — satu query per item
SELECT 1 FROM transaction.transactionitem ti JOIN transaction.transaction t ON t.transactionid = ti.transactionid
WHERE ti.transactionitemid = $1 AND t.branchcode = $2;
```

Validasi isi di `create_bsz` (`service.py:322-326`): `items` kosong → ValueError "BSZ harus memiliki minimal satu item detail"; `transactions` kosong → "BSZ harus memiliki minimal satu transaksi" (→ 400).
**Tidak ada** validasi: Σ`zakah_value` vs Σ nominal transaksi (hanya FE), `period_begin ≤ period_end`, kepemilikan item oleh `donor_id`, rentang periode, atau item yang sudah tertaut BSZ lain ([Catatan #1–#3](#catatan-review)).

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B7](#cell-b7)

`create_bsz` (`bsz/service.py:322-364`) memakai `get_pool().acquire()` + `conn.transaction()`; urutan:

```python
async with get_pool().acquire() as conn:
    async with conn.transaction():                                         # ← batas transaksi DB
        bsz_id     = _next_id_gen(conn, 'BSZ', 'fund.bsz', 'bszid')        # B4.1  (FOR UPDATE di baris counter)
        bsz_number = _next_bsz_number(conn, now.year, now.month)           # B4.2  (FOR UPDATE di baris counter tahun)
        sql("B4.3", ...)                                                   # INSERT fund.bsz (bszdate = now())
        for d in body.items:
            if d.zakah_value == 0: continue                                # baris nol dilewati
            detail_id = _next_id_gen(conn, 'BSZDETAIL', 'fund.bszdetail', 'bszdetailid')
            sql("B4.4", ...)                                               # INSERT fund.bszdetail
        for t in body.transactions:
            tran_id = _next_id_gen(conn, 'BSZTRANSACTION', 'fund.bsztransaction', 'bsztransactionid')
            sql("B4.5", ...)                                               # INSERT fund.bsztransaction
result = get_bsz_detail(bsz_id)                                            # koneksi lain, SESUDAH commit (B6.b–d)
if result is None: raise RuntimeError('BSZ created but not found after insert')
```

Setiap kegagalan di dalam blok → rollback seluruh BSZ (counter ikut rollback). Tidak ada idempotensi: panggilan POST ulang membuat BSZ baru.

#### Cell B4.1 · ID (`fund.id_gen`) — dipakai untuk `BSZ`, `BSZDETAIL`, `BSZTRANSACTION`

`_next_id_gen(conn, id_code, table, pk_col)` (`bsz/service.py:33-47`; salinan lokal, bukan `donors.service`):

```sql
-- B4.1.a  ($1 = 'BSZ' | 'BSZDETAIL' | 'BSZTRANSACTION')  kunci counter sampai akhir transaksi
SELECT last_id FROM fund.id_gen WHERE id_code=$1 FOR UPDATE;
-- B4.1.b  (baris ada)  $1 = last_id+1, $2 = id_code
UPDATE fund.id_gen SET last_id=$1 WHERE id_code=$2;
-- B4.1.c  (baris tidak ada — fallback; {pk_col}/{table} konstanta kode)
SELECT COALESCE(MAX({pk_col}), 0) FROM {table};
INSERT INTO fund.id_gen(id_code, last_id, locked) VALUES($1,$2,'F');    -- $2 = MAX+1, locked='F'
```

| Kolom | Nilai | Asal |
|---|---|---|
| `fund.id_gen.last_id` | `last_id + 1` per panggilan | counter per `id_code` (dev: `BSZ`=63, `BSZDETAIL`=435, `BSZTRANSACTION`=83) |

#### Cell B4.2 · Nomor BSZ (`fund.custom_idgen`)

`_next_bsz_number` (`bsz/service.py:50-68`). `now = datetime.now()` (waktu server, tanpa zona).

```sql
-- B4.2.a  ($1 = str(now.year))
SELECT last_id FROM fund.custom_idgen WHERE idname='BSZ' AND idcode=$1 FOR UPDATE;
-- B4.2.b  (baris ada)  $1 = last_id+1, $2 = year
UPDATE fund.custom_idgen SET last_id=$1 WHERE idname='BSZ' AND idcode=$2;
-- B4.2.c  (baris belum ada: awal tahun)  $1 = year, $2 = 1
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('BSZ',$1,$2,'F');
```

`bsz_number = f"{new_id:03d}/{ROMAN[now.month]}/BPZIS/{now.year}"` — contoh `004/XII/BPZIS/2026`. Counter **per tahun** (bukan per bulan); bagian bulan hanya label.

#### Cell B4.3 · `fund.bsz` — INSERT

```sql
-- B4.3   service.py:340-343
INSERT INTO fund.bsz (bszid, bsznumber, donorid, bszdate, bszperiodbegin, bszperiodend)
VALUES ($1, $2, $3, $4, $5, $6);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `bszid` | `bsz_id` | B4.1 (`id_gen` `BSZ`) |
| `bsznumber` | `NNN/<ROMAWI>/BPZIS/<tahun>` | B4.2 |
| `donorid` | `body.donor_id` | payload (tanpa FK; keberadaan tak dicek — lihat B3) |
| `bszdate` | `datetime.now()` | waktu server (timestamp tanpa zona) |
| `bszperiodbegin` / `bszperiodend` | `date.fromisoformat(period_begin/end)` | payload |

Struktur tabel (DB dev): `bszid int NOT NULL`, `bsznumber varchar(30)`, `donorid int`, `bszdate/bszperiodbegin/bszperiodend timestamp`. **Tidak ada kolom inputer/branch.**

#### Cell B4.4 · `fund.bszdetail` — INSERT (per objek zakat, `zakah_value ≠ 0`)

```sql
-- B4.4   service.py:349-352
INSERT INTO fund.bszdetail (bszdetailid, bszid, item, percentage, year, basicvalue, zakahvalue)
VALUES ($1, $2, $3, $4, $5, $6, $7);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `bszdetailid` | `detail_id` | B4.1 (`id_gen` `BSZDETAIL`) |
| `bszid` | `bsz_id` | B4.3 |
| `item` | `detail.item` | payload = `fund.zakahobject.zakahobjectid` (dari FE) |
| `percentage` | `detail.percentage` | payload (FE tetap `2.5`) |
| `year` | `detail.year` | payload (FE default = tahun `period_end`) |
| `basicvalue` | `detail.basic_value` | payload (FE: `round(zakah/0.025)`) |
| `zakahvalue` | `detail.zakah_value` | payload (Σ nominal transaksi objek tsb, dihitung FE) |

Tipe `percentage/basicvalue/zakahvalue` = `double precision` (DB dev).

#### Cell B4.5 · `fund.bsztransaction` — INSERT (per item transaksi)

```sql
-- B4.5   service.py:356-359
INSERT INTO fund.bsztransaction (bsztransactionid, bszid, transactionitemid) VALUES ($1, $2, $3);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `bsztransactionid` | `tran_id` | B4.1 (`id_gen` `BSZTRANSACTION`) |
| `bszid` | `bsz_id` | B4.3 |
| `transactionitemid` | `tran.transaction_item_id` | payload — **tanpa unique/FK** (DB dev hanya PK `bsztransactionid`) |

> Output: 1 `fund.bsz` + K `fund.bszdetail` (K = objek dengan `zakah_value ≠ 0`) + M `fund.bsztransaction` (M = jumlah item). `tran.zakah_object` dari FE tidak tersimpan.

<a id="cell-b5"></a>
### Cell B5 · Hapus BSZ

> 🧭 Tahap: HAPUS · Dari: [A5](#cell-a5) · Lanjut: [B7](#cell-b7)

```python
async def delete_bsz_endpoint(bsz_id, scope_branch):                       # router.py:124-136
    if not in_scope(BSZ, bsz_id, scope_branch): return 404 'BSZ tidak ditemukan'      # single-branch: SQL B5.a
    try: delete_bsz(bsz_id); return ok({'status':'deleted','bsz_id':bsz_id})
    except ValueError as e: return 404 NOT_FOUND(safe_error(e))                        # f'BSZ {id} tidak ditemukan'

async def delete_bsz(bsz_id):                                              # service.py:367-375
    async with get_pool().acquire() as conn:
        exists = await conn.fetchval('SELECT bszid FROM fund.bsz WHERE bszid=$1', bsz_id)   # DI LUAR transaksi
        if not exists: raise ValueError(f'BSZ {bsz_id} tidak ditemukan')
        async with conn.transaction():
            sql("B5.b"); sql("B5.c"); sql("B5.d")                          # urutan: bsztransaction → bszdetail → bsz
```

```sql
-- B5.a  BSZ scope (single-branch)   scope_guard.py:79-82   ($1=bsz_id, $2=scope_branch)
SELECT 1 FROM fund.bsz b JOIN fund.donor d ON d.donorid = b.donorid WHERE b.bszid = $1 AND d.branchcode = $2;
-- B5.b  ($1 = bsz_id)
DELETE FROM fund.bsztransaction WHERE bszid=$1;
-- B5.c
DELETE FROM fund.bszdetail WHERE bszid=$1;
-- B5.d
DELETE FROM fund.bsz WHERE bszid=$1;
```

Penghapusan membebaskan item transaksi (B6.a `NOT EXISTS` kembali benar). Counter `custom_idgen`/`id_gen` **tidak dikurangi** (nomor BSZ tidak dipakai ulang). Tidak ada pencatatan audit/riwayat penghapusan (BFF `delete_bsz` tak memanggil `audit.log`).

<a id="cell-b6"></a>
### Cell B6 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [A5](#cell-a5)

```sql
-- B6.0  lookup donor aktif (maks 30)   service.py:71-81   ($1='%q%', [$2=scope_branch → AND branchcode = $2])
SELECT donorid, donorno, donorname FROM fund.donor
WHERE status = 'A' AND (donorname ILIKE $1 OR donorno ILIKE $1) [AND branchcode = $2] ORDER BY donorname LIMIT 30;

-- B6.z  objek zakat   service.py:87-89
SELECT zakahobjectid, zakahobjectcode, zakahobjectname FROM fund.zakahobject ORDER BY zakahobjectid;

-- B6.a  item donasi tersedia   service.py:281-306   ($1=donor_id, $2=begin, $3=end+1 hari)
SELECT DISTINCT ON (ti.transactionitemid)
       ti.transactionitemid, t.transactionno, CAST(t.actualdate AS date) AS actualdate, ti.amount,
       fa.accountname, t.description, COALESCE(p.zakahobject, '1') AS zakahobject
FROM transaction.transaction t
JOIN transaction.transactionitem ti ON t.transactionid = ti.transactionid
JOIN transaction.accounttransactionitem ati ON ti.transactionitemid = ati.transactionitemid
     AND ati.fundentity = 1 AND ati.accounttitype = 'D' AND ati.donorid = $1
JOIN transaction.financialaccount fa ON ati.accountno = fa.accountno
LEFT JOIN transaction.productaccount pa ON fa.accountno = pa.accountno
LEFT JOIN transaction.product p ON pa.productid = p.productid
WHERE CAST(t.actualdate AS date) >= $2 AND CAST(t.actualdate AS date) < $3
  AND NOT EXISTS (SELECT 1 FROM fund.bsztransaction bt WHERE bt.transactionitemid = ti.transactionitemid)
ORDER BY ti.transactionitemid, t.actualdate, t.transactionno;

-- B6.l  list BSZ   service.py:127-153   (filter opsional donor/tanggal/cabang donor)
SELECT COUNT(DISTINCT b.bszid) FROM fund.bsz b JOIN fund.donor d ON b.donorid = d.donorid WHERE {where};
SELECT b.bszid, b.bsznumber, b.donorid, d.donorname, COALESCE(d.donorno,'') AS donorno,
       CAST(b.bszdate AS date), CAST(b.bszperiodbegin AS date), CAST(b.bszperiodend AS date),
       COALESCE(SUM(bd.zakahvalue), 0) AS total
FROM fund.bsz b JOIN fund.donor d ON b.donorid = d.donorid LEFT JOIN fund.bszdetail bd ON b.bszid = bd.bszid
WHERE {where} GROUP BY … ORDER BY b.bszdate DESC LIMIT $n OFFSET $m;

-- B6.b–d  detail BSZ (header + detail + transaksi)   service.py:179-229
--   header : fund.bsz ⨝ fund.donor (npwz, npwp, addressstreet)
--   detail : fund.bszdetail LEFT JOIN fund.zakahobject ON bd.item = zakahobjectid
--   trans  : fund.bsztransaction ⨝ transactionitem ⨝ transaction ⨝ accounttransactionitem(fundentity=1, accounttitype='D') ⨝ financialaccount …
```

Nilai `zakahobject` transaksi **diturunkan dari `product.zakahobject`** (default `'1'`), bukan dari pilihan FE saat simpan.

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B5

| Kondisi | HTTP / kode | Data DB |
|---|---|---|
| Tanpa menu/aksi (`view`/`tambah`/`hapus`) | 403 `MENU_DENIED` (BFF) | – |
| DB down | 503 `DB_UNAVAILABLE` | – |
| Donatur / item di luar cabang (single-branch) | 404 `NOT_FOUND` "Donatur tidak ditemukan" / "Transaksi tidak ditemukan" | – |
| `items` atau `transactions` kosong; tanggal ISO salah | 400 `VALIDATION_ERROR` | – (rollback) |
| Error DB lain | 500 `INTERNAL_ERROR` (`safe_error`) | rollback seluruh transaksi |
| Simpan sukses | 200 `{data: BszDetail}` (FE membaca `data.bsz_id`, `data.bsz_number`) | B4.3–B4.5 + counter |
| Hapus sukses | 200 `{status:'deleted', bsz_id}` | B5.b–d |
| Hapus BSZ tidak ada | 404 `NOT_FOUND` | – |

---

## Matriks skenario → data terbentuk

| Skenario | `fund.bsz` | `fund.bszdetail` | `fund.bsztransaction` | `fund.id_gen` | `fund.custom_idgen` |
|---|---|---|---|---|---|
| Create, 1 objek zakat, M item | 1 I | 1 I | M I | `BSZ` U, `BSZDETAIL` U, `BSZTRANSACTION` U×M | `BSZ/<tahun>` U |
| Create, 3 objek (1 bernilai 0) | 1 I | 2 I (baris nol dilewati) | M I | idem (×2 detail) | U |
| Create, tahun baru (belum ada counter) | 1 I | … | … | … | `BSZ/<tahun>` **I** (last_id=1) |
| `items`/`transactions` kosong | – | – | – | – | – (400) |
| Create gagal di tengah (mis. DB error) | – (rollback) | – | – | – (rollback) | – (rollback) |
| Hapus BSZ | 1 D | K D | M D | – | – |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Muat lookup / transaksi | A3 | `BszFormPage.vue:41-44,75-78,92-110` | B6.0, B6.z, B6.a |
| Simpan BSZ | A4 | `BszFormPage.vue` (`save()` ± `:150-190`) | – |
| BFF POST | B1 | `bff-api/…/bsz.py:113-126` | – |
| Guard cabang & validasi | B3 | `bsz/router.py:105-121`, `scope_guard.py:74-113` | B3.a, B3.b |
| ID / nomor BSZ | B4.1–B4.2 | `bsz/service.py:33-68` | B4.1.a–c, B4.2.a–c |
| INSERT bsz / detail / transaksi | B4.3–B4.5 | `bsz/service.py:322-364` | B4.3, B4.4, B4.5 |
| Hapus | B5 | `bsz/router.py:124-136`, `service.py:367-375` | B5.a–d |
| Baca | B6 | `bsz/service.py:71-319` | B6.* |
| E2E | – | `/testing/api-e2e/e2e-cetak-bsz.sh` | – |

## Catatan review

1. ⚠ **Item transaksi bisa tertaut ke lebih dari satu BSZ**: `create_bsz` tidak memeriksa `NOT EXISTS`/lock saat menulis `fund.bsztransaction`; pemeriksaan hanya di query baca B6.a. `fund.bsztransaction` tidak punya unique pada `transactionitemid` (DB dev: hanya PK `bsztransactionid`). Dua simpan bersamaan, atau POST API langsung, bisa menautkan item yang sama dua kali.
2. ⚠ **Server tidak memverifikasi kepemilikan/periode item**: `transaction_item_id` yang dikirim tidak dicek milik `donor_id`, berada dalam `period_begin..period_end`, atau bertipe donasi (hanya `in_scope` cabang untuk single-branch). Total BSZ (`bszdetail`) juga tidak dicocokkan dengan nominal item di BE (variabel `total_from_trans` di `service.py:329` adalah kode mati; `total_from_items` tidak dipakai).
3. ⚠ **`in_scope` selalu `True` untuk user all-access** (`scope_guard.py:109-110`), jadi donor/item yang tidak ada lolos; `fund.bsz.donorid` & `bsztransaction.transactionitemid` tanpa FK → bisa terbentuk baris yatim.
4. ⚠ **`zakah_object` per transaksi dari FE tidak disimpan** (`CreateBszTransactionItem.zakah_object` diterima tetapi tidak ada kolomnya di `fund.bsztransaction`). Pengelompokan per objek hanya tercermin pada `bszdetail`; saat dibaca ulang, objek transaksi diturunkan dari `product.zakahobject` sehingga pilihan operator di `Select` bisa **berbeda** dengan cetakan.
5. ⚠ **`year` per baris detail** diisi FE dari tahun `period_end` dan dapat diubah operator, tetapi di-reset setiap `buildDetailItems()` dipanggil (mis. ganti objek transaksi) — perubahan manual hilang. Atribut `min=2000 max=2099` tidak ditegakkan oleh BE.
6. ⚠ **Nomor BSZ**: counter `custom_idgen` per **tahun** tetapi string memuat bulan; nomor berurutan lintas bulan (`004/XII/…`). Kolom `bsznumber` `varchar(30)` tanpa unique constraint → keunikan hanya dijamin lock `FOR UPDATE` pada baris counter (tidak ada bila baris awal tahun belum ada: dua POST pertama bersamaan bisa sama-sama `INSERT` baris `BSZ/<tahun>`; keberadaan unique di `custom_idgen` tidak diverifikasi).
7. ⚠ **Tidak ada jejak pelaku/otorisasi**: `fund.bsz*` tidak punya `inputer/authuser`, BFF tidak memanggil `audit.log` untuk create maupun delete. Siapa yang membuat/menghapus BSZ tidak tercatat.
8. ⚠ **`delete_bsz`**: cek keberadaan di luar transaksi (`service.py:369-371`), lalu 3 DELETE dalam transaksi — jendela balapan kecil (BSZ terhapus oleh request lain di antara keduanya → DELETE no-op, tetap respons `deleted`). Tidak ada batasan "sudah dicetak/dilaporkan".
9. ⚠ **`bszdate = datetime.now()`** (naive, zona server), sedangkan `period_*` dari tanggal ISO murni → time-of-day ikut tersimpan; query baca memakai `CAST(… AS date)`.
10. ⚠ **List `total`** = Σ`bszdetail.zakahvalue` (bukan Σ nominal transaksi); FE hanya mengizinkan simpan bila keduanya sama, tapi data hasil API langsung bisa berbeda.
11. Catatan: BFF `POST` memanggil `session_json(request)` tanpa `force_branch`, sehingga `branch_code` **tidak** diinjeksi (hanya ditimpa bila client mengirimnya — `apply_session`, `session_ctx.py:82-109` — dan pydantic mengabaikannya); cabang BSZ hanya diturunkan dari cabang donatur saat dibaca (guard `BSZ`).
