# Specs — Maker-Checker Pemilik Anggaran (Budget Owner) Portal Wakaf

**Slug**: `wakaf-budget-owner-maker-checker`
**Tipe**: Approval (maker-checker) — fitur baru, bukan migrasi legacy
**Portal**: wakaf (`mziss_wakaf` + `isf_auth_wakaf`, BFF `:7001`, web `:5174`)
**Tanggal**: 2026-12-04
**Branch / worktree**: `feat/wakaf-maker-checker` (`isf-app-wt/f2-wakaf-mc`)
**Sumber keputusan**: `docs/todos/2026-12-04-002-security-audit-full/plan.md` (M6 selesai, L-m terbuka)
**ADR**: [`docs/adr/0001-otorisasi-wakaf-port-generik.md`](../../adr/0001-otorisasi-wakaf-port-generik.md)
**Tag commit**: `[OTORISASI-WAKAF]`

---

## 1. Latar Belakang

| | Zakat | Wakaf (sekarang) |
|---|---|---|
| Tulis Pemilik Anggaran | `save-and-submit` → `otorisasi.submission` → approve → dispatcher `budget_owner` | **Langsung** `POST/PUT/DELETE /api/finance/master/parameter/pemilik-anggaran` → `INSERT/UPDATE/DELETE transaction.budgetowner` |
| Modul otorisasi api-python | `finance/monitoring/authorization/` (repo/service/router/schema, ±1.360 baris) | **tidak ada** |
| BFF | `finance/monitoring.py` (pending, approve, reject, bulk, save-and-submit, my-submissions, …) | **tidak ada** |
| UI | `AuthorizationView.vue`, `SubmissionHistoryView.vue`, `StatusBadge`, `SubmissionDetailDrawer` | **tidak ada** |
| Schema `otorisasi` di DB bisnis | ada (`mziss_laz`, migrasi 001–007) | **tidak ada** di `mziss_wakaf` (diverifikasi 2026-12-04, §9 Q1) |

M6 (audit) sudah: actor dari session, tulis atomik, audit log. Yang kurang: **pemisahan maker ≠ checker** (checklist B6). Satu user dengan menu `.create/.edit/.delete` dapat mengubah/menghapus hierarki pemilik anggaran tanpa persetujuan orang kedua.

### Temuan tambahan saat analisis (ikut diperbaiki di fitur ini)

| # | Temuan | Lokasi | Dampak |
|---|---|---|---|
| T1 | FE list & update memanggil `/api/parameter/pemilik-anggaran…`, BFF hanya punya `/api/finance/master/parameter/pemilik-anggaran…` | `BudgetOwnerView.vue:54`, `PemilikAnggaranFormModal.vue:86` | Halaman list + simpan edit wakaf 404 (bug lama, sejenis L-j) |
| T2 | Cek "ada anggaran yang merujuk" memakai kolom `transaction.budget.budgetownerid` yang tidak ada; error ditelan (`does not exist`) → cek **tidak pernah jalan** | `apps_wakaf/api-python/.../parameter/service.py` `delete_owner` | Owner yang masih dipakai anggaran bisa terhapus. Terverifikasi: `transaction.budget` ada di `mziss_wakaf` dengan kolom `ownerid`. Zakat sudah diperbaiki |
| T3 | Path & field API wakaf masih Indonesia/legacy (`pemilik-anggaran`, `ownerid`, `ownercode`, `parentownerid`) — melanggar aturan #11; zakat sudah `budget-owner` + `owner_id/owner_code/owner_name/parent_owner_id` | api-python, BFF, FE wakaf | Payload submission wakaf ≠ zakat → dispatcher & UI drawer tidak bisa dibagi |
| T4 | Komentar seed `seed-pemilik-anggaran.sql` §3 "Tidak ada limit checker untuk master data → selalu AUTHORIZED langsung" **salah**: tanpa `ENTITY_TRANSACTION_CODE` limit = 0 → selalu `PENDING` | `infra/db/migrations/seed/seed-pemilik-anggaran.sql` | Dokumentasi menyesatkan; diperbaiki komentarnya |
| T5 | Zakat: UI menggerbang tombol dengan sub-key `finance.parameter.budget_owner.{create,edit,delete}`, sedangkan BFF `save-and-submit` mengecek `finance.parameter.budget_owner` + aksi. Dua sumber izin berbeda | zakat `BudgetOwnerView.vue` vs `monitoring.py _ENTITY_MENU` | Inkonsistensi zakat — **dicatat, tidak diubah di fitur ini** (lihat ADR §Konsekuensi) |

---

## 2. Tujuan & Non-Tujuan

**Tujuan**
1. Create / update / delete Pemilik Anggaran wakaf **hanya** lewat `save-and-submit` → `PENDING` → approve supervisor (≠ pembuat) → dispatcher `budget_owner` → `AUTHORIZED`.
2. Modul otorisasi wakaf **generik**: entity wakaf berikutnya (bank, kas, transaksi, …) cukup mendaftarkan dispatcher/validator/menu di registry, tanpa mengubah inti.
3. Halaman **Otorisasi** dan **Riwayat Submission** di portal wakaf, setara zakat (PROCESSING, "Perlu cek manual", auto-refresh 5 dtk, bulk approve/tolak).
4. Jalur tulis langsung budget owner **dihapus** dari BFF + api-python wakaf (bukan sekadar disembunyikan di UI).
5. Inti (core) otorisasi wakaf dibuat **byte-identik** dengan versi zakat setelah refactor fase 2, dijaga parity check (lihat §7 dan ADR).

**Non-tujuan**
- Limit transaksi (`enterprise.limittransaksi`) untuk budget owner — master data **tidak pernah** bypass; selalu PENDING.
- Multi-level approval (`level_required > 1`) — didukung inti, tapi budget owner tetap level 1.
- Batch upload sweeper (`otorisasi.batch_processing`, S15) — wakaf belum punya upload batch. Tabel ikut terbuat oleh migrasi 006 (idempoten) tapi tidak dipakai.
- Refactor zakat ke struktur core+registry → **Fase 2** (todo terpisah, lihat ADR). Fitur ini tidak mengubah perilaku zakat.
- Menjalankan migrasi/seed ke DB atau restart container — hanya file; apply menunggu konfirmasi user (§10).

---

## 3. Arsitektur

```mermaid
sequenceDiagram
    autonumber
    actor M as Maker (KEU/ACC)
    actor C as Checker (SPVKEU/ADM)
    participant FE as web-vue wakaf :5174
    participant BFF as bff-api wakaf :7001
    participant API as api-python wakaf :8000
    participant DB as mziss_wakaf

    M->>FE: Tambah/Ubah/Hapus Pemilik Anggaran
    FE->>BFF: POST /api/finance/monitoring/authorization/save-and-submit/<br/>{entity_type:'budget_owner', module:'keuangan', payload:{action,...}}
    BFF->>BFF: require login · resolve menu (entity, action) · strip identitas · resolve_branch
    BFF->>API: POST …/save-and-submit/?user_id=<session>&branch_code=<resolved>
    API->>API: entity_config ada? · validator(payload) → normalisasi + snapshot "before"
    API->>DB: hold guard (advisory lock + cek PENDING/PROCESSING objek sama)
    API->>DB: INSERT otorisasi.submission (DRAFT) → UPDATE … PENDING
    API-->>FE: {submission_id, status:'PENDING'}
    BFF->>BFF: audit_log budget_owner_submit (metadata)

    C->>FE: Halaman Otorisasi → centang → "Otorisasi (N)"
    FE->>BFF: POST …/bulk/approve {ids}
    BFF->>BFF: require_menu(finance.monitoring.authorization, edit) · branch_scope
    BFF->>API: POST …/bulk/approve?authorizer_id=<session>&scope_branch=…
    API->>DB: BEGIN · SELECT … FOR UPDATE · status=PENDING? · maker≠checker · log APPROVED · PENDING→PROCESSING · COMMIT
    API-->>FE: [{id, status:'PROCESSING'}]
    API->>DB: (BackgroundTask) claim_dispatch → dispatcher budget_owner (1 transaksi) → finalize AUTHORIZED
    Note over API,DB: gagal → PENDING + dispatch_error (aman) · mati di tengah → sweeper (PERLU_CEK_MANUAL)
```

### 3.1 Struktur modul api-python wakaf (baru)

```
apps_wakaf/api-python/app/
├── shared/scope.py                                   ← port dari zakat (ScopeBranch, add_branch_filter)
└── modules/finance/monitoring/
    ├── __init__.py
    └── authorization/
        ├── __init__.py
        ├── schema.py      ← CORE  (identik zakat)
        ├── repo.py        ← CORE  (identik zakat + list_submissions/hold helper generik)
        ├── service.py     ← CORE  (tanpa import modul entity; semua lewat registry)
        ├── router.py      ← CORE
        └── registry.py    ← PORTAL-SPECIFIC: register_defaults() — dispatcher, validator,
                              hold guard, amount extractor, ENTITY_TRANSACTION_CODE wakaf
```

**Kontrak registry (inti generik)** — semua di `service.py`, diisi oleh `registry.register_defaults()` saat startup:

| Registry | Signature | Default bila tak terdaftar |
|---|---|---|
| `_DISPATCHERS[entity]` | `async (payload, user_id, branch_code) -> int \| None` | tidak ada dispatcher → approve langsung `AUTHORIZED` (perilaku zakat) — **untuk wakaf: entity tanpa dispatcher ditolak di `save_and_submit` (400)**, fail-closed |
| `_VALIDATORS[entity]` *(baru)* | `async (payload, branch_code) -> dict` (payload ternormalisasi; raise `HTTPException(422/409)`) | payload dipakai apa adanya |
| `_SUBMIT_GUARDS[entity]` *(menggantikan `HOLD_GUARDED_ENTITIES` statis)* | `(payload, branch_code, exclude_submission_id) -> AsyncContextManager` | `nullcontext()`; entity ber-guard tidak pernah bypass limit |
| `ENTITY_AMOUNT_EXTRACTOR[entity]` | `(payload) -> float \| None` | `_sum_items_amount` |
| `ENTITY_TRANSACTION_CODE[entity]` | `str` | tanpa kode → limit 0 → selalu PENDING |

### 3.2 Dispatcher & validator `budget_owner` wakaf

Lokasi: `apps_wakaf/api-python/app/modules/finance/master/parameter/service.py` (port dari zakat `create_from_payload/_create/_update/_delete`, field English).

**Payload kanonik (disimpan di `otorisasi.submission.payload`)**

| action | Field dari client (allowlist) | Field diisi server (validator) |
|---|---|---|
| `create` | `owner_code`, `owner_name`, `is_detail` (`T`/`F`), `parent_owner_id` (wajib bila `is_detail='T'`), `status` (`A`/`N`) | `level` (dari parent), `parent_owner_code`, `parent_owner_name` |
| `edit` | `owner_id`, `owner_name`, `status` | `before: {owner_code, owner_name, status}` (snapshot DB) |
| `delete` | `owner_id` | `before: {owner_code, owner_name, is_detail, level, status}` |

- Key di luar allowlist **dibuang**; `action` di luar `{create, edit, delete}` → 422.
- Panjang (DDL `mziss_wakaf`, diverifikasi): `owner_code` ≤ 10, `owner_name` ≤ 100, `is_detail`/`status` 1 char (`T`/`F`, `A`/`N`); trim, tolak string kosong. `userpengubah`/`terminalubah` ≤ 30.
- **Validasi saat submit** (agar checker tidak menerima submission yang pasti gagal): kode unik, parent ada & bertipe Induk, `owner_id` ada, delete tidak punya child / anggaran.
- **Dispatcher memvalidasi ulang** di dalam satu `transaction()` dengan `SELECT … FOR UPDATE` pada baris target (B15) — kondisi bisa berubah antara submit dan approve.
- Delete: cek anggaran memakai **`transaction.budget.ownerid`** (perbaikan T2; tabel & kolom ada di `mziss_wakaf`) — tanpa menelan exception.
- `userpengubah` = **maker** (`submitted_by`), `terminalubah` = `branch_code` submission — sama dengan zakat (B13: "inputer hasil posting tetap pembuat").
- Return `owner_id` (create) / `None` (edit, delete) → `result_entity_id`.

**Hold guard `budget_owner`** — satu perubahan tertunda per objek:
- Kunci: `pg_advisory_xact_lock(hashtext('otorisasi:budget_owner:' || key))`, key = `owner_id` (edit/delete) atau `upper(owner_code)` (create).
- Di bawah lock: `EXISTS submission WHERE entity_type='budget_owner' AND status IN ('PENDING','PROCESSING') AND (payload->>'owner_id' = $k OR upper(payload->>'owner_code') = $k) AND id <> exclude` → 409 "Masih ada perubahan pemilik anggaran ini yang menunggu otorisasi".
- Index parsial pendukung: migrasi baru `008` (§4).

### 3.3 Aturan inti (port 1:1 dari zakat — tidak boleh dilemahkan)

| Aturan | Implementasi | Checklist |
|---|---|---|
| Maker ≠ checker | `start_approve`: `UPPER(TRIM(submitted_by)) == UPPER(TRIM(authorizer_id))` → 403; satu orang satu level per putaran | B7, B13 |
| Transisi atomik | `SELECT … FOR UPDATE` + `UPDATE … WHERE status=<expected> RETURNING`; submit/update/delete DRAFT/REJECTED bersyarat pemilik | B7, B15 (L-i) |
| Idempotensi dispatch | `claim_dispatch` (`dispatch_started_at`), `dispatched_at`, `DISPATCHED_OK`, finalize retry 3× | B8 (S14) |
| Sweeper | startup + tiap 5 mnt; PROCESSING > 15 mnt → AUTHORIZED / PENDING / `PERLU_CEK_MANUAL` | B8 |
| Tanpa bypass | budget_owner tidak punya `ENTITY_TRANSACTION_CODE` + ber-guard → selalu PENDING | B9, B12 |
| Error aman | `dispatch_error` = `safe_error(exc)[:500]`, finalize gagal hanya nama exception (M7) | — |
| Scope cabang | `scope_branch` dari BFF untuk user single-branch; di luar scope = 404 | S1 |

---

## 4. Database

### 4.1 `mziss_wakaf` — schema `otorisasi`

Migrasi **sudah ada & portal-neutral** di `infra/db/migrations/otorisasi/`; cukup diterapkan ke `mziss_wakaf` (urut, idempoten):

| File | Untuk wakaf | Catatan |
|---|---|---|
| `001_create_schema.sql` | ✅ | |
| `002_create_submission.sql` | ✅ | |
| `003_create_approval_log.sql` | ✅ | |
| `004_create_entity_config.sql` | ✅ | |
| `005_add_processing_status.sql` | ✅ | |
| `006_dispatch_idempotency_and_batch_sweeper.sql` | ✅ | `batch_processing` ikut terbuat, tidak dipakai |
| `007_submission_budget_hold_index.sql` | ❌ lewati | khusus anggaran zakat |
| **`008_submission_budget_owner_hold_index.sql`** *(baru)* | ✅ | index parsial `payload->>'owner_id'` & `upper(payload->>'owner_code')` WHERE `entity_type='budget_owner' AND status IN ('PENDING','PROCESSING')`; aman juga di `mziss_laz` |

Tambah header `APPLY TO` yang jelas di 001–004 (saat ini tanpa header) — hanya komentar.

### 4.2 Seed `otorisasi.entity_config` wakaf (baru)

`infra/db/migrations/seed/seed-otorisasi-entity-config-wakaf.sql` → **apply ke `mziss_wakaf` saja**:

```sql
INSERT INTO otorisasi.entity_config (entity_type, module, level_required, label, menu_key)
VALUES ('budget_owner', 'keuangan', 1, 'Pemilik Anggaran', 'finance.monitoring.authorization')
ON CONFLICT (entity_type) DO NOTHING;
```

`module = 'keuangan'` dipertahankan sama dengan zakat (nilai data, bukan identifier publik baru).

### 4.3 Seed `isf_auth_wakaf` (baru)

`infra/db/migrations/seed/seed-menu-otorisasi-wakaf.sql` (pola `seed-menu-appadmin-wakaf.sql`, tabel `role_menu_permission`, `BEGIN/COMMIT`, idempoten):

| menu_key | label | route_path | Peran (usulan, §9 Q3) | Aksi |
|---|---|---|---|---|
| `finance.monitoring` | Monitoring | NULL | — (group) | — |
| `finance.monitoring.authorization` | Otorisasi | `/finance/monitoring/authorization` | SPVKEU, SPVACC, SPVADM, ADM | view, edit, detail |
| `finance.monitoring.history` | Riwayat Submission | `/finance/monitoring/history` | KEU, ACC, SPVKEU, SPVACC, ADM | view, detail |

Menu `finance.parameter.budget_owner{,.create,.edit,.delete}` **sudah ada** di wakaf — tidak diubah.

---

## 5. BFF wakaf

### 5.1 File

| File | Isi |
|---|---|
| `app/services/session_ctx.py` *(baru, port zakat)* | `session_user_id`, `resolve_branch`, `branch_scope`, `apply_session` |
| `app/services/auth.py` *(ubah)* | tambah `has_menu`, `menus_allow` (port zakat); `require_menu` validasi `action` |
| `app/modules/finance/monitoring.py` *(baru)* | router `/api/finance/monitoring/authorization` |
| `app/modules/finance/master.py` *(ubah)* | path → `/api/finance/master/parameter/budget-owner` (+ `/lookup`, `/{owner_id}`) **GET saja**; hapus `POST/PUT/DELETE` |
| `app/main.py` | `include_router(monitoring_router)` |

### 5.2 Endpoint `/api/finance/monitoring/authorization/*`

| Method | Path | Gate | Diteruskan ke api-python dengan |
|---|---|---|---|
| GET | `/pending/` | `finance.monitoring.authorization` view | `status=PENDING,PROCESSING`, `branch`/`branch_access` dari session |
| GET | `/submission/{id}` | pre-check (monitoring view ATAU view menu entity mana pun) → cek presisi per entity setelah fetch | `branch_scope` |
| POST | `/submission/{id}/approve` | monitoring **edit** | `authorizer_id`=session, `branch_access`, `branch_scope` |
| POST | `/submission/{id}/reject` | monitoring **edit**; `notes` wajib (1–500) | sda |
| POST | `/bulk/approve` | monitoring **edit**; `ids` 1–100 int | sda |
| POST | `/bulk/reject` | monitoring **edit**; `ids` 1–100, `notes` wajib | sda |
| POST | `/save-and-submit/` | **dinamis** (§5.3) | `user_id`=session, `branch_code`=`resolve_branch` |
| PUT | `/save-and-submit/{id}` | pre-check edit → cek entity setelah fetch | `branch_scope`, `user_id`=session |
| DELETE | `/submission/{id}` | pre-check hapus → cek entity | sda (hanya DRAFT/REJECTED milik sendiri) |
| GET | `/my-submissions/` | `finance.monitoring.history` view (atau menu entity bila `entity_type` diberikan) | `submitted_by`=session |
| GET | `/entity-config/` | monitoring view | — |

**Tidak di-port** (tidak dipakai UI zakat untuk alur ini, menambah permukaan serangan): `POST /submission/` (DRAFT saja — CLAUDE.md melarang), `PUT /submission/{id}`, `POST /submission/{id}/submit`, `GET /user-limit/`. Endpoint api-python-nya tetap ada di core (identik zakat) tetapi tidak dapat dijangkau dari browser.

### 5.3 Resolusi menu entity (dinamis, fail-closed)

```python
# entity_type → {payload.action → (menu_key, aksi)}; entity/aksi tak dikenal → 403
_ENTITY_MENU = {
    'budget_owner': {
        'create': ('finance.parameter.budget_owner.create', 'tambah'),
        'edit':   ('finance.parameter.budget_owner.edit',   'edit'),
        'delete': ('finance.parameter.budget_owner.delete', 'hapus'),
        '_view':  ('finance.parameter.budget_owner',        'view'),
    },
}
```

Mempertahankan RBAC wakaf hari ini persis (sub-key + aksi method yang sama dengan endpoint langsung lama) — lihat ADR keputusan D3 dan §9 Q2.

### 5.4 Sanitasi body (anti-spoofing)

- Body `save-and-submit`: hanya `entity_type`, `module`, `payload` yang diteruskan; key identitas (`IDENTITY_FIELDS`: `submitted_by`, `user_id`, `updated_by`, `authorizer_id`, …) **dibuang dari `payload`** sebelum diteruskan.
- `branch_code` diambil dari `resolve_branch(request, requested)` (single → dikunci `primary_branch`, beda → 403 `BRANCH_DENIED`).
- `entity_type` hanya dari allowlist `_ENTITY_MENU` (B9).

### 5.5 Audit log (metadata saja, tanpa nilai field)

| Event | Payload audit |
|---|---|
| `authorization_submit` | `entity_type`, `action`, `submission_id`, `status` |
| `authorization_approve` / `authorization_reject` | `submission_ids`, hasil per id (status/error code), tanpa `notes` |

Gagal audit tidak menggagalkan response (pola M6).

---

## 6. Frontend wakaf

| File | Perubahan |
|---|---|
| `src/types/authorization.ts` *(baru, port)* | `SubmissionRow`, `SubmissionStatus`, `needsManualCheck`, `isActivelyProcessing`, `MANUAL_CHECK_MARKER` |
| `modules/finance/components/authorization/StatusBadge.vue` *(port)* | identik zakat |
| `modules/finance/components/authorization/SubmissionDetailDrawer.vue` *(port, diringkas)* | header + approval log + alert `dispatch_error` + approve/tolak; **renderer per entity** via map `entity_type → komponen`; buang renderer zakat (penghimpunan/bank lookup) |
| `modules/finance/components/authorization/payload/BudgetOwnerPayload.vue` *(baru)* | tampilkan aksi + tabel "Sebelum → Sesudah" (edit), data yang dihapus (delete), data baru + induk (create); nilai `before` dari server |
| `modules/finance/views/monitoring/AuthorizationView.vue` *(port)* | toolbar filter (jenis entity, tanggal) → paginator di atas (25) → tabel; checkbox nonaktif untuk PROCESSING; auto-refresh 5 dtk bila ada `isActivelyProcessing` |
| `modules/finance/views/monitoring/SubmissionHistoryView.vue` *(port)* | `my-submissions`, filter status termasuk "Diproses"; aksi "Ubah & Kirim Ulang" untuk REJECTED → buka form modal entity dengan payload lama |
| `modules/finance/routes.ts` | route `finance-monitoring-authorization`, `finance-monitoring-history` + `meta.menu_key` |
| `modules/finance/menu.ts` | grup **Monitoring** (Otorisasi, Riwayat Submission) |
| `shared/constants/menu-keys.ts` | `finance.monitoring`, `finance.monitoring.authorization`, `finance.monitoring.history` |
| `views/master/budget-owner/BudgetOwnerView.vue` | path `/api/finance/master/parameter/budget-owner` (T1), field English (T3), info banner "Perubahan memerlukan otorisasi supervisor" |
| `components/parameter/PemilikAnggaran*Modal.vue` → **rename** `BudgetOwnerFormModal.vue` / `BudgetOwnerDeleteModal.vue` | kirim `save-and-submit` (`entity_type:'budget_owner'`, `module:'keuangan'`, `payload.action`); toast "Permintaan … dikirim untuk otorisasi"; tangani 409 hold |

Semua mengikuti aturan non-negotiable (pagination di atas, `dmy/dmyt`, `DateField`, Lucide, `v-if` via `auth.hasMenu`, `loading`/toast/`finally`, tanpa `v-html`).

---

## 7. Strategi Generik & Pengurangan Duplikasi Zakat↔Wakaf

Ringkasan (detail & alternatif di ADR-0001):

1. **Fase 1 (fitur ini)** — port ke wakaf dengan pemisahan **core** (`schema/repo/service/router.py`, tanpa import modul entity) vs **registry** portal (`registry.py`). Core wakaf = core zakat + 3 perubahan kecil yang generik (validator registry, guard registry, fail-closed entity tanpa dispatcher).
2. **Fase 2 (todo terpisah, setelah fase 1 stabil)** — refactor zakat ke struktur core+registry yang sama (pindahkan `_register_defaults`, `HOLD_GUARDED_ENTITIES`, extractor ke `registry.py` zakat), lalu tambah **parity guard**: `scripts/check-otorisasi-core-parity.sh` + test (`sha256` core zakat == wakaf) yang dijalankan di `test.sh` kedua api-python. Perubahan core wajib diterapkan ke dua portal dalam satu commit.
3. **Tidak** membuat paket Python bersama sekarang: tiap `api-python` di-build & di-bind-mount dari foldernya sendiri (`apps_{portal}/api-python`); paket bersama butuh perubahan build context Dockerfile/compose (di luar cakupan & larangan brief). Dicatat sebagai opsi fase 3.
4. FE & BFF: pola sama — `types/authorization.ts`, `StatusBadge`, view monitoring dibuat identik; bagian per-entity diisolasi (`payload/*Payload.vue`, `_ENTITY_MENU`).

---

## 8. Keamanan (Ketentuan Keamanan nuwis + checklist)

| Item | Bagaimana dipenuhi | Bukti/test |
|---|---|---|
| **B6** tulis master via otorisasi | Endpoint `POST/PUT/DELETE pemilik-anggaran` **dihapus** di BFF & api-python; satu-satunya jalur tulis = dispatcher `budget_owner` | pytest BFF: method tulis lama → 404/405; grep `INSERT INTO transaction.budgetowner` hanya di dispatcher |
| **B7** approve atomik + maker≠checker | core zakat (`FOR UPDATE`, `UPDATE … WHERE status='PENDING' RETURNING`) | pytest service: self-approve 403, approve ganda → 1 sukses + 409 |
| **B8** idempotensi | `claim_dispatch`, `dispatched_at`, sweeper; tidak diubah | pytest: execute_dispatch 2× → dispatcher dipanggil 1× |
| **B9** entity_type tidak bisa diganti | BFF allowlist `_ENTITY_MENU` + api-python `entity_config` + dispatcher wajib ada | pytest BFF: `entity_type` asing → 403 |
| **B12** nominal limit | budget_owner tanpa kode limit + guard → tidak pernah bypass | pytest: `bypassed_auth=false` walau user punya limit |
| **B13** maker≠checker di semua jalur | hanya satu jalur approve (otorisasi); `userpengubah` = maker | pytest dispatcher: `userpengubah == submitted_by` |
| **B14** hapus | delete via dispatcher: `FOR UPDATE` baris owner, cek child & `transaction.budget.ownerid` dalam transaksi | pytest delete owner dengan anggaran → dispatch gagal → PENDING + dispatch_error |
| **B15** multi-statement atomik | dispatcher satu `transaction()` (budgetowner + hierarchy); guard advisory lock | pytest: error di hierarchy → tidak ada baris budgetowner |
| Identitas dari session | `user_id`/`authorizer_id` hanya dari session; payload dibersihkan dari key identitas | pytest BFF spoof `submitted_by` |
| Scope cabang | `branch_scope` / `scope_branch` di semua route by-id & bulk | pytest: single-branch approve submission cabang lain → 404 |
| Log/PII | `dispatch_error` lewat `safe_error`; audit tanpa nilai field/notes | review |
| XSS | tanpa `v-html`; payload dirender sebagai teks | review |

---

## 9. Keputusan User (2026-12-04)

| # | Pertanyaan | Keputusan |
|---|---|---|
| Q1 | Kondisi DB wakaf | Diverifikasi read-only: `mziss_wakaf` **belum** punya schema `otorisasi`; `transaction.budget(ownerid)` ada; `budgetowner.ownercode` varchar(10); 20 owner. `isf_auth_wakaf`: menu `finance.parameter.budget_owner{,.create,.edit,.delete}` ada (ACC, ADM, KEU, SPVKEU, +SPVADM view-key); menu `finance.monitoring*` **belum ada**; peran tersedia: ACC, ADM, DIST, GA, KEU, MIGRASI, PHP, QAC, SPVACC, SPVADM, SPVDIST, SPVGA, SPVKEU, SPVPHP |
| Q2 | RBAC submit | **Sub-key** wakaf (`budget_owner.create/.edit/.delete`) |
| Q3 | Peran | Checker: SPVKEU, SPVACC, SPVADM, ADM. Riwayat: + KEU, ACC |
| Q4 | Scope checker | **Cabang sendiri** (single-branch hanya submission cabangnya; parity zakat) |
| Q5 | Rename API | **Ya** — `budget-owner` + field English |

> ⚠️ **Catatan lingkungan**: tidak ada DB bisnis wakaf khusus dev (`mziss_wakaf_dev` tidak ada; `infra/.env` hanya memuat DSN zakat). Apply migrasi/seed ke `mziss_wakaf` / `isf_auth_wakaf` = DB yang dipakai portal wakaf — **wajib konfirmasi user terpisah** sebelum apply.

## 10. Apply & Verifikasi (setelah implementasi, dengan konfirmasi user)

### 10.1 Query verifikasi pra-apply (read-only)

```sql
-- mziss_wakaf
SELECT to_regnamespace('otorisasi') IS NOT NULL AS has_otorisasi,
       to_regclass('transaction.budget')       AS budget_tbl,
       to_regclass('transaction.budgetowner')  AS owner_tbl;
SELECT column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE table_schema = 'transaction' AND table_name IN ('budgetowner', 'budget')
ORDER BY table_name, ordinal_position;

-- isf_auth_wakaf
SELECT role_id, menu_key, array_agg(action ORDER BY action)
FROM isf_auth.role_menu_permission
WHERE menu_key LIKE 'finance.parameter.budget_owner%' OR menu_key LIKE 'finance.monitoring%'
GROUP BY 1, 2 ORDER BY 2, 1;
SELECT DISTINCT role_id FROM isf_auth.role_menu_permission ORDER BY 1;
```

### 10.2 Urutan apply (dev `mziss_wakaf` dulu, lalu prod)

1. `otorisasi/001…006` + `008` → `mziss_wakaf`
2. `seed/seed-otorisasi-entity-config-wakaf.sql` → `mziss_wakaf`
3. `seed/seed-menu-otorisasi-wakaf.sql` → `isf_auth_wakaf`
4. Restart `api-python` (startup: `register_defaults` + sweeper), `bff-api`, `web-vue` wakaf
5. User logout + login (menus[] snapshot)
6. `testing/api-e2e/e2e-wakaf-budget-owner-maker-checker.sh` (maker `KEU`-role user, checker `SPVKEU`-role user, password dev)

**Urutan deploy penting**: DB (1–3) **sebelum** kode baru — api-python baru tanpa schema `otorisasi` akan gagal saat submit; kode lama tetap berjalan dengan schema baru.

---

## 11. Kriteria Selesai

- [ ] Tidak ada jalur HTTP (BFF maupun api-python) yang menulis `transaction.budgetowner`/`budgetownerhierarchy` selain dispatcher `budget_owner`.
- [ ] Create/edit/delete dari UI → `PENDING`; maker tidak bisa approve submission sendiri (403); checker approve → `PROCESSING` → `AUTHORIZED` dan data berubah.
- [ ] Reject → `REJECTED`; maker bisa ubah & kirim ulang dari Riwayat Submission.
- [ ] Dua submit edit/delete untuk owner yang sama → kedua ditolak 409.
- [ ] Sweeper berjalan saat startup + periodik di api-python wakaf.
- [ ] pytest api-python + bff-api wakaf hijau; `vue-tsc --noEmit` wakaf bersih; e2e script hijau di dev.
- [ ] Security review (`nuwis-security-reviewer`) tanpa temuan HIGH.
- [ ] Zakat tidak berubah perilaku (diff `apps_zakat/` hanya komentar/seed bila ada).
