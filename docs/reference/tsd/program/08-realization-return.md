# TSD Program — Pengembalian Realisasi Program (distribution · realization_return)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · review DB & alur proses |
| Fungsi | CRUD **Pengembalian Realisasi**: mengembalikan sebagian/seluruh dana realisasi (per detail) + mencatat rincian biaya, sehingga **Σ pengembalian + Σ biaya = total realisasi**. **Tulis langsung** ke schema `program` (tanpa maker-checker) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `program` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.realization-return.list`. Aksi dari HTTP method: GET=`view`, POST=`tambah`, PUT=`edit`, DELETE=`hapus` |
| Tabel utama | `program.realizationreturn` (header), `program.realizationreturndetail`, `program.realizationcost` |
| Tabel dibaca | `program.realization`, `realizationdetail`, `realizationmemo`, `mustahiqproduct`, `costitem`, `transaction.cashaccount` |
| File acuan FE | `web-vue/src/modules/distribution/views/realization-return/RealizationReturnView.vue` → `components/realization-return/{RealizationReturnFormDialog,RealizationSearchDialog,RealizationReturnSummary,RealizationReturnDetailTab,RealizationReturnCostTab,RealizationReturnDeleteModal}.vue`, `useRealizationReturnForm.ts`, `useReturnCostItems.ts`, `helpers.ts`, `types.ts`; `modules/distribution/routes.ts:107-112`, `menu.ts:46` |
| File acuan BFF | `bff-api/app/modules/distribution/realization_return.py` (+ `scope.py`), `bff-api/app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/realization_return/{router,schema,service}.py`, `distribution/scope_guard.py` |

> Path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Konvensi cell: [TSD Finance §4](../finance/README.md#cara-membaca); index: [README](README.md). Prasyarat data: [07-realization.md](07-realization.md).
> Tidak memakai `otorisasi.submission`. Pengembalian **tidak** menghasilkan jurnal/mutasi saldo (kolom `transactionid`, `authuser`, `authdate` tidak diisi) — lihat [Cell B8](#cell-b8) dan tautan ke [../finance/02-fund-distribution.md](../finance/02-fund-distribution.md).

Ringkasan:

1. Operator memilih periode → **Tampilkan** (list tidak dimuat otomatis; default periode = hari ini) → **Tambah**.
2. Di form operator memilih satu **Realisasi** lewat dialog pencarian (hanya realisasi yang **belum** punya pengembalian). Detail realisasi dimuat ke grid; operator mengisi nominal pengembalian per detail, keterangan, dan rincian biaya (jenis biaya + nominal).
3. FE menolak simpan bila Σ pengembalian + Σ biaya ≠ total realisasi (toleransi 0,01); BE menolak bila **tidak persis sama** (perbandingan `Decimal`).
4. `POST` → satu transaksi: INSERT `realizationreturn` (+`returnamount`, `costamount` hasil hitung BE), INSERT N `realizationreturndetail`, INSERT M `realizationcost` (`realizationcosttype='R'`).
5. `PUT` = UPDATE header + hapus-lalu-insert ulang detail & biaya; `DELETE` = hapus detail, biaya, lalu header. Tidak ada guard status; **realisasi induk tidak diubah** (mis. `statusreclpj`).

<a id="peta-alur"></a>
## Peta alur

```mermaid
flowchart TD
    subgraph FE["FE · RealizationReturnView + FormDialog"]
        L0(["Tampilkan"]) --> L1["GET list (begin_date, end_date)"]
        F0(["Tambah"]) --> S0["Dialog Pilih Realisasi: GET lookup/realizations"]
        S0 --> S1["GET realization/{id}/details"]
        F0 --> C0["GET lookup/cost-items"]
        S1 --> SV(["Isi pengembalian + biaya → POST / PUT"])
        E0(["Edit / Lihat / Hapus"]) --> G0["GET /{return_id}"]
        G0 --> SV
        G0 --> DL(["DELETE"])
    end
    subgraph BFF["BFF · realization_return.py"]
        B1["require_menu('distribution.realization-return.list')"]
        B2["POST: session_json(identity=user_input, force_branch=True)<br/>PUT/DELETE: scoped_path(scope_branch)"]
    end
    subgraph API["api-python · realization_return"]
        R1["router: in_scope(REALIZATION / REALIZATION_RETURN)"]
        R2["create_return / update_return / delete_return<br/>pool.acquire + conn.transaction()"]
    end
    subgraph DB["PostgreSQL · schema program"]
        T1[("realizationreturn")]
        T2[("realizationreturndetail")]
        T3[("realizationcost")]
        Z1[("realization / realizationdetail (baca)")]
    end
    L1 --> B1 --> R1
    SV --> B1 --> B2 --> R2
    DL --> B1 --> B2 --> R2
    R2 -. "validasi nominal" .-> Z1
    R2 --> T1
    R2 --> T2
    R2 --> T3
```

Tidak ada fase "sebelum/sesudah approve" — efek DB terjadi saat request tulis, atomik per request.

### Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (create / update) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain: list, lihat, hapus | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input (pydantic) | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Urutan tulis & batas transaksi (pengganti submission) | SIMPAN | B3 | B5.1 |
| [B5.1](#cell-b5-1) | INSERT `program.realizationreturn` | SIMPAN | B4 | B5.2 |
| [B5.2](#cell-b5-2) | INSERT `program.realizationreturndetail` | SIMPAN | B5.1 | B5.3 |
| [B5.3](#cell-b5-3) | INSERT `program.realizationcost` | SIMPAN | B5.2 | Bn |
| [B6](#cell-b6) | UPDATE | UBAH | B3 | Bn |
| [B7](#cell-b7) | DELETE | HAPUS | – | Bn |
| [B8](#cell-b8) | Kaitan ke Realisasi, Rincian Biaya & Finance | Referensi | – | – |
| [Bn](#cell-bn) | Hasil & error | HASIL | B5–B7 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai | Rujukan |
|---|---|---|
| Path | `/distribution/realization-return` | `web-vue/src/modules/distribution/routes.ts:108` |
| Route name | `distribution-realization-return` | `routes.ts:109` |
| `meta.menu_key` | `distribution.realization-return.list` | `routes.ts:111`; registry `shared/constants/menu-keys.ts:86` |
| `meta.domain` | `distribution` | `routes.ts:111` |
| View | `views/realization-return/RealizationReturnView.vue` | – |
| Item sidebar | "Pengembalian Realisasi Program" | `modules/distribution/menu.ts:46` |

- Tombol Tambah / Ubah / Hapus tampil tanpa `v-if` role (`RealizationReturnView.vue:132,182-195`); hak akses ditegakkan BFF (`MENU_DENIED`).
- Menu laporan terkait (`distribution.report.realization-return`, `/distribution/report/realization-return`) read-only dan tidak dibahas di sini.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

**Toolbar/filter list** (`RealizationReturnView.vue:118-133`)

| Label | v-model | Tipe | Wajib | Komponen |
|---|---|---|---|---|
| Tanggal Dari | `beginDate` (default `todayIso()`) | ISO date | ya (query BE wajib) | `DateField` |
| s/d | `endDate` (default `todayIso()`) | ISO date | ya | `DateField` |
| Tampilkan | – | – | – | `Button` → `tampilkan()` |

Tabel (PrimeVue `DataTable` tanpa paginator bawaan; `TablePagination` di atas): Tgl Pengembalian (`dmy`), No Memo, Keterangan, Nilai Realisasi, Nilai Pengembalian, Aksi (Lihat/Ubah/Hapus).

**Form** (`RealizationReturnFormDialog.vue`, PrimeVue `Dialog` + `TabView`; state `ReturnFormState` di `types.ts:542-555`):

| Label | v-model | Tipe | Wajib | Validasi FE (`useRealizationReturnForm.ts:134-157`) | Komponen |
|---|---|---|---|---|---|
| Tanggal Pengembalian | `form.return_date` (default `todayIso()`) | ISO date | ya | kosong → "Tanggal pengembalian harus diisi"; `< realization_date` → "Tanggal pengembalian tidak boleh lebih kecil dari tanggal realisasi" | `DateField` (`FormDialog:32`) |
| Keterangan | `form.return_description` | string | ya | `trim()` kosong → "Keterangan pengembalian harus diisi" | `Input` (`:36-38`); BE `max_length=200` |
| Realisasi (ringkasan: tanggal, deskripsi, no memo, total) | `form.realization_id` + field read-only | int | ya | `!realization_id` → "Realisasi harus dipilih" | `RealizationReturnSummary` + tombol "pilih" → `RealizationSearchDialog` |
| Tab Detail — Nominal Pengembalian | `d.return_amount` (`v-model.number`) | number, `min=0`, `max=d.realization_amount`, `step=0.01` | – | negatif → "Nominal pengembalian tidak boleh negatif (…)"; `> realization_amount` → "…melebihi nominal realisasi (…)"; Σ ≤ 0 → "Total pengembalian harus lebih dari 0" | `Input type=number` (`DetailTab:42-52`) |
| Tab Detail — Keterangan | `d.detail_description` | string | tidak | – (BE `max_length=200`) | `Input` |
| Tab Biaya — Jenis Biaya | `c.cost_item_id` (via `onCostItemSelect`) | int | ya per baris | kosong → "Semua baris rincian biaya harus memilih jenis biaya" | `SearchSelect` (`CostTab:50`) |
| Tab Biaya — Nominal | `c.cost_amount` | number | – | negatif → "Nominal biaya tidak boleh negatif" | `Input type=number` |
| Keseimbangan | `balanceOk` | – | – | `|Σret + Σbiaya − total_realization| < 0.01`, kalau tidak → "Total pengembalian + total biaya harus sama dengan total pencairan realisasi" | ringkasan + tombol Simpan |

Dialog pilih realisasi (`RealizationSearchDialog.vue`): kolom cari (nomor memo), filter **Tipe** (Select: semua/R/N), paging manual 20/halaman.
Mode `view`: semua input `disabled`/`readonly`, tombol Simpan disembunyikan (`FormDialog:81` `v-if="!isReadOnly"`).

⚠ Pada mode `edit`, tombol "pilih realisasi" tetap aktif (`@pick-realization`, `:50`) — realisasi induk dapat diganti.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| Klik Tampilkan / ganti halaman (`watch(page)`) | `GET /api/distribution/realization-return?begin_date&end_date&page&page_size` | isi tabel list (`hasLoaded` baru true setelah Tampilkan) | `RealizationReturnView.vue:43-74` |
| Dialog dibuka (create) | `GET .../lookup/cost-items` | opsi Jenis Biaya (`code - description`), di-cache setelah load pertama | `useReturnCostItems.ts:26-34`; `FormDialog:watch(visible)` |
| Dialog "Pilih Realisasi" dibuka / cari / ganti halaman | `GET .../lookup/realizations?page&page_size=20&search&realization_type` | daftar realisasi **tanpa pengembalian** | `RealizationSearchDialog.vue:38-62` |
| Realisasi dipilih (`applyRealization`) | `GET .../realization/{realization_id}/details` | isi `form.details`; `total_realization` = Σ `realization_amount` detail | `useRealizationReturnForm.ts:101-130` |
| Edit / Lihat / Hapus | `GET .../{return_id}` | muat `RealizationReturnDetail` (header + details + costs) | `RealizationReturnView.vue:76-107` |

Catatan: `populateFormFromDetail` mengisi `total_realization` dari `detail.realization_amount` (header realisasi, `useRealizationReturnForm.ts:65-87`), sedangkan saat memilih realisasi baru dari Σ detail; di BE pembanding adalah **header** `realization.realizationamount` (lihat ⚠ Catatan).

<a id="cell-a4"></a>
### Cell A4 · Simpan (create / update)

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def saveForm():                                              # RealizationReturnFormDialog.vue:80
    errors = validateForm()                                  # useRealizationReturnForm.ts:134
    if errors: toast.add(error, 'Validasi Gagal', '; '.join(errors), life=6000); return
    saving = True
    try:
        payload = buildPayload()                             # :159
        if mode == 'create': api.post(API_PREFIX, payload);  toast('Pengembalian realisasi berhasil ditambahkan')
        elif mode == 'edit' and detail: api.put(f'{API_PREFIX}/{detail.return_id}', payload); toast('... berhasil diperbarui')
        visible = False; emit('saved')                       # → loadData() list
    except e:
        toast.add(error, 'Gagal Menyimpan', e.message if ApiError else 'Terjadi kesalahan', life=5000)
    finally:
        saving = False
```

Contoh payload (`POST /api/distribution/realization-return`; `PUT .../{return_id}` identik):

```json
{
  "return_date": "2026-12-07",
  "return_description": "Pengembalian sisa dana kegiatan",
  "realization_id": 9801,
  "details": [
    { "realization_detail_id": 50123, "return_amount": 200000, "detail_description": "",
      "mustahiq_product_id": 5501, "account_no": "1001.001" },
    { "realization_detail_id": 50124, "return_amount": 0, "detail_description": "",
      "mustahiq_product_id": 5502, "account_no": "1001.001" }
  ],
  "costs": [
    { "cost_item_id": 7, "cost_amount": 2050000 }
  ]
}
```

(Jika Σ detail realisasi = 2.250.000: 200.000 + 0 + 2.050.000 = 2.250.000.) FE **tidak** mengirim `additional_description` pada biaya, `branch_code`, maupun `user_input` (BFF menambahkan keduanya pada POST).

| Kondisi | Penanganan FE |
|---|---|
| 200/201 | toast sukses, dialog ditutup, list dimuat ulang |
| 400 `VALIDATION_ERROR` (pesan `ValueError`), 403 `MENU_DENIED`/`BRANCH_DENIED`, 404, 422, 500 | toast "Gagal Menyimpan" + `e.message` |
| 401 | ditangani `shared/api/client.ts` |
| 409 | tidak pernah dikembalikan modul ini |

`loading` = `saving` (tombol Simpan `:loading`), di-reset di `finally`. Catatan: FE memakai `toast.add({severity,…})` langsung (PrimeVue toast), bukan `useToast().error/success` helper pada modul 07.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

| Aksi | Pemicu | Request | Catatan |
|---|---|---|---|
| List + paging | Tampilkan / halaman | `GET /api/distribution/realization-return` (page_size 25) | memuat ulang setelah simpan/hapus (`loadData`) |
| Lihat | ikon mata | `GET /{return_id}` lalu dialog `view` | – |
| Ubah | ikon pensil | `GET /{return_id}` → dialog `edit` → `PUT` | – |
| Hapus | ikon sampah → `RealizationReturnDeleteModal` | `GET /{return_id}` (isi konfirmasi) lalu `DELETE /{return_id}` | toast "Pengembalian realisasi berhasil dihapus"; error → toast "Gagal Hapus" (`DeleteModal:20-41`) |
| Revisi REJECTED, cetak/export | – | – | tidak ada |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/distribution/realization_return.py`, prefix `/api/distribution/realization-return`, menu `_MENU_KEY = 'distribution.realization-return.list'` (`:17`). Setiap endpoint: `Depends(require_menu(_MENU_KEY))` (aksi dari method) + `current_user_id_or_401`.

| Method + path BFF | Aksi | Yang dilakukan BFF | Target api-python |
|---|---|---|---|
| `GET /lookup/cost-items` (`:27`) | `view` | tanpa param | `/api/distribution/realization-return/lookup/cost-items` |
| `GET /lookup/realizations` (`:39`) | `view` | teruskan `search`, `realization_type`, `page`, `page_size` — **tanpa scope cabang** | `/lookup/realizations` |
| `GET /realization/{id}/details` (`:60`) | `view` | `params=branch_scope(request)` | `/realization/{id}/details` |
| `GET /` list (`:73`) | `view` | `_resolve_branch`: `branch_access='all'` → `branch_code` dari query (opsional); selain itu `branch_code = primary_branch or ''` (menimpa query) | `/` |
| `GET /{return_id}` (`:100`) | `view` | `branch_scope` | `/{return_id}` |
| `POST /` (`:113`) | `tambah` | `session_json(request, identity=('user_input',), force_branch=True)` → `user_input` = user session; `branch_code` di-resolve (all: body/primary/`'001'`; single: dikunci primary, lain → 403 `BRANCH_DENIED`) | `POST /` |
| `PUT /{return_id}` (`:126`) | `edit` | `session_json(request)`; path `scoped_path(...?scope_branch=)` | `PUT /{return_id}` |
| `DELETE /{return_id}` (`:144`) | `hapus` | body `{}`; `scoped_path` | `DELETE /{return_id}` |

Yang di-inject: `user_input` dan `branch_code` (hanya POST). Berbeda dengan modul 07, di sini `CreateRealizationReturnBody` **memiliki** `user_input` & `branch_code`, sehingga keduanya sampai ke SQL.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`api-python/app/modules/distribution/realization_return/schema.py`

`RealizationReturnDetailInput` (`:8-13`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `realization_detail_id` | `int` | ya | – | – |
| `return_amount` | `Decimal` | ya | – | `Field(ge=0)` |
| `detail_description` | `str \| None` | tidak | `None` | `max_length=200` |
| `mustahiq_product_id` | `int` | ya | – | – (tidak dicek terhadap detail realisasi) |
| `account_no` | `str` | ya | – | – (tidak dicek terhadap detail realisasi) |

`RealizationReturnCostInput` (`:16-19`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `cost_item_id` | `int` | ya | – | – (tidak dicek ke `program.costitem`) |
| `cost_amount` | `Decimal` | ya | – | `ge=0` |
| `additional_description` | `str \| None` | tidak | `None` | `max_length=200` |

`CreateRealizationReturnBody` (`:22-29`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `return_date` | `str` (ISO) | ya | – | `fromisoformat` di service |
| `return_description` | `str` | ya | – | `max_length=200` |
| `realization_id` | `int` | ya | – | – |
| `branch_code` | `str \| None` | tidak | `None` | – (diisi BFF) |
| `user_input` | `str \| None` | tidak | `None` | – (ditimpa BFF) |
| `details` | `list[RealizationReturnDetailInput]` | ya | – | `service`: minimal 1 |
| `costs` | `list[RealizationReturnCostInput]` | tidak | `[]` | – |

`UpdateRealizationReturnBody` (`:32-37`): sama **tanpa** `branch_code`/`user_input`.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

`ValueError` → `400 VALIDATION_ERROR` + `safe_error(e)` (`router.py:132-135`); exception lain → `500 INTERNAL_ERROR` generik; DB tidak siap → `503`. Pydantic gagal (mis. `return_amount < 0`, deskripsi > 200) → respons validasi FastAPI.

```python
# create_return — service.py:378-450 ; update_return — :514-589 (identik, ditambah cek keberadaan return)
if not body.details:                               tolak(400, 'Return harus memiliki minimal satu detail')
return_date = date.fromisoformat(body.return_date)
async with pool.acquire() as conn, conn.transaction():
    # update saja: existing = sql("B3.0"); if not existing: tolak(400, 'Pengembalian tidak ditemukan')
    realization = sql("B3.a", body.realization_id)
    if not realization:                            tolak(400, 'Realisasi tidak ditemukan')
    if return_date < realization.realizationdate:
        tolak(400, f'Tanggal pengembalian tidak boleh sebelum tanggal realisasi ({real_date})')
    detail_map = {r.realizationdetailid: r.realizationamount for r in sql("B3.b", body.realization_id)}
    total_return = Decimal('0')
    for d in body.details:
        real_amount = detail_map.get(d.realization_detail_id)
        if real_amount is None:                    tolak(400, f'Detail realisasi {d.realization_detail_id} tidak ditemukan')
        if d.return_amount > real_amount:          tolak(400, f'Jumlah pengembalian {d.return_amount} melebihi jumlah realisasi {real_amount}')
        total_return += d.return_amount
    total_cost = sum(c.cost_amount for c in body.costs)
    total_expected = realization.realizationamount           # header realisasi
    if total_return + total_cost != total_expected:
        tolak(400, f'Total pengembalian + biaya ({total_return + total_cost}) harus sama dengan total realisasi ({total_expected})')
```

```sql
-- B3.0 (update; service.py:528-531)
SELECT returnid, realizationid FROM program.realizationreturn WHERE returnid = $1;

-- B3.a (service.py:397-406 create; :536-545 update)
SELECT realizationid,
       CAST(realizationdate   AS DATE)          AS realizationdate,
       CAST(realizationamount AS numeric(30,8)) AS realizationamount
FROM program.realization WHERE realizationid = $1;

-- B3.b (service.py:416-425 create; :555-564 update)
SELECT realizationdetailid, CAST(realizationamount AS numeric(30,8)) AS realizationamount
FROM program.realizationdetail WHERE realizationid = $1;
```

Guard cabang (router): `in_scope(REALIZATION, realization_id, scope_branch)` untuk `GET /realization/{id}/details` (`router.py:80-81`); `in_scope(REALIZATION_RETURN, return_id, scope_branch)` untuk `GET/PUT/DELETE /{return_id}` (`:118-119,143-144,158-159`; `scope_guard.py:54-57`) → baris cabang lain = `404 NOT_FOUND` "Pengembalian realisasi tidak ditemukan".

Yang **tidak** divalidasi: realisasi sudah punya pengembalian (hanya disaring di lookup), duplikat `realization_detail_id`, semua detail realisasi harus tercakup, `mustahiq_product_id`/`account_no` sesuai detail, `cost_item_id` ada, cabang realisasi vs user (POST/PUT), status LPJ/piutang realisasi, jenis realisasi (`R`/`N`).

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis & batas transaksi (pengganti submission)

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)

Tidak ada penyimpanan ke `otorisasi.submission` dan tidak ada limit transaksi; mesin maker-checker ([../finance/00-authorization.md](../finance/00-authorization.md)) tidak dipakai. Urutan tulis pada `POST`:

| # | Langkah | Tabel | Jenis |
|---|---|---|---|
| 1 | validasi B3 (3 SELECT) | – | – |
| 2 | `nextval('program.seq_realizationreturn')` + INSERT header ([B5.1](#cell-b5-1)) | `realizationreturn` | I |
| 3 | per detail: `nextval('program.seq_realizationreturndetail')` + INSERT ([B5.2](#cell-b5-2)) | `realizationreturndetail` | I × N |
| 4 | per biaya: `nextval('program.seq_realizationcost')` + INSERT ([B5.3](#cell-b5-3)) | `realizationcost` | I × M |

- **Batas transaksi:** `pool.acquire()` + `conn.transaction()` (`service.py:392-395`); semua langkah termasuk validasi berada di dalam transaksi → rollback total bila gagal.
- **Lock:** tidak ada `FOR UPDATE` pada `realization`/`realizationdetail`/`realizationreturn`; tidak ada unique constraint (hanya PK; tanpa FK — diverifikasi `\d program.*` di DB dev).
- **Idempotensi:** tidak ada; POST ganda menghasilkan dua pengembalian untuk realisasi yang sama (lookup UI menyaring, API tidak).
- **Audit/jurnal:** tidak ada.

<a id="cell-b5-1"></a>
### Cell B5.1 · Header — INSERT `program.realizationreturn`

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
return_id = conn.fetchval("SELECT nextval('program.seq_realizationreturn')")
sql("B5.1.a", return_id, return_date, body.return_description, total_return, total_cost,
    body.realization_id, body.branch_code or '', body.user_input or 'system')
```

```sql
-- B5.1.a  (service.py:454-469)
INSERT INTO program.realizationreturn (
    returnid, returndate, returndescription, returnamount, costamount,
    realizationid, branchcode, inputuser, inputdate
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW());
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `returnid` | `nextval('program.seq_realizationreturn')` | sequence |
| `returndate` | `date.fromisoformat(body.return_date)` (kolom `timestamp`) | payload |
| `returndescription` | `body.return_description` (≤ 200) | payload |
| `returnamount` | `total_return` = Σ `details[*].return_amount` | dihitung BE (bukan dari klien) |
| `costamount` | `total_cost` = Σ `costs[*].cost_amount` | dihitung BE |
| `realizationid` | `body.realization_id` | payload |
| `branchcode` | `body.branch_code or ''` | diisi BFF (session); `''` bila tak ada |
| `inputuser` | `body.user_input or 'system'` | diisi BFF = user session (kolom `varchar(50)`) |
| `inputdate` | `NOW()` | DB |
| *tidak diisi* | `authuser`, `authdate`, `transactionid` | `NULL` |

> Output: 1 baris `program.realizationreturn`.

<a id="cell-b5-2"></a>
### Cell B5.2 · Detail — INSERT `program.realizationreturndetail`

> 🧭 Tahap: SIMPAN · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
for d in body.details:                                         # service.py:472
    detail_id = conn.fetchval("SELECT nextval('program.seq_realizationreturndetail')")
    sql("B5.2.a", detail_id, return_id, d.realization_detail_id, d.mustahiq_product_id,
        d.account_no, d.return_amount, detail_map[d.realization_detail_id], d.detail_description)
```

```sql
-- B5.2.a  (service.py:474-489)
INSERT INTO program.realizationreturndetail (
    returndetailid, returnid, realizationdetailid, mustahiqproductid,
    accountno, returnamount, realizationamount, detaildescription
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `returndetailid` | `nextval('program.seq_realizationreturndetail')` | sequence |
| `returnid` | id header | B5.1 |
| `realizationdetailid` | `d.realization_detail_id` | payload (sudah dipastikan ada di `detail_map`) |
| `mustahiqproductid` | `d.mustahiq_product_id` | payload (**bukan** dari DB) |
| `accountno` | `d.account_no` | payload (**bukan** dari DB) |
| `returnamount` | `d.return_amount` (≥ 0, ≤ nominal detail realisasi) | payload |
| `realizationamount` | `detail_map[d.realization_detail_id]` (snapshot nominal realisasi detail) | B3.b |
| `detaildescription` | `d.detail_description` | payload |
| *tidak diisi* | `transactionid` | `NULL` |

> Output: N baris `program.realizationreturndetail`. Detail realisasi yang tidak dikirim FE tidak mendapat baris pengembalian (FE mengirim semua detail, termasuk `return_amount = 0`).

<a id="cell-b5-3"></a>
### Cell B5.3 · Rincian biaya — INSERT `program.realizationcost`

> 🧭 Tahap: SIMPAN · Dari: [B5.2](#cell-b5-2) · Lanjut: [Bn](#cell-bn)

```python
for c in body.costs:                                           # service.py:492
    cost_id = conn.fetchval("SELECT nextval('program.seq_realizationcost')")
    sql("B5.3.a", cost_id, c.cost_item_id, c.cost_amount, c.additional_description,
        body.realization_id, return_id)                        # realizationcosttype = konstanta 'R'
```

```sql
-- B5.3.a  (service.py:494-507)
INSERT INTO program.realizationcost (
    realizationcostid, costitemid, costamount, additionaldescription,
    realizationid, realizationcosttype, returnid
) VALUES ($1, $2, $3, $4, $5, 'R', $6);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realizationcostid` | `nextval('program.seq_realizationcost')` | sequence |
| `costitemid` | `c.cost_item_id` | payload (lookup `program.costitem`, tidak divalidasi BE) |
| `costamount` | `c.cost_amount` (`numeric(30,4)`) | payload |
| `additionaldescription` | `c.additional_description` | payload (FE tidak mengirim → `NULL`) |
| `realizationid` | `body.realization_id` | payload |
| `realizationcosttype` | `'R'` (konstanta; "return") | kode |
| `returnid` | id header | B5.1 |

> Output create: 1 `realizationreturn` + N `realizationreturndetail` + M `realizationcost`; respons `201 {"return_id": <id>}`.

<a id="cell-b6"></a>
### Cell B6 · UPDATE

> 🧭 Tahap: UBAH · Dari: [B3](#cell-b3) · Lanjut: [Bn](#cell-bn)

`update_return` (`service.py:514-650`) — satu transaksi, validasi B3 (+ cek `returnid` ada), lalu:

```sql
-- B6.a  (service.py:592-608)
UPDATE program.realizationreturn SET
    returndate = $2, returndescription = $3, returnamount = $4,
    costamount = $5, realizationid = $6
WHERE returnid = $1;
-- B6.b  (service.py:611-612)
DELETE FROM program.realizationreturndetail WHERE returnid = $1;
DELETE FROM program.realizationcost         WHERE returnid = $1;
-- lalu INSERT ulang detail (= B5.2.a) dan biaya (= B5.3.a), id baru dari sequence
```

| Kolom `realizationreturn` | Setelah UPDATE | Catatan |
|---|---|---|
| `returndate`, `returndescription`, `returnamount`, `costamount`, `realizationid` | dari payload / dihitung ulang | `realizationid` boleh berubah ke realisasi lain |
| `branchcode`, `inputuser`, `inputdate` | **tidak berubah** | tidak ada `updateuser`/`updatedate` — siapa pengubah tidak tercatat |
| `authuser`, `authdate`, `transactionid` | tidak disentuh | tetap `NULL` |

`returndetailid` dan `realizationcostid` **berganti** setiap PUT. Respons `200 {"return_id": id}`.

<a id="cell-b7"></a>
### Cell B7 · DELETE

> 🧭 Tahap: HAPUS · Lanjut: [Bn](#cell-bn)

`delete_return` (`service.py:655-674`) — satu transaksi; guard: baris harus ada (`SELECT returnid …` → `ValueError('Pengembalian tidak ditemukan')`); tidak ada guard status. Router sebelumnya memastikan cabang lewat `in_scope(REALIZATION_RETURN, …)`.

```sql
-- B7.a..c  (service.py:670-674) — urutan: detail, biaya, header
DELETE FROM program.realizationreturndetail WHERE returnid = $1;
DELETE FROM program.realizationcost         WHERE returnid = $1;
DELETE FROM program.realizationreturn       WHERE returnid = $1;
```

> Output: pengembalian + detail + biaya terhapus permanen. Respons `200 {"message": "Pengembalian realisasi berhasil dihapus"}`. Setelah dihapus, realisasi induk kembali muncul di `lookup/realizations` dan **dapat** diubah/dihapus lagi ([07 B3](07-realization.md#cell-b3)).

<a id="cell-b8"></a>
### Cell B8 · Kaitan ke Realisasi, Rincian Biaya & Finance Penyaluran Dana

> 🧭 Tahap: Referensi

| Relasi | Mekanisme (fakta dari kode) | Rujukan |
|---|---|---|
| **Realisasi (induk)** | `realizationreturn.realizationid` → `realization`; detail pengembalian → `realizationdetail`. Saat ada baris pengembalian, realisasi **tidak bisa** di-PUT/DELETE ([07 B3](07-realization.md#cell-b3)). Pengembalian tidak mengubah kolom apa pun di `realization*` (termasuk `statusreclpj`) | `realization/service.py:503-508,671-676` |
| **Lookup realisasi** | hanya realisasi **tanpa** baris `realizationreturn` (`NOT EXISTS`) dan ber-`JOIN realizationmemo` (INNER) → realisasi yang memonya sudah terhapus tak bisa dipilih | `service.py:94-96,114` |
| **Rincian Biaya (Parameter)** | `costitemid` merujuk `program.costitem`; hapus *Rincian Biaya* diblok bila ada `realizationcost` memakainya. Dokumen: [01-parameter.md](01-parameter.md) | `parameter/cost_item/service.py:153-160` |
| **Finance → Penyaluran Dana** ([../finance/02-fund-distribution.md](../finance/02-fund-distribution.md)) | **Tidak ada keterkaitan di kode.** Tidak ada `journal*`, `transaction.*`, atau `financialaccount` yang ditulis; `transactionid` (header & detail pengembalian), `authuser`, `authdate` tidak pernah diisi. Dana yang "dikembalikan" secara akuntansi tidak tercatat oleh modul ini; kolom `returnamount`/`costamount` hanya data program | `service.py:454-469`; pencarian `api-python/app/modules/finance/**` 2026-12-07 |
| **Laporan** | `/distribution/report/realization-return` membaca DWH (`dwh.v_realization_return`) — read-only | `infra/db/migrations/dwh/v_realization_return.sql` |

<a id="cell-bn"></a>
### Cell Bn · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5-1)–[B7](#cell-b7)

| Kondisi | HTTP | Kode `error.code` / pesan | Data DB |
|---|---|---|---|
| Create sukses | 201 | `{"return_id": id}` | B5.1–B5.3 |
| Update sukses | 200 | `{"return_id": id}` | B6 |
| Delete sukses | 200 | `{"message": "Pengembalian realisasi berhasil dihapus"}` | B7 |
| `details` kosong | 400 | `VALIDATION_ERROR` "Return harus memiliki minimal satu detail" | – |
| Realisasi tidak ada | 400 | `VALIDATION_ERROR` "Realisasi tidak ditemukan" | rollback |
| Tanggal pengembalian < tanggal realisasi | 400 | `VALIDATION_ERROR` "Tanggal pengembalian tidak boleh sebelum tanggal realisasi (…)" | rollback |
| Detail realisasi tak ditemukan | 400 | `VALIDATION_ERROR` "Detail realisasi N tidak ditemukan" | rollback |
| Pengembalian > nominal detail | 400 | `VALIDATION_ERROR` "Jumlah pengembalian … melebihi jumlah realisasi …" | rollback |
| Σ pengembalian + biaya ≠ total realisasi | 400 | `VALIDATION_ERROR` "Total pengembalian + biaya (…) harus sama dengan total realisasi (…)" | rollback |
| Pengembalian tidak ada (PUT/DELETE service) | 400 | `VALIDATION_ERROR` "Pengembalian tidak ditemukan" | – |
| Baris cabang lain (single-branch) | 404 | `NOT_FOUND` "Pengembalian realisasi tidak ditemukan" / "Realisasi tidak ditemukan" | – |
| Body tidak lolos pydantic (`return_amount<0`, teks > 200) | 422 | validasi FastAPI | – |
| Menu/aksi ditolak; branch tak sesuai | 403 | `MENU_DENIED` / `BRANCH_DENIED` (BFF) | – |
| Error DB tak terduga | 500 | `INTERNAL_ERROR` generik | rollback |
| DB tidak siap | 503 | `DB_UNAVAILABLE` | – |

---

## Matriks skenario → data terbentuk

| Skenario | `realizationreturn` | `realizationreturndetail` | `realizationcost` | Catatan |
|---|---|---|---|---|
| Kembali penuh, tanpa biaya (Σ return = total) | +1 | +N (semua detail, `return_amount` = nominal realisasi) | 0 | `costamount = 0` |
| Kembali sebagian + biaya (Σ ret + Σ biaya = total) | +1 | +N (sebagian `return_amount = 0`) | +M | `returnamount` & `costamount` dihitung BE |
| Seluruhnya biaya, Σ return = 0 (API langsung) | +1 | +N (semua 0) | +M | FE menolak (Σ return harus > 0); BE menerima |
| Σ tidak seimbang | 0 | 0 | 0 | 400, rollback |
| Update | U 1 | D semua + I N | D semua + I M | id anak baru; `branchcode`/`inputuser` tetap |
| Update ganti `realization_id` | U (`realizationid` baru) | D + I (detail realisasi baru) | D + I (`realizationid` biaya = baru) | tanpa cek duplikat |
| Delete | D 1 | D N | D M | permanen; realisasi induk lepas dari guard |
| User single-branch POST | `branchcode` = `primary_branch` | – | – | dari BFF |
| POST tanpa `branch_code` (tak lewat BFF) | `branchcode = ''` | – | – | `body.branch_code or ''` |

## Keterlacakan

| Langkah | Cell | file:baris | SQL |
|---|---|---|---|
| Route & menu key | A1 | `web-vue/.../routes.ts:108-112`; `menu-keys.ts:86` | – |
| Validasi FE & payload | A4 | `useRealizationReturnForm.ts:134-170` | – |
| Simpan FE | A4 | `RealizationReturnFormDialog.vue:80-110` | – |
| BFF POST/PUT/DELETE | B1 | `bff-api/.../realization_return.py:113-158` | – |
| Router + scope guard | B3 | `api-python/.../realization_return/router.py:114-166`; `scope_guard.py:54-57` | `in_scope` |
| Validasi nominal | B3 | `service.py:397-450`, `536-589` | B3.a, B3.b |
| INSERT header | B5.1 | `service.py:453-469` | B5.1.a |
| INSERT detail | B5.2 | `service.py:472-489` | B5.2.a |
| INSERT biaya | B5.3 | `service.py:492-507` | B5.3.a |
| UPDATE | B6 | `service.py:592-650` | B6.a, B6.b |
| DELETE | B7 | `service.py:655-674` | B7 |
| Lookup realisasi / detail / biaya | A3 | `service.py:84-196` | – |

## Catatan review

Fakta dari kode (branch `dev`, 2026-12-07); struktur tabel dicek read-only via `\d program.*` di DB dev (772 pengembalian & 9.727 realisasi saat dicek).

| # | Temuan | Rujukan |
|---|---|---|
| ⚠1 | **Tidak ada cek "realisasi sudah punya pengembalian" di BE.** Hanya `lookup/realizations` yang menyaring (`NOT EXISTS`). `create_return` dan `update_return` (ganti `realization_id`) menerima realisasi yang sudah dikembalikan → dua pengembalian untuk satu realisasi (API langsung, dua tab, atau race). Tanpa unique constraint/lock. | `service.py:94-96`; `:397-409,536-548` |
| ⚠2 | **Tidak ada pengecekan cabang pada POST/PUT.** `body.realization_id` hanya dicek ada; `in_scope(REALIZATION, …)` dipakai pada `GET realization/{id}/details`, tetapi tidak pada create/update, dan `lookup/realizations` tak difilter cabang. User single-branch yang mengetahui id dapat membuat pengembalian atas realisasi cabang lain (`branchcode` pengembalian = cabang user, bukan cabang realisasi). | `router.py:126-151`; `realization_return.py:39-57,113-123` |
| ⚠3 | **`mustahiq_product_id` & `account_no` per detail berasal dari klien**, tidak diambil dari `realizationdetail` (hanya `realizationdetailid` divalidasi). Data bisa tidak konsisten dengan detail realisasi. `cost_item_id` juga tidak dicek ke `costitem`. | `service.py:474-489,494-507`; `schema.py:8-19` |
| ⚠4 | **Pembanding total memakai header `realization.realizationamount`**, bukan Σ detail; kedua nilai dapat berbeda (header numeric(30,8) dari float, detail `double precision`) dan perbandingan `Decimal` **eksak** (`!=`). Selisih presisi menolak simpan walau FE (toleransi 0,01) lolos. Sebaliknya, mode edit FE memakai header (`detail.realization_amount`) sedangkan pilih-baru memakai Σ detail. | `service.py:443-450`; `useRealizationReturnForm.ts:65-87,101-130,59-63` |
| ⚠5 | **Inkonsistensi FE↔BE:** FE mewajibkan Σ pengembalian > 0 (`:359`), BE menerima 0; FE toleransi ±0,01, BE eksak; BE tidak mewajibkan semua detail realisasi hadir. | `useRealizationReturnForm.ts:134-157`; `service.py:429-450` |
| ⚠6 | **Tanpa lock & tanpa guard dua arah dengan Realisasi.** Pengembalian dibuat tanpa `FOR UPDATE` atas realisasi; guard di [07 B3](07-realization.md#cell-b3) (`COUNT`) berjalan pada transaksi terpisah — realisasi dapat diubah/dihapus bersamaan sehingga detail yang divalidasi hilang. Tidak ada FK sehingga baris `realizationreturndetail` yatim mungkin terbentuk. | `service.py:416-425`; `realization/service.py:503-508` |
| ⚠7 | **Tidak ada jejak pengubah & tidak ada posting.** UPDATE tidak menyimpan user/tanggal ubah; `authuser`, `authdate`, `transactionid` (header & detail) tidak pernah diisi; tidak ada jurnal/mutasi saldo meski tabel menyediakan kolomnya. Hubungan ke Finance Penyaluran Dana belum ada. | `service.py:454-469,592-608` |
| ⚠8 | **`branchcode = ''` bila `branch_code` kosong** (`body.branch_code or ''`) dan `inputuser = 'system'` bila `user_input` kosong — nilai default menyembunyikan ketiadaan data (lewat BFF selalu terisi). Pada list BFF single-branch yang tak punya `primary_branch`, filter `branch_code=''` mengembalikan kosong tanpa error. | `service.py:467-468`; `realization_return.py:20-24,73-98` |
| ⚠9 | **Realisasi yang memonya terhapus tidak muncul di lookup & list pengembalian** (INNER JOIN `realizationmemo`); hapus memo tidak memeriksa realisasi ([07 ⚠6](07-realization.md#catatan-review)) → pengembalian eksisting dapat "hilang" dari list/detail (`get_return` juga INNER JOIN → 404 kosong). | `service.py:114,249-250,287-290` |
| ⚠10 | **UI:** tombol aksi tanpa `v-if` role; mode edit membolehkan mengganti realisasi; toast memakai `toast.add` PrimeVue langsung; `additional_description` biaya ada di API tetapi tak ada inputnya; list `DataTable` membungkus `v-if` sehingga paging tampil walau belum ada data (`TablePagination` selalu dirender). | `RealizationReturnView.vue:136-144,182-195`; `FormDialog:50` |
