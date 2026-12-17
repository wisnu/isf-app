# TSD Fund / Penghimpunan — ZIS Account Manager (zisam_internal · zisam_external)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | Master ZIS Account Manager (marketer) **Internal** (karyawan) dan **Independen** (eksternal) beserta target tahunan. Tambah/ubah lewat maker-checker; aktif/nonaktif langsung |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key (maker/view) | `fundraising.account-manager.internal`, `fundraising.account-manager.external` (aksi `view` / `detail` / `tambah` / `edit`) |
| Menu key (approver) | `fundraising.approval.master` (aksi `edit` untuk memutuskan, `view` untuk melihat) — `bff-api/app/modules/finance/monitoring.py:58-66` |
| entity_type | `zisam_internal`, `zisam_external` (FROZEN; `module='penghimpunan'`); `payload.action` = `create` \| `edit` |
| Kode transaksi | – (tidak ada limit nominal; entity ber-hold **tidak pernah bypass** → selalu `PENDING`) |
| File acuan FE | `web-vue/src/modules/fundraising/views/account-manager/{AccountManagerListView,AccountManagerFormView}.vue`, `types/account-manager.ts`, `utils/account-manager-submission.ts`, `routes.ts:175-231` |
| File acuan BFF | `bff-api/app/modules/fundraising/account_manager.py` |
| File acuan api-python | `api-python/app/modules/fundraising/account_manager/{router,service,schema,authorization}.py`; helper `donors/service.py:_next_id_gen` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker umum
> (save-and-submit, approve, dispatcher, sweeper) ada di [../finance/00-authorization.md](../finance/00-authorization.md) —
> di sini hanya bagian spesifik Account Manager. Pola yang sama dipakai donor (ADR [0002](../../../adr/0002-otorisasi-fund-master-data.md)).

Ringkasan:

1. Operator maker (role PHP) mengisi form lalu **Simpan & Ajukan** → `POST|PUT /api/fundraising/account-managers/{kind}[/{id}]`. BFF **tidak** menulis
   langsung: ia merakit `payload` (membuang kunci terlarang, menambah `action` & `branch_code`) dan memanggil `save-and-submit` dengan `entity_type=zisam_{kind}`. Respons selalu **202**.
2. Guard submit (`internal_submit_guard` / `external_submit_guard`) memvalidasi payload (422), mengunci baris marketer / karyawan, menolak bila sudah ada submission
   `PENDING/PROCESSING` untuk objek yang sama (409), lalu `INSERT otorisasi.submission` berstatus `PENDING`.
3. `fund.marketer` / `fund.marketertarget` **hanya** ditulis oleh dispatcher `create_internal_from_payload` / `create_external_from_payload` setelah approver (SPVPHP, menu `fundraising.approval.master`) menyetujui.
   Satu transaksi DB: (create) `id_gen` → `custom_idgen` → `INSERT fund.marketer` → replace-set `fund.marketertarget`; (edit) `UPDATE fund.marketer` → replace-set target.
4. **Aktif/Nonaktif** (`PATCH .../status`) langsung `UPDATE fund.marketer SET status` (tanpa otorisasi, parity legacy) + audit `isf_auth.audit_log` (metadata saja).
5. Tidak ada endpoint DELETE marketer di modul ini.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/account-managers/{internal|external}[/new|/:id|/:id/edit]"]
        A2["A2 List + Form (AccountManagerListView / FormView)"]
        A3["A3 Lookup karyawan · supervisor · detail · pending"]
        A4["A4 Simpan & Ajukan (POST/PUT)"]
        A5["A5 Aktif/Nonaktif (PATCH)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 require_menu(menu_kind, tambah|edit)<br/>buang _RESERVED_KEYS · inject action, branch_code<br/>→ save-and-submit"]
    end
    subgraph API["api-python"]
        B2["B2 InternalPayload / ExternalPayload"]
        B3["B3 _submit_guard: parse · hold 409 · _prepare (DB)"]
        B4["B4 INSERT otorisasi.submission PENDING"]
        B5["B5 _dispatch: id · kode · marketer · target"]
        B6["B6 set_status (PATCH) FOR UPDATE + hold 409"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission")]
        M[("fund.marketer · fund.marketertarget<br/>fund.id_gen · fund.custom_idgen")]
    end
    subgraph F1["① SEBELUM APPROVE — fund.marketer belum disentuh"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> S
    end
    S --> Q(["Antrian Otorisasi — approver menu fundraising.approval.master<br/>approve (00#cell-b5) → PROCESSING"])
    subgraph F2["② SESUDAH APPROVE — dispatcher (BackgroundTask)"]
        Q -. BackgroundTask .-> B5 --> M
        B5 --> AU[("UPDATE submission AUTHORIZED")]
        B5 -- "gagal" --> PE[("PENDING + dispatch_error")]
    end
    A5 --> B6 --> M
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan / ajukan | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, filter, aktif/nonaktif | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B3 / B6 |
| [B2](#cell-b2) | Model input | SIMPAN & DISPATCH | B1 | B3 |
| [B3](#cell-b3) | Validasi (guard & `_prepare`) | SIMPAN & DISPATCH | B2 | B4 |
| [B4](#cell-b4) | Simpan submission | SIMPAN | B3 | 00#cell-b5 |
| [B5](#cell-b5) | Dispatch / posting (B5.1–B5.6) | DISPATCH | approve | B7 |
| [B6](#cell-b6) | Aktif/Nonaktif langsung | LANGSUNG | A5 | B7 |
| [B7](#cell-b7) | Hasil & error | HASIL | B4–B6 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen · props | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/account-managers/internal` | `fundraising-account-manager-internal` | `AccountManagerListView` · `kind=internal` | `fundraising.account-manager.internal` |
| `/fundraising/account-managers/internal/new` | `…-internal-new` | `AccountManagerFormView` · `kind=internal, mode=create` | idem |
| `/fundraising/account-managers/internal/:id` | `…-internal-detail` | `AccountManagerFormView` · `mode=view` | idem |
| `/fundraising/account-managers/internal/:id/edit` | `…-internal-edit` | `AccountManagerFormView` · `mode=edit` | idem |
| `/fundraising/account-managers/external[/new\|/:id\|/:id/edit]` | `fundraising-account-manager-external[-new\|-detail\|-edit]` | idem, `kind=external` | `fundraising.account-manager.external` |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:175-231`; kedua key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:132-133`;
menu sidebar `modules/fundraising/menu.ts:31-36`.

```python
# app/router/guards.ts (beforeEach) — kosmetik; BFF tetap 403 MENU_DENIED
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})
```

Gating aksi di layar (`auth.menuActions[menuKey]`, `AccountManagerListView.vue:36`, `AccountManagerFormView.vue:49`):

| Elemen | Syarat tampil | Aksi BFF yang dibutuhkan |
|---|---|---|
| Tombol "Tambah" (list) | `can('tambah')` | `tambah` (POST) |
| Ikon "Lihat" | `can('detail') \|\| can('view')` | `detail` (GET by id) |
| Ikon "Ubah" (disabled bila ada badge "menunggu otorisasi") | `can('edit')` | `edit` (PUT) |
| Ikon Aktif/NonAktif | `can('edit')` | `edit` (PATCH) |
| Tombol "Ubah" di mode view | `canEdit` = `edit` ∈ menuActions | `edit` |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**List** — `AccountManagerListView.vue`: toolbar (pencarian debounce, filter status `''|A|N`), pagination di atas tabel (`TablePagination`, default 25 baris, "Showing X–Y of Z records"),
tabel (kode, nama, [Jenis hanya external], supervisor, tgl bergabung `dmy()`, status, aksi). Banner biru bila ada submission `create` PENDING (`pendingNewCount`).

**Form** — `AccountManagerFormView.vue` (satu komponen untuk 2 kind × 3 mode). Field `form` (`:59-70`):

| Label | v-model | Tipe | Wajib (FE) | Validasi FE (`validate()` `:192-211`) | Komponen |
|---|---|---|---|---|---|
| Karyawan *(internal)* | `employee_id` | string | ya | "Karyawan wajib dipilih."; blok bila `phoneInvalid` | `SearchSelect remote` |
| Nama *(internal)* | `name` | string | – | read-only (diisi dari lookup; **tidak dikirim**) | `Input disabled` |
| Jenis *(external)* | `marketer_kind` | `'P'\|'C'` | ya | – | `Select` |
| Nama *(external)* | `name` | string (maks 40) | ya | "Nama wajib diisi." | `Input maxlength=40` |
| No HP *(external)* | `mobile_phone` | string (maks 14) | ya | "No HP wajib diisi." | `Input maxlength=14` |
| Alamat *(external)* | `address` | string | ya | "Alamat wajib diisi." | `Input` |
| Nama Narahubung *(external, jenis C)* | `cp_name` | string | ya bila `C` | "Nama narahubung wajib diisi untuk jenis Korporat." | `Input` |
| Telepon Narahubung | `cp_phone` | string | tidak | – | `Input` |
| Supervisor | `supervisor_id` | string→number\|null | tidak | – | `SearchSelect` (`all-label="— Tanpa supervisor —"`) |
| Tanggal Bergabung | `join_date` | ISO `YYYY-MM-DD` | tidak | – | `DateField` |
| Target Tahunan[] | `targets[].year` / `target_amount` | string→number | – | tahun integer 1900–2100, tidak duplikat; nilai `>= 0` | `Input type=number` |

Tombol "Simpan & Ajukan" disabled bila `submitting \|\| pendingItem \|\| phoneInvalid` (`:436`). Mode `view` menampilkan teks (bukan input) dan kolom Realisasi (`realization_amount`, read-only, hanya baris yang sudah punya `target_id`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Dipanggil di `onMounted` (`AccountManagerFormView.vue:267-272`) dan saat interaksi:

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| mount (semua mode) | `GET /api/fundraising/account-managers/lookup/supervisors?exclude_id=<id>` | opsi Supervisor (marketer aktif, semua cabang/tipe). Gagal → opsi kosong (non-kritis) |
| mount & tiap ketikan (internal, bukan view) | `GET .../lookup/employees?search=&limit=20&exclude_marketer_id=<id>` | opsi Karyawan yang **belum** punya marketer Internal (+ milik marketer yang sedang diedit) |
| mount (mode ≠ create) | `GET .../{kind}/{id}` | isi form + `targets[]` (+ realisasi) |
| mount (mode edit) | `GET .../{kind}/pending` | cari submission PENDING/PROCESSING untuk `account_manager_id` ini → tampilkan banner & kunci tombol |

<a id="cell-a4"></a>
### Cell A4 · Simpan / ajukan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def submit():                                   # AccountManagerFormView.vue:238-262
    if (err := validate()): formError = err; return
    submitting = True
    try:
        payload = buildPayload()
        if mode == 'edit': res = PUT  /api/fundraising/account-managers/{kind}/{id}  payload
        else:              res = POST /api/fundraising/account-managers/{kind}        payload
        toast.success(accountManagerSubmitMessage(res, ...))   # "Pengajuan ... berhasil dikirim (Submission #n) dan menunggu otorisasi supervisor."
        router.push(list)
    except ApiError as e:
        formError = e.message; toast.error(e.message)          # 409 / 422 / 403 membawa pesan server
        if e.status == 409: loadPendingHold()
    finally: submitting = False
```

Contoh payload — **Internal** (hanya `employee_id`; nama/alamat/HP **tidak** dikirim):

```json
{
  "employee_id": "EMP0012",
  "supervisor_id": 7,
  "join_date": "2026-01-15",
  "targets": [
    { "year": 2026, "target_amount": 120000000 },
    { "target_id": 31, "year": 2025, "target_amount": 90000000 }
  ]
}
```

**External** (jenis Korporat):

```json
{
  "name": "PT MITRA SEJAHTERA",
  "address": "Jl. Merdeka No. 1, Jakarta",
  "mobile_phone": "081234567890",
  "marketer_kind": "C",
  "cp_name": "BUDI",
  "cp_phone": "0215550123",
  "supervisor_id": null,
  "join_date": null,
  "targets": [{ "year": 2026, "target_amount": 50000000 }]
}
```

Tanpa Authorization header khusus (cookie session). Error: 401 → login; 403 `MENU_DENIED` / `BRANCH_DENIED`; 404 kind tak dikenal / marketer di luar scope; 409 hold/duplikat; 422 validasi.
Pada edit, `target_id` menandai baris target lama (diubah); baris tanpa `target_id` = baru; target lama yang tidak ada di payload **dihapus** ([B5.5](#cell-b5)).

<a id="cell-a5"></a>
### Cell A5 · Daftar, filter, aktif/nonaktif

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1), [B6](#cell-b6)

- **List**: `GET /api/fundraising/account-managers/{kind}?page=&page_size=25&search=&status=` (`AccountManagerListView.vue:78-81`) dan `GET .../{kind}/pending` untuk badge (`:67`).
- **Aktif/Nonaktif**: modal konfirmasi → `PATCH .../{kind}/{id}/status` body `{"status":"A"|"N"}` (`:125`); toast sukses "ZIS Account Manager berhasil diaktifkan/dinonaktifkan." Error 409 (hold) / 404 ditampilkan di modal + toast (`:129-131`).
- Klik "Ubah" pada baris yang punya badge pending ditolak FE dengan `toast.warning('Data ini masih memiliki perubahan yang menunggu otorisasi.')` (`:103`).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B3](#cell-b3) / [B6](#cell-b6)

Prefix `/api/fundraising/account-managers` (`bff-api/app/modules/fundraising/account_manager.py:18`). Menu per kind (`:21-24`): `internal`→`fundraising.account-manager.internal`, `external`→`fundraising.account-manager.external`; `kind` lain → 404 `NOT_FOUND` (`_menu_for`, `:34-38`).

| Method · path | Gate | Target |
|---|---|---|
| `GET /lookup/employees` | login + punya `tambah` **atau** `edit` pada menu internal (`_lookup_employees_gate`, `:58-65`) | api-python `/lookup/employees` |
| `GET /lookup/supervisors` | login + `view` pada salah satu menu internal/external (`:68-74`) | api-python `/lookup/supervisors` |
| `GET /{kind}/pending` | `view` | api-python `/{kind}/pending` (+`scope_branch`) |
| `GET /{kind}` | `view` | api-python `/{kind}` (+`scope_branch`, paging) |
| `GET /{kind}/{am_id}` | `detail` | api-python `/{kind}/{id}` (+`scope_branch`) |
| `POST /{kind}` (202) | `tambah` | `save-and-submit` (`action=create`, `branch_code` = `resolve_branch` dari session — `session_json(force_branch=True)`) |
| `PUT /{kind}/{am_id}` | `edit` | `save-and-submit` (`action=edit`; cabang = cabang **objek di DB**, `_object_branch` `:99-105`) |
| `PATCH /{kind}/{am_id}/status` | `edit` | api-python `PATCH /{kind}/{id}/status?user_id&scope_branch`; sukses → audit `account_manager_status_changed` |

```python
def _submit(request, kind, action, body, branch_code, account_manager_id=None):   # :81-96
    payload = {k: v for k, v in body.items() if k not in _RESERVED_KEYS}          # action, account_manager_id, before, entity_type,
                                                                                    # module, branch_code, user_id, inputer_id, input_user,
                                                                                    # submitted_by, created_by, updated_by  → dibuang
    payload['action'] = action
    payload['branch_code'] = branch_code                                           # dari session / DB, bukan client
    if account_manager_id is not None: payload['account_manager_id'] = account_manager_id
    downstream = post_api_python('/api/finance/monitoring/authorization/save-and-submit/',
        json_body={'entity_type': f'zisam_{kind}', 'module': 'penghimpunan', 'payload': payload},
        params={'user_id': session_user_id(request), 'branch_code': branch_code})
    return JSONResponse(202 if downstream.status_code == 200 else downstream.status_code, downstream.json())
```

PUT: `_object_branch` memanggil `GET /{kind}/{id}` dengan `branch_scope(request)` — user single-branch yang menyentuh objek cabang lain mendapat 404 (bukan 403). Rujukan scope: [../finance/00-authorization.md#cell-b1](../finance/00-authorization.md#cell-b1).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`account_manager/schema.py` — `extra='ignore'` (kunci asing dibuang). Model yang sama dipakai guard (saat submit) **dan** dispatcher (saat posting) lewat `parse_payload` (`authorization.py:55-59`; `ValidationError` → `ValueError` pesan Indonesia, `schema.py:25-35`).

Basis `_Base` (`:70-92`):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `action` | `'create'\|'edit'` | – | `create` | – |
| `account_manager_id` | `int\|None` | wajib & `>0` bila `edit` | `None` | "account_manager_id wajib untuk action edit" |
| `supervisor_id` | `int\|None` | – | `None` | – |
| `join_date` | `date\|None` | – | `None` | – |
| `targets` | `list[TargetItem]` | **minimal 1 bila `create`** | `[]` | "Minimal satu target wajib diisi"; "Tahun target tidak boleh duplikat"; "target_id duplikat" |

`TargetItem` (`:38-57`): `target_id:int?`, `year:int` (4 digit: 1000–9999 → "Tahun target harus 4 digit"), `target_amount:Decimal` (finite, `>=0` → "Target tidak boleh negatif"); `realization_amount` dari klien **diabaikan**.

`InternalPayload` (+): `employee_id:str` wajib — strip, tidak kosong ("Silakan pilih karyawan terlebih dahulu"), maks 20 ("ID karyawan maksimal 20 karakter").

`ExternalPayload` (+): `name`(≤40), `address`(≤200), `mobile_phone`(≤14), `marketer_kind:'C'|'P'`(default `P`), `cp_name`(≤200), `cp_phone`(≤20) — semuanya di-strip.
Validator model (`:142-154`): `name` wajib ("Nama wajib diisi"); bila `create`: `address` wajib ("Alamat wajib diisi"), `mobile_phone` wajib ("No HP/Telpn tidak boleh kosong"); bila `marketer_kind='P'` → `cp_name=''`, `cp_phone=''` (parity legacy).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN & DISPATCH · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) / [B5](#cell-b5)

Guard dipasang oleh core otorisasi (`_HOLD_GUARD_PROVIDERS`, `finance/monitoring/authorization/service.py:104-123`) mengelilingi `create_submission`. Seluruh pengecekan berjalan di **satu transaksi DB** yang menahan kunci sampai `yield` selesai.

```python
async def _submit_guard(entity_type, payload, branch_code, exclude_submission_id):   # authorization.py:309-351
    try: model = parse_payload(entity_type, payload)
    except ValueError as e: tolak(422, safe_error(e))
    mid = model.account_manager_id if model.action == 'edit' else None
    if mid is not None: payload['account_manager_id'] = mid        # kanonik (int) agar hold tak lolos via '05'/5.0
    if internal: payload['employee_id'] = model.employee_id
    async with transaction() as conn:
        if mid is not None:
            row = sql("B3.a", ...)                                  # kunci baris marketer FOR UPDATE, cabang = cabang submission
            if not row: tolak(422, f'{label} {mid} tidak ditemukan di cabang submission')
            if sql("B3.b", ...): tolak(409, f'{label} ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
        if internal:
            sql("B3.c", ...)                                        # advisory lock per karyawan
            if sql("B3.d", ...): tolak(409, 'Karyawan ini sudah memiliki pengajuan ZIS Account Manager Internal yang menunggu otorisasi.')
        await _prepare(entity_type, model, conn, self_id=mid)       # validasi berbasis DB (B3.e–B3.k) — ValueError→422, ConflictError→409
    yield    # → create_submission (B4)
```

```sql
-- B3.a  _load_marketer(lock=True)   authorization.py:162-170    -- $1=account_manager_id, $2='I'|'E', $3=branch_code submission
SELECT marketerid, status FROM fund.marketer
WHERE marketerid = $1 AND marketertype = $2 AND branchcode = $3 FOR UPDATE;

-- B3.b  _pending_by_key(key='account_manager_id')   :293-306   -- $1=entity_type, $2={PENDING,PROCESSING}, $3=str(id), $4=exclude_submission_id (bila update-and-submit)
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'account_manager_id' = $3 AND s.id <> $4 LIMIT 1;

-- B3.c  _lock_employee   :68-70
SELECT pg_advisory_xact_lock(hashtext($1));          -- $1 = 'zisam_internal:<employee_id>'

-- B3.d  _pending_by_key(key='employee_id')
SELECT s.id FROM otorisasi.submission s
WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'employee_id' = $3 LIMIT 1;
```

`_prepare` (`:133-159`) — dipakai guard **dan** dispatcher:

```python
def _prepare(entity_type, model, conn, self_id):
    cols = {'supervisiorid': model.supervisor_id, 'joindate': datetime.combine(model.join_date, time.min) if model.join_date else None}
    if model.supervisor_id is not None: _check_supervisor(conn, model.supervisor_id, self_id)       # B3.e/B3.f
    if internal:
        _lock_employee(conn, model.employee_id)                                                       # B3.c
        ident = _employee_identity(conn, model.employee_id)                                           # B3.g — nama/alamat/HP DARI personalia, bukan body
        if sql("B3.h", ...): raise ConflictError('Karyawan ini sudah terdaftar sebagai ZIS Account Manager Internal')
        cols.update(employeeid=..., marketername=ident.name, marketeraddress=ident.address, marketermobilephone=ident.mobile_phone)
    else:
        cols.update(marketername=model.name, marketeraddress=model.address, marketermobilephone=model.mobile_phone,
                    jenismarketer=model.marketer_kind, cpname=model.cp_name, cpphonenumber=model.cp_phone)
    if self_id is not None: _check_target_ids(conn, self_id, model)                                   # B3.k
    return cols
```

```sql
-- B3.e  _check_supervisor   :98-101   ($1 = supervisor_id)
SELECT marketerid, status, supervisiorid FROM fund.marketer WHERE marketerid = $1;
-- B3.f  telusuri rantai supervisor (maks 1000 langkah) untuk deteksi siklus   :118
SELECT supervisiorid FROM fund.marketer WHERE marketerid = $1;
-- B3.g  _employee_identity   :75-80   ($1 = employee_id)
SELECT i.individuname AS name, i.addressstreet AS address, i.mobilenumberpersonal AS mobile_phone
FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid WHERE e.employeeid = $1;
-- B3.h  unik karyawan Internal   :141-146   ($1=employee_id, [$2=self_id saat edit])
SELECT marketerid FROM fund.marketer WHERE marketertype = 'I' AND employeeid = $1 [AND marketerid <> $2] LIMIT 1;
-- B3.k  _check_target_ids   :123-125   ($1 = marketer_id)
SELECT targetid FROM fund.marketertarget WHERE marketerid = $1;
```

Pesan error asli (Indonesia): "Supervisor tidak ditemukan"; "Supervisor harus berstatus aktif"; "Supervisor tidak boleh diri sendiri"; "Supervisor membentuk siklus (rantai supervisor kembali ke diri sendiri)";
"Karyawan tidak ditemukan"; "Nama karyawan kosong di data individu"; "Nama karyawan melebihi 40 karakter; koreksi di data individu"; "No HP/Telpn tidak boleh kosong; lengkapi di data individu karyawan"; "No HP karyawan melebihi 14 karakter; koreksi di data individu";
"Target {id} bukan milik ZIS Account Manager ini". `ValueError` → **422**, `ConflictError` → **409** (`:345-350`).

<a id="cell-b4"></a>
### Cell B4 · Simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [../finance/00-authorization.md#cell-b5](../finance/00-authorization.md#cell-b5) (approve)

Rujuk [../finance/00-authorization.md#cell-b3](../finance/00-authorization.md#cell-b3) untuk `save_and_submit`. Spesifik entity ini:

- `entity_type` harus punya baris di `otorisasi.entity_config` (bila tidak: 400 "entity_type '…' tidak dikenal"); BFF generik juga memetakan `zisam_*` ke menu inputer di `_ENTITY_MENU` (`monitoring.py:29-30`).
- **Tidak ada limit**: `ENTITY_TRANSACTION_CODE` tidak memuat `zisam_*`, dan entity di `HOLD_GUARDED_ENTITIES` tidak pernah bypass (`service.py:546-552`) → `_decide_and_finalize` selalu `submit_submission` ⇒ status **`PENDING`** (`bypassed_auth=False`).
- `payload` yang disimpan = hasil BFF (`action`, `branch_code`, `account_manager_id` bila edit) + field form; `payload['account_manager_id']` & `payload['employee_id']` sudah dikanonikkan oleh guard (dipakai hold lookup `payload->>'…'`).
- **Gate approver** (ADR-0002 #4): `_ENTITY_APPROVER_MENU['zisam_*'] = 'fundraising.approval.master'` (`monitoring.py:64-65`). BFF meneruskan `deny_entity_type` ke api-python; maker tidak bisa approve submission sendiri (maker≠checker, lihat 00); SPVACC/SPVKEU/SPVGA tidak memegang menu ini.
- Cabang submission (`otorisasi.submission.branch_code`) = cabang maker (create) / cabang objek (edit). Dispatcher memakai nilai ini, **bukan** cabang approver.

<a id="cell-b5"></a>
### Cell B5 · Dispatch / posting

> 🧭 Tahap: DISPATCH · Dari: approve ([../finance/00-authorization.md#cell-b6](../finance/00-authorization.md#cell-b6)) · Lanjut: [B7](#cell-b7)

Registry: `service._register_defaults()` mendaftarkan `zisam_internal` → `create_internal_from_payload`, `zisam_external` → `create_external_from_payload` (`finance/monitoring/authorization/service.py:74-76`; lihat [../finance/00-authorization.md#cell-b10](../finance/00-authorization.md#cell-b10)). Signature `(payload, user_id, branch_code) -> marketerid` (→ `result_entity_id`).

```python
async def _dispatch(entity_type, payload, user_id, branch_code) -> int:            # authorization.py:231-280
    model = parse_payload(entity_type, payload)                                    # validasi ulang penuh
    mtype = 'I' if internal else 'E'
    async with transaction() as conn:                                              # ← satu transaksi DB
        if model.action == 'edit':
            mid = model.account_manager_id
            row = _load_marketer(conn, mid, entity_type, branch_code, lock=True)   # B3.a (FOR UPDATE)
            if not row: raise ValueError(f'{label} {mid} tidak ditemukan di cabang submission')
            cols = _prepare(entity_type, model, conn, self_id=mid)                 # B3.e–B3.k (identitas karyawan dibaca ULANG)
            existing_ids = _check_target_ids(conn, mid, model)
            if internal: sql("B5.4a", ...)   # UPDATE marketer (internal)
            else:        sql("B5.4b", ...)   # UPDATE marketer (external)
            _replace_targets(conn, mid, model, existing_ids)                       # B5.5
            return mid
        cols = _prepare(entity_type, model, conn, self_id=None)
        mid  = _next_id_gen(conn, 'MARKETER', 'fund.marketer', 'marketerid')       # B5.1
        code = _next_marketer_code(conn, mtype)                                    # B5.2
        sql("B5.3", ...)                                                           # INSERT fund.marketer, status='A', branchcode=branch_code (submission)
        _replace_targets(conn, mid, model, set())                                  # B5.5
        return mid
```

Setelah dispatcher kembali: core otorisasi `UPDATE otorisasi.submission SET status='AUTHORIZED', result_entity_id=<mid>` (lihat 00). Kegagalan (exception) → `PENDING` + `dispatch_error` (lihat 00#cell-b6).

#### Cell B5.1 · ID marketer (`fund.id_gen`)

`_next_id_gen` (`donors/service.py:41-57`): `'MARKETER'`/`'MARKETERTARGET'` **tidak** ada di `_SEQ_MAP` (hanya DONOR, BANKACCOUNTLIST, DONORCOMMITMENT) → jalur `fund.id_gen`.

```sql
-- B5.1.a  ($1 = 'MARKETER')  — kunci baris counter sampai akhir transaksi
SELECT last_id FROM fund.id_gen WHERE id_code=$1 FOR UPDATE;
-- B5.1.b  (baris ada)  $1 = last_id+1, $2 = 'MARKETER'
UPDATE fund.id_gen SET last_id=$1 WHERE id_code=$2;
-- B5.1.c  (baris TIDAK ada — fallback)  $1='MARKETER', $2=MAX(marketerid)+1
SELECT COALESCE(MAX(marketerid), 0) FROM fund.marketer;
INSERT INTO fund.id_gen(id_code, last_id, locked) VALUES($1,$2,'F');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `fund.id_gen.last_id` | `last_id + 1` | counter (`id_code='MARKETER'`) |
| `fund.marketer.marketerid` | hasil `new_id` | PK tanpa DEFAULT (verifikasi DB dev: `marketerid` NOT NULL, tanpa default) |

#### Cell B5.2 · Kode marketer (`fund.custom_idgen`)

`_next_marketer_code(conn, prefix)` (`authorization.py:175-199`), prefix = `'I'` / `'E'`:

```python
row = sql("B5.2.a")                                  # FOR UPDATE
if row:  new_id = row.last_id + 1; sql("B5.2.b")
else:    new_id = MAX(angka sesudah huruf pertama marketercode LIKE prefix%) + 1; sql("B5.2.c")
return prefix + str(new_id).zfill(7)                 # contoh 'I0000003'
```

```sql
-- B5.2.a  ($1 = 'I'|'E')
SELECT last_id FROM fund.custom_idgen WHERE idname = 'MARKETER' AND idcode = $1 FOR UPDATE;
-- B5.2.b  ($1 = new_id, $2 = prefix)
UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'MARKETER' AND idcode = $2;
-- B5.2.c  (fallback bila baris belum ada)  $1 = prefix||'%'
SELECT COALESCE(MAX(CASE WHEN SUBSTRING(marketercode, 2) ~ '^[0-9]+$'
                         THEN CAST(SUBSTRING(marketercode, 2) AS INTEGER) ELSE 0 END), 0) AS mx
FROM fund.marketer WHERE marketercode LIKE $1;
INSERT INTO fund.custom_idgen(idname, idcode, last_id, locked) VALUES('MARKETER', $1, $2, 'F');
```

#### Cell B5.3 · `fund.marketer` — INSERT (create)

```sql
-- B5.3   authorization.py:268-278
INSERT INTO fund.marketer(marketerid, marketertype, marketercode, marketername,
  marketeraddress, marketermobilephone, employeeid, supervisiorid, jenismarketer,
  cpname, cpphonenumber, joindate, status, branchcode)
VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,'A',$13);
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `marketerid` | `new_id` | B5.1 (`fund.id_gen` `MARKETER`) |
| `marketertype` | `'I'` / `'E'` | konstanta dari `entity_type` (`_TYPE`) |
| `marketercode` | `prefix + zfill(7)` | B5.2 (`fund.custom_idgen`) |
| `marketername` | internal: `personalia.individu.individuname` (strip); external: `payload.name` | lookup B3.g / payload |
| `marketeraddress` | internal: `individu.addressstreet` (strip, **dipotong 200**); external: `payload.address` | lookup / payload |
| `marketermobilephone` | internal: `individu.mobilenumberpersonal`; external: `payload.mobile_phone` | lookup / payload |
| `employeeid` | internal: `payload.employee_id`; external: `NULL` | payload |
| `supervisiorid` | `payload.supervisor_id` | payload (divalidasi B3.e/f) |
| `jenismarketer` | external: `payload.marketer_kind` (`C`/`P`); internal: `NULL` | payload |
| `cpname` / `cpphonenumber` | external: `payload.cp_name` / `cp_phone` (kosong bila `P`); internal: `NULL` | payload |
| `joindate` | `datetime.combine(join_date, 00:00)` atau `NULL` | payload |
| `status` | `'A'` | konstanta |
| `branchcode` | `branch_code` argumen dispatcher | `otorisasi.submission.branch_code` (maker), bukan approver |
| `statusedit` | – (tidak diisi) | – |

> Output: 1 baris `fund.marketer` (aktif) + 1 update counter `fund.id_gen` + 1 update/insert counter `fund.custom_idgen`.
> `fund.marketer` **tidak punya kolom pelaku** (inputer/authorizer): `user_id` dispatcher tidak ditulis; jejak maker/checker hanya di `otorisasi.submission` + `approval_log`.

#### Cell B5.4 · `fund.marketer` — UPDATE (edit)

`status`, `marketertype`, `marketercode`, `branchcode` **tidak disentuh**.

```sql
-- B5.4a  internal  (authorization.py:244-251)
UPDATE fund.marketer SET marketername = $1, marketeraddress = $2,
  marketermobilephone = $3, employeeid = $4, supervisiorid = $5, joindate = $6
WHERE marketerid = $7 AND marketertype = $8 AND branchcode = $9;

-- B5.4b  external  (:253-261)
UPDATE fund.marketer SET marketername = $1, marketeraddress = $2,
  marketermobilephone = $3, supervisiorid = $4, jenismarketer = $5,
  cpname = $6, cpphonenumber = $7, joindate = $8
WHERE marketerid = $9 AND marketertype = $10 AND branchcode = $11;
```

| Kolom | Asal |
|---|---|
| `$1–$3` internal | **dibaca ulang** dari `personalia.individu` (snapshot nama/alamat/HP diperbarui setiap edit) |
| `$1–$3, $5–$7` external | `payload.name/address/mobile_phone/marketer_kind/cp_name/cp_phone` |
| `supervisiorid` / `joindate` | `payload.supervisor_id` / `join_date` (tidak ada di payload → `NULL`, **menimpa** nilai lama) |
| `$7`/`$9` (id), `$8`/`$10` (tipe), `$9`/`$11` (cabang) | `payload.account_manager_id`, konstanta tipe, cabang submission (WHERE) |

#### Cell B5.5 · `fund.marketertarget` — replace-set

`_replace_targets` (`authorization.py:204-228`): update by `target_id`, insert tanpa id (`realizationamount=0`), hapus target lama yang tidak ada di payload. `realizationamount` baris yang bertahan **tidak disentuh**.

```python
keep = set()
for t in model.targets:
    if t.target_id is not None:
        sql("B5.5.a", ...); keep.add(t.target_id)            # UPDATE
    else:
        tid = _next_id_gen(conn, 'MARKETERTARGET', 'fund.marketertarget', 'targetid')   # fund.id_gen (B5.1 pola sama)
        sql("B5.5.b", ...); keep.add(tid)                    # INSERT
for tid in existing_ids - keep: sql("B5.5.c", ...)           # DELETE
```

```sql
-- B5.5.a  UPDATE   ($1=year, $2=target_amount, $3=target_id, $4=marketerid)
UPDATE fund.marketertarget SET year = $1, targetamount = $2 WHERE targetid = $3 AND marketerid = $4;
-- B5.5.b  INSERT   ($1=tid, $2=marketerid, $3=year, $4=target_amount)
INSERT INTO fund.marketertarget(targetid, marketerid, year, targetamount, realizationamount) VALUES($1, $2, $3, $4, 0);
-- B5.5.c  DELETE   ($1=tid, $2=marketerid)
DELETE FROM fund.marketertarget WHERE targetid = $1 AND marketerid = $2;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `targetid` (insert) | `new_id` | `fund.id_gen` `id_code='MARKETERTARGET'` |
| `marketerid` | id marketer | B5.3 / payload |
| `year`, `targetamount` | `t.year`, `t.target_amount` | payload |
| `realizationamount` | `0` (insert); tak diubah pada update | konstanta |

<a id="cell-b6"></a>
### Cell B6 · Aktif/Nonaktif langsung (tanpa otorisasi)

> 🧭 Tahap: LANGSUNG · Dari: [A5](#cell-a5) · Lanjut: [B7](#cell-b7)

`service.set_status` (`account_manager/service.py:192-228`); body `StatusBody{status: 'A'|'N'}` (`schema.py:157-158`). BFF menimpa `user_id` (query) dari session dan `scope_branch` dari `branch_scope`.

```python
async def set_status(kind, id, status, actor, scope_branch):
    if status not in ('A','N'): raise ValueError('Status harus A atau N')
    async with transaction() as conn:
        row = sql("B6.a")                                  # FOR UPDATE, filter marketertype + cabang (add_branch_filter)
        if not row: return None                            # → 404 'ZIS Account Manager tidak ditemukan'
        if row.status == status: return {id, status}       # idempoten, tanpa UPDATE
        if sql("B6.b"): tolak(409, 'ZIS Account Manager ini masih memiliki perubahan yang menunggu otorisasi. Selesaikan (otorisasi/tolak) terlebih dahulu.')
        sql("B6.c")
    logger.info('zisam.set_status id=%s %s->%s by=%s', ...)  # tanpa PII
```

```sql
-- B6.a   ($1=id, $2='I'|'E', [$3=scope_branch → AND branchcode = $3])
SELECT marketerid, status FROM fund.marketer WHERE marketerid = $1 AND marketertype = $2 [AND branchcode = $3] FOR UPDATE;
-- B6.b   ($1=entity_type, $2={PENDING,PROCESSING}, $3=str(id))
SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'account_manager_id' = $3 LIMIT 1;
-- B6.c   ($1='A'|'N', $2=id)
UPDATE fund.marketer SET status = $1 WHERE marketerid = $2;
```

BFF sesudah 200: `audit.log('account_manager_status_changed', user_id, payload={kind, account_manager_id, status})` → `isf_auth.audit_log` (DB auth; best-effort, kegagalan audit ditelan — `account_manager.py:108-120`).

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B6

| Kondisi | HTTP / kode | Status submission | Data DB |
|---|---|---|---|
| `kind` ≠ internal/external | 404 `NOT_FOUND` "Jenis account manager tidak dikenal" (BFF) / `not_found` api-python | – | – |
| Tanpa hak menu/aksi | 403 `MENU_DENIED` (BFF) | – | – |
| Payload tidak valid (B2/B3) | 422 (pesan Indonesia) | – (tidak dibuat) | – |
| Edit: marketer tidak ada di cabang submission | 422 "… tidak ditemukan di cabang submission" | – | – |
| Hold: sudah ada PENDING/PROCESSING untuk id / karyawan | 409 | – | – |
| Karyawan sudah jadi marketer Internal | 409 "Karyawan ini sudah terdaftar sebagai ZIS Account Manager Internal" | – | – |
| Submit sukses | **202** `{submission_id, status:'PENDING'}` | `PENDING` | 1 baris `otorisasi.submission` |
| Approve → dispatcher sukses | – (async) | `PROCESSING` → `AUTHORIZED`, `result_entity_id=marketerid` | marketer + target (B5) |
| Dispatcher gagal (mis. NIP berubah jadi duplikat, supervisor nonaktif) | – | kembali `PENDING` + `dispatch_error` | rollback seluruh transaksi B5 (tidak ada baris) |
| `PATCH status` sukses / sama | 200 `{account_manager_id, status}` | – | `UPDATE fund.marketer.status` (no-op bila sama) |
| `PATCH status` saat ada hold | 409 | – | – |
| `PATCH status` objek lintas cabang (single-branch) | 404 | – | – |

---

## Matriks skenario → data terbentuk

| Skenario | `otorisasi.submission` | `fund.marketer` | `fund.marketertarget` | `fund.id_gen` | `fund.custom_idgen` | `isf_auth.audit_log` |
|---|---|---|---|---|---|---|
| Create **Internal**, N target | 1 I (PENDING→AUTHORIZED) | 1 I (`I`+7 digit, `status='A'`) | N I | `MARKETER` U, `MARKETERTARGET` U×N | `MARKETER/I` U | – |
| Create **External** jenis `P` | 1 I | 1 I (`cpname=''`, `cpphonenumber=''`) | N I | idem | `MARKETER/E` U | – |
| Create **External** jenis `C` | 1 I | 1 I (cp terisi) | N I | idem | `MARKETER/E` U | – |
| Edit internal/external (target: ubah/tambah/hapus) | 1 I | 1 U | I (baris baru) / U (ada `target_id`) / D (tidak dikirim) | `MARKETERTARGET` U per baris baru | – | – |
| Submit ke-2 saat hold aktif | – (409) | – | – | – | – | – |
| Approve gagal di dispatcher | 1 (kembali PENDING + `dispatch_error`) | – (rollback) | – | – (rollback) | – (rollback) | – |
| `PATCH status` A↔N | – | 1 U (`status`) | – | – | – | 1 I (`account_manager_status_changed`) |
| `PATCH status` sama dengan status sekarang | – | – (no-op) | – | – | – | 1 I (BFF mencatat audit karena respons 200) |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Kirim form | A4 | `AccountManagerFormView.vue:238-262` | – |
| Rakit payload, panggil save-and-submit | B1 | `bff-api/…/account_manager.py:81-96,192-208` | – |
| Parse & validasi payload | B2 | `account_manager/schema.py:70-154`, `authorization.py:55-59` | – |
| Guard hold + pre-validasi | B3 | `authorization.py:309-351,133-159` | B3.a–B3.k |
| Simpan submission PENDING | B4 | `finance/monitoring/authorization/service.py:587-600` | (00) |
| ID marketer | B5.1 | `donors/service.py:41-57` | B5.1.a–c |
| Kode marketer | B5.2 | `authorization.py:175-199` | B5.2.a–c |
| INSERT marketer | B5.3 | `authorization.py:265-280` | B5.3 |
| UPDATE marketer | B5.4 | `authorization.py:235-263` | B5.4a/b |
| Replace-set target | B5.5 | `authorization.py:204-228` | B5.5.a–c |
| Aktif/nonaktif | B6 | `account_manager/service.py:192-228`, `router.py:88-105` | B6.a–c |
| Registry dispatcher & guard | B5/B3 | `finance/monitoring/authorization/service.py:74-76,110-111` | – |
| E2E | – | `/testing/api-e2e/e2e-fund-zis-account-manager.sh` | – |

## Catatan review

1. ⚠ **FE tidak menegakkan "minimal 1 target" saat create**, sedangkan BE menolak (`schema.py:84-85` "Minimal satu target wajib diisi"). `validate()` (`AccountManagerFormView.vue:192-211`) hanya memeriksa baris yang ada → create tanpa target baru ketahuan di 422 dari guard.
2. ⚠ **Rentang tahun target FE ≠ BE**: FE 1900–2100 (`:205`), BE 1000–9999 (`schema.py:47`). Tahun di luar 1900–2100 ditolak FE padahal BE menerima — tidak berbahaya, tapi tidak konsisten.
3. ⚠ **Aturan CP (korporat)**: FE mewajibkan `cp_name` bila `marketer_kind='C'` (`:197`), BE tidak mewajibkan (`schema.py:142-154`). Pemanggil API langsung bisa membuat marketer Korporat tanpa narahubung.
4. ⚠ **FE mewajibkan alamat & HP juga saat edit external** (`:195-196`), BE hanya saat `create` (`schema.py:146-150`).
5. ⚠ **Edit internal menimpa snapshot identitas** (`marketername/address/mobilephone`) dari `personalia` setiap dispatch (`_prepare` → B3.g) dan **dapat mengganti `employeeid`** (UPDATE B5.4a memasukkan `employeeid`; SearchSelect karyawan aktif di mode edit). Perubahan nama di HR otomatis ikut pada edit berikutnya; ganti karyawan pada marketer yang sudah punya realisasi target tidak dibatasi.
6. ⚠ **`UPDATE` mengosongkan `supervisiorid`/`joindate`** bila tidak dikirim (payload edit tanpa `supervisor_id` → `NULL`, B5.4). FE selalu mengirim keduanya, tapi API langsung bisa menghapus supervisor tanpa sengaja.
7. ⚠ **Lookup karyawan tidak di-scope cabang**: BFF mengirim `scope_branch` (`branch_scope(request)`, `account_manager.py:137`) tetapi route api-python `/lookup/employees` tidak menerimanya (`router.py:28-36`) — daftar karyawan semua cabang tampil ke maker mana pun yang punya `tambah|edit`. (PII sudah diminimalkan: hanya `employee_id`, nama, `mobile_phone_valid`.) `lookup_supervisors` sengaja global (docstring `service.py:174`).
8. ⚠ **Aktif/Nonaktif tanpa maker-checker** dan memakai aksi `edit` yang sama dengan maker (`_gate('edit')`, `:213`) — operator PHP bisa menonaktifkan marketer tanpa persetujuan. Ini keputusan parity legacy (docstring `service.py:196`; ADR-0002 #1 untuk donor), bukan bug, namun tidak ada pengganda kontrol selain audit_log.
9. ⚠ **Audit dicatat meski status tidak berubah**: `PATCH` dengan status sama → `set_status` mengembalikan 200 tanpa UPDATE, BFF tetap `audit.log` (`account_manager.py:223-224`).
10. ⚠ **`fund.marketer` tanpa kolom pelaku/waktu input** (hanya `statusedit` yang tidak dipakai). Siapa yang membuat/menyetujui hanya dapat dilacak via `otorisasi.submission.submitted_by` + `approval_log` (docstring `authorization.py:13-15`).
11. ⚠ **ID dari `fund.id_gen` (`MARKETER`, `MARKETERTARGET`)** — counter terpisah dari `MAX(PK)` (hanya dipakai bila baris `id_gen` belum ada). Bila data legacy/seed menambah marketer di luar jalur ini tanpa memperbarui `id_gen`, INSERT bisa bentrok PK (tidak diverifikasi nilai aktual terhadap `MAX(marketerid)`).
12. ⚠ **`list_pending` dibatasi 500 baris** (`authorization.py:378`); badge FE bergantung pada daftar ini.
13. Catatan data: tidak ada FK di `fund.marketertarget` / `fund.marketer` (hasil `pg_constraint` DB dev hanya PK); `fund.marketer.supervisiorid` tidak dijaga DB — integritas supervisor hanya oleh B3.e/f.
