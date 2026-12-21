# TSD Finance — Mesin Otorisasi Maker-Checker (semua `entity_type`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance · 00 — dokumen rujukan untuk 01–13 |
| Fungsi | Mesin maker-checker: save-and-submit, limit auto-authorize, hold guard, approve/reject (single & bulk), dispatcher (BackgroundTask), sweeper `PROCESSING` macet, sweeper batch upload; layar Otorisasi & Riwayat Submission |
| Portal | Zakat (`mziss_laz`; dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.monitoring.authorization` (layar Otorisasi), `finance.monitoring.history` (Riwayat); menu approver entity bergate lihat [Cell B1](#cell-b1) |
| `entity_type` | semua — daftar terdaftar di [Cell B10](#cell-b10) |
| Kode transaksi (limit) | hanya entity di `ENTITY_TRANSACTION_CODE` (`service.py:433`): `penghimpunan`→SD001, `penyaluran`→DD001, `upload_penghimpunan`→SDULBA, `zis_multi_bank_upload`→SDMULTI, `uang_muka`→KK, `piutang`→EAR, `amil_income`→CI |
| File acuan FE | `web-vue/src/modules/finance/views/monitoring/{AuthorizationView,SubmissionHistoryView}.vue`, `components/authorization/{StatusBadge,SubmissionDetailDrawer}.vue`, `components/authorization/payload/**`, `src/types/authorization.ts` |
| File acuan BFF | `bff-api/app/modules/finance/monitoring.py` (+ `app/services/auth.py`, `app/services/session_ctx.py`) |
| File acuan api-python | `api-python/app/modules/finance/monitoring/authorization/{router,service,repo,schema}.py`, `app/main.py:116-142` (lifespan/sweeper), `app/modules/finance/transaction/_shared/{repository,commit}.py` (batch_processing) |

> Semua transaksi keuangan dan master data sensitif **tidak langsung** ditulis ke tabel utama. Payload disimpan
> sebagai baris `otorisasi.submission` (JSONB). Tabel target baru disentuh oleh **dispatcher** milik tiap
> `entity_type` — langsung (jalur *bypass limit*, sinkron) atau setelah supervisor *approve* (BackgroundTask).
> Dokumen 01–13 merinci isi dispatcher; dokumen ini merinci **mesin** di sekitarnya. Pseudo-code hanya notasi alur
> keputusan; SQL dikutip dari kode (bind asyncpg `$n`).

Ringkasan tabel yang ditulis mesin ini:

| Tabel | Operasi | Cell |
|---|---|---|
| `otorisasi.submission` | I (create), U (status, level, payload, dispatch_*), D (hapus DRAFT/REJECTED) | B3–B8 |
| `otorisasi.approval_log` | I (APPROVED/REJECTED, juga `SYSTEM_AUTO`) | B3, B5, B7 |
| `otorisasi.batch_processing` | I/U/D (pelacak batch upload `'Q'`) | B9 |
| `transaction.batchupload` | U `authstatus` (P/F → Q → A / F) — dirinci di [09-upload-collection.md](09-upload-collection.md) | B9 |
| `otorisasi.entity_config`, `enterprise.limittransaksi`, `transaction.transactiontype` | hanya SELECT | B3, B4 |

---

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        FA(["Form modul: Simpan/Ajukan"])
        FB["AuthorizationView<br/>[A1·A2]"]
        FC["SubmissionDetailDrawer<br/>Otorisasi / Tolak [A4]"]
        FH["SubmissionHistoryView<br/>(readonly) [A5]"]
    end
    subgraph BFF["BFF · bff-api monitoring.py"]
        B1["_check_dynamic_menu / _require_decider<br/>branch_scope · resolve_branch [B1]"]
    end
    subgraph API["api-python · authorization/*"]
        S1["save_and_submit / update_and_submit [B3]"]
        S4["save_draft · submit_for_auth · PUT/DELETE [B4]"]
        S5["start_approve (FOR UPDATE) [B5]"]
        S6["execute_dispatch (BackgroundTask) [B6]"]
        S7["reject [B7]"]
        S8["sweep_stale_processing [B8]"]
        S9["batch approve + sweep_stale_batches [B9]"]
    end
    subgraph DB["PostgreSQL · otorisasi + transaction"]
        T1[("otorisasi.submission")]
        T2[("otorisasi.approval_log")]
        T3[("otorisasi.batch_processing")]
        T4[("tabel target entity<br/>(01–13)")]
    end

    subgraph P1["① SEBELUM APPROVE — tabel target belum disentuh"]
        direction TB
        FA --> B1 --> S1
        S1 -- "INSERT status DRAFT" --> T1
        S1 --> L{"0 < total ≤ limit user<br/>& bukan hold-guarded?"}
        L -- "Tidak" --> PE[("UPDATE → PENDING<br/>level_current=1")]
        PE --> T1
    end
    L -- "Ya (bypass)" --> D
    FB --> B1
    FC --> B1 --> S5
    S5 -- "approval_log APPROVED" --> T2
    S5 -- "level ≥ required & ada dispatcher" --> PR[("UPDATE → PROCESSING")]
    S5 -- "level < required" --> LV[("level_current + 1 (tetap PENDING)")]
    S7 --> RJ[("UPDATE → REJECTED + approval_log")]
    PR -. "BackgroundTask" .-> S6
    subgraph P2["② SESUDAH APPROVE / BYPASS — dispatcher"]
        direction TB
        S6 --> CL[("claim_dispatch: dispatch_started_at = NOW()")]
        CL --> D["dispatcher(payload, user_id, branch_code)"]
        D --> T4
        D -- sukses --> FN[("finalize_authorized<br/>AUTHORIZED + dispatched_at")]
        D -- exception --> RV[("revert_processing → PENDING (approve)<br/>atau DRAFT (bypass) + dispatch_error")]
    end
    FN --> T1
    S8 -. "tiap 5 mnt, > 15 mnt" .-> T1
    S9 --> T3
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar Otorisasi & komponen | FE | [A1](#cell-a1) | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal (+ auto-refresh) | FE | [A2](#cell-a2) | [A4](#cell-a4) |
| [A4](#cell-a4) | Simpan/ajukan (dari form modul) & Approve/Tolak | FE | [A3](#cell-a3) | [B1](#cell-b1) |
| [A5](#cell-a5) | Riwayat Submission & detail drawer | FE | [A1](#cell-a1) | – |
| [B1](#cell-b1) | BFF route & gate menu/cabang | BFF | [A4](#cell-a4) | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input (pydantic) | SIMPAN | [B1](#cell-b1) | [B3](#cell-b3) |
| [B3](#cell-b3) | **save-and-submit / update-and-submit** (limit, hold guard, bypass) | SIMPAN | [B2](#cell-b2) | [B6](#cell-b6) (bypass) / [B5](#cell-b5) |
| [B4](#cell-b4) | Draft, submit, edit, hapus, list, detail | SIMPAN | [B1](#cell-b1) | [B5](#cell-b5) |
| [B5](#cell-b5) | **Approve** (`start_approve`, bulk) | APPROVE | [B3](#cell-b3)/[B4](#cell-b4) | [B6](#cell-b6) |
| [B6](#cell-b6) | **Dispatch** (`execute_dispatch`, finalize, revert) | DISPATCH | [B5](#cell-b5)/[B3](#cell-b3) | [B11](#cell-b11) |
| [B7](#cell-b7) | Reject (single & bulk) | APPROVE | [B3](#cell-b3)/[B4](#cell-b4) | [B4](#cell-b4) (revisi) |
| [B8](#cell-b8) | **Sweeper** submission `PROCESSING` | DISPATCH | [B6](#cell-b6) | [B11](#cell-b11) |
| [B9](#cell-b9) | `batch_processing` & sweeper batch upload | DISPATCH | [09](09-upload-collection.md) | – |
| [B10](#cell-b10) | Registry `entity_type` (dispatcher, hold guard, limit, menu BFF) | Referensi | – | – |
| [B11](#cell-b11) | Hasil & error | HASIL | B3–B8 | – |
| [M](#matriks) · [K](#keterlacakan) · [C](#catatan-review) | Matriks, keterlacakan, catatan review | Referensi | – | – |

Anchor rujukan untuk dokumen 01–13: `00-authorization.md#cell-b3` (save-and-submit), `#cell-b5` (approve),
`#cell-b6` (dispatch), `#cell-b7` (reject), `#cell-b8` (sweeper), `#cell-b9` (batch), `#cell-b10` (registry).

### Status lifecycle

```
DRAFT ──submit──▶ PENDING ──approve (level ≥ required)──▶ PROCESSING ──dispatcher OK──▶ AUTHORIZED
  ▲                  │  ╲                                      │
  │ (edit/revisi)    │   ╲ approve level < required            └─dispatcher gagal──▶ PENDING (+dispatch_error)
  │                  │    ╲─▶ level_current+1, tetap PENDING
  └──────── REJECTED ◀┘ reject
DRAFT ──bypass limit (save-and-submit)──▶ PROCESSING ──OK──▶ AUTHORIZED  |  gagal ──▶ DRAFT
```

CHECK constraint DB: `submission_status_check` ∈ {DRAFT, PENDING, AUTHORIZED, REJECTED, PROCESSING}
(dibaca dari `\d otorisasi.submission`, DB dev).

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Layar | Path | Route name | `meta.menu_key` | Rujukan |
|---|---|---|---|---|
| Otorisasi | `/finance/monitoring/authorization` | `finance-monitoring-authorization` | `finance.monitoring.authorization` | `web-vue/src/modules/finance/routes.ts:495-499` |
| Riwayat Submission | `/finance/monitoring/history` | `finance-monitoring-history` | `finance.monitoring.history` | `routes.ts:500-505` |

Kedua key terdaftar di `shared/constants/menu-keys.ts:55-56`. Guard navigasi (`app/router/guards.ts`) memeriksa
`meta.menu_key` terhadap `auth.menus[]` (snapshot login).

Akses di level komponen:

```python
# AuthorizationView.vue:216  isSelectable(row)
return row.status == 'PENDING' and canDecideEntity(row.entity_type, auth.menuActions)

# types/authorization.ts  canDecideEntity()
menuKey = ENTITY_APPROVER_MENU.get(entity_type)      # hanya entity bergate (donor_*, zisam_*, collection_target, ga_*, hr_payroll_param, hr_salary_slip)
if not menuKey:
    return 'edit' in auth.menuActions['finance.monitoring.authorization']     # entity finance
return 'edit' in auth.menuActions[menuKey]
```

| Elemen UI | Syarat tampil (`v-if`) |
|---|---|
| Checkbox baris | aktif hanya bila `isSelectable(row)`; `PROCESSING` → disabled (title "Sedang diproses" / "Perlu cek manual…") |
| Tombol "Otorisasi (N)" / "Tolak (N)" | `selectedRows.length > 0` |
| Tombol Otorisasi/Tolak di drawer | `submission.status === 'PENDING' && !readonly && canDecide`; bila `!canDecide` tampil teks "Anda tidak berwenang … (hanya melihat)" (`SubmissionDetailDrawer.vue:451-486`) |
| Alert `dispatch_error` di drawer | `manualCheck || submission.dispatch_error` (`SubmissionDetailDrawer.vue:319`) |

> `auth.menus[]` hanya berubah setelah logout + login. Penegakan akses sebenarnya di BFF ([B1](#cell-b1)); aturan FE hanya menyembunyikan aksi yang pasti ditolak.

<a id="cell-a2"></a>
### Cell A2 · Layar Otorisasi & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

File: `views/monitoring/AuthorizationView.vue`. Komponen: `StatusBadge.vue`, `SubmissionDetailDrawer.vue`, `TablePagination.vue`,
`DateField.vue`, `Select.vue`, `Input.vue`, `PageHeader.vue`. Layout 3-bagian (toolbar → pagination atas → tabel).

| Label | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Dari Tanggal | `filterDateFrom` (default hari ini − 1 bulan, `defaultDateFrom()`) | ISO `YYYY-MM-DD` | tidak | – | `DateField` |
| Sampai Tanggal | `filterDateTo` (default `todayIso()`) | ISO | tidak | – | `DateField` |
| Jenis Input | `filterEntityType` | string \| null | tidak | opsi statis `entityTypes` (`AuthorizationView.vue:50-64`: hanya 12 jenis) | `Select` |
| Alasan penolakan (bulk) | `bulkRejectNotes` | string | **ya** untuk Tolak | tombol Konfirmasi `disabled` bila `!trim()` | `Input` |
| Alasan penolakan (drawer) | `rejectNotes` | string (textarea) | **ya** | tombol `disabled` bila `!trim()` | `<textarea>` |

Kolom tabel: Jenis (`entity_label`), Inputer (`submitted_by`), Cabang (`branch_code`), Disubmit (`dmyt(submitted_at)`),
Operasi (`payload.action` → badge CREATE/EDIT/DELETE), Ringkasan (`summaryFor()` per `entity_type`), Total (`rowTotal()`: Σ `items[].amount`,
fallback `total_amount` / `summary.total_amount` / `init_value`), Level (`level_current/level_required`), Status (`StatusBadge`), Aksi ("Lihat Detail").

`StatusBadge`: PENDING "Menunggu", PROCESSING "Diproses" (titik berkedip), AUTHORIZED "Terotorisasi", REJECTED "Ditolak", DRAFT "Draft";
`PROCESSING` + `dispatch_error` berawalan `PERLU_CEK_MANUAL` → badge merah "Perlu cek manual" (`types/authorization.ts: needsManualCheck`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| # | Endpoint BFF | Kapan | Dipakai untuk |
|---|---|---|---|
| 1 | `GET /api/finance/monitoring/authorization/pending/?page&page_size&entity_type&date_from&date_to` | `onMounted(load)`, ganti filter, ganti halaman, tombol Refresh, auto-refresh | isi tabel (status `PENDING,PROCESSING` ditetapkan BFF) |
| 2 | `GET /api/finance/monitoring/authorization/submission/{id}` | klik "Lihat Detail" (`openDetail`, baris 318) | isi drawer (payload + `approval_log`) |
| 3 | `GET /api/finance/master/bank/lookup/banks` & `/lookup/branches` | drawer dibuka untuk `entity_type='bank'` saja (`loadBankLookups`) | kode → nama bank/cabang |

```python
# Auto-refresh (AuthorizationView.vue:294-316)
hasProcessing = any(isActivelyProcessing(r) for r in rows)   # PROCESSING & bukan PERLU_CEK_MANUAL
if hasProcessing and not timer:  timer = setInterval(lambda: loading or load(silent=True), 5000)
elif not hasProcessing and timer: clearInterval(timer)
# load(silent=True): checkbox yang masih PENDING dipertahankan; input alasan tolak tidak direset
```

> Halaman Otorisasi **memuat data saat mount** (berbeda dari aturan "report page"; ini bukan halaman laporan).
> Pagination default 25 baris, kontrol di atas tabel.

<a id="cell-a4"></a>
### Cell A4 · Simpan/ajukan (dari form modul) & Approve/Tolak

> 🧭 Tahap: FE · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

**(a) Pengajuan dari form modul** (mis. `FundCollectionCreateView.vue:246-304`). Payload nyata `penghimpunan`:

```json
POST /api/finance/monitoring/authorization/save-and-submit/
{
  "entity_type": "penghimpunan",
  "module": "keuangan",
  "payload": {
    "actual_date": "2026-12-07", "reference_no": null, "description": "Zakat maal",
    "paid_to": null, "donor_id": 123, "donor_no": "D-0001", "donor_name": "Fulan",
    "payment_type": "B", "payment_account_no": "001.01.001", "rate": 1, "currency_code": "IDR",
    "product_branch_code": "001",
    "items": [
      {"product_id": 7, "account_no": "410101", "amount": 1500000, "description": "Zakat maal",
       "fund_entity": 1, "percentage_of_amil": 0}
    ]
  }
}
// revisi submission REJECTED:
PUT /api/finance/monitoring/authorization/save-and-submit/{id}      body: {"payload": {...}}
```

Respons sukses (diunwrap `api.post`): `{"submission_id": 42, "status": "AUTHORIZED"|"PENDING", "transaction_id": 98765|null, "bypassed_auth": true|false}`.
FE: `loading=true` → toast "Transaksi berhasil — langsung efektif" (AUTHORIZED) / "Transaksi dikirim — menunggu otorisasi" (PENDING);
`catch` → `errorMsg` + toast "Gagal menyimpan transaksi"; `finally loading=false`. Limit ditampilkan dari `GET …/user-limit/?entity_type=penghimpunan`
(`fetchUserLimit`, hanya mode baru; gagal = diabaikan).

**(b) Approve / Tolak** (drawer & bulk):

| Aksi | Pemanggil | Request | Toast |
|---|---|---|---|
| Approve satu | `SubmissionDetailDrawer.approve()` | `POST …/submission/{id}/approve` body `{"notes": null}` | sukses "Submission diotorisasi"; gagal "Otorisasi gagal" |
| Tolak satu | `reject()` | `POST …/submission/{id}/reject` body `{"notes": "<alasan>"}` | warning "Submission ditolak"; gagal "Penolakan gagal" |
| Approve bulk | `AuthorizationView.bulkApprove()` | `POST …/bulk/approve` body `{"ids":[…]}` | bila ada elemen respons ber-`error`: warning "N submission gagal diotorisasi", selain itu success |
| Tolak bulk | `bulkReject()` | `POST …/bulk/reject` body `{"ids":[…],"notes":"…"}` | warning "N submission ditolak" (tanpa memeriksa `error` per elemen) |

Penanganan error HTTP: `shared/api/client.ts` melempar `ApiError`; 401 → redirect login. 403 `MENU_DENIED` / 409 (sudah diproses) / 404 hanya
tampil sebagai toast generik "… gagal" (`catch` tanpa membedakan kode) — lihat [Catatan C-7](#catatan-review).

<a id="cell-a5"></a>
### Cell A5 · Riwayat Submission & detail drawer

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

`SubmissionHistoryView.vue`: filter periode (default 1 bulan), `Jenis` (hanya 8 opsi jenis di `entityTypes`), `Status` (Pending, Diproses, Diotorisasi, Ditolak, Draft).
Data: `GET /api/finance/monitoring/authorization/my-submissions/?page&page_size&entity_type&status&date_from&date_to` (`onMounted(load)`).
Menampilkan **submission milik sendiri** (BFF menambah `submitted_by = user_id`). Klik baris → `SubmissionDetailDrawer` dengan `:readonly="true"`
(tanpa tombol Otorisasi/Tolak). Detail diambil dari baris list (tidak memanggil `GET submission/{id}`).
Drawer menampilkan: section per `entity_type` (atau renderer khusus `PAYLOAD_RENDERERS` di `payload/index.ts` untuk donor, zisam, collection_target, ga_asset_*, hr_*),
tabel item, alert `dispatch_error`, dan "Riwayat Otorisasi" dari `approval_log` (`authorizer_id='SYSTEM_AUTO'` ditampilkan "Sistem (dalam limit)").

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route & gate menu/cabang

> 🧭 Tahap: BFF · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Prefix BFF `/api/finance/monitoring/authorization` → api-python `/api/finance/monitoring/authorization` (`monitoring.py:14`); header `X-Internal-Token` via `internal_client`.

| Method + path BFF | Gate menu | Param yang BFF isi/timpa | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET /pending/` | `require_menu('finance.monitoring.authorization')` (aksi turunan GET→`view`) | `status='PENDING,PROCESSING'`, `branch` (kosong bila `branch_access='all'`), `branch_access`, `exclude_entity_type`/`include_entity_type` dari `_visibility()` | `GET /submissions/` | `monitoring.py:258` |
| `POST /submission/{id}/approve` | `_require_decider` | `authorizer_id`=session `user_id`, `branch_access`, `scope_branch` (`branch_scope`), `deny_entity_type`/`allow_entity_type` (`_decision_scope`) | `POST /submission/{id}/approve` | `:306` |
| `POST /submission/{id}/reject` | `_require_decider` | idem tanpa `branch_access` | `POST …/reject` | `:324` |
| `POST /bulk/approve` · `/bulk/reject` | `_require_decider` | idem | `POST /bulk/approve|reject` | `:342`, `:359` |
| `GET /entity-config/` | `require_menu('finance.monitoring.authorization')` | `module` | `GET /entity-config/` | `:376` |
| `POST /submission/` | `_check_dynamic_menu(entity_type, aksi dari payload.action)`; entity di `_DIRECT_BLOCKED` → 400 `DIRECT_SUBMISSION_DISABLED` | `user_id`, `branch_code=resolve_branch(request, _requested_branch(body))` | `POST /submission/` (save_draft) | `:400` |
| `GET /my-submissions/` | login; bila `entity_type` diisi: `view` menu entity; bila kosong: `finance.monitoring.authorization:view` (sembunyikan entity bergate) **atau** `view` ≥ 1 menu di `_ENTITY_MENU` (`include_entity_type`) | `submitted_by`=session user | `GET /submissions/` | `:434` |
| `GET /submission/{id}` | `_precheck_any(view, include_monitoring)` → fetch (`scope_branch`) → cek presisi per `entity_type` | `scope_branch` | `GET /submission/{id}` | `:494` |
| `PUT /submission/{id}` | `_precheck_any(edit)` → fetch → `_check_dynamic_menu(edit)`; `_DIRECT_BLOCKED` → 400 | `scope_branch`, `user_id` | `PUT /submission/{id}` | `:536` |
| `DELETE /submission/{id}` | `_precheck_any(hapus)` → fetch → `_check_dynamic_menu(hapus)` | `scope_branch`, `user_id` | `DELETE /submission/{id}` | `:569` |
| `POST /submission/{id}/submit` | `_precheck_any(tambah)` → fetch → `_check_dynamic_menu(tambah)` | `scope_branch`, `user_id` | `POST …/submit` | `:593` |
| `POST /save-and-submit/` | `_check_dynamic_menu(entity_type, _submission_action(body))` (+`_payroll_param_menu` bila `hr_payroll_param`) | `user_id`, `branch_code=resolve_branch(...)` | `POST /save-and-submit/` | `:622` |
| `PUT /save-and-submit/{id}` | `_precheck_any(edit)` → fetch → `_check_dynamic_menu(edit)` | `scope_branch`, `user_id` | `PUT /save-and-submit/{id}` | `:640` |
| `GET /user-limit/` | `_check_dynamic_menu(entity_type, 'view')` | `user_id`=session | `GET /user-limit/` | `:670` |

```python
# _check_dynamic_menu (monitoring.py:141)
menu_key = menu_key_override or _ENTITY_MENU.get(entity_type)
if not menu_key:
    require_login(); tolak(403, 'MENU_DENIED', f"entity_type tidak diizinkan: '{entity_type}'")
await require_menu(menu_key, action=action)        # action ∈ view/tambah/edit/hapus

# _submission_action: payload.action → aksi menu  (create|add→tambah, edit|update→edit, delete→hapus, lain→edit; kosong→tambah)

# _decision_scope (monitoring.py:163)
approver_of = [et for et, menu in _ENTITY_APPROVER_MENU.items() if has_menu(menu, 'edit')]
if has_menu('finance.monitoring.authorization', 'edit'):
    return {'deny_entity_type': [et for et in _ENTITY_APPROVER_MENU if et not in approver_of]} or {}
return {'allow_entity_type': approver_of}           # bukan approver finance → allow-list ketat (fail-closed)

# _require_decider: lolos bila user punya 'edit' pada salah satu menu approver entity, selain itu require_menu(monitoring, 'edit')
```

`resolve_branch` (`session_ctx.py:56`): `single` → hanya `primary_branch` (cabang lain di body → 403 `BRANCH_DENIED`); `all` → cabang yang diminta, fallback `primary_branch` → default.
`branch_scope` (`session_ctx.py:138`): `single` → `{"scope_branch": primary}` (api-python memfilter; di luar scope → 404), `all` → `{}`.
`_ENTITY_MENU` (baris 16-41) dan `_ENTITY_APPROVER_MENU` (60-75) dirinci di [B10](#cell-b10). Entity yang **tidak** ada di `_ENTITY_MENU` tidak bisa memakai endpoint generik
`save-and-submit` (403 `MENU_DENIED`); mereka memakai endpoint modul masing-masing (mis. `POST /api/finance/transaction/amil-income/save-and-submit`, `transaction.py:346`) yang memanggil `otorisasi_service.save_and_submit` di api-python.

<a id="cell-b2"></a>
### Cell B2 · Model input (pydantic)

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Rujukan: `schema.py:1-41`.

| Model | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `SubmissionIn` / `SaveAndSubmitIn` | `entity_type` | `str` | ya | – | – (diperiksa ke `entity_config` di service) |
| | `module` | `str` | ya | – | – |
| | `payload` | `dict[str, Any]` | ya | – | – (isi bebas; divalidasi dispatcher / hold guard) |
| `UpdatePayloadIn` / `UpdateAndSubmitIn` | `payload` | `dict[str, Any]` | ya | – | – |
| `ApproveIn` | `notes` | `str \| None` | tidak | `None` | – |
| `RejectIn` | `notes` | `str` | ya | – | non-null (string kosong **lolos**) |
| `BulkApproveIn` | `ids` / `notes` | `list[int]` / `str\|None` | `ids` ya | – | – |
| `BulkRejectIn` | `ids` / `notes` | `list[int]` / `str` | ya | – | – |

Query param router (`router.py`): `user_id` / `branch_code` (wajib untuk create & save-and-submit), `authorizer_id` (wajib untuk approve/reject/bulk),
`branch_access` (default `'single'`), `deny_entity_type[]`, `allow_entity_type[]`, `scope_branch` (`ScopeBranch`).
`list_submissions`: `status` (daftar; allowlist `SUBMISSION_STATUSES` — di luar itu → 422 `VALIDATION_ERROR` "Status tidak valid"), `page_size` 1–200 (default 25).

<a id="cell-b3"></a>
### Cell B3 · save-and-submit / update-and-submit (limit, hold guard, bypass)

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B6](#cell-b6) (bypass limit) atau tetap PENDING → [B5](#cell-b5)/[B7](#cell-b7)

Jalur utama semua entity finance. Satu panggilan: buat baris submission → cek limit → (a) dispatch langsung bila dalam limit **atau** (b) `PENDING`.

```python
# service.save_and_submit (service.py:587)
config = sql("B3.a", entity_type)
if not config: tolak(400, f"entity_type '{entity_type}' tidak dikenal")
nilai_limit = get_user_limit_for_entity(user_id, entity_type)           # B3.1
async with _submit_guard(entity_type, payload, branch_code):           # hold guard (B3.2) — kunci objek target, 409 bila ada submission lain PENDING/PROCESSING
    sub_id = sql("B3.b", entity_type, module, branch_code, json(payload), user_id)     # status 'DRAFT', level_current 0
    return _decide_and_finalize(sub_id, entity_type, payload, user_id, branch_code, nilai_limit)   # B3.3
```

```sql
-- B3.a  cek entity_type (repo.py:200)
SELECT * FROM otorisasi.entity_config WHERE entity_type = $1;

-- B3.b  buat submission (repo.py:9) — status default 'DRAFT', level_current default 0
INSERT INTO otorisasi.submission (entity_type, module, branch_code, payload, submitted_by)
VALUES ($1, $2, $3, CAST($4 AS jsonb), $5)
RETURNING id;
-- $1=body.entity_type  $2=body.module  $3=branch_code (BFF resolve_branch)  $4=json.dumps(body.payload)  $5=user_id (session BFF)
```

#### B3.1 · Limit user & total nominal

```python
# get_user_limit_for_entity (service.py:532)
tx_code = ENTITY_TRANSACTION_CODE.get(entity_type)          # lihat tabel header; selain 7 entity itu → None
if not tx_code: return 0.0                                  # tanpa limit → tidak pernah bypass
return repo.get_user_limit(user_id, tx_code)

# compute_total_amount (service.py:524) — extractor per entity (ENTITY_AMOUNT_EXTRACTOR, default _sum_items_amount)
#   penghimpunan | penyaluran | amil_income | default : Σ items[*].amount     (None bila items kosong / amount None, non-numerik, NaN, negatif)
#   uang_muka | piutang | budget | budget_update | budget_delete : payload['amount']
#   zis_multi_bank_upload : Σ field produk per baris rows[*] (row_products_total) — bukan total_amount klien
#   budget_import : Σ rows[*].amount
# extractor melempar exception → None (fail-closed)
```

```sql
-- B3.1  limit per user per kode transaksi (repo.py:217)
SELECT lt.nilai_limit
FROM enterprise.limittransaksi lt
JOIN transaction.transactiontype tt ON tt.jenis_limit = lt.jenis_limit
WHERE lt.id_user = UPPER($1) AND tt.transactioncode = $2
LIMIT 1;
-- $1 = user_id (UPPER)   $2 = ENTITY_TRANSACTION_CODE[entity_type]
-- Python: baris kosong / nilai_limit NULL atau 0 → 0.0
```

> `enterprise.limittransaksi` (kolom: `id_limit_transaksi`, `jenis_limit varchar(1)`, `nilai_limit float`, `nilai_limit_akumulasi`, `jumlah_item_limit`, `id_user varchar(20)`) dan
> `transaction.transactiontype` (`transactioncode`, `jenis_limit`; semua kode ber-limit bernilai `jenis_limit='O'` di DB dev) hanya dibaca. `nilai_limit_akumulasi` / `jumlah_item_limit` **tidak** dipakai kode.

#### B3.2 · Hold guard (`_submit_guard`)

```python
# _submit_guard (service.py:126) — dipanggil di SEMUA jalur submit: save_and_submit, submit_for_auth, update_and_submit
ref = _HOLD_GUARD_PROVIDERS.get(entity_type)       # 12 entity (lihat B10)
if ref: return importlib.import_module(modul).fn(payload, branch_code, exclude_submission_id)   # async context manager
return contextlib.nullcontext()
# Guard: mengunci objek target, menolak 409 bila sudah ada submission lain PENDING/PROCESSING utk objek yang sama, boleh menormalkan/menghitung ulang payload.
# Isi tiap guard dirinci di dokumen entity (mis. 12-master-data, 13-budget).
```

#### B3.3 · Keputusan bypass (`_decide_and_finalize`, `service.py:540-584`)

```python
total = compute_total_amount(entity_type, payload)
bypassed = (nilai_limit > 0 and total is not None and 0 < total <= nilai_limit
            and entity_type not in HOLD_GUARDED_ENTITIES)

if bypassed:                                                       # ── jalur A: auto-authorize (tanpa supervisor)
    if not sql("B3.c", sub_id, 'DRAFT'): tolak(409, 'Submission sudah diproses')   # klaim atomik DRAFT→PROCESSING + dispatch_started_at
    dispatcher = _DISPATCHERS.get(entity_type)
    result_entity_id = None
    if dispatcher:
        try:
            result_entity_id = await dispatcher(payload=dict(payload), user_id=user_id, branch_code=branch_code)   # SINKRON; tulis tabel target (01–13)
        except Exception:
            sql("B6.revert", sub_id, 'DRAFT', None)                # lepas klaim → DRAFT, dispatch_error NULL
            raise                                                  # error ke FE (bukan 'PENDING')
    sql("B3.d", sub_id, level=0, 'SYSTEM_AUTO', 'APPROVED', 'Dalam limit')
    await _finalize_after_dispatch(sub_id, result_entity_id)       # B6.finalize
    return {submission_id, status:'AUTHORIZED', transaction_id: result_entity_id, bypassed_auth: True}
else:                                                              # ── jalur B: ke antrian supervisor
    sql("B3.e", sub_id)                                            # DRAFT → PENDING
    return {submission_id, status:'PENDING', transaction_id: None, bypassed_auth: False}
```

```sql
-- B3.c  klaim bypass (repo.py:343)
UPDATE otorisasi.submission
SET status = 'PROCESSING', dispatch_started_at = NOW(), dispatch_error = NULL, updated_at = NOW()
WHERE id = $1 AND status = $2 AND dispatched_at IS NULL
RETURNING id;                                          -- $2 = 'DRAFT'

-- B3.d  log approval sistem (repo.py:117) — level 0 (bukan level approver)
INSERT INTO otorisasi.approval_log (submission_id, level, authorizer_id, status, notes)
VALUES ($1, 0, 'SYSTEM_AUTO', 'APPROVED', 'Dalam limit') RETURNING id;

-- B3.e  submit biasa (repo.py:67) — tanpa payload baru
UPDATE otorisasi.submission
SET status = 'PENDING', level_current = 1, submitted_at = NOW(), updated_at = NOW()
WHERE id = $1 AND status IN ('DRAFT', 'REJECTED')
RETURNING id;
```

Tabel kolom → sumber nilai:

| Tabel.kolom | Nilai | Asal |
|---|---|---|
| `submission.entity_type` / `module` | string | `body.entity_type` / `body.module` |
| `submission.branch_code` | cabang | BFF `resolve_branch(request, body.branch_code ‖ payload.branch_code)` |
| `submission.payload` | JSONB | `json.dumps(body.payload)` |
| `submission.submitted_by` | user | session BFF (`user_id`), **bukan** dari body |
| `submission.status` | `DRAFT` → `PENDING` / `PROCESSING` | default DDL, lalu B3.c/B3.e |
| `submission.level_current` | `0` (DDL) → `1` saat submit | B3.e (jalur bypass tetap `0`) |
| `submission.submitted_at` | `NOW()` | B3.e saja — **tidak diisi** pada jalur bypass |
| `submission.dispatch_started_at` | `NOW()` | B3.c (bypass) / [B6](#cell-b6) `claim_dispatch` (approve) |
| `submission.dispatched_at`, `result_entity_id` | `NOW()`, id hasil dispatcher | B6.finalize |
| `approval_log.level` / `authorizer_id` / `status` / `notes` | `0` / `'SYSTEM_AUTO'` / `'APPROVED'` / `'Dalam limit'` | konstanta B3.d |

**update-and-submit** (`PUT /save-and-submit/{id}`, `service.py:602`) — revisi submission `REJECTED`:

```python
sub = get_submission(id); 404 bila tidak ada
if sub.submitted_by != user_id:   tolak(403, 'Bukan submission Anda')            # perbandingan EXACT (tidak di-UPPER)
if sub.status != 'REJECTED':      tolak(400, f"Hanya submission REJECTED yang bisa di-update. Status saat ini: '{status}'")
async with _submit_guard(entity_type, payload, sub.branch_code, exclude=id):
    if not sql("B3.f", payload, id, 'REJECTED', submitted_by): tolak(409, 'Submission sudah diproses')
    return _decide_and_finalize(...)        # sama seperti B3.3; jalur bypass memakai from_status 'DRAFT' (hasil B3.f)
```

```sql
-- B3.f  (repo.py:374) payload baru + status kembali DRAFT, hanya bila status & pemilik masih cocok
UPDATE otorisasi.submission
SET payload = CAST($1 AS jsonb), status = 'DRAFT', updated_at = NOW()
WHERE id = $2 AND status = $3 AND submitted_by = $4
RETURNING id;
```

> Output: 1 baris `otorisasi.submission` (+1 baris `approval_log` `SYSTEM_AUTO` bila bypass). Tabel target hanya tersentuh pada jalur bypass (di dalam dispatcher).

<a id="cell-b4"></a>
### Cell B4 · Draft, submit, edit, hapus, list, detail

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B5](#cell-b5)

Jalur *non-bypass* alternatif (dipakai bila FE menyimpan dulu sebagai draft):

| Endpoint api-python | Fungsi | SQL (label) | Aturan |
|---|---|---|---|
| `POST /submission/` (`router.py:59`) | `service.save_draft` (`service.py:138`) | `B3.a` + `B3.b` | 400 bila `entity_type` tak dikenal; status `DRAFT`, **tidak** cek limit/hold guard |
| `PUT /submission/{id}` (`:83`) | `repo.update_payload` | B4.a | pemilik exact (`submitted_by != user_id` → 403 `FORBIDDEN` "Bukan submission Anda"); status ∈ DRAFT/REJECTED (else 400 `INVALID_STATUS`); `UPDATE` 0 baris → 409; **status menjadi `DRAFT`** |
| `DELETE /submission/{id}` (`:102`) | `repo.delete_submission` | B4.b | pemilik exact; DRAFT/REJECTED saja (400), 0 baris → 409; `approval_log` ikut terhapus (FK `ON DELETE CASCADE`) |
| `POST /submission/{id}/submit` (`:120`) | `service.submit_for_auth` (`service.py:151`) | `B3.e` | 404/403/400 (`Status 'X' tidak bisa disubmit`); `_submit_guard`; payload hasil guard disimpan ulang bila berubah (`submit_submission(payload=…)`); 0 baris → 409 `Status submission sudah berubah`. **Tidak ada cek limit** — selalu `PENDING` |
| `GET /submission/{id}` (`:72`) | `repo.get_submission` + `get_approval_log` | B4.c/B4.d | filter `scope_branch`; di luar scope → 404 `NOT_FOUND` |
| `GET /submissions/` (`:159`) | `repo.list_submissions` | B4.e | filter module/entity/status[]/submitted_by/branch/tanggal/include+exclude entity; `ORDER BY s.created_at DESC`; `LIMIT/OFFSET` |

```sql
-- B4.a  (repo.py:92)
UPDATE otorisasi.submission SET payload = CAST($1 AS jsonb), status = 'DRAFT', updated_at = NOW()
WHERE id = $2 AND status IN ('DRAFT', 'REJECTED') AND submitted_by = $3 RETURNING id;
-- B4.b  (repo.py:105)
DELETE FROM otorisasi.submission
WHERE id = $1 AND status IN ('DRAFT', 'REJECTED') AND submitted_by = $2 RETURNING id;
-- B4.c  (repo.py:26) detail + label + level_required (+ AND s.branch_code = $2 bila scope_branch)
SELECT s.*, ec.label AS entity_label, ec.level_required, ec.menu_key
FROM otorisasi.submission s LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
WHERE s.id = $1;
-- B4.d  (repo.py:59)
SELECT * FROM otorisasi.approval_log WHERE submission_id = $1 ORDER BY level, logged_at;
-- B4.e  (repo.py:179) list — filter opsional dengan pola (CAST($n AS text) IS NULL OR kolom = $n)
SELECT s.*, ec.label AS entity_label, ec.level_required
FROM otorisasi.submission s LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
WHERE ... ORDER BY s.created_at DESC LIMIT $9 OFFSET $10;
-- tanggal: s.submitted_at >= CAST($7 AS date) AND s.submitted_at < CAST($8 AS date) + INTERVAL '1 day'
-- cabang : (CAST($5 AS text) IS NULL OR $6 = 'all' OR s.branch_code = $5)
```

> Filter tanggal memakai `submitted_at`; baris `DRAFT` (belum pernah disubmit, `submitted_at` NULL) **tidak pernah muncul** bila filter tanggal diisi (FE selalu mengisi default 1 bulan) — lihat [Catatan C-8](#catatan-review).

<a id="cell-b5"></a>
### Cell B5 · Approve (`start_approve`, bulk)

> 🧭 Tahap: APPROVE · Dari: [B3](#cell-b3)/[B4](#cell-b4) · Lanjut: [B6](#cell-b6) · Gagal: [B11](#cell-b11)

Satu transaksi DB (`repo.transaction()` = `conn.transaction()`) dengan `SELECT … FOR UPDATE`; transisi status memakai `UPDATE` bersyarat. Approve ganda/bersamaan hanya meloloskan satu (yang lain 409).

```python
# service.start_approve (service.py:192-251) — router.py:195 menjadwalkan BackgroundTask bila needs_dispatch
if scope_branch and submission di luar cabang: tolak(404)                         # router._out_of_scope
async with repo.transaction() as conn:
    sub = sql("B5.a", id)                                                          # FOR UPDATE OF s
    if not sub: tolak(404, 'Submission tidak ditemukan')
    _assert_may_decide(sub, deny_entity_types, allow_entity_types)                 # 403 'Anda tidak berwenang mengotorisasi jenis submission ini'
    if sub.status != 'PENDING': tolak(409, f"Submission sudah diproses (status '{status}')")
    if upper(trim(sub.submitted_by)) == upper(trim(authorizer_id)):
        tolak(403, 'Pembuat submission tidak boleh mengotorisasi submission sendiri')   # maker ≠ checker
    if sub.dispatched_at is not None: tolak(409, 'Submission sudah pernah didispatch')
    if sql("B5.b", id, authorizer_id):                                             # sudah APPROVED di putaran submit ini
        tolak(403, 'Anda sudah menyetujui level sebelumnya pada submission ini')
    level, level_required = int(sub.level_current or 1), int(sub.level_required or 1)
    sql("B5.c", id, level, authorizer_id, 'APPROVED', notes)                       # approval_log

    if level >= level_required:
        dispatcher = _DISPATCHERS.get(sub.entity_type)
        if dispatcher:
            if not sql("B5.d", id, 'PENDING', 'PROCESSING'): tolak(409, 'Submission sudah diproses')
            return {status:'PROCESSING', needs_dispatch:True, entity_type, payload, submitted_by, branch_code}
        if not sql("B5.e", id, 'PENDING'): tolak(409, 'Submission sudah diproses')  # tanpa dispatcher → langsung AUTHORIZED (tidak ada posting)
        return {status:'AUTHORIZED', needs_dispatch:False}
    if not sql("B5.f", id, level): tolak(409, 'Submission sudah diproses')
    return {status:'PENDING', needs_dispatch:False, level_current: level+1}        # multi-level
# di luar transaksi (router): background_tasks.add_task(execute_dispatch, id, entity_type, payload, submitted_by, branch_code)
```

```sql
-- B5.a  lock (repo.py:249)
SELECT s.*, ec.level_required
FROM otorisasi.submission s LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
WHERE s.id = $1 FOR UPDATE OF s;

-- B5.b  (repo.py:282) cegah satu orang menyetujui >1 level pada putaran yang sama
SELECT 1 FROM otorisasi.approval_log l JOIN otorisasi.submission s ON s.id = l.submission_id
WHERE l.submission_id = $1 AND l.status = 'APPROVED'
  AND UPPER(TRIM(l.authorizer_id)) = UPPER(TRIM($2))
  AND l.logged_at >= COALESCE(s.submitted_at, CAST('-infinity' AS timestamptz))
LIMIT 1;

-- B5.c  (repo.py:267)
INSERT INTO otorisasi.approval_log (submission_id, level, authorizer_id, status, notes)
VALUES ($1, $2, $3, $4, $5) RETURNING id;

-- B5.d  (repo.py:303) PENDING → PROCESSING; bersihkan dispatch_error lama
UPDATE otorisasi.submission
SET status = $3, updated_at = NOW(), dispatch_error = CASE WHEN $4 THEN NULL ELSE dispatch_error END
WHERE id = $1 AND status = $2 RETURNING id;          -- $3='PROCESSING', $4=true

-- B5.e  (repo.py:331) tanpa dispatcher
UPDATE otorisasi.submission SET status = 'AUTHORIZED', updated_at = NOW()
WHERE id = $1 AND status = $2 RETURNING id;          -- $2='PENDING'

-- B5.f  (repo.py:319) naik level (multi-level)
UPDATE otorisasi.submission SET level_current = $2 + 1, updated_at = NOW()
WHERE id = $1 AND status = 'PENDING' AND level_current = $2 RETURNING id;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `approval_log.submission_id` | id | path |
| `approval_log.level` | `submission.level_current` (default 1 bila 0/NULL) | `int(sub['level_current'] or 1)` |
| `approval_log.authorizer_id` | user approver | session BFF (`authorizer_id`) |
| `approval_log.status` | `'APPROVED'` | konstanta |
| `approval_log.notes` | `ApproveIn.notes` | body (FE mengirim `null`) |
| `approval_log.logged_at` | `now()` | default DDL |
| `submission.level_required` (dibaca) | `otorisasi.entity_config.level_required` | JOIN; baris config tak ada → NULL → dianggap 1 |

**Bulk approve** (`service.bulk_approve`, `service.py:359`; `router.py:247`): `_split_scope` memisah id di luar cabang (`submission_ids_in_scope` →
hasil `{'error': 'Submission tidak ditemukan'}`), lalu `start_approve` dipanggil **berurutan satu per satu** (masing-masing transaksi sendiri; `_dedupe(ids)`),
`HTTPException` ditangkap menjadi `{'id', 'error', 'needs_dispatch': False}`; setiap `needs_dispatch=True` dijadwalkan `execute_dispatch`. Respons dibersihkan ke
`[{id, status, error?}]`.

```sql
-- submission_ids_in_scope (repo.py:46)
SELECT id FROM otorisasi.submission WHERE id = ANY(CAST($1 AS INTEGER[])) AND branch_code = $2;
```

> Output: +1 `approval_log`; `submission.status` = `PROCESSING` (dispatcher ada & level terpenuhi), `AUTHORIZED` (tanpa dispatcher), atau tetap `PENDING` (`level_current`+1).
> Respons HTTP: `{id, status}` (< 1 dtk — dispatcher berjalan setelah respons dikirim).

<a id="cell-b6"></a>
### Cell B6 · Dispatch (`execute_dispatch`, finalize, revert)

> 🧭 Tahap: DISPATCH · Dari: [B5](#cell-b5) (BackgroundTask) atau [B3](#cell-b3) (bypass, sinkron) · Lanjut: [B11](#cell-b11)

Dispatcher = fungsi `async fn(payload, user_id, branch_code) -> int` terdaftar di `_DISPATCHERS` ([B10](#cell-b10)); memakai pool/transaksinya **sendiri** (bukan transaksi submission),
sehingga penanda idempotensi ditulis **sebelum** dispatcher dipanggil. `user_id` = `submission.submitted_by` (maker), `branch_code` = `submission.branch_code`.

```python
# service.execute_dispatch (service.py:288-332) — BackgroundTask
sub = get_submission(id)
if not sub or sub.status != 'PROCESSING': return                                  # dilewati
if sub.dispatched_at or sub.result_entity_id is not None or sub.dispatch_error.startswith('DISPATCHED_OK'):
    await _finalize_after_dispatch(id, sub.result_entity_id); return              # sudah terbukti didispatch → hanya finalisasi
if sub.dispatch_started_at is not None: return                                    # pernah dimulai, hasil tak diketahui → TIDAK diulang
if not sql("B6.claim", id): return                                                # klaim atomik gagal → dilewati
try:
    result_entity_id = await _DISPATCHERS[entity_type](payload=payload, user_id=submitted_by, branch_code=branch_code)   # tulis tabel target (01–13)
except Exception as exc:
    sql("B6.revert", id, 'PENDING', safe_error(exc)[:500]); return                # transaksi dispatcher ter-rollback → kembali PENDING (boleh di-approve ulang)
await _finalize_after_dispatch(id, result_entity_id)

# _finalize_after_dispatch (service.py:261): coba B6.finalize hingga 3× (jeda 0.5 dtk)
for attempt in range(3):
    try:
        if sql("B6.finalize", id, result_entity_id): return
        log.warning('tidak ada baris PROCESSING/PENDING'); return                 # 0 baris: sudah AUTHORIZED / status lain
    except Exception: sleep(0.5)
sql("B6.mark", id, result_entity_id, f'DISPATCHED_OK: transaksi tercatat (id={result_entity_id}), finalisasi gagal: {ExcName}')   # tetap PROCESSING → sweeper → AUTHORIZED
```

```sql
-- B6.claim  klaim hak menjalankan dispatcher (repo.py:359) — sekali seumur submission
UPDATE otorisasi.submission SET dispatch_started_at = NOW(), updated_at = NOW()
WHERE id = $1 AND status = 'PROCESSING' AND dispatch_started_at IS NULL AND dispatched_at IS NULL
RETURNING id;

-- B6.finalize  sukses → AUTHORIZED (repo.py:389); juga menerima PENDING (sweeper sempat me-reset saat dispatcher masih berjalan)
UPDATE otorisasi.submission
SET status = 'AUTHORIZED', result_entity_id = COALESCE($2, result_entity_id),
    dispatched_at = COALESCE(dispatched_at, NOW()), dispatch_error = NULL, updated_at = NOW()
WHERE id = $1 AND status IN ('PROCESSING', 'PENDING') RETURNING id;

-- B6.mark  dispatcher sukses tapi finalisasi gagal (repo.py:407)
UPDATE otorisasi.submission
SET result_entity_id = COALESCE($2, result_entity_id), dispatched_at = COALESCE(dispatched_at, NOW()),
    dispatch_error = $3, updated_at = NOW()
WHERE id = $1 AND status = 'PROCESSING';              -- $3 dipotong 500 karakter

-- B6.revert  dispatcher gagal (repo.py:424) — lepas klaim; hanya bila belum tercatat didispatch
UPDATE otorisasi.submission
SET status = $2, dispatch_error = $3, dispatch_started_at = NULL, updated_at = NOW()
WHERE id = $1 AND status = 'PROCESSING' AND dispatched_at IS NULL RETURNING id;
-- $2 = 'PENDING' (jalur approve) | 'DRAFT' (jalur bypass);  $3 = safe_error(exc)[:500] | NULL
```

| Kolom `submission` | Diisi oleh | Nilai |
|---|---|---|
| `dispatch_started_at` | B3.c / B6.claim | `NOW()` tepat sebelum dispatcher |
| `dispatched_at` | B6.finalize / B6.mark | `COALESCE(dispatched_at, NOW())` |
| `result_entity_id` | B6.finalize / B6.mark | nilai balik dispatcher (`int`; bisa `NULL` bila dispatcher tidak mengembalikan id) |
| `dispatch_error` | B6.revert / B6.mark / B8 | pesan error aman (`safe_error`), `DISPATCHED_OK: …`, atau `PERLU_CEK_MANUAL: …`; di-NULL-kan oleh B5.d, B6.finalize |
| `status` | B5.d, B6.finalize, B6.revert | PROCESSING → AUTHORIZED / PENDING / DRAFT |

Idempotensi & batas transaksi: tidak ada transaksi DB tunggal yang membungkus "dispatcher + finalisasi". Desain **fail-closed** — setiap kegagalan di tengah berakhir di
`PERLU_CEK_MANUAL` ([B8](#cell-b8)), bukan posting ganda. Untuk penjelasan isi dispatcher (INSERT/UPDATE tabel target) lihat dokumen entity masing-masing.

<a id="cell-b7"></a>
### Cell B7 · Reject (single & bulk)

> 🧭 Tahap: APPROVE · Dari: [B3](#cell-b3)/[B4](#cell-b4) · Lanjut: revisi di [B3](#cell-b3) (`update-and-submit`) / [B4](#cell-b4)

```python
# service.reject (service.py:335)   — router.py:227 (scope → 404)
async with repo.transaction() as conn:
    sub = sql("B5.a", id)                                  # FOR UPDATE
    if not sub: tolak(404, 'Submission tidak ditemukan')
    _assert_may_decide(sub, deny_entity_types, allow_entity_types)       # 403
    if sub.status != 'PENDING': tolak(409, f"Submission sudah diproses (status '{status}')")
    sql("B5.c", id, sub.level_current, authorizer_id, 'REJECTED', notes)
    if not sql("B5.d", id, 'PENDING', 'REJECTED'): tolak(409, 'Submission sudah diproses')   # clear_dispatch_error=False
return {id, status:'REJECTED'}
```

> Berbeda dari approve: **tidak ada** cek maker ≠ checker pada reject (pembuat boleh menolak submission sendiri). Bulk reject (`service.bulk_reject:377`) memanggil `reject` berurutan;
> kegagalan per id → `{id, error}`. Setelah `REJECTED`, pemilik bisa: revisi via `PUT /save-and-submit/{id}` ([B3](#cell-b3)), `PUT /submission/{id}` (jadi `DRAFT`, [B4](#cell-b4)), atau hapus.
> `approval_log` lama tetap; putaran approve baru dihitung sejak `submitted_at` terbaru (B5.b).

<a id="cell-b8"></a>
### Cell B8 · Sweeper submission `PROCESSING` macet

> 🧭 Tahap: DISPATCH · Dari: [B6](#cell-b6) · Lanjut: [B11](#cell-b11)

Dijalankan sekali saat startup lalu tiap `SWEEP_INTERVAL_SECONDS = 300` (`main.py:116-142`: `sweep_once()` → `asyncio.create_task(run_sweeper_forever())`; kegagalan startup tidak menggagalkan app).
Ambang `STALE_PROCESSING_MINUTES = 15` berdasarkan `updated_at`. Tiga `UPDATE` berurutan dalam **satu transaksi** (`repo.sweep_stale_processing`, `repo.py:442`).

```python
# service.sweep_stale_processing (service.py:402)
finalized = sql("B8.a", 15, 'DISPATCHED_OK')      # bukti sudah didispatch        → AUTHORIZED
reset     = sql("B8.b", 15, 'Reset otomatis: PROCESSING > 15 menit (dispatcher tidak selesai)')   # dispatcher belum mulai → PENDING
manual    = sql("B8.c", 15, "PERLU_CEK_MANUAL: dispatcher dimulai tetapi tidak tercatat selesai (> 15 menit). Periksa apakah transaksi sudah terposting.")
```

```sql
-- B8.a  (repo.py:459)
UPDATE otorisasi.submission
SET status = 'AUTHORIZED', dispatch_error = NULL, dispatched_at = COALESCE(dispatched_at, NOW()), updated_at = NOW()
WHERE status = 'PROCESSING' AND updated_at < NOW() - make_interval(mins => $1)
  AND (dispatched_at IS NOT NULL OR result_entity_id IS NOT NULL OR dispatch_error LIKE $2 || '%')
RETURNING id;
-- B8.b  (repo.py:471)
UPDATE otorisasi.submission SET status = 'PENDING', dispatch_error = $2, updated_at = NOW()
WHERE status = 'PROCESSING' AND updated_at < NOW() - make_interval(mins => $1)
  AND dispatch_started_at IS NULL AND dispatched_at IS NULL
RETURNING id;
-- B8.c  (repo.py:481) — updated_at TIDAK diubah; hanya dispatch_error (sekali: IS DISTINCT FROM)
UPDATE otorisasi.submission SET dispatch_error = $2
WHERE status = 'PROCESSING' AND updated_at < NOW() - make_interval(mins => $1)
  AND dispatch_started_at IS NOT NULL AND dispatched_at IS NULL AND dispatch_error IS DISTINCT FROM $2
RETURNING id;
```

| Kondisi baris `PROCESSING` > 15 mnt | Aksi sweeper | Hasil UI |
|---|---|---|
| `dispatched_at` / `result_entity_id` terisi, atau `dispatch_error` berawalan `DISPATCHED_OK` | → `AUTHORIZED`, `dispatch_error=NULL` | "Terotorisasi" |
| `dispatch_started_at` **dan** `dispatched_at` kosong | → `PENDING` + `dispatch_error` "Reset otomatis…" | "Menunggu", boleh di-approve ulang |
| `dispatch_started_at` terisi, `dispatched_at` kosong | tetap `PROCESSING` + `dispatch_error='PERLU_CEK_MANUAL: …'` | badge merah "Perlu cek manual", checkbox nonaktif |

Recovery manual `PERLU_CEK_MANUAL` (satu per satu, setelah memeriksa tabel target; jangan ubah `status`/`updated_at` langsung) — rujukan header `infra/db/migrations/otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql`:

```sql
-- (a) transaksi SUDAH tercatat → sweeper berikutnya → AUTHORIZED
UPDATE otorisasi.submission SET dispatched_at = NOW(), result_entity_id = <id_entitas_hasil>
WHERE id = <submission_id> AND status = 'PROCESSING';
-- (b) transaksi BELUM tercatat → sweeper berikutnya → PENDING (boleh approve ulang)
UPDATE otorisasi.submission SET dispatch_started_at = NULL
WHERE id = <submission_id> AND status = 'PROCESSING' AND dispatched_at IS NULL;
```

> Jangan `UPDATE … SET status='PENDING' WHERE status='PROCESSING'` massal — mengabaikan `dispatch_started_at` dan membuka posting ganda.

<a id="cell-b9"></a>
### Cell B9 · `batch_processing` & sweeper batch upload

> 🧭 Tahap: DISPATCH · Rujukan isi: [09-upload-collection.md](09-upload-collection.md)

Upload batch penghimpunan **tidak** melewati `otorisasi.submission`; statusnya di `transaction.batchupload.authstatus`: `P` pending, `Q` processing, `A` authorized, `F` failed.
`otorisasi.batch_processing` melacak batch `'Q'` (DDL: `batchid int PK`, `started_at`, `heartbeat_at`, `error varchar(500)`).

```python
# POST /api/finance/transaction/upload/fund-collection/batches/{id}/approve  (upload/collection/router.py ≈107-140; api-python)
batch = get_batch_header(id, scope_branch)                         # 404 bila di luar cabang
if norm(batch.uploaduser) and norm(batch.uploaduser) == norm(req.authorized_user):
    tolak(403, 'FORBIDDEN', 'Pembuat batch tidak boleh menyetujui batch sendiri')   # dicek SEBELUM klaim
if not claim_batch_processing(id):                                 # B9.a
    tolak(409, 'ALREADY_APPROVED' / 'ALREADY_PROCESSING')
background_tasks.add_task(approve_batch_background, id, authorized_user, branch_code, uploaduser)
return {batch_id, status: 'PROCESSING'}

# commit.approve_batch_background: approve_batch(); BatchAbortedError → log saja (sweeper sudah menandai F);
#   Exception → set_batch_failed (B9.c)
# approve_batch: per item satu transaksi → lock_batch_for_item (B9.b: batch masih 'Q' + heartbeat); akhir: UPDATE batchupload 'A' + DELETE batch_processing (B9.e)
```

```sql
-- B9.a  klaim atomik (transaction/_shared/repository.py:145) — dalam satu transaksi
UPDATE transaction.batchupload SET authstatus = 'Q'
WHERE batchid = $1 AND COALESCE(authstatus, 'P') IN ('P', 'F') RETURNING batchid;
INSERT INTO otorisasi.batch_processing (batchid, started_at, heartbeat_at, error)
VALUES ($1, NOW(), NOW(), NULL)
ON CONFLICT (batchid) DO UPDATE SET started_at = NOW(), heartbeat_at = NOW(), error = NULL;

-- B9.b  heartbeat per item (repository.py:191)
SELECT authstatus FROM transaction.batchupload WHERE batchid = $1 FOR UPDATE;     -- jika bukan 'Q' → hentikan (BatchAbortedError)
INSERT INTO otorisasi.batch_processing (batchid) VALUES ($1)
ON CONFLICT (batchid) DO UPDATE SET heartbeat_at = NOW();

-- B9.c  gagal (repository.py:175)
UPDATE transaction.batchupload SET authstatus = 'F' WHERE batchid = $1;
INSERT INTO otorisasi.batch_processing (batchid, error) VALUES ($1, $2)
ON CONFLICT (batchid) DO UPDATE SET error = EXCLUDED.error;                       -- $2 = pesan[:500]

-- B9.d  sweeper (repository.py:209) — STALE_BATCH_MINUTES = 30, interval 300 dtk (commit.py:539-560)
INSERT INTO otorisasi.batch_processing (batchid)
SELECT b.batchid FROM transaction.batchupload b WHERE b.authstatus = 'Q' ON CONFLICT (batchid) DO NOTHING;
UPDATE transaction.batchupload b SET authstatus = 'F'
FROM otorisasi.batch_processing bp
WHERE bp.batchid = b.batchid AND b.authstatus = 'Q' AND bp.heartbeat_at < NOW() - make_interval(mins => $1)
RETURNING b.batchid;
UPDATE otorisasi.batch_processing SET error = $2 WHERE batchid = ANY(CAST($1 AS INTEGER[]));

-- B9.e  finalisasi sukses (commit.py:497-508)
UPDATE transaction.batchupload SET authstatus = 'A', authorizeduser = $2, totalrecord = $3, totalamount = $4 WHERE batchid = $1;
DELETE FROM otorisasi.batch_processing WHERE batchid = $1;
```

> Batch `'F'` cukup di-approve ulang dari UI: item yang sudah `'A'` dilewati. Tidak butuh SQL manual.

<a id="cell-b10"></a>
### Cell B10 · Registry `entity_type`

> 🧭 Tahap: Referensi

> ⚠ Daftar di bawah adalah snapshot 2026-12-07. Registry terkini (39 entity zakat) beserta **seluruh SQL tiap dispatcher**
> ada di [katalog dispatcher](../dispatcher/README.md).

**Dispatcher** — `service._register_defaults()` (`service.py:21-93`), dipanggil di `lifespan` (`main.py:122`). Fungsi `create_from_payload` dll. berada di modul berikut:

| `entity_type` | Dispatcher | Dokumen |
|---|---|---|
| `penghimpunan` | `transaction/fund_collection/service.py: create_from_payload` | 01 |
| `penyaluran` | `transaction/fund_distribution/service.py: create_from_payload` | 02 |
| `transaksi_umum` | `transaction/general/service.py: create_from_payload` | 03 |
| `transfer_antar_rekening` | `transaction/inter_account_transfer/service.py: create_from_payload` | 04 |
| `amil_income` | `transaction/amil_income/service.py: create_from_payload` | 05 |
| `amil_expense` | `transaction/amil_expense/service.py: create_from_payload` | 06 |
| `uang_muka` | `transaction/cash_advance/service.py: create_from_payload` | 07 |
| `uang_muka_pengembalian` | `transaction/cash_advance_settlement/service.py: create_from_payload` | 07 |
| `piutang` | `transaction/receivable/service.py: create_from_payload` | 08 |
| `zis_multi_bank_upload` / `zis_multi_bank_delete` | `upload/zis_multi_bank/commit.py: create_from_payload` / `delete_from_payload` | 10 |
| `hc_zis_upload` / `hc_zis_delete` / `hc_zis_update_date` | `upload/hc_zis/commit.py: create_from_payload` / `delete_from_payload` / `update_date_from_payload` | 11 |
| `bank` | `master/bank/service.py: create_from_payload` | 12 |
| `budget_owner` | `master/parameter/service.py: create_from_payload` | 12 |
| `budget_import` / `budget` / `budget_update` / `budget_delete` | `budget/service.py: import_from_payload` / `create_from_payload` / `update_from_payload` / `delete_from_payload` | 13 |
| `donor_individual` / `donor_corporate` | `fundraising/donors/authorization.py: create_individual_from_payload` / `create_corporate_from_payload` | di luar finance |
| `zisam_internal` / `zisam_external` | `fundraising/account_manager/authorization.py` | di luar finance |
| `collection_target` | `fundraising/collection_target/authorization.py: create_collection_target_from_payload` | di luar finance |
| `ga_asset_depreciation` / `ga_asset_mutation` | `generalaffair/assets/authorization.py: dispatch_depreciation` / `dispatch_mutation` | di luar finance |
| `hr_employee` | `hr/employees/authorization.py: dispatch_employee` | di luar finance |
| `hr_payroll_param` / `hr_salary_slip` | `hr/payroll/authorization.py: dispatch_param` / `dispatch_slip` | di luar finance |
| `coa`, `kas`, `upload_penghimpunan` | **tidak ada dispatcher** (komentar `service.py:93`) — approve → `AUTHORIZED` tanpa posting (B5.e) | – |

**Hold guard** (`_HOLD_GUARD_PROVIDERS`, `service.py:104-123`; entity ini juga **tidak pernah bypass limit**): `budget_update`, `budget_delete` (`finance/budget/service:hold_guard`),
`donor_individual`, `donor_corporate`, `zisam_internal`, `zisam_external`, `collection_target`, `ga_asset_depreciation`, `ga_asset_mutation`, `hr_employee`, `hr_payroll_param`, `hr_salary_slip`.

**Extractor limit** (`ENTITY_AMOUNT_EXTRACTOR`, `service.py:499-517`): lihat [B3.1](#cell-b3). **Menu BFF** `_ENTITY_MENU` (`monitoring.py:16-41`): `penghimpunan`→`finance.transactions.fund_collection`,
`penyaluran`→`finance.transactions.fund_distribution`, `upload_penghimpunan`→`finance.upload.collection`, `coa`→`finance.coa`, `kas`→`finance.cash`, `bank`→`finance.bank`,
`transaksi_umum`→`finance.transactions.general`, `budget_owner`→`finance.parameter.budget_owner`, plus entity non-finance (donor, zisam, collection_target, ga_*, hr_*).
**Approver bergate** (`_ENTITY_APPROVER_MENU`, `monitoring.py:60-75`): donor_*/zisam_* → `fundraising.approval.master`; `collection_target` → `fundraising.approval.target`; `ga_asset_*` → `generalaffair.approval.asset`;
`hr_employee` → `hr.approval.employee`; `hr_payroll_param` → `hr.approval.payroll_param`; `hr_salary_slip` → `hr.approval.salary_slip`. Cermin FE: `types/authorization.ts: ENTITY_APPROVER_MENU` (tidak memuat `hr_employee`).

`otorisasi.entity_config` (DDL: `entity_type` PK, `module`, `level_required int default 1`, `label`, `menu_key`) pada DB dev saat dokumen ini ditulis berisi 28 baris (semua `level_required=1`); entity berikut **tidak punya baris**:
`transfer_antar_rekening`, `budget`, `budget_import`, `budget_update`, `budget_delete` — lihat [Catatan C-3](#catatan-review).

<a id="cell-b11"></a>
### Cell B11 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3–B8

| Kondisi | HTTP / kode (api-python → BFF) | Status submission | Data DB |
|---|---|---|---|
| `entity_type` tak ada di `entity_config` | 400 `ERROR` "entity_type '…' tidak dikenal" | – (tidak dibuat) | – |
| `entity_type` tak ada di `_ENTITY_MENU` (endpoint generik) | 403 `MENU_DENIED` "entity_type tidak diizinkan" (BFF) | – | – |
| Hold guard menolak (objek sudah punya submission PENDING/PROCESSING) | 409 (dari guard) | – (guard membungkus `create_submission`; exception terjadi sebelum INSERT) | – |
| Dalam limit, dispatcher sukses | 200 `{status:'AUTHORIZED', bypassed_auth:true, transaction_id}` | AUTHORIZED | tabel target + submission + approval_log `SYSTEM_AUTO` |
| Dalam limit, dispatcher exception | error dispatcher (mis. 4xx/5xx) | **DRAFT** (`dispatch_started_at=NULL`, `dispatch_error=NULL`) | submission DRAFT tertinggal; tabel target rollback |
| Di atas limit / tanpa limit / hold-guarded | 200 `{status:'PENDING', bypassed_auth:false}` | PENDING | submission (`level_current=1`, `submitted_at`) |
| Approve: status ≠ PENDING | 409 `Submission sudah diproses (status 'X')` | tetap | – |
| Approve: maker = checker | 403 `Pembuat submission tidak boleh mengotorisasi submission sendiri` | PENDING | – |
| Approve: sudah menyetujui level sebelumnya | 403 `Anda sudah menyetujui level sebelumnya pada submission ini` | PENDING | – |
| Approve: bukan wewenang entity | 403 `Anda tidak berwenang mengotorisasi jenis submission ini` | – | – |
| Approve: di luar cabang (`scope_branch`) | 404 `NOT_FOUND` "Submission tidak ditemukan" | – | – |
| Approve sukses, ada dispatcher | 200 `{id, status:'PROCESSING'}` | PROCESSING → (BG) AUTHORIZED | +approval_log APPROVED |
| Approve level < required | 200 `{status:'PENDING'}` (router hanya mengirim id+status) | PENDING (`level_current`+1) | +approval_log |
| Dispatcher gagal (BG) | tidak ada respons (BG) | PENDING + `dispatch_error` | tabel target rollback; klaim dilepas |
| Dispatcher sukses, finalisasi gagal 3× | – | PROCESSING + `DISPATCHED_OK…` | tabel target terisi |
| Dispatcher dimulai, proses mati | – | PROCESSING → `PERLU_CEK_MANUAL` (B8) | tabel target mungkin terisi |
| Reject sukses | 200 `{id, status:'REJECTED'}` | REJECTED | +approval_log REJECTED |
| Edit/Delete bukan pemilik | 403 `FORBIDDEN` "Bukan submission Anda" | – | – |
| Edit/Delete status salah | 400 `INVALID_STATUS` | – | – |
| Kondisi balapan edit/delete/submit | 409 `INVALID_STATUS` "Status submission sudah berubah" | – | – |
| Filter `status` di luar allowlist | 422 `VALIDATION_ERROR` "Status tidak valid" | – | – |

---

<a id="matriks"></a>
## Matriks skenario → data terbentuk

| # | Skenario | `submission` | `approval_log` | Tabel target | Catatan |
|---|---|---|---|---|---|
| 1 | save-and-submit, 0 < total ≤ limit, entity tidak hold-guarded, dispatcher OK | 1 baris I → U(PROCESSING) → U(AUTHORIZED) | 1 (level 0, `SYSTEM_AUTO`) | terisi (sinkron) | `submitted_at` NULL |
| 2 | idem, dispatcher exception | 1 baris I → U(PROCESSING) → U(DRAFT) | 0 | rollback | baris DRAFT tertinggal |
| 3 | save-and-submit, total > limit atau limit 0 / entity tanpa kode limit / total tak terhitung | 1 baris I → U(PENDING, level 1) | 0 | – | masuk antrian Otorisasi |
| 4 | save-and-submit entity hold-guarded (limit tidak berlaku) | idem #3 | 0 | – | guard memberi 409 bila ada submission lain |
| 5 | approve, `level_required=1`, dispatcher OK | U(PROCESSING) → U(AUTHORIZED) | +1 (level = `level_current`) | terisi (BG) | respons < 1 dtk |
| 6 | approve, `level_required=1`, dispatcher gagal | U(PROCESSING) → U(PENDING + error) | +1 (tetap tercatat) | rollback | approve ulang menambah log lagi |
| 7 | approve multi-level (`level_required>1`) level < required | U(`level_current`+1) | +1 | – | orang sama tak boleh dua level (B5.b) |
| 8 | approve entity tanpa dispatcher (`coa`,`kas`,`upload_penghimpunan`) | U(AUTHORIZED) | +1 | **tidak ada** | – |
| 9 | reject | U(REJECTED) | +1 (REJECTED) | – | revisi → #1/#3 |
| 10 | bulk approve N id | per id seperti #5/#6/#7 | +1 per id sukses | per id | kegagalan per id tidak membatalkan yang lain |
| 11 | PROCESSING macet, belum dimulai | U(PENDING + error) | – | – | sweeper |
| 12 | PROCESSING macet, sudah didispatch | U(AUTHORIZED) | – | sudah terisi | sweeper |
| 13 | PROCESSING macet, sudah dimulai | `dispatch_error='PERLU_CEK_MANUAL…'` | – | tidak pasti | recovery manual |
| 14 | upload batch approve | – | – | `batchupload` P/F→Q→A/F | `batch_processing` I/U/D (B9) |

---

<a id="keterlacakan"></a>
## Keterlacakan

| Langkah | Cell | `file:baris` (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & menu key FE | A1 | `web-vue/src/modules/finance/routes.ts:495-505`; `shared/constants/menu-keys.ts:55-56` | – |
| Muat daftar & auto-refresh | A2/A3 | `AuthorizationView.vue:262-316` | B4.e |
| Approve/Tolak (drawer, bulk) | A4 | `SubmissionDetailDrawer.vue:55-84`; `AuthorizationView.vue:328-362` | B5.*, B7 |
| Gate menu/cabang BFF | B1 | `bff-api/app/modules/finance/monitoring.py:141-248` | – |
| BFF save-and-submit / approve | B1 | `monitoring.py:622-637`, `:306-321` | – |
| Skema input | B2 | `api-python/.../authorization/schema.py:1-41` | – |
| save-and-submit | B3 | `service.py:587-599`, `router.py:305` | B3.a, B3.b |
| Limit & total | B3.1 | `service.py:433-537`; `repo.py:217` | B3.1 |
| Hold guard | B3.2 | `service.py:104-135` | – |
| Bypass / PENDING | B3.3 | `service.py:540-584`; `repo.py:343, 117, 67` | B3.c–e |
| update-and-submit | B3 | `service.py:602-622`; `repo.py:374` | B3.f |
| Draft/submit/edit/hapus | B4 | `router.py:59-132`; `service.py:138-167`; `repo.py:67-114` | B4.a–e |
| Approve (lock, gate, level) | B5 | `service.py:192-251`; `repo.py:249-340` | B5.a–f |
| Bulk approve | B5 | `service.py:359-374`; `router.py:247-278`; `repo.py:46` | – |
| Dispatch & finalize | B6 | `service.py:261-332`; `repo.py:359-439` | B6.* |
| Reject | B7 | `service.py:335-352`, `377-391` | B5.a/c/d |
| Sweeper | B8 | `service.py:394-430`; `repo.py:442-495`; `main.py:116-142` | B8.a–c |
| Batch upload | B9 | `transaction/_shared/repository.py:145-241`; `_shared/commit.py:497-560`; `upload/collection/router.py:107-140` | B9.a–e |
| Registry | B10 | `service.py:21-123`; `monitoring.py:16-75` | – |

---

<a id="catatan-review"></a>
## Catatan review

| # | Temuan | Rujukan |
|---|---|---|
| ⚠ C-1 | **Validasi bisnis payload baru terjadi di dispatcher**, bukan di `save_and_submit` (hanya `entity_config` + hold guard). Untuk entity tanpa pre-validasi, payload invalid baru ketahuan saat supervisor approve → submission kembali `PENDING` + `dispatch_error` (atau error ke maker bila bypass). | `service.py:587-599`, `:322-331` |
| ⚠ C-2 | **Kegagalan dispatcher di jalur bypass meninggalkan baris `DRAFT` yatim** (`revert_processing(..., 'DRAFT')` lalu `raise`). Setiap percobaan ulang user membuat baris baru; baris DRAFT tanpa `submitted_at` tidak tampil di Riwayat bila filter tanggal aktif. | `service.py:559-568`; `repo.py:424` |
| ⚠ C-3 | `entity_config` DB dev tidak memuat `transfer_antar_rekening`, `budget`, `budget_import`, `budget_update`, `budget_delete`, padahal dispatcher-nya terdaftar → `save_and_submit` ditolak 400 "entity_type … tidak dikenal" bila seed belum diterapkan. `zis_multi_bank_*` memakai `menu_key` lama `keuangan.monitoring.otorisasi`. Verifikasi seed di DB produksi. (dibaca read-only dari `otorisasi.entity_config`) | `service.py:142-144, 592-594`; migrasi `otorisasi/004` |
| ⚠ C-4 | Kode limit `KK` (uang_muka) di `ENTITY_TRANSACTION_CODE` tidak ada dengan `jenis_limit` terisi di `transaction.transactiontype` DB dev (daftar kode ber-limit: CA, CAP, …, SD001, … — tanpa `KK`) → limit `uang_muka` selalu 0 → tidak pernah bypass. Entity `transaksi_umum` (GT), `amil_expense` (CO), `transfer_antar_rekening` (TI), `uang_muka_pengembalian` tidak punya mapping → selalu PENDING walau kodenya ada. Perlu konfirmasi apakah disengaja. | `service.py:433-441`; `repo.py:217-231` |
| ⚠ C-5 | Entity tanpa dispatcher (`coa`, `kas`, `upload_penghimpunan`) yang masih ber-baris `entity_config`: approve → `AUTHORIZED` **tanpa efek apa pun** (`authorize_tx`). | `service.py:245-247`, `:93` |
| ⚠ C-6 | `reject` tidak mengecek maker ≠ checker (approve mengecek). Perbandingan pemilik di `PUT/DELETE/submit` memakai `!=` exact (tanpa UPPER), sedangkan approve memakai `UPPER(TRIM())`; aman selama BFF selalu mengirim user_id seragam (UPPERCASE). | `service.py:214` vs `:155, 609`; `router.py:93, 111` |
| ⚠ C-7 | FE: error 403/404/409 dari approve/reject ditampilkan sebagai toast generik ("Otorisasi gagal"); bulk reject tidak memeriksa elemen `error` pada respons (toast "N submission ditolak" walau ada yang gagal). Bulk approve/reject mengembalikan HTTP 200 meski sebagian gagal. | `SubmissionDetailDrawer.vue:55-84`; `AuthorizationView.vue:348-362`; `router.py:278, 296` |
| ⚠ C-8 | Filter tanggal list memakai `submitted_at`; draft (belum pernah disubmit) tersaring habis. Daftar `entityTypes` di FE Otorisasi (12) dan Riwayat (8) hanya subset — banyak entity (amil_income, uang_muka, piutang, budget_*, donor_*) tak bisa difilter per jenis lewat dropdown. `SubmissionHistoryView.summaryText` hanya menangani 8 entity (selebihnya "—"). | `repo.py:170-171`; `AuthorizationView.vue:50-64`; `SubmissionHistoryView.vue:41-50, 118-140` |
| ⚠ C-9 | Tidak ada transaksi DB yang membungkus dispatcher + finalisasi; kegagalan di antaranya berakhir `PERLU_CEK_MANUAL` (fail-closed, perlu tindakan manusia). `dispatch_started_at` sekali terisi tidak dilepas kecuali `revert_processing` (exception dispatcher) — proses mati saat dispatcher berjalan selalu butuh cek manual. | `service.py:315-320`; migrasi `otorisasi/006` |
| ⚠ C-10 | Entity di `_ENTITY_MENU` BFF hanya 9 finance + non-finance; `transfer_antar_rekening`, `uang_muka*`, `piutang`, `amil_*`, `zis_multi_bank_*`, `hc_zis_*`, `budget*` tidak ada → inputer-nya tidak bisa membuka `GET /submission/{id}` / `my-submissions` per entity (403 `MENU_DENIED`) kecuali memegang `finance.monitoring.authorization:view`. | `monitoring.py:16-41, 494-533` |
| ⚠ C-11 | Ketika `level_required` lebih dari 1, `approve` level < required tetap mengembalikan 200 dengan `status:'PENDING'`; FE menampilkan toast "Submission diotorisasi" tanpa membedakan. Semua baris `entity_config` dev bernilai `level_required=1`, jadi jalur multi-level belum teruji di data nyata. | `service.py:249-251`; `SubmissionDetailDrawer.vue:61` |
