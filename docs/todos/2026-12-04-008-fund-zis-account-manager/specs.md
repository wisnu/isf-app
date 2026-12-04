# specs — ZIS Account Manager (Internal & Independen) · Portal Zakat

Tanggal: 2026-12-04 · Sumber: `MIGRATION_ANALYSIS.md` (folder ini) · Status: DRAFT (menunggu keputusan di bagian 9)

## 1. Ringkasan

Migrasi menu legacy **Penghimpunan › Kegiatan › Data ZIS Account Manager Internal / Independen** (`fund.marketer`
+ `fund.marketertarget`). Fungsi: daftar, lihat, tambah, ubah, aktif/nonaktif. Tambah & ubah di legacy melewati
otorisasi (OtorEntri FUND001–004, peran SPVPHP); aktif/nonaktif langsung tanpa otorisasi.

Portal: **zakat saja** (skema `fund.*` ada di `mziss_laz`; wakaf tidak punya modul ini).
Tidak ada jurnal, tidak ada laporan baru. Workflow: **CRUD + Approval (maker-checker)**.

## 2. Yang SUDAH ada & bisa dipakai ulang

| Aset | Lokasi | Pemakaian |
|---|---|---|
| Lookup marketer | `GET /api/fundraising/donors/lookup/marketers` (api-python `fundraising/donors/router.py` → `service.lookup_marketers`, BFF `fundraising/donors.py` `lookup_router`) | Dropdown Supervisor. **Perlu penyesuaian**: tidak memfilter `status`/`marketertype`, tidak menghasilkan tipe. Dipakai juga form Donatur — jangan diubah kontraknya; buat lookup baru khusus supervisor atau tambah query-param opsional (`status=A`, `exclude_id`). |
| `_next_id_gen(conn, id_code, table, pk_col)` | `fundraising/donors/service.py` | Pola pembangkit ID (SELECT…FOR UPDATE di `fund.id_gen`, auto-seed dari MAX). Ekstrak ke helper bersama (`fundraising/_ids.py`) atau import langsung — tidak menyalin ulang. |
| `fund.custom_idgen` (idname/idcode) + `_next_donor_no` | `donors/service.py` | Pola kode dengan prefix → untuk `MARKETER` `'I'/'E'` (zfill 7). |
| Pola list/detail/toggle donor (`scope_branch`, `in_scope`, `toggle_status`) | `fundraising/donors/*`, `distribution/scope_guard.py`, `app/shared/scope.py` | Template router/service/BFF. |
| Otorisasi generik | `finance/monitoring/authorization/` (`register_dispatcher`, `save_and_submit`, `repo.get_entity_config`, tabel `otorisasi.*`) | Integrasi maker-checker (bagian 5). Dispatcher didaftarkan di `service.py::_register_defaults()`. |
| BFF `_ENTITY_MENU` + `/save-and-submit/` | `bff-api/app/modules/finance/monitoring.py` | Cek menu per entity saat approve/reject/submit. |
| UI fundraising | `web-vue/src/modules/fundraising/` (`menu.ts`, `routes.ts`, `views/donor/*FormView.vue`) | Pola ListView + FormView; grup "Kegiatan" di `menu.ts` tinggal ditambah 2 item. |
| Komponen otorisasi | `finance/components/authorization/{StatusBadge,SubmissionDetailDrawer}.vue` | Tampil submission `zisam_*` — cek apakah drawer punya fallback JSON generik; jika tidak, tambah renderer payload (folder `payload/` belum ada di zakat). |
| Seed pola menu | `infra/db/migrations/seed/seed-menu-data-donatur.sql` | Template seed (menu + `role_menu_permission`). |

Yang **belum ada**: modul `account_manager` (api-python/BFF/web-vue), menu keys, entity_config `zisam_*`, endpoint lookup karyawan,
endpoint ubah-status, entry `_ENTITY_MENU`.

## 3. Arsitektur target

```mermaid
flowchart LR
  subgraph FE[web-vue :5173]
    L[AccountManagerListView<br/>internal / external]
    F[AccountManagerFormView<br/>create / edit / view]
  end
  subgraph BFF[bff-api :7000]
    B1[/api/fundraising/account-managers/.../]
    B2[/api/finance/monitoring/authorization/…<br/>approve · reject/]
  end
  subgraph API[api-python :8000]
    R[fundraising/account_manager<br/>router · service · schema]
    O[finance/monitoring/authorization<br/>save_and_submit · dispatcher registry]
  end
  DB[(mziss_laz<br/>fund.marketer<br/>fund.marketertarget<br/>otorisasi.submission)]

  L --> B1 --> R
  F --> B1
  R -- "validasi + save_and_submit(entity zisam_*)" --> O
  O -- "status PENDING" --> DB
  B2 --> O
  O -- "approve → dispatcher zisam_*" --> R
  R -- "INSERT/UPDATE (1 transaksi)" --> DB
```

Alur tambah/ubah (sequence):

```mermaid
sequenceDiagram
  actor M as Maker (PHP/ADM)
  participant FE as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant OT as otorisasi.*
  actor C as Checker (SPVPHP)
  M->>FE: isi form, Simpan
  FE->>BFF: POST /api/fundraising/account-managers/internal
  BFF->>BFF: require_menu(...internal, tambah); branch dari session
  BFF->>API: POST …?user_id&branch_code
  API->>API: validasi (Pydantic + cek karyawan/duplikat/supervisor)
  API->>OT: save_and_submit(zisam_internal, payload{action:create})
  OT-->>API: {submission_id, status: PENDING}
  API-->>FE: 202-style {status: PENDING}  → toast "Menunggu otorisasi"
  C->>BFF: approve (halaman Otorisasi)
  BFF->>OT: start_approve (maker≠checker, FOR UPDATE)
  OT-->>OT: PROCESSING → BackgroundTask dispatcher
  OT->>API: create_from_payload(payload, user_id, branch_code)
  API->>API: transaksi: id_gen + kode I/E + INSERT marketer + targets
  OT-->>OT: AUTHORIZED (result_entity_id = marketerid)
```

## 4. Naming (CLAUDE.md rule 11)

- URL: `/fundraising/account-managers/{internal|external}` (FE) · `/api/fundraising/account-managers/{internal|external}` (BFF/API).
  Istilah UI tetap "ZIS Account Manager"; di kode/JSON memakai `account_manager`. (Tabel legacy `marketer*` tidak di-rename; alias di SELECT.)
- Python: `app/modules/fundraising/account_manager/{router,service,schema,repo}.py`; fungsi `list_account_managers`, `get_account_manager`, `create_from_payload`, `set_status`.
- JSON (snake_case English), alias dari kolom legacy:

| JSON | Kolom `fund.marketer` / `marketertarget` |
|---|---|
| `account_manager_id` | `marketerid` |
| `account_manager_code` | `marketercode` |
| `kind` (`internal`/`external`; di DB `type` = `I`/`E`) | `marketertype` |
| `name` | `marketername` |
| `address` | `marketeraddress` |
| `mobile_phone` | `marketermobilephone` |
| `employee_id` | `employeeid` (varchar) |
| `supervisor_id` / `supervisor_name` | `supervisiorid` (sic) / join `marketername` |
| `marketer_kind` (`corporate`/`personal`; DB `C`/`P`) | `jenismarketer` — hanya external. Nilai API: `C`/`P` (dipertahankan sebagai kode, diberi label Korporat/Personal di UI) |
| `cp_name`, `cp_phone` | `cpname`, `cpphonenumber` |
| `join_date` (ISO `YYYY-MM-DD`) | `joindate` (`to_char(...,'YYYY-MM-DD')`) |
| `status` (`A`/`N`) | `status` |
| `branch_code` | `branchcode` |
| `targets[].target_id/year/target_amount/realization_amount` | `marketertarget.targetid/year/targetamount/realizationamount` |

  Nilai `status`, `type` I/E, `jenismarketer` C/P adalah diskriminator DB → dipertahankan apa adanya. `entity_type` baru = `zisam_internal`, `zisam_external`
  (English; bukan nilai FROZEN yang sudah ada — tidak menabrak).

## 5. Integrasi otorisasi (`otorisasi.submission`) — OPSI & REKOMENDASI

### 5.1 Pemetaan legacy → baru

| Legacy | Baru |
|---|---|
| FUND001 Registrasi Internal | `entity_type='zisam_internal'`, `payload.action='create'` |
| FUND002 Edit Internal | `zisam_internal`, `action='edit'` (`account_manager_id` di payload) |
| FUND003 Registrasi Eksternal | `zisam_external`, `action='create'` |
| FUND004 Edit Eksternal | `zisam_external`, `action='edit'` |
| `id_peran='SPVPHP'`, 1 level | `entity_config.level_required=1`; pengotorisasi = user yang punya hak approve (RBAC menu otorisasi/`edit`); seed memberi SPVPHP |
| `keterangan` 'Registrasi/Edit ZIS Account Manager … %s' | `payload.summary` atau label dari `entity_config.label` + nama (tampil di drawer) |
| `storeDataPacket` + `CheckExistList` (guard antrian per nama/ID) | hold-guard submit (bagian 5.3) |
| `StatusEdit` T/F | tidak dipakai (hold-guard menggantikan) |
| `authorize()` | dispatcher `create_from_payload` (background, idempoten via mekanisme `dispatch_started_at/dispatched_at` yang sudah ada) |
| `reject()` (Internal edit: StatusEdit='F') | `reject` generik → REJECTED → maker revisi (`PUT /save-and-submit/{id}`) |

Satu entity per jenis + `action` (preseden `budget_owner`: `create|edit`) — bukan 4 entity — agar `_ENTITY_MENU` (1 menu per entity) cocok dengan 2 menu key.

### 5.2 Opsi untuk tambah/ubah

| | Opsi A — Pakai `otorisasi.submission` (REKOMENDASI) | Opsi B — Langsung tulis tabel (tanpa maker-checker) |
|---|---|---|
| Paritas legacy | Sama (tambah/ubah diotorisasi SPVPHP) | Menyimpang: hilang kontrol supervisor |
| Konsistensi | Sama dengan penghimpunan/bank/budget_owner; tampil di halaman Otorisasi & Riwayat | Pengecualian |
| Biaya | 2 entity_config, 2 dispatcher, `_ENTITY_MENU`, renderer payload, hold-guard | Paling kecil |
| Risiko | Validasi kembali di dispatcher (data berubah antara submit–approve) | Tidak ada jejak pembuat/pengotorisasi |

**Rekomendasi: Opsi A.** Limit transaksi tidak relevan: `ENTITY_TRANSACTION_CODE` tidak diisi → `get_user_limit_for_entity` = 0 → `_decide_and_finalize`
tidak pernah bypass → selalu **PENDING** (sesuai legacy: selalu perlu supervisor). Tidak ada perubahan di core otorisasi untuk bagian ini.

Entity config (seed, `nuwis-seed-gen`):
```
entity_type: zisam_internal | zisam_external
module: 'penghimpunan'          -- usulan (Q7); entity lain memakai 'keuangan'
level_required: 1
label: 'ZIS Account Manager Internal' | 'ZIS Account Manager Independen'
menu_key: finance.monitoring.authorization   -- preseden entity lain (halaman monitoring)
```

### 5.3 Hold-guard (satu perubahan tertunda per objek)

Legacy: antrian ditolak bila `nama_tabel='Marketer' AND key_string=<…>` sudah ada. Baru:
- `HOLD_GUARDED_ENTITIES` di `authorization/service.py` saat ini khusus `budget_*` dan `_submit_guard` memanggil `budget_service.hold_guard`.
  **Perubahan kecil di core**: generalisasi `_submit_guard` menjadi dispatch per entity (dict `entity_type → guard factory`) lalu daftarkan
  `zisam_internal/external` → `account_manager_service.hold_guard(payload, branch_code, exclude_submission_id)`.
  Konsekuensi (sudah dirancang di core): entity ber-hold **tidak pernah bypass limit** (cocok) dan guard terpasang di semua jalur submit.
- Aturan guard:
  - `action=edit`: tolak 409 bila ada submission `PENDING/PROCESSING` lain untuk `account_manager_id` yang sama (lock baris `fund.marketer` FOR UPDATE).
  - `action=create` Internal: tolak 409 bila ada submission aktif lain dengan `employee_id` yang sama (menggantikan guard-nama legacy yang salah sasaran — B6).
  - `action=create` Independen: tanpa guard identitas (nama tidak unik secara bisnis — Q5).
- Catatan migrasi baru: unit test race: dua submit bersamaan untuk objek yang sama → satu 409.
- Alternatif lebih ringan (jika tidak mau menyentuh core): validasi di endpoint domain `POST/PUT` dengan query `otorisasi.submission` aktif. Tidak atomik → tidak direkomendasikan.

### 5.4 Aktif / Non-aktif — opsi

| | Opsi A — Langsung (REKOMENDASI, paritas legacy) | Opsi B — Lewat otorisasi |
|---|---|---|
| Legacy | Sama: langsung, tanpa otorisasi | Lebih ketat dari legacy |
| Implementasi | `PATCH …/{id}/status` + RBAC `edit` + scope cabang + log | `entity` ke-3 / `action='set_status'` + hold |
| Catatan | Tambah audit (siapa/kapan) — legacy tidak ada | UX lebih berat untuk operasi sehari-hari |

Rekomendasi: **A** dengan pengaman: (a) wajib aksi `edit` pada menu; (b) cek scope cabang; (c) tulis `audit_log`/log terstruktur (user, id, status lama→baru) —
tanpa kolom baru pada `fund.marketer`; (d) nonaktif ditolak (409) bila ada submission `PENDING/PROCESSING` untuk objek itu; (e) transisi idempoten (status sama → 200 no-op).
Efek hilir yang harus dikonfirmasi (Q8): marketer `N` harus hilang dari dropdown Donatur baru? Legacy `lookup_marketers` tidak memfilter status.

## 6. Kontrak endpoint

Semua respons memakai bentuk standar (`{data, meta}` / `{data, pagination, meta}` / `{error}`). `kind` ∈ `internal|external` (path param; di-map ke `marketertype` I/E; nilai lain → 404).
`branch_code`/`user_id` **tidak pernah** dari body — BFF mengisi dari session (query internal ke api-python).

### 6.1 BFF → api-python

| Method | BFF path | api-python path | menu_key · aksi | Keterangan |
|---|---|---|---|---|
| GET | `/api/fundraising/account-managers/{kind}` | `/api/fundraising/account-managers/{kind}` | `fundraising.account-manager.{kind}` · `view` | Query: `search` (ILIKE nama/kode/HP), `status` (`A`/`N`/kosong=semua), `page`, `page_size` (default 25, max 200). `ORDER BY marketername`. `scope_branch` via `branch_scope`. Filter wajib `marketertype` = I/E. |
| GET | `…/{kind}/{id}` | idem | idem · `detail` | Header + `targets[]` (+ nama karyawan/supervisor). 404 bila `marketertype` ≠ kind atau di luar scope. |
| POST | `…/{kind}` | idem | idem · `tambah` | Body create (6.2). Validasi lalu `save_and_submit(zisam_{kind}, module, payload{action:'create'})`. Respons `{submission_id, status:'PENDING'}`. |
| PUT | `…/{kind}/{id}` | idem | idem · `edit` | Body edit. `payload.action='edit'`, `account_manager_id=id`. Hold-guard → 409. |
| PATCH | `…/{kind}/{id}/status` | idem | idem · `edit` | Body `{status:'A'|'N'}`; langsung. 404/409 seperti di atas. |
| GET | `/api/fundraising/account-managers/lookup/employees` | idem | `…internal` · `tambah` atau `edit` | Query `search`, `limit` (≤50). Karyawan `personalia.employee` (isactive aktif — Q9) yang BELUM punya marketer; sertakan `employee_id`, `name` (individu), `address`, `mobile_phone` (dipotong/diverifikasi ≤14). Menggantikan `cek`. Saat edit: sertakan karyawan marketer itu sendiri. |
| GET | `/api/fundraising/account-managers/lookup/supervisors` | idem | `…internal` atau `…external` · `view` | Marketer `status='A'`, kecualikan `exclude_id`; `account_manager_id, code, name, kind`. (Alternatif: reuse `/fundraising/donors/lookup/marketers` + param.) |
| (sudah ada) | `/api/finance/monitoring/authorization/…` | idem | `_ENTITY_MENU[zisam_*]` | approve/reject/riwayat — tanpa endpoint baru. |

> `lookup/*` didaftarkan SEBELUM route `/{kind}/{id}` agar tidak tertangkap sebagai path param. Setiap handler BFF wajib `require_menu(...)` (bukan hanya login).

### 6.2 Payload (`POST`/`PUT`, juga isi `submission.payload`)

Internal:
```json
{
  "action": "create",
  "employee_id": "E000123",
  "name": "…", "address": "…", "mobile_phone": "08…",
  "supervisor_id": 12,
  "join_date": "2026-01-15",
  "targets": [{"year": 2026, "target_amount": "100000000.00"}]
}
```
External menambah `marketer_kind: "C"|"P"`, `cp_name`, `cp_phone` (hanya `C`; `P` → diabaikan/dikosongkan) dan tidak memakai `employee_id`.
Edit: tambah `account_manager_id`; `targets[]` boleh membawa `target_id` (update) / tanpa `target_id` (insert).

Validasi server (Pydantic + service), menggabungkan semua yang di legacy hanya di klien:
- Internal create: `employee_id` wajib & ada di `personalia.employee` & belum dipakai marketer lain (dicek ULANG di dispatcher); `mobile_phone` wajib; ≥1 target.
- External create: `name`, `address`, `mobile_phone` wajib; `marketer_kind` ∈ {C,P}; ≥1 target. Edit external: `name` wajib.
- Edit internal: legacy tanpa validasi klien → baru memakai aturan minimal yang sama (nama, HP wajib) — Q-lain.
- `name` ≤ 40 (sesuai `app.mdt`; DB 50) · `address` ≤ 200 · `mobile_phone` ≤ 14 · `cp_name` ≤ 200 · `cp_phone` ≤ 20.
- `supervisor_id` bila ada: harus marketer `A`, bukan dirinya sendiri, tidak membentuk siklus (telusuri rantai).
- `targets[].year` 4 digit & unik per payload; `target_amount` ≥ 0 `Decimal`. `realization_amount` tidak diterima dari klien (dikelola sistem; dipertahankan saat edit).
- Semua error → `HTTPException(422/409/404)` berformat `err()`; pesan Bahasa Indonesia.

### 6.3 Dispatcher `create_from_payload(payload, user_id, branch_code) -> int | None`

Satu transaksi asyncpg (`async with transaction() as conn`), validasi ulang di dalam transaksi (data bisa berubah sejak submit):
- **create**: `marketerid = _next_id_gen(conn,'MARKETER','fund.marketer','marketerid')`; `marketercode = prefix + zfill(7)` dari `fund.custom_idgen('MARKETER', 'I'|'E')` (SELECT…FOR UPDATE);
  `INSERT fund.marketer(marketerid, marketertype, marketercode, marketername, marketeraddress, marketermobilephone, employeeid, supervisiorid, jenismarketer, cpname, cpphonenumber, joindate, status='A', branchcode=<submission.branch_code>)`;
  per target `INSERT fund.marketertarget(targetid←id_gen 'MARKETERTARGET', marketerid, year, targetamount, realizationamount=0)`. Return `marketerid` → `result_entity_id`.
- **edit**: `SELECT … FOR UPDATE` baris + cek `marketertype` & `branchcode` (cabang submission = cabang objek, atau pelaku scope 'all' — Q3); `UPDATE` kolom yang diedit (termasuk `joindate` — koreksi B2);
  target: semantik **replace-set** (Q4): update by `target_id`, insert tanpa id, hapus yang tak ada dalam payload TANPA mengubah `realizationamount` baris yang tetap. Internal: cek unik `employeeid` bila berubah.
  External `P` → `cpname=''`, `cpphonenumber=''` (parity `fEExtMarketer.authorize`).
- Tidak menyentuh `statusedit`, `status` (hanya jalur PATCH), `marketertype`, `marketercode`.
- Idempotensi/posting ganda: mengandalkan klaim `dispatch_started_at` core (CLAUDE.md "Recovery Manual"); dispatcher sendiri tidak boleh melakukan `UPDATE … status` submission.
- Gagal → exception → core mengembalikan ke PENDING + `dispatch_error` (rollback transaksi penuh).

## 7. Frontend

Menu keys baru (registry `shared/constants/menu-keys.ts`, blok "Fundraising — Penghimpunan"; format mengikuti `fundraising.donor.*`):

```ts
'fundraising.account-manager.internal',
'fundraising.account-manager.external',
```

Route (named; `meta.menu_key`, `meta.domain:'fundraising'`) di `modules/fundraising/routes.ts`:

| name | path | view |
|---|---|---|
| `fundraising-account-manager-internal` | `/fundraising/account-managers/internal` | `views/account-manager/AccountManagerListView.vue` (prop `kind='internal'`) |
| `fundraising-account-manager-internal-new` / `-detail` / `-edit` | `…/internal/new`, `…/internal/:id`, `…/internal/:id/edit` | `AccountManagerFormView.vue` (`mode`: create/view/edit) |
| `fundraising-account-manager-external` (+ `-new/-detail/-edit`) | `/fundraising/account-managers/external…` | idem, `kind='external'` |

Menu sidebar (`modules/fundraising/menu.ts`, group "Kegiatan"): 2 item baru — "Data ZIS Account Manager Internal", "Data ZIS Account Manager Independen".

Aturan UI (skill `vue-primevue-zakat-ui`): paginator di ATAS tabel (25/hal, "Showing X–Y of Z"); toolbar = search + filter status + tombol Tambah (`v-if` aksi `tambah`);
tanggal via `DateField` + `dmy()`; lookup karyawan & supervisor via `SearchSelect`; loading/toast sukses/toast gagal/`finally`; ikon Lucide; aksi per baris
(Lihat, Ubah, Aktifkan/Non-aktifkan dengan konfirmasi `Modal`) dikendalikan `v-if` pada aksi menu di `auth` store; tanpa `alert/confirm`.

Form:
- Internal: pilih karyawan → panggil lookup (data nama/alamat/HP terisi **read-only**); supervisor opsional; tanggal gabung opsional; grid target (tambah/hapus baris: tahun, target; realisasi tak ditampilkan di form — tampil read-only di mode lihat bila > 0).
- Independen: jenis (Korporat/Personal, default Personal) → field CP muncul hanya Korporat; sisanya sama.
- Setelah simpan: toast "Data tersimpan dan menunggu otorisasi supervisor" (bukan "tersimpan"); mode edit menampilkan banner bila ada submission PENDING (respons 409 hold-guard → pesan jelas, tombol Simpan non-aktif).
- Tabel list: Kode, Nama, No HP, Alamat, Supervisor, Status (badge A/N); (Independen: kolom Jenis).

## 8. Seed & RBAC (nuwis-seed-gen)

- `isf_auth.menu`: 2 baris (group "Penghimpunan / Kegiatan", sort_order lanjutan 40x). `isf_auth.role_menu_permission`: ADM, PHP → view/detail/tambah/edit; SPVPHP → view/detail
  (+ pastikan SPVPHP punya akses `finance.monitoring.authorization` untuk approve). **AMBIGU**: role PHP/SPVPHP tidak ada di tabel mapping nuwis — ikuti preseden donatur, konfirmasi arsitek.
- `otorisasi.entity_config` (mziss_laz & `_dev`): 2 baris (bagian 5.2).
- `_ENTITY_MENU` BFF: `'zisam_internal': 'fundraising.account-manager.internal'`, `'zisam_external': 'fundraising.account-manager.external'` — memastikan hanya user yang punya menu terkait yang bisa submit/approve entity itu.
- Konsistensi 3-arah: menu-keys.ts ↔ route `meta.menu_key` ↔ seed.

## 9. Keputusan yang dibutuhkan (user / arsitek)

| # | Pertanyaan | Rekomendasi |
|---|---|---|
| Q1 | Mapping role: `PHP`, `SPVPHP`, `ADM` (tidak ada di tabel mapping) | Ikuti seed donatur apa adanya |
| Q2 | Aktif/Nonaktif langsung atau lewat otorisasi? | Langsung + RBAC + audit (5.4) |
| Q3 | Scope cabang: legacy list global. Baru: user `single` hanya melihat marketer cabangnya? Marketer dipakai lintas cabang oleh Donatur (lookup global). | List/detail ikut `scope_branch`; **lookup supervisor/marketer untuk Donatur tetap global** (tidak mengubah perilaku Donatur); `branchcode` = cabang inputer. Perlu konfirmasi bisnis |
| Q4 | Semantik edit grid target (legacy hanya update per TargetId) | Replace-set; realisasi dipertahankan |
| Q5 | Unik nama/HP marketer? (legacy tidak menjamin) | Tidak ada unik-nama; unik `employeeid` untuk Internal |
| Q6 | Data produksi: dev `fund.marketer` kosong padahal 3.316 donor merujuk marketer; `id_gen.MARKETER=43` | Pastikan data tertransfer sebelum UAT; **jangan** tambah unique index sebelum cek duplikat `employeeid` di data prod |
| Q7 | Nilai `entity_config.module` (`penghimpunan`?) — memengaruhi filter modul di halaman Otorisasi | `penghimpunan` |
| Q8 | Marketer nonaktif tetap muncul di dropdown Donatur? | Dropdown donor-create hanya `A`; donor lama tetap menampilkan nama |
| Q9 | Lookup karyawan: hanya `isactive='Y'`? (kolom `isactive` varchar(1); nilai valid belum diverifikasi) | Verifikasi nilai di data, lalu filter aktif |
| Q10 | Edit Internal: boleh ganti karyawan? (legacy ya, tanpa cek duplikat) | Boleh, dengan cek duplikat |
| Q11 | Panjang `marketername` 40 (app.mdt) vs 50 (DB); `mobilenumberpersonal` 40 → `marketermobilephone` 14 | Batas 40/14; saat auto-fill, tolak (422) bila HP karyawan >14 dan minta koreksi di data individu |

## 10. Keamanan (checklist ringkas — rujuk `nuwis-skill-security-review.md`)

- BFF: setiap route `require_menu` dengan aksi yang tepat; `branch_code`/`user_id` dari session; PATCH status & PUT edit tidak boleh melewati scope (IDOR: id marketer cabang lain → 404).
- api-python: query ter-parameter (hapus string-format legacy); `kind` divalidasi allowlist; `marketertype` selalu di WHERE; dispatcher validasi ulang & `FOR UPDATE`.
- Maker≠checker dijamin `start_approve`; entity tanpa limit → tidak ada auto-approve.
- Log: jangan log `mobile_phone`/alamat penuh di audit_log; cukup id & perubahan status.
- Tidak ada kredensial/DSN di dokumen ini.

## 11. Ketergantungan ke grup lain

- **Donatur** (`fundraising/donors`): memakai `fund.marketer` via `lookup_marketers` & join list; perubahan filter status memengaruhi dropdown — koordinasi dengan grup Donatur (jangan ubah kontrak lookup lama).
- **Laporan Target ZIS Account Manager** (`Laporan/fLapTargetMarketer`) & **Histori Donasi per Marketer**: membaca `fund.marketertarget`/`fund.marketer`; harus kompatibel dengan semantik edit target (realisasi dipertahankan).
- **Otorisasi (finance/monitoring)**: perubahan core kecil (generalisasi `_submit_guard`), entity_config, `_ENTITY_MENU`, renderer payload drawer — milik grup Otorisasi/Keuangan.
- **Personalia** (`personalia.employee/individu`): sumber lookup karyawan.
- **Seed/Auth DB**: role PHP/SPVPHP & hak SPVPHP ke menu otorisasi.
