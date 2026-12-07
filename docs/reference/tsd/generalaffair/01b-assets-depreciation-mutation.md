# TSD General Affair / Aset — Proses Depresiasi & Mutasi/Penghapusan Aset (ga_asset_depreciation · ga_asset_mutation · jurnal GT)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul General Affair / Aset · review DB & alur proses |
| Fungsi | (1) **Proses Depresiasi** bulanan per cabang+tahun + posting jurnal GL `GT`; (2) **Mutasi nilai perolehan / penghapusan aset** — keduanya maker-checker |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | maker: `generalaffair.asset.depreciation` (`tambah`) · `generalaffair.asset.list` (`edit`); approver: `generalaffair.approval.asset` (`edit`) |
| entity_type | `ga_asset_depreciation`, `ga_asset_mutation` (FROZEN; `module='generalaffair'`, `level_required=1`) |
| Kode transaksi | **tanpa** limit (tidak ada di `ENTITY_TRANSACTION_CODE`); jurnal GL yang dibentuk memakai `transactioncode='GT'` |
| File acuan FE | `web-vue/src/modules/generalaffair/views/assets/{AssetDepreciationView,FixedAssetFormView}.vue`, `modules/finance/components/authorization/payload/GaAssetPayload.vue`, `modules/generalaffair/routes.ts:60-65` |
| File acuan BFF | `bff-api/app/modules/generalaffair/assets.py:195-274,337-364`; gate approver `bff-api/app/modules/finance/monitoring.py:34-35,59-70,393-411` |
| File acuan api-python | `api-python/app/modules/generalaffair/assets/{authorization,service,repo,gl_posting,router,schema}.py`; registry `finance/monitoring/authorization/service.py:83-85,114-123` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker umum (save-and-submit, approve, dispatcher, sweeper)
> ada di [../finance/00-authorization.md](../finance/00-authorization.md) — di sini hanya hold-guard, dispatcher, dan posting milik modul ini.
> ADR: `docs/adr/0004-otorisasi-generalaffair-asset.md` (keputusan O1, O2, O4, O6, O7, B12), `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md` (SPVGA, gate approver).
> Master & registrasi aset: [01a-assets-master.md](01a-assets-master.md).

Ringkasan:

1. **Depresiasi**: operator memilih tahun (+cabang bila all-access) → **Hitung** (preview, read-only) → **Ajukan Otorisasi**. FE/BFF hanya mengirim `{year, branch_code, user_id}`; nominal dari client **tidak pernah dipercaya** (B12) —
   server menghitung ulang saat submit (guard) dan saat dispatch.
2. **Mutasi** (`PUT /assets/{id}` dengan `status='2'` atau `init_value` berubah) dikirim lewat `save_and_submit(ga_asset_mutation)`; payload = seluruh field `FixedAssetUpdate` + `action` (`update`/`retire`) + `asset_id`.
3. Kedua entity: `hold guard` (satu perubahan tertunda per objek, `409` bila ada submission `PENDING`/`PROCESSING`), **tanpa bypass limit**, approver hanya pemegang `generalaffair.approval.asset:edit` (SPVGA).
4. **Posting depresiasi** (dispatcher `dispatch_depreciation`) = satu `conn.transaction()` yang menulis 5 tabel `personalia.*` (log proses, transaksi, item) dan 8 tabel GL `transaction.*` (batch EXT, transaction GT, externaltransaction, riwayat, journalblock, journal, transactionitem ×2, journalitem ×2) per baris periode-aset, lalu UPDATE nilai aset.
5. **Dispatch mutasi** (`apply_asset_mutation_tx`) hanya UPDATE `depreciableasset` + `fixedasset`; **tidak ada jurnal GL** untuk penghapusan/penyesuaian nilai.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A2["A2/A3 AssetDepreciationView: tahun · cabang · Hitung (preview)"]
        A4["A4 Ajukan Otorisasi · FixedAssetFormView Ubah (status 2 / init_value)"]
        A5["A5 Riwayat proses · badge pending · layar Otorisasi (GaAssetPayload)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu · resolve_branch · hanya year+branch+user_id (B12) · _strip_reserved"]
    end
    subgraph API["api-python"]
        B3["B3 hold guard: advisory lock + FOR UPDATE + hitung ulang (strict)"]
        B4["B4 save_and_submit → INSERT otorisasi.submission (PENDING)"]
        B5["B5 dispatch_depreciation → execute_depreciation_tx (1 transaksi DB)"]
        B6["B6 dispatch_mutation → apply_asset_mutation_tx"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission")]
        P[("personalia.* : depreciationprocesslog · transaction · assettransaction · transactionitem · assettransactionitem · depreciableasset · fixedasset")]
        G[("transaction.* : transactionbatch · transaction · externaltransaction · transhistoryofchanges · journalblock · journal · transactionitem · journalitem")]
    end
    subgraph F1["① SEBELUM APPROVE — tabel aset/GL belum disentuh"]
        A4 --> B1 --> B3 --> B4 --> S
        B4 --> Q{{"limit? tidak ada → selalu PENDING"}}
    end
    Q --> AP(["SPVGA approve (00#cell-b5) → PROCESSING"])
    AP -. BackgroundTask .-> B5
    AP -. BackgroundTask .-> B6
    subgraph F2["② SESUDAH APPROVE — dispatcher"]
        B5 --> P
        B5 --> G
        B6 --> P
        B5 --> AU[("UPDATE submission AUTHORIZED · result_entity_id = process_id")]
        B5 -- "ValueError" --> PE[("PENDING + dispatch_error")]
    end
    A2 -. GET preview .-> B1
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal (preview) | FE | A2 | A4 |
| [A4](#cell-a4) | Ajukan (depresiasi & mutasi) | FE → SIMPAN | A2, A3 | B1 |
| [A5](#cell-a5) | Riwayat proses, badge pending, tampilan approver | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & hold guard | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Simpan submission & keputusan limit | SIMPAN | B3 | 00#cell-b5 |
| [B5](#cell-b5) | Dispatch depresiasi (B5.1–B5.16) | DISPATCH | approve | B7 |
| [B6](#cell-b6) | Dispatch mutasi (B6.1) | DISPATCH | approve | B7 |
| [B7](#cell-b7) | Hasil & error | HASIL | B4–B6 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/generalaffair/asset/depreciation` | `generalaffair-asset-depreciation` | `AssetDepreciationView.vue` | `generalaffair.asset.depreciation` |
| `/generalaffair/asset/list/:id/edit` | `generalaffair-asset-edit` | `FixedAssetFormView.vue` (jalur mutasi) | `generalaffair.asset.list` |
| `/finance/monitoring/authorization` | `finance-monitoring-authorization` | layar Otorisasi (approver) — [00#cell-a1](../finance/00-authorization.md#cell-a1) | `finance.monitoring.authorization` ⚠ lihat [Catatan](#catatan-review) #8 |

Rujukan: `web-vue/src/modules/generalaffair/routes.ts:60-65,54-59`; `menu.ts:30`.

```python
# AssetDepreciationView.vue:46,210-220
canAdd = usePermission('generalaffair.asset.depreciation').canAdd
tombol "Ajukan Otorisasi" tampil  ⇔  canAdd   ;  aktif ⇔ hasPreview and canProcess and previewRows.length and not submitting
# FixedAssetFormView: tombol berlabel "Ajukan Otorisasi" ⇔ needsAuthorization (mode ubah & (status==='2' atau init_value ≠ nilai awal))
```

Aksi di BFF: `view` (preview, logs, accounting-years), `tambah` (POST depresiasi), `edit` (PUT aset). Approver memutuskan dengan `generalaffair.approval.asset:edit` ([00#cell-b1](../finance/00-authorization.md#cell-b1)).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**A2.1 — `AssetDepreciationView.vue`** — dua tab: *Kalkulasi & Proses* dan *Riwayat Proses*. Komponen: `Select`, `BranchSelect`, `Button`, `Modal` (konfirmasi), `TablePagination`.

| Label | v-model (state) | Tipe | Wajib | Validasi FE | Komponen | Masuk payload |
|---|---|---|---|---|---|---|
| Tahun Proses | `selectedYear` (default tahun aktif `periode_status==='A'`, fallback tahun terakhir) | number | ya | – | `Select` | `year` |
| Cabang | `selectedBranch` (default `auth.user.primary_branch ?? '001'`; tampil bila all-access) | string | – | – | `BranchSelect` | `branch_code` (hanya all-access; else `undefined`) |

Tidak ada auto-load preview saat mount (hanya `loadYears`); area hasil menampilkan prompt kosong sampai tombol **Hitung** diklik (`AssetDepreciationView.vue:159-160`). Tombol ajukan nonaktif sebelum preview dan bila `can_process=false` (ada `issues`).

**A2.2 — Mode ubah di `FixedAssetFormView.vue`** (field umum: lihat [01a Cell A2.2](01a-assets-master.md#cell-a2)). Khusus mutasi:

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Payload |
|---|---|---|---|---|---|---|
| Status Asset | `status` `1` Tersedia / `2` Dihapuskan | `'1'|'2'` | – | – | `<select>` | `status` |
| Tgl Penghapusan | `retire_date` (tampil bila `2`) | ISO date | ya bila `2` | "Tanggal penghapusan wajib diisi" | `DateField` | `retire_date` (else `null`) |
| Alasan Penghapusan | `retire_reason` `1` Dijual · `2` Dihibahkan · `3` Rusak · `4` Hilang | string | ya bila `2` | "Alasan penghapusan wajib dipilih" | `<select>` | `retire_reason` |
| Keterangan | `retire_description` (max 200) | string | tidak | – | `<input>` | `retire_description` |
| Nilai Perolehan | `init_value` | number | ya | ≠ `initialInitValue` → `needsAuthorization` | `AmountInput` | `init_value` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| mount | `GET /api/generalaffair/assets/accounting-years` | opsi tahun (`periode_code`, `periode_status`; tahun `C` diberi label "(Tutup)") |
| klik **Hitung** (`loadPreview`) | `GET /api/generalaffair/assets/depreciation/preview?year&branch_code` | `summary`, `rows`, `issues`, `can_process` (read-only, `strict=False`, tanpa lock) |
| BranchSelect | `GET /api/generalaffair/assets/lookup/branches` | opsi cabang |
| buka tab Riwayat / ganti halaman | `GET /api/generalaffair/assets/depreciation/logs?branch_code&page&page_size` | log proses (paging 25) |
| mount `FixedAssetListView` | `GET /api/generalaffair/assets/pending` | badge "Menunggu Otorisasi" per aset |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

**A4.1 — Ajukan depresiasi** (`submitDepreciation()` :115-131): `submitting=true` → `POST /api/generalaffair/assets/depreciation` → toast "Proses depresiasi diajukan untuk otorisasi SPVGA" → tutup modal, reset preview → `finally submitting=false`; `catch` → `toast.error(e.message)` ("Gagal mengajukan proses depresiasi").

```json
POST /api/generalaffair/assets/depreciation        → HTTP 202
{ "year": 2026, "branch_code": "001" }              // branch_code hanya dikirim bila all-access
```

Respons sukses (dari `save_and_submit`, tidak ada limit sehingga selalu PENDING):

```json
{ "data": { "submission_id": 123, "status": "PENDING", "transaction_id": null, "bypassed_auth": false }, "meta": { "request_id": "…" } }
```

**A4.2 — Ajukan mutasi** (`submitForm()` mode ubah, [01a Cell A4.3](01a-assets-master.md#cell-a4)): `PUT /api/generalaffair/assets/{id}`. Contoh penghapusan:

```json
PUT /api/generalaffair/assets/45
{ "register_number": "INV-2026-001", "asset_type_id": 12, "name": "Laptop Dell Latitude", "model": "5440",
  "category": "T", "fund_entity": null, "description": null, "register_date": "2026-12-01",
  "init_value": 18000000, "is_insured": "F", "insurance_due_date": null, "stnk_due_date": null,
  "status": "2", "retire_date": "2027-03-31", "retire_reason": "1", "retire_description": "Dijual ke karyawan" }
```
Respons `202` `{ "data": { "submission_id": …, "status": "PENDING", …, "requires_approval": true } }` → toast "…diajukan untuk otorisasi SPVGA" → kembali ke daftar.

Penanganan error (status dari `ApiError.message`): 409 hold ("masih menunggu otorisasi"), 422 (validasi/guard/GL/periode), 403 `MENU_DENIED`/`BRANCH_DENIED`, 401 → login ulang.

<a id="cell-a5"></a>
### Cell A5 · Riwayat proses, badge pending, tampilan approver

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET)

| Aksi | Layar | Endpoint | Catatan |
|---|---|---|---|
| Riwayat Proses | tab 2 `AssetDepreciationView` | `GET /assets/depreciation/logs` | kolom `process_id`, tgl/jam proses, `user_id`, `total_transactions`, `total_amount` |
| Badge pending | `FixedAssetListView` | `GET /assets/pending` | `list_pending` → `otorisasi.submission` entity GA, status `PENDING`/`PROCESSING` |
| Review approver | `AuthorizationView` + `GaAssetPayload.vue` | `GET .../authorization/pending/`, `GET /api/generalaffair/assets/{asset_id}` | Depresiasi: tampil `payload.summary` + `payload.preview_rows` (hasil hitung server). Mutasi: **data aset terkini dimuat dari server** (tidak memakai `payload.before`) lalu dibandingkan dengan field payload. Butuh hak `detail` (lihat Catatan #9) |
| Revisi `REJECTED`, hapus draft | – | – | **Tidak ada** di form aset: pengajuan GA hanya lewat `save-and-submit`; revisi = ajukan ulang dari form |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

| Method + path BFF | `require_menu` (key, action) | Cabang | Yang di-inject/ditimpa BFF | Target api-python | Rujukan |
|---|---|---|---|---|---|
| `GET /assets/accounting-years` | `generalaffair.asset.depreciation`, `view` | – | – | `GET /assets/accounting-years` | `assets.py:186-192` |
| `GET /assets/depreciation/preview` | idem, `view` | `resolve_branch(request, branch_code)` (single → dikunci primary; beda cabang → 403 `BRANCH_DENIED`) | `branch_code` hasil resolve | `GET /assets/depreciation/preview` | `:195-207` |
| `POST /assets/depreciation` (202) | idem, `tambah` | `resolve_branch(request, raw.branch_code)` | **hanya** `{year:int, branch_code, user_id: session_user_id}`; `year` wajib & numerik (422 bila tidak); body lain dibuang; audit `ga_asset_depreciation_submitted` | `POST /assets/depreciation` | `:210-249` |
| `GET /assets/depreciation/logs` | idem, `view` | `_resolve_optional_branch` | `branch_code` bila ada | `GET /assets/depreciation/logs` | `:252-265` |
| `GET /assets/pending` | `generalaffair.asset.list`, `view` | `branch_scope` → `scope_branch` | – | `GET /assets/pending` | `:268-274` |
| `PUT /assets/{id}` | `generalaffair.asset.list`, `edit` | `branch_scope` | `_strip_reserved`; `user_id` dari sesi | `PUT /assets/{id}?scope_branch=` | `:337-364` |
| `POST /api/finance/monitoring/authorization/submission/` (jalur DRAFT) | dinamis | – | entity `ga_asset_*` ∈ `_DIRECT_BLOCKED` → **400 `DIRECT_SUBMISSION_DISABLED`** | – | `monitoring.py:393-411` |

Gate approver (BFF `monitoring.py`): `_ENTITY_MENU` maker (`:34-35`) → `generalaffair.asset.depreciation` / `generalaffair.asset.list`; `_ENTITY_APPROVER_MENU` (`:68-69`) → `generalaffair.approval.asset` untuk kedua entity. Rincian gate: [00#cell-b1](../finance/00-authorization.md#cell-b1), registry [00#cell-b10](../finance/00-authorization.md#cell-b10). Frontend mirror: `web-vue/src/types/authorization.ts:82-83`.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

**`DepreciationSubmitBody`** (`schema.py:222-233`) · `extra='ignore'` (B12: `rows`/nominal dari client diabaikan)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `year` | int 2000–2100 | ya | – | – |
| `branch_code` | str ≤10 \| None | tidak di model, **wajib di router** | None | strip; kosong → 422 "branch_code wajib diisi" |
| `user_id` | str \| None | – | None | strip; `require_actor(body.user_id,'user_id')` |

**Payload submission `ga_asset_depreciation`** (disimpan di `otorisasi.submission.payload` JSONB):

| Key | Asal |
|---|---|
| `year` | `body.year` (dikanonkan `int`, 2000–2100) |
| `branch_code` | `body.branch_code` UPPER/trim |
| `summary` | **ditimpa server** oleh `depreciation_submit_guard` (`{total_assets, total_transactions, total_amount}`) |
| `preview_rows` | **ditimpa server**: `calc['rows'][:200]` (`_PREVIEW_ROW_LIMIT`) |

**Payload submission `ga_asset_mutation`**: `FixedAssetUpdate.model_dump(mode='json', exclude={'user_id','branch_code'})` + `action` (`'retire'` bila `status=='2'` else `'update'`) + `asset_id` + `branch_code` (cabang **aset**, bukan cabang user) — `router.py:262-268`. Field model: lihat [01a Cell B2](01a-assets-master.md#cell-b2).

<a id="cell-b3"></a>
### Cell B3 · Validasi & hold guard

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

Guard dirujuk statis di `_HOLD_GUARD_PROVIDERS` (`service.py:114-123`) dan dipanggil di **semua** jalur submit (`save_and_submit`, `submit_for_auth`, `update_and_submit`) sebagai async context manager; **kunci dilepas setelah blok `async with` selesai** (submission sudah di-INSERT/diputuskan di dalamnya).

**B3.1 · `depreciation_submit_guard`** (`authorization.py:118-155`)

```python
try:   branch, year = canonical_depr_key(payload, branch_code)         # authorization.py:49-69
except: tolak(422, msg)
#   year bool/non-angka → 'payload.year wajib berupa angka tahun'; di luar 2000–2100 → 'payload.year harus berada di rentang 2000-2100'
#   branch kosong        → 'branch_code wajib diisi'
#   membuang payload keys: rows, total_amount, summary, preview_rows, before ; menulis year(int) & branch_code(UPPER)
async with transaction() as conn:
    sql("B3.1.a", "SELECT pg_advisory_xact_lock(hashtext($1))", f"ga_depr:{branch}:{year}")
    if sql("B3.1.b", _pending_depreciation(conn, branch, year, exclude_submission_id)):
        tolak(409, f"Proses depresiasi cabang '{branch}' tahun {year} masih menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.")
    try:   calc = calculate_depreciation_schedule(branch, year, conn=conn, for_update=True, strict=True)   # B3.3
    except Exception as e: tolak(422, safe_error(e))
    payload['summary']      = calc['summary']
    payload['preview_rows'] = calc['rows'][:200]
    yield          # → save_and_submit INSERT submission + keputusan limit (B4)
```

```sql
-- B3.1.b  (authorization.py:80-97)
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1                                   -- 'ga_asset_depreciation'
  AND s.status = ANY(CAST($2 AS TEXT[]))                   -- ['PENDING','PROCESSING']
  AND UPPER(TRIM(s.branch_code)) = $3
  AND s.payload->>'year' = $4
  [AND s.id <> $5]                                         -- exclude_submission_id (revisi/submit draft)
LIMIT 1;
```

**B3.2 · `mutation_submit_guard`** (`authorization.py:158-195`)

```python
payload.pop('before', None)                                      # snapshot dari client tidak dipercaya
try:   asset_id = canonical_asset_id(payload)                    # int > 0, bukan bool ; payload['asset_id']=int
       body = build_mutation_body(payload, branch_code)          # FixedAssetUpdate.model_validate(payload − _META_KEYS + branch_code)
except: tolak(422, msg)
async with transaction() as conn:
    existing = sql("B3.2.a", get_asset_by_id(asset_id, scope_branch=branch_code, conn, for_update=True))   # FOR UPDATE OF d, f
    if not existing:                          tolak(422, f"Aset tetap {asset_id} tidak ditemukan di cabang submission")
    if not requires_authorization_for_update(existing, body):
                                              tolak(422, 'Mutasi tanpa perubahan nilai perolehan atau penghapusan tidak memerlukan otorisasi')
    if exists_register_number(body.register_number, exclude_asset_id=asset_id):
                                              tolak(422, f"Nomor register '{body.register_number}' sudah digunakan")
    if sql("B3.2.b", _pending_mutation(conn, asset_id, exclude_submission_id)):
                                              tolak(409, 'Aset tetap ini masih memiliki perubahan/penghapusan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
    payload['action'] = 'retire' if body.status == '2' else 'update'
    yield
```

```sql
-- B3.2.b (authorization.py:100-115)
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'asset_id' = $3 [AND s.id <> $4]
LIMIT 1;
```

**B3.3 · Hitung jadwal depresiasi** — `calculate_depreciation_schedule(branch, year, strict, for_update)` (`service.py:491-655`). Dipakai oleh preview (`strict=False`), guard submit (`strict=True, for_update=True`) dan dispatcher (`strict=True, for_update=True`).

```python
now = date.today(); cutoff = min(date(year,12,31), now)
accounting_day  = sql("B3.3.a", get_active_accounting_day())           # accountingday periode_status='A' terbaru
accounting_year = sql("B3.3.b", get_accounting_year(year))             # accountingyear periode_code = str(year)
assets   = sql("B3.3.c", list_depreciable_assets(branch, cutoff, for_update))   # FOR UPDATE OF d, f bila for_update
gli      = sql("B3.3.d", get_gli_members_by_containers(container_ids))
existing = sql("B3.3.e", get_existing_depr_periods(asset_ids))          # {(deprassetid, tanggal)} yang sudah punya depresiasi 'D'
for a in assets:
    if a.is_depreciable != 'T' or lifetime <= 0:   continue
    if not a.next_depr_date or a.next_depr_date > min(cutoff, a.retire_date or cutoff):  continue
    try:  depr_acct, depr_name, cost_acct, cost_name = resolve_asset_gl_accounts(a.category, a.fund_entity, gli_map)   # service.py:82-114
    except ValueError: strict → raise ValueError(f"Aset {reg} ({nama}): {e}") ; else issues.append(...) ; continue
    cur = a.next_depr_date
    while cur <= max_asset_date and seq < lifetime and book_val > 0:
        if (asset_id, cur) in existing:  cur = add_months_day15(cur, 1); continue
        next_seq = seq + 1
        amt = compute_depreciation_amount(init, monthly, lifetime, next_seq)   # next_seq >= lifetime → init − (lifetime−1)×monthly (min 0) ; else monthly
        if amt <= 0: break
        if amt > book_val: amt = book_val
        err = validate_accounting_period(cur, accounting_day, accounting_year)   # gl_posting.py:10-41
        if err: strict → raise ValueError(err) ; else issues.append(err)
        seq += 1; accum += amt; book_val = max(0, book_val − amt); baris kandidat ditambahkan (+ nilai internal)
        cur = add_months_day15(cur, 1)
coa_map = sql("B3.3.f", get_valid_coa_map(needed_accounts)); acct_inst = sql("B3.3.g", get_account_instances(branch, needed_accounts))
for acct in sorted(needed_accounts):
    if acct not in coa_map:        msg = f"Akun GL '{acct}' tidak terdaftar pada COA detail aktif (transaction.account)"
    elif acct not in acct_inst:    msg = f"AccountInstance untuk akun '{acct}' cabang '{branch}' tidak ditemukan"
    strict → raise ValueError(msg) ; else issues.append(msg)
if strict and not candidate_rows:  raise ValueError(f"Tidak ada aset yang jatuh tempo depresiasi untuk cabang '{branch}' tahun {year}")
can_process = bool(candidate_rows) and not issues
```

Aturan GL (`resolve_asset_gl_accounts`): kategori `T` → `DEPR_T` (kredit akumulasi) & `COST_T` (debit biaya); kategori `K` → `DEPR_K` & `COST_K_ZA|IFT|IFTT|WA` menurut `fund_entity` 1–4 (`schema.py:21-26`). Kode kosong/`'NA'` → "GL Interface '{key}' belum diisi atau bernilai 'NA'". Kode `ASSET_T`/`ASSET_K` **tidak dipakai** pada proses depresiasi.

SQL lookup pokok:

```sql
-- B3.3.a  repo.py:752-767
SELECT periode_code, fl_accountingperiode, fl_accountingyear, datevalue, periode_status
FROM transaction.accountingday WHERE periode_status = 'A' ORDER BY datevalue DESC LIMIT 1;

-- B3.3.b  repo.py:770-780
SELECT periode_code, description, periode_status FROM transaction.accountingyear WHERE periode_code = $1 LIMIT 1;   -- $1 = str(year)

-- B3.3.c  repo.py:783-831  (+ ' FOR UPDATE OF d, f' bila for_update)
SELECT d.deprassetid AS asset_id, d.deprassetregnumber AS register_number, d.deprassetname AS asset_name, d.branchcode AS branch_code,
       COALESCE(d.depreciationsequence,0) AS depreciation_sequence, COALESCE(d.depreciationaccumvalue,0) AS depreciation_accum_value,
       d.deprassetstate AS depreciation_state, f.fatypeid AS asset_type_id, f.fixedassetcategory AS category, f.fundentity AS fund_entity,
       f.model, f.initvalue AS init_value, f.bookvalue AS book_value, f.depreciationvalue AS depreciation_value,
       CAST(f.nextdeprdate AS DATE) AS next_depr_date, CAST(f.lastdeprdate AS DATE) AS last_depr_date,
       f.fixedassetstatus AS status, CAST(f.retiredate AS DATE) AS retire_date, ft.fatypename AS asset_type_name,
       COALESCE(ft.fatypedepreciationtime,0) AS depreciation_months,
       COALESCE(ft.isdepreciable, CASE WHEN COALESCE(ft.fatypedepreciationtime,0) > 0 THEN 'T' ELSE 'F' END) AS is_depreciable,
       ft.glicontainerid AS gli_container_id
FROM personalia.depreciableasset d
JOIN personalia.fixedasset f ON f.deprassetid = d.deprassetid
LEFT JOIN personalia.fixedassettype ft ON ft.fatypeid = f.fatypeid
WHERE d.deprassettype = 'F' AND d.deprassetstate = 'A' AND f.fixedassetstatus = '1'
  AND d.branchcode = $1 AND f.nextdeprdate IS NOT NULL AND CAST(f.nextdeprdate AS DATE) <= $2
ORDER BY d.deprassetid ASC;          -- $1 = branch, $2 = cutoff

-- B3.3.e  repo.py:884-905
SELECT deprassetid, CAST(deprperiode AS DATE) AS depr_periode FROM personalia.assettransactionitem
WHERE assettransitemtype = 'D' AND deprassetid = ANY(CAST($1 AS INT[]));

-- B3.3.g  repo.py:859-881
SELECT account_code, accountinstance_id FROM transaction.accountinstance
WHERE branch_code = $1 AND currency_code = 'IDR' AND account_code = ANY(CAST($2 AS TEXT[])) ORDER BY accountinstance_id ASC;
```

`validate_accounting_period` (`gl_posting.py:10-41`): `accountingday` aktif tak ada → "Tanggal akuntansi aktif (accountingday) tidak ditemukan"; `tx_date <= aktif − 1 hari` → "Periode tanggal {tgl} sudah tutup buku (tanggal aktif: {aktif})"; `accountingyear` tak ada → "Tahun akuntansi {tx_date.year} tidak terdaftar"; status `C` → "Tahun akuntansi {tx_date.year} sudah ditutup (status C)".

<a id="cell-b4"></a>
### Cell B4 · Simpan submission & keputusan limit

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: approve → [../finance/00-authorization.md#cell-b5](../finance/00-authorization.md#cell-b5)

Router memanggil `otorisasi_svc.save_and_submit(entity_type, module='generalaffair', payload, user_id=actor, branch_code)` (`router.py:151-174`, `:262-286`). Detail `INSERT otorisasi.submission`, `get_entity_config` (`otorisasi.entity_config`, seed `infra/db/migrations/seed/seed-entity-config-ga-asset.sql`: `level_required=1`) dan keputusan limit: [00#cell-b3](../finance/00-authorization.md#cell-b3). Khusus modul ini:

| Aspek | Nilai |
|---|---|
| Cara hitung total untuk limit | **tidak relevan** — `ga_asset_*` tidak ada di `ENTITY_TRANSACTION_CODE` ⇒ `get_user_limit_for_entity()` = `0.0`; sekaligus ∈ `HOLD_GUARDED_ENTITIES` ⇒ `bypassed=False` (`service.py:549-552`) |
| Status setelah submit | **selalu `PENDING`**, `bypassed_auth=false`, `transaction_id=null` |
| Approver | pemegang `generalaffair.approval.asset:edit` (SPVGA); finance `SPVACC/SPVKEU/SPVADM` ditolak `deny_entity_type` — [00#cell-b5](../finance/00-authorization.md#cell-b5), ADR-0004 butir 3 |
| Dispatcher terdaftar | `register_dispatcher('ga_asset_depreciation', dispatch_depreciation)`, `('ga_asset_mutation', dispatch_mutation)` (`service.py:83-85`) |
| Kunci selama submit | advisory lock `ga_depr:{branch}:{year}` + `FOR UPDATE OF d, f` seluruh aset jatuh tempo (depresiasi); `FOR UPDATE OF d, f` aset target (mutasi) — dilepas setelah INSERT submission |

<a id="cell-b5"></a>
### Cell B5 · Dispatch depresiasi (`dispatch_depreciation` → `execute_depreciation_tx`)

> 🧭 Tahap: DISPATCH · Dari: approve ([00#cell-b6](../finance/00-authorization.md#cell-b6)) · Lanjut: [B7](#cell-b7)

```python
# authorization.py:198-206 — dipanggil BackgroundTask execute_dispatch(payload, user_id = submitted_by, branch_code)
branch, year = canonical_depr_key(dict(payload), branch_code)
return execute_depreciation_tx(branch, year, maker_user_id=user_id, approver_user_id='OTORISASI')    # result_entity_id = process_id

# service.py:658-749
process_date = date.today()
async with transaction() as conn:                                     # ← SATU batas transaksi DB untuk SEMUA tabel di bawah
    calc = calculate_depreciation_schedule(branch, year, today=process_date, conn=conn, for_update=True, strict=True)   # B3.3 (hitung ULANG)
    process_id = insert_depreciation_log(conn, process_date, maker)                                                     # B5.1
    for r in calc.rows:                                                # urut: aset ASC, periode ASC
        personalia_tx_id, personalia_tx_no = insert_personalia_depr_tx(...)                                              # B5.2–B5.5
        core_tx_id, _ = post_depreciation_gl(conn, ..., reference_no=personalia_tx_no, ...)                              # B5.6–B5.13
        set_personalia_core_tx_id(conn, personalia_tx_id, core_tx_id)                                                    # B5.14
        final_asset_state[asset_id] = {seq, accum, book, new_state = 'N' if (seq >= lifetime or book <= 0) else 'A',
                                       last_depr_date = r.process_date, next_depr_date = add_months_day15(r.process_date, 1)}
    for asset_id, st in final_asset_state.items():
        update_asset_after_depreciation(conn, asset_id, **st)                                                            # B5.15
# exception (ValueError/DB) di mana pun → rollback SEMUA → dispatcher gagal → submission kembali PENDING + dispatch_error (00#cell-b6)
```

Idempotensi: (a) `existing_periods` melewati periode yang sudah punya baris `D`; (b) **unique index** `uq_asset_tx_item_depr_period` pada `personalia.assettransactionitem (deprassetid, CAST(deprperiode AS DATE)) WHERE assettransitemtype='D'` (`infra/db/migrations/personalia/001_asset_depreciation_guards.sql`; terverifikasi ada di DB dev) menggagalkan ganda secara fisik; (c) klaim `dispatch_started_at` pada `otorisasi.submission` ([00#cell-b6](../finance/00-authorization.md#cell-b6)).

#### B5.1 · `personalia.depreciationprocesslog` (INSERT ×1 per proses) — `repo.py:908-922`

```sql
INSERT INTO personalia.depreciationprocesslog (processid, processdate, userid, processtime) VALUES ($1, $2, $3, $4);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `processid` | `$1` | `nextval('personalia.seq_depreciationprocesslog')` — dikembalikan sebagai `result_entity_id` submission |
| `processdate` | `$2` | `date.today()` saat dispatch |
| `userid` | `$3` | `maker_user_id` (= `otorisasi.submission.submitted_by`) |
| `processtime` | `$4` | `datetime.utcnow()` (naive UTC) |

#### B5.2 – B5.5 · Transaksi personalia (per baris periode-aset) — `repo.py:966-1044`

```python
tx_id      = nextval('personalia.seq_transaction')
tx_item_id = nextval('personalia.seq_transactionitem')
tx_no      = f"{depr_date.year}{depr_date.month}.{branch_code}.{tx_id:07d}"      # bulan TANPA zero-pad
```

```sql
-- B5.2  personalia.transaction
INSERT INTO personalia.transaction (transactionid, transactiondate, inputdate, editdate, inputuser, edituser,
    transactiontype, transactionno, description, referencenumber, branchcode, core_transactionid, authuser, authdate)
VALUES ($1, $2, $3, $3, $4, $4, 'A', $5, $6, $5, $7, NULL, $8, $3);

-- B5.3  personalia.assettransaction
INSERT INTO personalia.assettransaction (transactionid, assettranstype, processid) VALUES ($1, 'D', $2);

-- B5.4  personalia.transactionitem
INSERT INTO personalia.transactionitem (transactionitemid, transactionitemtype, branchcode, description, transactionid, amount)
VALUES ($1, 'A', $2, $3, $4, $5);

-- B5.5  personalia.assettransactionitem
INSERT INTO personalia.assettransactionitem (transactionitemid, deprassetid, assettransitemtype, deprcostaccount, depraccount, deprperiode, deprsequence)
VALUES ($1, $2, 'D', $3, $4, $5, $6);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transaction.transactionid` | `$1` | `seq_transaction` (personalia) |
| `transactiondate` | `$2` | `depr_date` = tanggal periode (tgl 15) |
| `inputdate` / `editdate` / `authdate` | `$3` | `utcnow()` |
| `inputuser` / `edituser` | `$4` | `maker_user_id[:30]` (⚠ tidak di-UPPER di sini) |
| `transactiontype` | `'A'` | konstanta |
| `transactionno` / `referencenumber` | `$5` | `tx_no[:30]` |
| `description` | `$6` | `"Penyusutan {asset_name} ({register_number}) ke-{seq}"`, `[:200]` |
| `branchcode` | `$7` | cabang submission |
| `core_transactionid` | `NULL` → diisi B5.14 | id `transaction.transaction` GL |
| `authuser` | `$8` | konstanta `'OTORISASI'` (**bukan** user approver) |
| `assettransaction.assettranstype` / `processid` | `'D'` / `$2` | konstanta / `process_id` (B5.1) |
| `transactionitem.transactionitemid` | `$1` | `seq_transactionitem` (personalia) |
| `transactionitem.transactionitemtype` | `'A'` | konstanta |
| `transactionitem.amount` | `$5` | `r._amount_dec` (hasil hitung server) |
| `assettransactionitem.deprassetid` | `$2` | `r.asset_id` |
| `assettransitemtype` | `'D'` | konstanta (D = depresiasi) |
| `deprcostaccount` / `depraccount` | `$3` / `$4` | akun biaya / akumulasi dari GL Interface (`[:20]`) |
| `deprperiode` | `$5` | `depr_date` |
| `deprsequence` | `$6` | urutan penyusutan ke-n |

#### B5.6 · `transaction.transactionbatch` (INSERT bersyarat) — `gl_posting.py:84-118`

```python
row = sql("B5.6.sel", SELECT batchid ... WHERE branchcode=$1 AND batchtag='EXT' AND CAST(batchdate AS DATE)=$2 AND COALESCE(isclosed,'F')='F' ORDER BY batchid DESC LIMIT 1)
if row: batch_id = row.batchid                                                    # pakai ulang batch EXT hari itu (tanpa lock)
else:   batch_id = nextval('transaction.seq_transactionbatch'); batch_no = f"EXT-{process_date:%Y%m%d}-{branch}-{batch_id}"; sql("B5.6.ins", INSERT)
```

```sql
INSERT INTO transaction.transactionbatch (batchid, batchno, batchdate, description, branchcode, inputer, isclosed, isposted, batchtag)
VALUES ($1, $2, $3, $4, $5, $6, 'F', 'F', 'EXT');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `$1` | `seq_transactionbatch` |
| `batchno` | `$2` | `EXT-YYYYMMDD-{branch}-{batchid}` dipotong 30 |
| `batchdate` | `$3` | `process_date` |
| `description` | `$4` | konstanta "Batch Depresiasi Aset Tetap" |
| `branchcode` / `inputer` | `$5` / `$6` | cabang / `maker[:30]` (UPPER) |
| `isclosed` / `isposted` / `batchtag` | `'F'` / `'F'` / `'EXT'` | konstanta |

#### B5.7 · `transaction.transaction` (INSERT ×1) — `gl_posting.py:120-159`

```python
core_tx_id = nextval('transaction.seq_transaction')
seq  = nextval('transaction.seq_transactionnumber');  jseq = nextval('transaction.seq_transactionnumber')   # dua nilai berbeda
block_id = nextval('transaction.seq_journalblock')
transaction_no = f"GT-{tx_date.year}-{branch}-{seq:07d}";  journal_no = f"GT.{tx_date.year}.{tx_date.month:02d}.{jseq:07d}"
```

```sql
INSERT INTO transaction.transaction (
    transactionid, transactiondate, transactiontime, actualdate, referenceno, description, inputer, transactioncode, channelcode,
    branchcode, authstatus, authuser, authdate, isposted, batchid, journalblockid, journalno, amount, currencycode, rate, transactionno)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'GT', '10', $8, 'T', $9, $3, 'T', $10, $11, $12, $13, 'IDR', 1.0, $14);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `$1` | `seq_transaction` |
| `transactiondate` | `$2` | `process_date` (hari proses) |
| `transactiontime` / `authdate` | `$3` | `utcnow()` |
| `actualdate` | `$4` | `tx_date` = tanggal periode (tgl 15) |
| `referenceno` | `$5` | `reference_no[:30]` = `transactionno` personalia (B5.2) |
| `description` | `$6` | `description[:200]` |
| `inputer` | `$7` | `maker[:30]` (UPPER) |
| `transactioncode` / `channelcode` | `'GT'` / `'10'` | konstanta |
| `branchcode` | `$8` | cabang |
| `authstatus` / `isposted` | `'T'` / `'T'` | konstanta — langsung ter-otorisasi & ter-posting |
| `authuser` | `$9` | `approver[:50]` = `'OTORISASI'` |
| `batchid` / `journalblockid` / `journalno` | `$10`..`$12` | B5.6 / `block_id` / `journal_no` |
| `amount` | `$13` | nominal periode |
| `currencycode` / `rate` | `'IDR'` / `1.0` | konstanta |
| `transactionno` | `$14` | `GT-{tahun}-{cabang}-{seq:07d}` |

#### B5.8 – B5.10 · Penghubung & riwayat — `gl_posting.py:161-199`

```sql
-- B5.8  transaction.externaltransaction  (exttransactionid = nextval('transaction.seq_externaltransaction'))
INSERT INTO transaction.externaltransaction (exttransactionid, subsystemcode, transactionid) VALUES ($1, 'ADM', $2);

-- B5.9  transaction.transhistoryofchanges  (historyid = nextval('transaction.seq_transhistoryofchanges'))
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');                 -- $4 = maker[:30], $5 = utcnow()

-- B5.10  transaction.journalblock
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'GT');   -- $1 = block_id, $2 = core_tx_id, $3 = journal_no
```

#### B5.11 · `transaction.journal` (INSERT ×1) — `gl_posting.py:201-232`

```sql
INSERT INTO transaction.journal (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
    userid_create, userid_posting, is_posted, status, journal_state, branch_code, source_app, source_app_class, source_app_ref,
    lastitemno, periode_code, fl_accountingperiode, fl_accountingyear)
VALUES ($1, 'GT', $2, $2, $2, $3, $4, $5, 'T', 'C', 'C', $6, 'CORE', 'Transaction', $7, 2, $8, $9, $10);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `journal_no` | `$1` | `GT.{yyyy}.{mm}.{jseq:07d}` |
| `journal_date` / `journal_date_posting` / `transaction_date` | `$2` | `tx_date` (tanggal periode) |
| `userid_create` / `userid_posting` | `$4` / `$5` | `maker[:30]` / `approver[:30]` (`'OTORISASI'`) |
| `is_posted` / `status` / `journal_state` | `'T'` / `'C'` / `'C'` | konstanta |
| `branch_code` | `$6` | cabang |
| `source_app_ref` | `$7` | `str(core_tx_id)` |
| `lastitemno` | `2` | konstanta (2 item jurnal) |
| `periode_code` / `fl_accountingperiode` / `fl_accountingyear` | `$8..$10` | **dari baris `accountingday` aktif** (bukan dari tanggal transaksi) |

#### B5.12 – B5.13 · `transaction.transactionitem` ×2 & `transaction.journalitem` ×2 — `gl_posting.py:234-294`

Dua baris per transaksi: `(1,'D', akun biaya, debit=amount)` dan `(2,'C', akun akumulasi, kredit=amount)` ⇒ **D = K**.

```sql
-- B5.12  (tx_item_id = nextval('transaction.seq_transactionitem'))
INSERT INTO transaction.transactionitem (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, rate,
    ekuivalenamount, transactionitemtype, description, refaccountno, refaccountname, accountcode, glnumber, glname, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'G', $6, $7, $8, $7, $7, $8, '10');

-- B5.13
INSERT INTO transaction.journalitem (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code,
    valuta_code, journalitemtype, journalitemstatus, userid_create, userid_posting, datecreate, dateposting, kode_kurs, nilai_kurs,
    accountinstance_id, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'IDR', 'V', 'P', $8, 'SYSTEM', $9, $9, 'BOOKING', 1.0, $10, $11, 'GLTransactionItem', $12);
```

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.mutationtype` | `$4` | `'D'` (item 1, biaya) / `'C'` (item 2, akumulasi) |
| `transactionitem.amount` / `ekuivalenamount` | `$5` | nominal periode |
| `transactionitemtype` | `'G'` | konstanta (item GL) |
| `refaccountno` / `accountcode` / `glnumber` | `$7` | kode akun (biaya / akumulasi) |
| `refaccountname` / `glname` | `$8` | `(nama or kode)[:100]`; nama dari `coa_map` (`transaction.account`) |
| `parameterjournalid` | `'10'` | konstanta |
| `journalitem.fl_journal` / `journalitem_no` | `$1` / `$2` | `journal_no` / 1 atau 2 |
| `fl_account` | `$3` | kode akun |
| `amount_debit` / `amount_credit` | `$4` / `$5` | `(amount, 0)` untuk item 1; `(0, amount)` untuk item 2 |
| `journalitemtype` / `journalitemstatus` | `'V'` / `'P'` | konstanta (P = posted) |
| `userid_create` / `userid_posting` | `$8` / `'SYSTEM'` | `maker[:30]` / konstanta |
| `datecreate` / `dateposting` | `$9` | `utcnow()` |
| `kode_kurs` / `nilai_kurs` | `'BOOKING'` / `1.0` | konstanta |
| `accountinstance_id` | `$10` | `account_instances[kode_akun]` (B3.3.g, per cabang IDR) |
| `id_journalblock` | `$11` | `block_id` |
| `source_class_id` / `source_key_id` | `'GLTransactionItem'` / `$12` | `tx_item_id` (item B5.12) |

#### B5.14 · `UPDATE personalia.transaction` (tautkan jurnal) — `repo.py:1047-1057`

```sql
UPDATE personalia.transaction SET core_transactionid = $2 WHERE transactionid = $1;     -- $2 = core_tx_id (B5.7)
```

#### B5.15 · `UPDATE depreciableasset` + `UPDATE fixedasset` (per aset, setelah semua baris) — `repo.py:925-963`

```sql
UPDATE personalia.depreciableasset
SET depreciationsequence = $2, depreciationaccumvalue = $3, deprassetstate = $4
WHERE deprassetid = $1 AND deprassettype = 'F';

UPDATE personalia.fixedasset SET bookvalue = $2, lastdeprdate = $3, nextdeprdate = $4 WHERE deprassetid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `depreciationsequence` | `$2` | urutan periode terakhir (`r.depreciation_sequence`) |
| `depreciationaccumvalue` | `$3` | `_new_accum` = akumulasi awal + Σ nominal |
| `deprassetstate` | `$4` | `'N'` bila `seq >= lifetime` atau `book <= 0`, else `'A'` |
| `bookvalue` | `$2` | `_new_book` = `max(0, book − Σ nominal)` |
| `lastdeprdate` | `$3` | tanggal periode terakhir |
| `nextdeprdate` | `$4` | `add_months_day15(periode terakhir, 1)` (tgl 15 bulan berikut) |

Tidak ada UPDATE saldo (`financialaccount`/`accountinstance`) atau penghitung nomor jurnal pada alur ini — hanya INSERT `journalitem` (lihat [Catatan](#catatan-review) #6).

<a id="cell-b6"></a>
### Cell B6 · Dispatch mutasi (`dispatch_mutation` → `apply_asset_mutation_tx`)

> 🧭 Tahap: DISPATCH · Dari: approve · Lanjut: [B7](#cell-b7)

```python
# authorization.py:209-216 — user_id diabaikan (del user_id); result_entity_id = asset_id
work = dict(payload); asset_id = canonical_asset_id(work); body = build_mutation_body(work, branch_code)    # FixedAssetUpdate.model_validate → ValueError bila payload rusak
# service.py:412-482
async with transaction() as conn:
    existing = sql("B6.sel", get_asset_by_id(asset_id, scope_branch=branch_code, conn, for_update=True))      # FOR UPDATE OF d, f
    if not existing:                                  raise ValueError(f"Aset {asset_id} tidak ditemukan di cabang '{branch_code}'")
    if exists_register_number(body.register_number, exclude_asset_id=asset_id):   raise ValueError(f"Nomor register '{n}' sudah digunakan")
    asset_type = get_asset_type(body.asset_type_id);  if not asset_type: raise ValueError('Jenis aset tidak ditemukan')
    accum = existing.depreciation_accum_value ; seq = existing.depreciation_sequence
    new_init = body.init_value ; new_book = max(0.00, new_init − accum)
    if body.status == '2':                                    # PENGHAPUSAN
        depr_state = 'N'; depr_val, last_depr, next_depr = existing.*          # jadwal tidak diubah, hanya dimatikan
    else:                                                     # UBAH NILAI PEROLEHAN / UPDATE
        depr_state, depr_val, calc_next = compute_initial_schedule(body.register_date, new_init, months, is_depr)   # depr_val = new_init / months (dibulatkan)
        if seq > 0:
            last_depr, next_depr = existing.*                  # jadwal berjalan dipertahankan
            if new_book <= 0 or (months > 0 and seq >= months): depr_state = 'N'
        else:
            last_depr = None; next_depr = calc_next
    sql("B6.a", UPDATE depreciableasset) ; sql("B6.b", UPDATE fixedasset)     # SQL & kolom sama dengan 01a B5.5, nilai berikut
```

SQL: sama dengan [01a B5.5](01a-assets-master.md#cell-b5) (`repo.py:651-734`). Sumber nilai pada jalur mutasi:

| Kolom | Nilai | Asal |
|---|---|---|
| `deprassetstate` | `'N'` / `'A'` | lihat pseudo-code |
| `bookvalue` | `new_book` | `max(0, body.init_value − depreciation_accum_value existing)` |
| `initvalue` | `new_init` | `body.init_value` |
| `depreciationvalue` | `depr_val` | `existing` (retire) atau `new_init / months` (update) |
| `lastdeprdate` / `nextdeprdate` | `last_depr` / `next_depr` | existing (retire / `seq>0`) atau `NULL`/dihitung (`seq==0`) |
| `fixedassetstatus` / `retiredate` / `retirereason` / `retiredescription` | `body.status` / `body.retire_*` | payload (status `1` → ketiga retire `NULL` oleh validator) |
| Field metadata lain | `body.*` | payload |

**Tidak ada INSERT** ke `personalia.transaction*` maupun jurnal GL pada mutasi/penghapusan (tidak ada jurnal penyesuaian/laba-rugi pelepasan).

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4), [B5](#cell-b5), [B6](#cell-b6)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Submit depresiasi/mutasi valid | `PENDING` | 1 baris `otorisasi.submission`; tabel aset/GL **belum berubah** | 202 `{submission_id, status:'PENDING', bypassed_auth:false}` |
| `year`/`branch_code` tidak valid | tidak dibuat | – | 422 (`canonical_depr_key`/router "branch_code wajib diisi") |
| Ada submission aktif untuk (cabang, tahun) / aset yang sama | tidak dibuat | – | **409** `HTTP_ERROR` "…masih menunggu otorisasi…" |
| Jadwal tidak dapat dihitung (GL kosong/`NA`, COA/AccountInstance tak ada, periode tutup, tidak ada aset jatuh tempo) | tidak dibuat | – | 422 `HTTP_ERROR` + pesan `ValueError` |
| Aset mutasi tidak ditemukan/tanpa perubahan finansial | tidak dibuat | – | 422 |
| Jalur `POST /submission/` untuk entity GA | – | – | 400 `DIRECT_SUBMISSION_DISABLED` |
| Approve → dispatcher sukses | `AUTHORIZED`, `result_entity_id = process_id` (depresiasi) / `asset_id` (mutasi) | tabel pada B5 / B6 terbentuk | – |
| Dispatcher gagal (ValueError: periode tutup, akun hilang, tidak ada aset jatuh tempo lagi, DB error) | kembali `PENDING` + `dispatch_error` ([00#cell-b6](../finance/00-authorization.md#cell-b6)) | **rollback penuh** (satu transaksi) | – |
| Proses ganda periode yang sama | – | unique index `uq_asset_tx_item_depr_period` menolak INSERT B5.5 → rollback | dispatcher gagal |
| Approver tak berhak | tetap `PENDING` | – | 403 "Anda tidak berwenang mengotorisasi jenis submission ini" |

---

## Matriks skenario → data terbentuk

Satuan: jumlah baris. `P` = jumlah periode-aset (baris jadwal), `A` = jumlah aset berbeda.

| Skenario | `otorisasi.submission` | `depreciationprocesslog` | `personalia.transaction` / `assettransaction` / `transactionitem` / `assettransactionitem` | `transactionbatch` (EXT) | GL `transaction` / `externaltransaction` / `transhistoryofchanges` / `journalblock` / `journal` | GL `transactionitem` / `journalitem` | UPDATE `depreciableasset` / `fixedasset` |
|---|---|---|---|---|---|---|---|
| Depresiasi, 1 aset, 1 periode | +1 | +1 | +1 / +1 / +1 / +1 | +1 (atau 0 bila batch EXT hari itu & cabang sudah ada) | +1 / +1 / +1 / +1 / +1 | +2 / +2 | 1 / 1 |
| Depresiasi, 1 aset, N periode (catch-up) | +1 | +1 | +N ×4 | +1/0 | +N ×5 | +2N / +2N | 1 / 1 (nilai akhir) |
| Depresiasi, `A` aset, `P` periode total | +1 | +1 | +P ×4 | +1/0 | +P ×5 | +2P / +2P | A / A |
| Periode terakhir (`seq ≥ lifetime`) | +1 | +1 | +1 ×4 | +1/0 | +1 ×5 | +2 / +2 | `deprassetstate='N'`; nominal = `init − (lifetime−1)×bulanan` |
| Aset kategori `K` | idem | idem | idem | idem | idem | akun `DEPR_K` + `COST_K_*` menurut `fund_entity` | idem |
| Aset tidak disusutkan / `status='2'` / `state≠'A'` | – | – | – | – | – | – | tidak masuk jadwal |
| GL kosong/`NA`, COA/AccountInstance hilang, periode tutup | +0 (ditolak 422 saat submit) | – | – | – | – | – | – |
| Mutasi: ubah `init_value` (status 1) | +1 | – | – | – | – | – | 1 / 1 (`bookvalue`, `initvalue`, `depreciationvalue`) |
| Mutasi: penghapusan (`status='2'`) | +1 | – | – | – | – | – | 1 / 1 (`state='N'`, `retire*`), **tanpa jurnal** |
| Submit kedua (cabang+tahun / aset sama) saat PENDING | +0 (409) | – | – | – | – | – | – |
| Dispatch gagal | status → `PENDING` (+`dispatch_error`) | rollback | rollback | rollback | rollback | rollback | rollback |

## Keterlacakan

| Langkah | Cell | `file:baris` | SQL label |
|---|---|---|---|
| View depresiasi / submit | A2–A4 | `web-vue/.../views/assets/AssetDepreciationView.vue:91-131` | – |
| BFF submit depresiasi (B12) | B1 | `bff-api/.../assets.py:210-249` | – |
| Endpoint submit depresiasi | B1/B4 | `api-python/.../assets/router.py:151-174` | – |
| Endpoint mutasi | B1/B4 | `router.py:254-298` | – |
| Hold guard depresiasi | B3.1 | `authorization.py:80-97,118-155` | B3.1.a–b |
| Hold guard mutasi | B3.2 | `authorization.py:100-115,158-195` | B3.2.a–b |
| Hitung jadwal | B3.3 | `service.py:491-655`, `repo.py:752-905` | B3.3.a–g |
| Validasi periode | B3.3 | `gl_posting.py:10-41` | – |
| Registry dispatcher & hold guard | B4 | `finance/monitoring/authorization/service.py:83-85,114-123` | – |
| Dispatch depresiasi | B5 | `authorization.py:198-206`, `service.py:658-749` | – |
| Log proses | B5.1 | `repo.py:908-922` | B5.1 |
| Transaksi personalia | B5.2–B5.5 | `repo.py:966-1044` | B5.2–B5.5 |
| Batch EXT | B5.6 | `gl_posting.py:84-118` | B5.6 |
| `transaction` GT | B5.7 | `gl_posting.py:120-159` | B5.7 |
| ext/riwayat/block | B5.8–B5.10 | `gl_posting.py:161-199` | B5.8–B5.10 |
| `journal` | B5.11 | `gl_posting.py:201-232` | B5.11 |
| item + journalitem | B5.12–B5.13 | `gl_posting.py:234-294` | B5.12–B5.13 |
| Tautkan `core_transactionid` | B5.14 | `repo.py:1047-1057` | B5.14 |
| UPDATE aset | B5.15 | `repo.py:925-963` | B5.15 |
| Dispatch mutasi | B6 | `authorization.py:209-216`, `service.py:412-482` | B6.sel/a/b |
| Index anti-ganda | B5 | `infra/db/migrations/personalia/001_asset_depreciation_guards.sql` | – |

## Catatan review

1. ⚠ **Tanggal periode vs "tanggal aktif" `accountingday` dapat membuat depresiasi tertunggak mustahil diposting.** `validate_accounting_period` menolak `tx_date <= tanggal aktif − 1` (`gl_posting.py:30-35`) dan jadwal selalu bertanggal tgl 15 bulan-bulan lalu (`service.py:560-608`). Bila `accountingday` aktif = hari berjalan (data produksi tidak diverifikasi; di DB dev baris aktif = `2026-01-01`), maka tiap periode sebelum hari ini ditolak ("sudah tutup buku") dan proses hanya bisa jalan pada hari yang sama dengan tgl periode. Perlu konfirmasi perilaku `accountingday` di produksi.
2. ⚠ **Pesan error tahun akuntansi memakai tahun yang salah.** `get_accounting_year(year)` mengambil **tahun payload**, tetapi dipakai untuk memvalidasi semua `cur_date` (yang bisa jatuh di tahun sebelumnya) dan pesannya memakai `tx_date.year` (`gl_posting.py:37-40`, `service.py:574`).
3. ⚠ **Angka yang dilihat approver bisa berbeda dari yang diposting.** `payload.summary`/`preview_rows` dibekukan saat submit, sedangkan dispatcher menghitung ulang dengan `date.today()` baru (`service.py:667,669`). Bila tanggal 15 terlewati antara submit dan approve, periode tambahan ikut diposting tanpa terlihat di layar approver. Tidak ada pembandingan hasil hitung ulang dengan `payload.summary`.
4. ⚠ **Approver tidak tercatat.** `approver_user_id='OTORISASI'` (konstanta, `authorization.py:206`) disimpan sebagai `authuser` di `personalia.transaction` dan `transaction.transaction`, serta `userid_posting` di `journal` — nama SPVGA yang menyetujui hanya ada di `otorisasi.approval_log`. Selain itu `inputuser` personalia tidak di-UPPER (`repo.py:998`) sedangkan GL di-UPPER.
5. ⚠ **Mutasi nilai perolehan setelah depresiasi berjalan** (`seq > 0`): `depreciationvalue` dihitung ulang sebagai `new_init / months` (`service.py:445-447`) bukan `sisa nilai / sisa bulan`, sementara `bookvalue = new_init − akumulasi`. Hasilnya total penyusutan tidak otomatis menutup `new_init` kecuali periode terakhir (penyesuaian `init − (lifetime−1)×bulanan`, `compute_depreciation_amount`) — bisa terlalu besar/kecil atau terpotong `book_val`. Tidak ada jurnal koreksi untuk selisih akumulasi.
6. ⚠ **Tidak ada UPDATE saldo / penghitung** pada posting GL depresiasi; hanya INSERT `journalitem`. Perbedaan dengan modul finance: `journalitem` GA mengisi `accountinstance_id` (dari `transaction.accountinstance`), sedangkan `grep accountinstance_id` pada `api-python/app/modules/finance` tidak menemukan pemakaian sama sekali. Belum diverifikasi apakah laporan/saldo akun bergantung pada kolom itu (dan apakah baris GA diperlakukan sama dengan baris finance).
7. ⚠ **Penghapusan aset tanpa jurnal.** `status='2'` hanya mematikan jadwal (`state='N'`); tidak ada jurnal pelepasan (laba/rugi, hapus akumulasi) meskipun `retire_reason` = Dijual/Dihibahkan/Rusak/Hilang.
8. ⚠ **Inkonsistensi dokumentasi approver.** ADR-0004 butir 1 & seed (`seed-menu-ga-fixed-asset.sql:118-120`) memberi hak approve hanya ke **SPVGA**, tetapi docstring `authorization.py:1-9`, komentar `service.py:82` dan `seed-entity-config-ga-asset.sql` menyebut "SPVGA/SPVADM". `entity_config.menu_key` untuk kedua entity = `finance.monitoring.authorization` (seed) sedangkan gate sebenarnya `generalaffair.approval.asset`. Perlu penyelarasan teks/konfigurasi; perilaku aktual mengikuti `_ENTITY_APPROVER_MENU`.
9. ℹ `GaAssetPayload.vue` memuat aset terkini lewat `GET /assets/{asset_id}`; BFF mensyaratkan `generalaffair.asset.list` **atau** `generalaffair.approval.asset` aksi `detail` (`assets.py:331`). Seed memberi SPVGA `detail` pada `approval.asset` sehingga perbandingan tampil; role approver lain tanpa hak itu hanya melihat pesan "Data aset saat ini tidak dapat dimuat".
10. ⚠ **Race dengan ubah-langsung** (lihat [01a](01a-assets-master.md#catatan-review) #7) dan **tidak ada hold silang** antara depresiasi dan mutasi pada aset yang sama: kedua dispatcher saling serial lewat `FOR UPDATE`, tetapi guard keduanya tidak memeriksa entity yang lain; mutasi `PENDING` + depresiasi `PENDING` untuk aset yang sama dapat diapprove berurutan dengan hasil bergantung urutan.
11. ⚠ Pembuatan batch `EXT` memakai `SELECT … LIMIT 1` lalu INSERT tanpa lock (`gl_posting.py:85-118`); dua dispatcher bersamaan (cabang+tanggal sama) dapat membuat dua batch EXT — tidak merusak data (batch hanya penampung).
12. ⚠ `process_date = date.today()` (lokal) dan `utcnow()` (UTC) dicampur pada `transactiondate`, `transactiontime`, `inputdate` — dapat selisih satu hari di sekitar tengah malam WIB.
13. ℹ `list_depreciation_logs` (`repo.py:1060-1111`) menjumlah `ti.amount` dari `personalia.transactionitem` dan memfilter cabang via `personalia.transaction.branchcode`; proses lintas-cabang tidak ada (setiap proses = 1 cabang).
