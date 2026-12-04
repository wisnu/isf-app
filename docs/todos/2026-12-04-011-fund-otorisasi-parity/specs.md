# specs — fund-otorisasi-parity

Status: **opsi (c) hybrid DISETUJUI (K2) dan DIIMPLEMENTASI** — lihat `README.md` (status, keputusan builder, pola entity fund) dan `docs/adr/0002-otorisasi-fund-master-data.md`. Beda dari draft di bawah: tanpa snapshot `before` di payload (diff dibuat FE dari data saat ini), tanpa feature flag, tanpa kolom baru di `entity_config` (approver via mapping BFF `_ENTITY_APPROVER_MENU` + menu izin `fundraising.approval.master`).

## 1. Inventaris yang SUDAH ada (reuse)

| Komponen | Lokasi | Dipakai ulang untuk |
|---|---|---|
| Core otorisasi (save-and-submit, approve, reject, sweeper, limit, level) | `apps_zakat/api-python/app/modules/finance/monitoring/authorization/{service,repo,router,schema}.py` | seluruh alur maker-checker; tinggal `register_dispatcher(...)` di `service.py:_register_defaults()` (baris 20-66) |
| Guard hold per objek | `service.py:HOLD_GUARDED_ENTITIES` + `_submit_guard` (baris ~71-85) | satu edit tertunda per donor (menggantikan `StatusEdit` legacy) |
| Maker≠checker, FOR UPDATE, anti-approve ganda | `service.py:start_approve` (baris ~120-170) | sudah ada; legacy tidak punya |
| `otorisasi.entity_config` (entity_type, module, level_required, label, menu_key) | DB dev: 18 entity (tidak ada fund/donor) | tambah baris `donor_individual`, `donor_corporate` |
| BFF otorisasi | `apps_zakat/bff-api/app/modules/finance/monitoring.py` (`_ENTITY_MENU` baris 16-25, approve baris 139-152) | tambah map entity→menu donor |
| UI | `AuthorizationView.vue`, `SubmissionHistoryView.vue`, `SubmissionDetailDrawer.vue`, `StatusBadge.vue` (`modules/finance/{views/monitoring,components/authorization}`) | list/histori/approve; tambah renderer payload donor |
| Donor CRUD | api-python `fundraising/donors/{router,service,schema}.py` (`create_corporate:421`, `update_corporate:486`, `create_individual:815`, `update_individual:929`, `toggle_status:1071`); BFF `fundraising/donors.py`; FE `fundraising/views/donor/*FormView.vue` | logika tulis dipindah/di-wrap menjadi dispatcher; schema `CreateUpdate*Body` dipakai sebagai skema payload |
| Menu key | `shared/constants/menu-keys.ts:104-105` `fundraising.donor.{corporate,individual}`; `finance.monitoring.{authorization,history}` | tidak perlu menu key baru untuk list/histori |
| Role seed | `isf_auth.role_menu_permission`: `fundraising.donor.*` = ADM,PHP,SPVPHP,DIST,SPVDIST (semua aksi); `finance.monitoring.authorization` = SPVDIST,SPVADM,SPVACC,SPVKEU,SPVPHP,SPVGA,ADM | sudah mencakup PHP/SPVPHP |

**Belum ada**: modul marketer (hanya `lookup_marketers`, `donors/router.py:57`); tabel `fund.marketer` kosong di dev; dispatcher/entity donor; `input_user` tidak diisi `create_*` (grep `input_user` di `donors/service.py` = 0 hasil) padahal kolom `fund.donor.input_user/input_date` ada; renderer payload khusus (`components/authorization/payload/` belum ada di zakat).

## 2. Arsitektur target (opsi c)

```mermaid
sequenceDiagram
  participant FE as web-vue (DonorFormView)
  participant BFF as bff-api fundraising/donors
  participant API as api-python authorization
  participant DB as mziss_laz (otorisasi.* + fund.donor)
  participant SPV as SPVPHP (AuthorizationView)
  FE->>BFF: POST /api/fundraising/donors/individual (body)
  BFF->>BFF: require_menu(fundraising.donor.individual,tambah) + force_branch + inputer dari session
  BFF->>API: POST /api/otorisasi/save-and-submit (entity_type=donor_individual, payload{action:create,...})
  API->>DB: INSERT otorisasi.submission (PENDING; limit 0 => tidak bypass)
  API-->>FE: 202 {submission_id, status:PENDING}
  SPV->>API: POST /submission/{id}/approve (maker≠checker)
  API->>DB: status PROCESSING
  API->>API: BackgroundTask dispatcher donor_individual
  API->>DB: validasi ulang + INSERT/UPDATE fund.donor(+bank,+commitment), input_user=maker
  API->>DB: AUTHORIZED, result_entity_id=donorid
```

Status toggle (`PATCH .../status`) dan semua GET/lookup **tetap langsung** (parity legacy: `fCorporateDonor_data.py:9-31` langsung).

## 3. Entity baru

| entity_type (FROZEN setelah dirilis) | Legacy | module | level_required | label (UI, Indonesia) | `payload.action` |
|---|---|---|---|---|---|
| `donor_individual` | FUND007 + FUND008 | `penghimpunan` | 1 | Donatur Individu | `create` \| `update` |
| `donor_corporate` | FUND005 + FUND006 | `penghimpunan` | 1 | Donatur Korporat | `create` \| `update` |
| `marketer` (DITUNDA) | FUND001-004 | — | — | — | menunggu modul marketer |

Catatan: `entity_type` mengikuti pola `budget_owner` (satu entity, `payload.action`) bukan pola legacy (kode terpisah Registrasi/Edit). Alasan: `_PAYLOAD_ACTION` di BFF (`monitoring.py:39-45`) sudah memetakan `create/update`→`tambah/edit`. `entity_config.menu_key` mengikuti seed existing = `finance.monitoring.authorization` (satu-satunya yang dipakai seed `budget*`); RBAC submit memakai menu entity di `_ENTITY_MENU`.
Penamaan English (rule 11): entity_type English `donor_*`; module string `penghimpunan` = nilai FROZEN.

## 4. Endpoint contract

### 4.1 BFF (perubahan; path publik tetap)

| Method + path | Sebelum | Sesudah | RBAC |
|---|---|---|---|
| `POST /api/fundraising/donors/individual` | proxy → api-python tulis langsung (201 `{donor_id}`) | proxy → `save-and-submit` `donor_individual/create`; **202** `{data:{submission_id,status}}` | `fundraising.donor.individual` aksi `tambah` |
| `PUT /api/fundraising/donors/individual/{id}` | tulis langsung | `save-and-submit` `update`, payload memuat `donor_id`; 202 | aksi `edit` + scope cabang (`branch_scope`) |
| idem `corporate` | | | `fundraising.donor.corporate` |
| `PATCH .../{id}/status` | langsung | **tetap langsung** | aksi `edit` |
| `GET` list/detail/lookup | — | tidak berubah | view/detail |
| `GET /api/fundraising/donors/{type}/{id}/pending` (baru, opsional) | — | submission PENDING milik donor (untuk banner "menunggu otorisasi" di form) | view |
| `GET/POST /api/finance/monitoring/authorization/*` | `_ENTITY_MENU` tanpa donor | tambah `'donor_individual':'fundraising.donor.individual'`, `'donor_corporate':'fundraising.donor.corporate'` | lihat D3 |

`inputer_id`/`branch_code` **tidak** dari body: diambil dari session (`session_json(request, force_branch=True)` sudah dipakai, `bff donors.py:121`). Respons 422 `VALIDATION_ERROR` dari pre-validasi tetap sinkron (validasi field/NIP unik dijalankan SEBELUM submit agar maker tahu cepat; diulang di dispatcher).

### 4.2 api-python

Tanpa router baru. Tambahan di `fundraising/donors/service.py`:
- `async def create_from_payload(payload, user_id, branch_code) -> int` per entity (`donor_individual`, `donor_corporate`): validasi ulang (NIP unik, `IsInternalEmployee`), `payload.action=='update'` → `update_*` dengan **cek cabang** (`branchcode == branch_code` submission; pola `budget_service`), isi `input_user=user_id` dan `input_date`.
- Registrasi di `_register_defaults()`; `ENTITY_AMOUNT_EXTRACTOR` tidak perlu (tanpa `ENTITY_TRANSACTION_CODE` → limit 0 → selalu PENDING).
- `HOLD_GUARDED_ENTITIES |= {'donor_individual','donor_corporate'}` + `hold_guard` mengunci baris donor (`update` saja; `create` tak punya objek) → 409 bila sudah ada PENDING/PROCESSING untuk `donor_id` yang sama (parity `StatusEdit` marketer; memperbaiki 526 edit menggantung).
- Refaktor: tulis-langsung lama dipertahankan sebagai fungsi internal; router `POST/PUT` donor lama dinonaktifkan untuk jalur publik (hanya dipanggil dispatcher).

### 4.3 Payload (JSONB) — contoh `donor_individual`

```json
{ "action": "create|update", "donor_id": 123,
  "donor_name": "...", "join_date": "YYYY-MM-DD", "status": "A|N",
  "is_internal_employee": "T|F", "work_identity_number": "...",
  "bank_accounts": [{"bank_account_no":"","bank_account_name":"","bank_code":""}],
  "commitments": [{"account_no":"","commitment_amount":0}],
  "...": "field lain mengikuti CreateUpdateIndividualBody" }
```
Snapshot "before" untuk edit (`before: {...}`) disarankan agar drawer menampilkan diff (legacy hanya menampilkan form read-only).

## 5. Seed (nuwis-seed-gen)

`infra/db/migrations/seed/seed-entity-config-donor.sql` (idempoten, `ON CONFLICT DO NOTHING`, **setelah** kode api-python baru jalan — pelajaran dari `seed-entity-config-budget.sql`: entity tanpa dispatcher langsung AUTHORIZED tanpa menulis):

```sql
INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key) VALUES
 ('donor_individual','penghimpunan',1,'Donatur Individu','finance.monitoring.authorization'),
 ('donor_corporate','penghimpunan',1,'Donatur Korporat','finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
```
Menu/role_menu: tidak ada key baru (opsi D4-A). Bila D3 memutuskan approver per-entity → perlu sub-key/kolom baru (lihat ADR).

## 6. Dampak UI (web-vue)

- `IndividualDonorFormView.vue` / `CorporateDonorFormView.vue`: tombol "Simpan" → "Simpan & Ajukan"; sukses: toast "Diajukan, menunggu otorisasi" + redirect ke list (bukan ke detail donor baru, karena `donor_id` belum ada); handle 202 & 409 (hold).
- `IndividualDonorView/CorporateDonorView` (list): badge "Menunggu otorisasi" pada baris yang punya submission PENDING (butuh endpoint pending §4.1).
- `SubmissionDetailDrawer.vue`: renderer payload donor (field utama, bank, komitmen; diff before/after untuk update). Pola rujukan `budget_owner`.
- `AuthorizationView` / `SubmissionHistoryView`: filter `entity_type` otomatis memuat label dari `entity_config`; tanpa perubahan struktur. "List Data Belum Otorisasi" legacy (read-only semua peran) = tab/filter `PENDING` yang sudah ada.
- Rule: pagination di atas, `DateField`, `dmy()`, toast loading/sukses/gagal, `SearchSelect` untuk dropdown panjang.

## 7. Keamanan (checklist)

- Maker≠checker: sudah (`start_approve`, 403).
- Scope cabang approve: `ScopeBranch` + `_out_of_scope` sudah; user `single` tidak bisa approve submission cabang lain.
- **Gap**: approve di BFF hanya `require_menu('finance.monitoring.authorization','edit')` (`monitoring.py:143`) — semua role pemegang menu itu (SPVACC, SPVKEU, SPVGA, …) bisa meng-approve submission donor; legacy membatasi per `id_peran`=SPVPHP. → D3.
- Payload JSONB memuat PII donor (nama, telepon, alamat, NPWP) → jangan di-log; audit_log tanpa isi payload.
- Dispatcher harus idempotent (`dispatch_started_at` klaim sudah ada di core) dan validasi ulang NIP/unik (celah legacy `fTIndividualDonor_data.py:122-136`).
- `input_user` wajib terisi dari maker (bukan approver).

## 8. Migrasi data legacy

- 565 entri FUND pending (FUND007=39, FUND008=526) di `enterprise.otorentri` dev; payload blob file `OTORDATADIR` tidak ada di DB → tidak dapat diimpor. Rekomendasi D6: freeze — operator selesaikan/tolak di legacy sebelum cut-over; histori FUND di DB dev = 0 baris (tidak ada yang dimigrasi).
