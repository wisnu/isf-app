# TSD Fund / Penghimpunan — Target Penghimpunan (collection_target · fund.colltarget)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | Lihat target penghimpunan per periode (tahun) × produk, dan **ajukan perubahan** target lewat maker-checker (legacy FUND011) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key (maker/view) | `fundraising.target.collection` (aksi `view`; `edit` untuk mengajukan) |
| Menu key (approver) | `fundraising.approval.target` (menu izin SPVADM, **tanpa halaman/route** — `menu-keys.ts:136`, `monitoring.py:61,66`) |
| entity_type | `collection_target` (FROZEN; `module='penghimpunan'`; `payload.action='edit'` saja) |
| Kode transaksi | – (tanpa `ENTITY_TRANSACTION_CODE` → tanpa limit; entity ber-hold tidak pernah bypass → selalu `PENDING`) |
| Tabel utama | `fund.colltarget` (I/U), `fund.colltargetperiod.periodamount` (U); pendukung `otorisasi.submission` (I) |
| File acuan FE | `web-vue/src/modules/fundraising/views/target/{CollectionTargetListPage,CollectionTargetDetailPage}.vue`, `routes.ts:44-55` |
| File acuan BFF | `bff-api/app/modules/fundraising/collection_target.py` |
| File acuan api-python | `api-python/app/modules/fundraising/collection_target/{router,service,schema,authorization}.py` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mesin maker-checker: [../finance/00-authorization.md](../finance/00-authorization.md).
> Pola hold/approver-gate sama dengan ADR [0002](../../../adr/0002-otorisasi-fund-master-data.md) (di sini approver = SPVADM lewat `fundraising.approval.target`).

Ringkasan:

1. List periode (`fund.colltargetperiod`) dan detail target per produk C/Z-detail (`transaction.product` LEFT JOIN `fund.colltarget`) hanya **dibaca**.
2. Maker (pemegang aksi `edit`) mengubah nilai target di halaman detail (`?mode=edit`) → FE hanya mengirim **item yang berubah** →
   `POST /api/fundraising/collection-targets/periods/{id}/submit` (202) → BFF memanggil `save-and-submit` (`entity_type=collection_target`).
3. Guard submit memvalidasi payload (422), mengunci baris periode `FOR UPDATE`, dan menolak bila periode itu sudah punya submission `PENDING/PROCESSING` (409). Submission → `PENDING`.
4. Setelah SPVADM menyetujui, dispatcher `create_collection_target_from_payload` **upsert** `fund.colltarget (periodid, productid)` lalu menghitung ulang `fund.colltargetperiod.periodamount = SUM(targetamount)` — satu transaksi, idempoten.
5. Tidak ada endpoint tulis langsung, tidak ada pembuatan/penghapusan periode atau produk di modul ini.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/targets/collection[/:periodId]"]
        A2["A2 List periode · Detail target (mode ubah)"]
        A3["A3 GET periods · GET periods/:id"]
        A4["A4 Ajukan (hanya item berubah)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(fundraising.target.collection, edit)<br/>_clean_items · period_year dari server → save-and-submit"]
    end
    subgraph API["api-python"]
        B2["B2 parse_payload (tanpa pydantic)"]
        B3["B3 _validate_db: periode ada (FOR UPDATE) · produk C/Z detail · hold 409"]
        B4["B4 INSERT otorisasi.submission PENDING"]
        B5["B5 create_collection_target_from_payload: UPSERT colltarget · UPDATE periodamount"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission")]
        T[("fund.colltarget · fund.colltargetperiod")]
    end
    subgraph F1["① SEBELUM APPROVE — fund.colltarget belum berubah"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> S
    end
    S --> Q(["Antrian Otorisasi — approver fundraising.approval.target (SPVADM)<br/>approve (00#cell-b5) → PROCESSING"])
    subgraph F2["② SESUDAH APPROVE — dispatcher (BackgroundTask)"]
        Q -. BackgroundTask .-> B5 --> T
        B5 --> AU[("UPDATE submission AUTHORIZED, result_entity_id = period_id")]
        B5 -- "gagal" --> PE[("PENDING + dispatch_error")]
    end
    A3 -. GET .-> T
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain (paging list, mode lihat) | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN & DISPATCH | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN & DISPATCH | B2 | B4 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | 00#cell-b5 |
| [B5](#cell-b5) | Dispatch / posting (B5.1–B5.2) | DISPATCH | approve | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B4, B5 | – |
| [B7](#cell-b7) | Query baca | Referensi | A3 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/targets/collection` | `fundraising-collection-target-list` | `CollectionTargetListPage.vue` | `fundraising.target.collection` |
| `/fundraising/targets/collection/:periodId(\d+)` | `fundraising-collection-target-detail` | `CollectionTargetDetailPage.vue` (`?mode=edit` → ubah) | idem |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:44-55`; key `menu-keys.ts:135`; sidebar `menu.ts:22` ("Target Penghimpunan").

- Gating: `usePermission(MENU_KEY).canEdit` (aksi `edit` dari `auth.menus`). Tombol "Ubah target" di list: `v-if="canEdit"` (`CollectionTargetListPage.vue:118`); mode ubah di detail: `editMode = canEdit && route.query.mode === 'edit'` (`CollectionTargetDetailPage.vue:40`). Tanpa `edit` → hanya baca.
- Guard router: `app/router/guards.ts` (redirect kosmetik bila menu tak ada; BFF tetap 403 `MENU_DENIED`).
- Hak BFF: GET → `view`; POST `/submit` → `edit` (eksplisit `require_menu(_MENU, action='edit')`).
- Approver **tidak** memakai halaman ini: keputusan di layar Otorisasi (`/finance/monitoring/authorization`), gated menu `fundraising.approval.target`.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**List** (`CollectionTargetListPage.vue`): tabel periode (`period_code` / `period_year`, `total_target` via `formatIdr`), pagination **di atas** tabel (`TablePagination`, default 25, dipotong di sisi klien dari seluruh hasil — `:35-37`), aksi Lihat (`Eye`) dan Ubah (`Pencil`, `canEdit`).

**Detail** (`CollectionTargetDetailPage.vue`): tabel produk × target; mode ubah menampilkan `AmountInput` per baris (`draft[product_id]`), footer total langsung (`liveTotal`), tombol Batal / Ajukan.

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Target per produk | `draft[product_id]` | `number\|null` | – | tidak ada selain "Tidak ada perubahan target untuk diajukan." bila `changedItems` kosong (`:79-82`) | `AmountInput` |

`changedItems` (`:56-60`): hanya produk yang `draft ?? 0 !== target_amount` dikirim sebagai `{product_id, target_amount}`.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| mount list (`:67`) | `GET /api/fundraising/collection-targets/periods` | daftar periode + total target |
| mount detail (`loadData`, `:62-76`) | `GET /api/fundraising/collection-targets/periods/{periodId}` | header periode + `items[]` (`product_id`, `product_name`, `target_amount`); `draft` diisi dari sini |

Tidak ada auto-load tambahan; error → toast + `errorMsg`.

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def submit():                                    # CollectionTargetDetailPage.vue:78-98
    if not changedItems: errorMsg = 'Tidak ada perubahan target untuk diajukan.'; return
    submitting = True; errorMsg = None
    try:
        await POST /api/fundraising/collection-targets/periods/{periodId}/submit  {items: changedItems}
        toast.success('Perubahan target diajukan, menunggu otorisasi.')
        router.push(list)
    except ApiError as e:                              # 409 (hold) / 422 (validasi) / 403 / 404
        errorMsg = e.message; toast.error(e.message)
    finally: submitting = False
```

```json
{ "items": [ { "product_id": 12, "target_amount": 250000000 }, { "product_id": 15, "target_amount": 0 } ] }
```

Hanya `items[].product_id` dan `items[].target_amount` yang dipakai BFF; kunci lain dari client (`period_id`, `action`, `entity_type`, identitas) dibuang ([B1](#cell-b1)).

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

- Paging list **sisi klien** (`pageRows` slice) — endpoint `periods` tidak berpaginasi.
- Mode Lihat: klik ikon mata → detail tanpa `?mode=edit`; tabel read-only, total dari `target_amount` server.
- Tidak ada hapus/ekspor/cetak, tidak ada revisi `REJECTED` khusus di halaman ini (maker mengajukan ulang dari awal).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B3](#cell-b3)

Prefix `/api/fundraising/collection-targets`, menu `fundraising.target.collection` (`collection_target.py:20-28`).

| Method · path | Gate | Target |
|---|---|---|
| `GET /periods` | `require_menu(_MENU)` (view) | api-python `/api/fundraising/collection-targets/periods` |
| `GET /periods/{period_id}` | view | api-python `/periods/{id}` |
| `POST /periods/{period_id}/submit` (202) | `require_menu(_MENU, action='edit')` | `save-and-submit` |

```python
async def submit_period(period_id, request):                       # collection_target.py:57-90
    body = await request.json()        # ValueError → 422 'Body JSON tidak valid'
    items = _clean_items(body)         # hanya {product_id, target_amount}; bukan list → 422 'Daftar target produk wajib berupa array'
    user_id = session_user_id(request)
    branch  = resolve_branch(request, None)                         # cabang efektif session (single-branch → primary_branch)
    detail  = GET api-python /periods/{period_id}                   # sekaligus cek periode ada
    if detail.status_code != 200: return passthrough(detail)        # 404 NOT_FOUND 'Periode target tidak ditemukan'
    payload = {'action':'edit', 'period_id': period_id, 'period_year': period.period_year, 'items': items}   # tahun dari SERVER
    downstream = POST /api/finance/monitoring/authorization/save-and-submit/
                 json={'entity_type':'collection_target','module':'penghimpunan','payload':payload}
                 params={'user_id': user_id, 'branch_code': branch}
    return JSONResponse(202 if downstream.status_code == 200 else downstream.status_code, downstream.json())
```

Target bersifat **global** (tanpa filter cabang di GET); `branch_code` hanya menjadi cabang submission. Gate approver: `_ENTITY_APPROVER_MENU['collection_target'] = 'fundraising.approval.target'`; menu inputer generik: `_ENTITY_MENU['collection_target'] = 'fundraising.target.collection'` (`monitoring.py:32,66`).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Tidak memakai pydantic; `parse_payload(payload) -> (period_id, [(product_id, Decimal)])` (`authorization.py:71-92`):

| Field payload | Tipe | Wajib | Default | Validasi / pesan |
|---|---|---|---|---|
| `action` | str | – | `'edit'` | selain `edit` → "payload.action harus 'edit'" |
| `period_id` | int | ya | – | `_to_int`: bukan bool/float non-integer, `> 0`, else "period_id tidak valid" |
| `period_year` | int | – | – | **tidak dibaca** (informasi untuk renderer otorisasi) |
| `items` | list[dict] | ya, tidak kosong | – | "Daftar target produk tidak boleh kosong"; item bukan dict → "Item target tidak valid" |
| `items[].product_id` | int | ya | – | `> 0` ("product_id tidak valid"); duplikat → "Produk {id} duplikat dalam daftar" |
| `items[].target_amount` | number/str | ya | – | None/''/bool → "Target produk {id} wajib diisi"; non-angka → "… harus berupa angka"; `<0` → "… tidak boleh negatif"; `> 9999999999999999.99` → "… terlalu besar"; di-`quantize(0.01)` |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) / [B5](#cell-b5)

```python
@asynccontextmanager
async def collection_target_submit_guard(payload, branch_code, exclude_submission_id=None):   # authorization.py:164-186
    try: period_id, items = parse_payload(payload)
    except ValueError as e: tolak(422, safe_error(e))
    payload['period_id'] = period_id                                   # kanonik (int) agar hold tidak lolos via '05'/5.0
    async with transaction() as conn:
        try: await _validate_db(conn, period_id, items, lock=True)     # B3.a, B3.b
        except ValueError as e: tolak(422, safe_error(e))
        if sql("B3.c"): tolak(409, 'Target periode ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
        yield                                                           # → create_submission (B4); kunci periode tertahan sampai INSERT selesai
```

```sql
-- B3.a  periode ada + kunci (lock=True)     authorization.py:99-102   -- $1 = period_id
SELECT periodid FROM fund.colltargetperiod WHERE periodid = $1 FOR UPDATE;

-- B3.b  semua produk = produk target (tipe C/Z, isdetail 'T')   :221-226
SELECT productid FROM transaction.product
WHERE productid = ANY(CAST($1 AS INTEGER[])) AND producttype = ANY(CAST($2 AS TEXT[])) AND isdetail = $3;
-- $1 = [product_id...], $2 = ['C','Z'], $3 = 'T'

-- B3.c  hold: periode sama sudah PENDING/PROCESSING   :267-277
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'period_id' = $3 [AND s.id <> $4] LIMIT 1;
-- $1 = 'collection_target', $2 = ['PENDING','PROCESSING'], $3 = str(period_id)
```

Pesan error: "Periode target {id} tidak ditemukan"; "Produk bukan produk target penghimpunan (tipe C/Z detail): {ids}". `ValueError` → 422, hold → 409.

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [../finance/00-authorization.md#cell-b5](../finance/00-authorization.md#cell-b5)

Rujuk [../finance/00-authorization.md#cell-b3](../finance/00-authorization.md#cell-b3) (`save_and_submit`). Spesifik entity ini:

- Core memanggil guard di atas (`_HOLD_GUARD_PROVIDERS['collection_target']`, `finance/monitoring/authorization/service.py:113`), lalu `repo.create_submission(entity_type, module, branch_code, payload, user_id)`.
- Tidak ada total nominal/limit (docstring `authorization.py:7-8`: "tanpa ENTITY_TRANSACTION_CODE → selalu PENDING"); entity ber-hold tidak pernah bypass (`service.py:546-552`).
- Approver: pemegang `fundraising.approval.target` (aksi `edit`); maker ≠ checker (lihat 00). Registry dispatcher: `service.py:78-81`; entity juga harus ada di `otorisasi.entity_config` ([00#cell-b10](../finance/00-authorization.md#cell-b10)).

<a id="cell-b5"></a>
### Cell B5 · Dispatch / posting

> 🧭 Tahap: DISPATCH · Dari: approve ([../finance/00-authorization.md#cell-b6](../finance/00-authorization.md#cell-b6)) · Lanjut: [B6](#cell-b6)

```python
async def create_collection_target_from_payload(payload, user_id, branch_code) -> int:     # authorization.py:121-146
    period_id, items = parse_payload(payload)                    # validasi ulang penuh (B2)
    async with transaction() as conn:                            # ← satu transaksi DB
        await _validate_db(conn, period_id, items, lock=True)    # B3.a + B3.b (periode dikunci FOR UPDATE)
        for product_id, amount in items:
            sql("B5.1", ...)                                     # UPSERT per (periodid, productid)
        sql("B5.2", ...)                                         # hitung ulang periodamount
    return period_id                                             # → submission.result_entity_id
```

Idempoten: menjalankan dua kali dengan payload sama menghasilkan data sama (upsert + SUM). `user_id` / `branch_code` **tidak ditulis** (`colltarget` tidak punya kolom pelaku).
Registry: `service._register_defaults()` → `register_dispatcher('collection_target', …create_collection_target_from_payload)` (`finance/monitoring/authorization/service.py:78-81`).

#### Cell B5.1 · `fund.colltarget` — UPSERT

Unique index `colltarget_periodid_productid_key (periodid, productid)` (diverifikasi di DB dev); PK `targetid` ber-DEFAULT `nextval('fund.colltarget_targetid_seq')`.

```sql
-- B5.1   authorization.py:133-138   ($1=product_id, $2=period_id, $3=amount Decimal 2 desimal)
INSERT INTO fund.colltarget (productid, periodid, targetamount)
VALUES ($1, $2, $3)
ON CONFLICT (periodid, productid) DO UPDATE SET targetamount = EXCLUDED.targetamount;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `targetid` | `nextval('fund.colltarget_targetid_seq')` (hanya saat INSERT) | default kolom |
| `productid` | `product_id` | `payload.items[].product_id` |
| `periodid` | `period_id` | `payload.period_id` |
| `targetamount` | `amount` (quantize 0.01) | `payload.items[].target_amount` |
| `branchcode` | – (tidak diisi; kolom `varchar(5)` ada) | – |

#### Cell B5.2 · `fund.colltargetperiod` — UPDATE total

```sql
-- B5.2   authorization.py:140-143   ($1 = period_id)
UPDATE fund.colltargetperiod SET periodamount = (
  SELECT COALESCE(SUM(targetamount), 0) FROM fund.colltarget WHERE periodid = $1
) WHERE periodid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `periodamount` | `SUM(colltarget.targetamount)` untuk periode | agregat DB — item yang tidak diubah ikut terhitung |

> Output: ≤ N baris `fund.colltarget` (insert/update) + 1 update `fund.colltargetperiod`. Item yang tidak ada di payload **tidak dihapus/diubah**.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B5

| Kondisi | HTTP / kode | Status submission | Data DB |
|---|---|---|---|
| Tanpa menu / aksi `edit` | 403 `MENU_DENIED` (BFF) | – | – |
| Body bukan JSON / `items` bukan array | 422 `VALIDATION_ERROR` (BFF) | – | – |
| Periode tak ada (cek BFF) | 404 `NOT_FOUND` "Periode target tidak ditemukan" | – | – |
| Payload tidak valid (B2) / produk bukan C/Z detail (B3.b) | 422 | – (tidak dibuat) | – |
| Hold: periode sudah punya submission PENDING/PROCESSING | 409 | – | – |
| Submit sukses | **202** `{submission_id, status:'PENDING'}` | `PENDING` | 1 baris `otorisasi.submission` |
| Approve → dispatcher sukses | – (async) | `PROCESSING` → `AUTHORIZED`, `result_entity_id=period_id` | B5.1 + B5.2 |
| Dispatcher gagal (mis. produk berubah tipe sejak submit) | – | kembali `PENDING` + `dispatch_error` | rollback (tak ada perubahan) |

<a id="cell-b7"></a>
### Cell B7 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3)

```sql
-- B7.a  list periode   service.py:14-19
SELECT periodid AS period_id, periodvalue AS period_year, periode_code AS period_code,
       COALESCE(periodamount, 0) AS total_target
FROM fund.colltargetperiod ORDER BY periode_code, periodid;

-- B7.b  header periode   service.py:33-37   ($1 = period_id)
SELECT periodid AS period_id, periodvalue AS period_year, periode_code AS period_code,
       COALESCE(periodamount, 0) AS total_target
FROM fund.colltargetperiod WHERE periodid = $1;

-- B7.c  target per produk (LEFT JOIN dibatasi per periode — perbaikan bug legacy)   service.py:41-49
SELECT p.productid AS product_id, p.productname AS product_name, COALESCE(c.targetamount, 0) AS target_amount
FROM transaction.product p
LEFT JOIN fund.colltarget c ON c.productid = p.productid AND c.periodid = $1
WHERE p.producttype = ANY(CAST($2 AS TEXT[])) AND p.isdetail = $3
ORDER BY p.productname, p.productid;     -- $2 = ['C','Z'], $3 = 'T'
```

Nilai numerik dikembalikan sebagai `float` (`schema.py`: `total_target`, `target_amount`).

---

## Matriks skenario → data terbentuk

| Skenario | `otorisasi.submission` | `fund.colltarget` | `fund.colltargetperiod` |
|---|---|---|---|
| Submit 1+ item berubah (periode bebas hold) | 1 I (PENDING) | – | – |
| Approve; produk belum punya baris target | → AUTHORIZED | I (1 per produk baru; `targetid` dari sequence) | U `periodamount` |
| Approve; produk sudah punya baris | → AUTHORIZED | U `targetamount` | U `periodamount` |
| Submit saat periode ada hold | – (409) | – | – |
| Payload dengan produk non-C/Z / duplikat / negatif | – (422) | – | – |
| Approve ulang / dispatcher dijalankan 2× (payload sama) | – | hasil sama (upsert) | hasil sama (SUM) |
| Reject oleh approver | REJECTED | – | – |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Muat periode / detail | A3 | `CollectionTargetListPage.vue:39-52`, `CollectionTargetDetailPage.vue:62-76` | B7.a–c |
| Ajukan (item berubah) | A4 | `CollectionTargetDetailPage.vue:56-60,78-98` | – |
| BFF rakit payload & save-and-submit | B1 | `bff-api/…/collection_target.py:43-90` | – |
| Parse payload | B2 | `collection_target/authorization.py:41-92` | – |
| Validasi DB + hold | B3 | `authorization.py:95-116,151-186` | B3.a–c |
| Simpan submission | B4 | `finance/monitoring/authorization/service.py:587-600` | (00) |
| Dispatcher: upsert + total | B5 | `authorization.py:121-146` | B5.1, B5.2 |
| Registry | B4/B5 | `finance/monitoring/authorization/service.py:78-81,113` | – |
| Baca | B7 | `collection_target/service.py:14-62`, `router.py:15-30` | B7.a–c |
| E2E | – | `/testing/api-e2e/e2e-fundraising-collection-target.sh` | – |

## Catatan review

1. ⚠ **`fund.colltarget.branchcode` tidak pernah diisi** oleh dispatcher (B5.1) padahal kolom ada (`varchar(5)`, DB dev). Target diperlakukan global (docstring `authorization.py:7`); konsumen lama yang memfilter per cabang akan melihat `NULL`.
2. ⚠ **Hanya item yang berubah yang dikirim** (`changedItems`). Mengembalikan nilai ke `0` untuk produk yang belum punya baris tidak membuat baris; mengubah ke `0` produk yang sudah punya baris menulis `0` (bukan menghapus baris). Tidak ada jalur DELETE target.
3. ⚠ **`periodamount` dihitung dari seluruh baris `fund.colltarget` periode itu** (B5.2), termasuk baris produk yang tidak lagi memenuhi filter C/Z-detail (bila ada data legacy) — sedangkan detail UI hanya menampilkan produk C/Z detail, jadi `total_target` di list bisa ≠ jumlah baris di detail.
4. ⚠ **`period_year` di payload diisi server tetapi tidak dibaca dispatcher** (`parse_payload` mengabaikannya) — hanya informasi untuk tampilan otorisasi; bila tahun periode diubah sebelum approve, payload menyimpan nilai lama.
5. ⚠ **Guard dan dispatcher sama-sama `FOR UPDATE` pada baris periode** — sengaja membuat entity ber-hold tidak bypass limit (komentar `service.py:546-548`); konsekuensinya satu periode hanya bisa punya satu perubahan tertunda dan tidak bisa diedit paralel oleh maker berbeda.
6. ⚠ **Paging list sisi klien**: `GET /periods` mengembalikan semua periode tanpa `LIMIT` (`service.py:14-19`). Aman untuk jumlah periode kecil, tidak untuk pertumbuhan besar.
7. Approver `fundraising.approval.target` adalah menu izin tanpa halaman (`menu-keys.ts:136`); siapa yang memegangnya ditentukan seed `role_menu` (tidak diverifikasi di dokumen ini — komentar kode menyebut SPVADM).
8. Jejak pelaku: `fund.colltarget` tak punya kolom pelaku/waktu; pembuat & penyetuju hanya ada di `otorisasi.submission` / `approval_log`.
