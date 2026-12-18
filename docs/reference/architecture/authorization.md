# Otorisasi (Maker-Checker) — Arsitektur & Referensi Kondisional

Dokumen ini mendeskripsikan **implementasi aktual** modul otorisasi per 2026-12-18 (branch `feat/authz-doc`,
basis commit `7d579581`) — portal **zakat** sebagai acuan, portal **wakaf** di §10. Seluruh klaim bersumber
dari kode/seed (format `file:baris`). Dokumen ini **tidak mengubah kode**; ketidakkonsistenan dicatat di §12.

Terkait: ADR [0001](../../adr/0001-otorisasi-wakaf-port-generik.md) (wakaf, core generik) ·
[0002](../../adr/0002-otorisasi-fund-master-data.md) (fund) · [0003](../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md) (HR/GA) ·
[0004](../../adr/0004-otorisasi-generalaffair-asset.md) (aset) · [0005](../../adr/0005-upload-zis-non-routine.md) (upload ZIS non-rutin) ·
[rbac-permission-model.md](rbac-permission-model.md) · [architecture.md](architecture.md).

Singkatan path: **BFF** = `apps_zakat/bff-api/app/modules/finance/monitoring.py`;
**SVC/ROUTER/REPO/DISP** = `apps_zakat/api-python/app/modules/finance/monitoring/authorization/{service,router,repo,display}.py`;
**FE-T** = `apps_zakat/web-vue/src/types/authorization.ts`; **FE-P** = `apps_zakat/web-vue/src/modules/finance/components/authorization/payload/`.

---

## 1. Ringkasan

Transaksi keuangan dan master data sensitif tidak langsung ditulis ke tabel target. Maker mengirim
payload ke `otorisasi.submission`; checker (supervisor) menyetujui/menolak; baru setelah disetujui
**dispatcher** per `entity_type` menulis ke tabel target. Ada dua jalur masuk yang sama-sama berujung di
`service.save_and_submit` (SVC:722): (a) endpoint generik BFF `POST /api/finance/monitoring/authorization/save-and-submit/`
(BFF:677) yang menggerbang akses lewat `_ENTITY_MENU`, dan (b) endpoint modul (penghimpunan→amil, uang muka, piutang, upload ZIS,
anggaran, HR, periode akuntansi, …) yang menggerbang lewat menu modulnya sendiri lalu memanggil `save_and_submit` langsung. Setelah
submit, **limit nominal per user** (`enterprise.limittransaksi`) menentukan: total ≤ limit → langsung `AUTHORIZED` (bypass,
dispatcher dipanggil sinkron, approver tercatat `SYSTEM_AUTO`); selain itu → `PENDING`. Approve oleh checker
tidak memblokir: status → `PROCESSING`, dispatcher jalan di FastAPI `BackgroundTask`, lalu `AUTHORIZED`
atau kembali `PENDING` + `dispatch_error`. Sweeper (startup + tiap 5 menit) membereskan `PROCESSING` yang macet tanpa
pernah membuka peluang posting ganda. Hak lihat/putuskan per entity ditegakkan **tiga lapis**: BFF (menu + gate approver per
entity), api-python (allow/deny list + scope cabang + maker≠checker di dalam transaksi `FOR UPDATE`), dan FE
(hanya menyembunyikan aksi yang pasti ditolak).

---

## 2. Alur end-to-end

```mermaid
sequenceDiagram
  actor Maker
  actor Checker
  participant FE as web-vue
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz (otorisasi.*)
  participant D as Dispatcher entity

  Note over Maker,D: A. Submit (maker)
  Maker->>FE: isi form, klik Submit
  FE->>BFF: POST /authorization/save-and-submit/ (atau endpoint modul)
  Note over BFF: _check_dynamic_menu(entity_type, aksi dari payload.action)<br/>_enforce_global_only, resolve_branch, user_id dari session
  BFF->>API: POST save-and-submit?user_id&branch_code
  API->>DB: SELECT entity_config (400 bila tidak ada)
  API->>DB: get_user_limit(user, ENTITY_TRANSACTION_CODE)
  API->>API: _attach_display (isi payload._display dari server)
  API->>DB: _submit_guard (hold) lalu INSERT submission DRAFT
  alt total valid, 0 lt total le limit, bukan entity ber-hold
    API->>DB: claim DRAFT ke PROCESSING (dispatch_started_at)
    API->>D: dispatcher(payload, user_id, branch_code)
    D-->>API: result_entity_id
    API->>DB: approval_log level 0 SYSTEM_AUTO "Dalam limit"
    API->>DB: finalize ke AUTHORIZED (result_entity_id, dispatched_at)
    API-->>FE: status AUTHORIZED, bypassed_auth true
  else total di atas limit / tanpa limit / ber-hold / total tidak bisa dihitung
    API->>DB: submit_submission DRAFT ke PENDING (level_current=1)
    API-->>FE: status PENDING
  end

  Note over Maker,D: B. Approve (checker)
  Checker->>FE: halaman Otorisasi, centang atau Lihat Detail, Otorisasi
  FE->>BFF: POST /submission/{id}/approve
  Note over BFF: _require_decider, _decision_scope menghasilkan deny atau allow_entity_type, branch_scope
  BFF->>API: POST approve?authorizer_id&deny/allow_entity_type&scope_branch
  API->>DB: BEGIN, SELECT FOR UPDATE submission
  API->>API: gate entity, status PENDING, maker bukan checker, belum didispatch, 1 approval per putaran
  API->>DB: INSERT approval_log APPROVED
  alt level_current lt level_required
    API->>DB: level_current + 1 (tetap PENDING)
  else level terakhir dan dispatcher terdaftar
    API->>DB: PENDING ke PROCESSING, COMMIT
    API-->>FE: status PROCESSING (kurang dari 1 detik)
    API--)D: BackgroundTask execute_dispatch
    API->>DB: claim_dispatch (dispatch_started_at), sekali seumur submission
    D-->>API: result_entity_id
    API->>DB: finalize AUTHORIZED (retry 3x, gagal ditandai DISPATCHED_OK)
  else dispatcher melempar exception
    API->>DB: revert_processing ke PENDING + dispatch_error (maks 500)
  else entity TIDAK punya dispatcher (fail-closed sejak 2026-12-18)
    API-->>BFF: 422, tidak ada log/transisi — submission tetap PENDING (hanya bisa ditolak)
  end
  FE->>BFF: auto-refresh 5 detik selama ada PROCESSING aktif
```

### Dua jalur submit, satu mesin

| Jalur | Endpoint BFF | Gerbang menu | Dipakai oleh |
|---|---|---|---|
| Generik | `POST /api/finance/monitoring/authorization/save-and-submit/` (BFF:677), `PUT …/{id}` untuk revisi REJECTED (BFF:696) | `_ENTITY_MENU[entity_type]` + aksi dari `payload.action` (BFF:192) | FE langsung: `bank`, `coa`, `kas`, `penghimpunan`, `penyaluran`, `transaksi_umum`, `budget_owner`, … |
| Modul | Route modul (mis. `…/amil-income/save-and-submit`, `…/fundraising/donors`, `…/hr/employees`, `…/accounting_period`, `…/closing`) | `require_menu` modul itu sendiri; BFF **whitelist field** payload | amil, uang muka, piutang, transfer, upload ZIS, anggaran, donor, zisam, target, GA aset, HR, periode akuntansi, tutup buku |
| DRAFT manual | `POST /submission/` (BFF:452) → `…/{id}/submit` (BFF:647) | `_ENTITY_MENU` + `_DIRECT_BLOCKED` menolak entity berpayload server-computed (BFF:444-449) | Hanya `upload_penghimpunan` (`UploadCollectionView.vue:99`) — lihat §12 |

Semua jalur memanggil fungsi yang sama di SVC (`save_draft` L237, `submit_for_auth` L251, `save_and_submit` L722,
`update_and_submit` L738), sehingga limit, hold guard, display-resolver, dan dispatcher berlaku seragam.

---

## 3. State machine status

Kolom `otorisasi.submission.status` ∈ `DRAFT | PENDING | PROCESSING | AUTHORIZED | REJECTED`
(CHECK diperluas di `otorisasi/005_add_processing_status.sql`; allowlist filter list di ROUTER:137).
`PERLU_CEK_MANUAL` **bukan status**, melainkan penanda awalan di `dispatch_error` pada baris `PROCESSING` (SVC:504).

```mermaid
stateDiagram-v2
  [*] --> DRAFT: save_draft / save_and_submit (INSERT)
  DRAFT --> PROCESSING: bypass limit (claim_for_bypass_dispatch)
  DRAFT --> PENDING: submit (di atas limit / tanpa limit / ber-hold)
  DRAFT --> [*]: delete (pemilik)
  PENDING --> PENDING: approve level < level_required (level_current+1)
  PENDING --> PROCESSING: approve level terakhir + dispatcher ada
  PENDING --> REJECTED: reject (checker)
  REJECTED --> DRAFT: update_and_submit / PUT submission (payload direvisi)
  DRAFT --> PENDING: update_and_submit selesai (di atas limit)
  REJECTED --> [*]: delete (pemilik)
  PROCESSING --> AUTHORIZED: dispatcher sukses, finalize_authorized
  PROCESSING --> PENDING: dispatcher exception (revert_processing, dispatch_error terisi)
  PROCESSING --> DRAFT: dispatcher exception pada jalur bypass (revert ke DRAFT)
  PROCESSING --> AUTHORIZED: sweeper, ada bukti dispatched (dispatched_at / result_entity_id / DISPATCHED_OK)
  PROCESSING --> PENDING: sweeper, dispatch_started_at kosong (belum pernah mulai)
  PROCESSING --> PERLU_CEK_MANUAL: sweeper, dispatch_started_at terisi tanpa bukti selesai
  PERLU_CEK_MANUAL --> AUTHORIZED: operator isi dispatched_at, sweeper berikutnya
  PERLU_CEK_MANUAL --> PENDING: operator kosongkan dispatch_started_at, sweeper berikutnya
  AUTHORIZED --> [*]
```

Kunci integritas (semua di REPO):

| Mekanisme | Lokasi | Fungsi |
|---|---|---|
| `SELECT … FOR UPDATE` + UPDATE bersyarat | REPO:249 `lock_submission`, REPO:303 `transition_status` | Approve ganda/bersamaan → hanya satu lolos, sisanya 409 |
| Klaim dispatch sekali seumur submission | REPO:359 `claim_dispatch`, REPO:343 `claim_for_bypass_dispatch` | `dispatch_started_at` atomik sebelum dispatcher; run kedua tidak mengulang (S14) |
| Finalisasi selalu menuju AUTHORIZED | SVC:362 `_finalize_after_dispatch`, REPO:389/407 | Dispatcher sukses tidak pernah kembali PENDING (cegah posting ganda); gagal finalisasi → penanda `DISPATCHED_OK` untuk sweeper |
| Sweeper | REPO:442 `sweep_stale_processing`; SVC:500-535; `main.py:126-145` | Startup + tiap 300 dtk; ambang 15 menit dari `updated_at` |
| `safe_error` | SVC:435 | Pesan exception dispatcher tidak bocor mentah ke `dispatch_error` |

Tabel (migrasi `infra/db/migrations/otorisasi/`): `001` schema · `002` `submission` · `003` `approval_log` (FK CASCADE) ·
`004` `entity_config` (`entity_type` PK, `module`, `level_required`, `label`, `menu_key`) · `005` status PROCESSING + `dispatch_error` ·
`006` `dispatched_at`, `dispatch_started_at`, `otorisasi.batch_processing` (heartbeat sweeper batch) · `007`/`008` indeks hold
(anggaran / budget owner). Wakaf melewati `007` (README migrasi).

Recovery manual `PERLU_CEK_MANUAL`: lihat `CLAUDE.md` §"Recovery Manual" — **jangan** reset massal `PROCESSING→PENDING`.

---

## 4. Komponen & file kunci

| Layer | File:baris | Peran |
|---|---|---|
| **FE halaman** | `web-vue/src/modules/finance/views/monitoring/AuthorizationView.vue` — `entityTypes` L53, `rowTotal` L92, `summaryFor` L108, `isSelectable` L284, `hasProcessing`/timer 5 dtk L365-372, `bulkApprove` L396 | Daftar `PENDING`+`PROCESSING`, filter, bulk approve/reject |
| | `…/views/monitoring/SubmissionHistoryView.vue` — `entityTypes` L35, `my-submissions` L86 | Riwayat submission milik sendiri |
| | `…/components/authorization/SubmissionDetailDrawer.vue` — `payloadRenderer` L26, `canDecide` L29, `approve` L61, `reject` L80, blok “tidak berwenang” L398; section inline `upload_penghimpunan`/`zis_multi_bank_delete`/`coa`/`kas`/`bank` | Detail + aksi |
| | `FE-P/index.ts` — `PAYLOAD_RENDERERS` L30, `WIDE_PAYLOAD_ENTITIES` L73; `FE-P/display.ts` (kontrak `_display` v1) | Renderer per entity |
| | `FE-T` — `needsManualCheck` L51, `isActivelyProcessing` L58, `ENTITY_APPROVER_MENU` L74, `canDecideEntity` L96 | Helper gate/status |
| | `routes.ts:526-535`, `menu.ts:143-144`, `menu-keys.ts:62-63` | Route/menu `finance.monitoring.authorization` & `.history` |
| **BFF** | BFF `_ENTITY_MENU` L16-47 · `_ENTITY_APPROVER_MENU` L70-91 · `_GLOBAL_ONLY_ENTITIES` L96 · `_PAYLOAD_ACTION` L140 · `_ENTITY_VIEW_NEEDS_WRITE` L161 · `_check_dynamic_menu` L192 · `_decision_scope` L214 · `_require_decider` L232 · `_hidden_entity_types` L250 · `_visibility` L264 · `_precheck_any` L284 · `_DIRECT_BLOCKED` L444-449 | Gerbang menu/entity/cabang |
| | Route: `list_pending` L309 · `approve` L357 · `reject` L375 · `bulk/approve|reject` L393/410 · `entity-config` L427 · `submission` L452 · `my-submissions` L487 · `get_submission` L547 · `update` L589 · `delete` L623 · `submit` L647 · `save-and-submit` L677/696 · `user-limit` L727 | Proxy ke api-python |
| **api-python** | ROUTER — `list_submissions` L160, `approve` L196 (BackgroundTask), `reject` L228, `bulk/*` L248/282, `entity-config` L300, `save-and-submit` L306/321, `user-limit` L337, scope cabang L39-56 | HTTP |
| | SVC — `_register_defaults` L91-186 · `_HOLD_GUARD_PROVIDERS` L197-221 · `_assert_may_decide` L275 · `start_approve` L293 · `execute_dispatch` L389 · `reject` L440 · `ENTITY_TRANSACTION_CODE` L538 · `ENTITY_AMOUNT_EXTRACTOR` L631 · `_decide_and_finalize` L674 · `_attach_display` L58 | Logika inti |
| | REPO — `get_submission` L26 · `list_submissions` L142 · `get_user_limit` L217 (JOIN `enterprise.limittransaksi` × `transaction.transactiontype`) · transisi L249-440 · sweeper L442 | SQL |
| | DISP — `NAMESPACES` L19 · `_EXTRACTORS` L257 · `register_defaults` L270 | Resolver label `payload._display` |
| | `app/main.py:131` (`_register_defaults()`), `:137-145` (sweeper otorisasi + batch) | Startup |
| **DB** | `otorisasi.submission/approval_log/entity_config/batch_processing`; `isf_auth.menu` + `role_menu_permission` (auth DB) | Data |
| **Seed** | `infra/db/migrations/seed/seed-entity-config-*.sql` (accounting-period, amil-expense, amil-income, budget, budget-import, closing, collection-target, donor, ga-asset, hr-employee, hr-payroll, uang-muka, uang-muka-pengembalian, zisam) · `seed-otorisasi-entity-config.sql` (penghimpunan, penyaluran, upload_penghimpunan, coa, kas, bank, transfer_antar_rekening) · `seed-otorisasi-{hc-zis,zis-multi-bank,zis-non-routine}-config.sql` · `seed-menu-transaksi-umum.sql`, `seed-menu-piutang.sql` (entity_config `transaksi_umum`, `piutang`) · `seed-menu-*` (menu approver + role_menu) | Konfigurasi |

---

## 5. Matriks kondisional

Setiap baris = satu titik keputusan. “Data” = sumber nilai yang dipakai untuk memutuskan.

### 5.1 Siapa boleh apa

| # | Keputusan | Diputuskan di | Data |
|---|---|---|---|
| K1 | **Boleh submit** entity X (generik) | BFF `_check_dynamic_menu` L192 → `require_menu(_ENTITY_MENU[X], action)`; aksi = `_PAYLOAD_ACTION[payload.action]` (`create/add`→`tambah`, `edit/update`→`edit`, `delete`→`hapus`; tak dikenal → `edit`; default `tambah`) BFF:140-156 | `_ENTITY_MENU` (kode) + `role_menu_permission` role session (auth DB) |
| K2 | entity_type tidak ada di `_ENTITY_MENU` | BFF:198-205 → **403 `MENU_DENIED`** (tanpa fallback ke menu monitoring) | `_ENTITY_MENU` |
| K3 | Submit via endpoint **modul** | `require_menu(<menu modul>)` di route modul; BFF whitelist payload & inject identitas (`session_json`) | Menu modul; **tidak** melalui `_ENTITY_MENU` |
| K4 | Submit `hr_payroll_param` | `_payroll_param_menu` BFF:179 — menu per `payload.kind` (`group/item/scheme/variable`); kind tak dikenal → 422; revisi: harus berhak di kind lama **dan** baru (BFF:709-716) | `_PAYROLL_PARAM_KIND_MENU` BFF:171 |
| K5 | Entity **global** (periode akuntansi, tutup buku/backdate) | `_enforce_global_only` BFF:124 → `_can_submit_global`: `branch_access=='all'` **atau** `primary_branch=='001'`, selain itu 403 `BRANCH_DENIED` | session |
| K6 | **Boleh lihat daftar** `/pending/` | `require_menu('finance.monitoring.authorization')` (view, dari method GET) BFF:312 + `_visibility` BFF:264 | role_menu |
| K7 | Entity apa yang tampak di daftar | `_visibility`: pemegang `monitoring:edit` → semua kecuali entity bergate yang `_hidden_entity_types`; non-edit → **hanya** entity bergate yang boleh ia lihat (`include_entity_type`; kosong → daftar kosong tanpa memanggil downstream) BFF:335-344 | `_ENTITY_APPROVER_MENU`, view menu approver/menu entity |
| K8 | Entity bergate **tersembunyi** | `_hidden_entity_types` BFF:250: butuh `view` di menu approver **atau** di menu entity sendiri (PII) | idem |
| K9 | **Boleh approve/reject** (pintu masuk) | `_require_decider` BFF:232: `edit` di salah satu menu approver entity **atau** `monitoring:edit` | role_menu |
| K10 | **Boleh approve entity X** | `_decision_scope` BFF:214 → kirim ke api-python; `_assert_may_decide` SVC:275 menegakkan: pemegang `monitoring:edit` ⇒ `deny_entity_type` = entity bergate yang approver-nya bukan dia; selain itu `allow_entity_type` = hanya entity bergate miliknya (fail-closed, entity tak dikenal ditolak) → 403 | `_ENTITY_APPROVER_MENU` |
| K11 | **Self-approval** | `start_approve` SVC:315: `UPPER(TRIM(submitted_by)) == UPPER(TRIM(authorizer))` → 403. **`reject` tidak memeriksa ini** (SVC:440-457) | `submitted_by` |
| K12 | Satu orang satu level per putaran | SVC:320 → `has_approved_in_current_round_tx` REPO:282 (sejak `submitted_at` terakhir) → 403 | `approval_log` |
| K13 | Multi-level | `level_current` vs `entity_config.level_required` SVC:325-352; `advance_level_tx` REPO:319 | `entity_config` (seluruh baris DB dev = 1) |
| K14 | **Branch scope** by-id | BFF `branch_scope` → `scope_branch` (single-branch=primary; all=tanpa filter) → ROUTER `_out_of_scope` L39 → **404** (tak bocorkan keberadaan); bulk: `_split_scope` L46 | session `branch_access`, `primary_branch` |
| K15 | Branch scope daftar | BFF:331-334 kirim `branch` (kosong untuk `all`) + `branch_access`; REPO:169 `($6='all' OR branch_code=$5)` | session |
| K16 | Cabang submission baru | `resolve_branch` (single: hanya primary, cabang lain → 403; all: diminta/primary/default) BFF:468,689 | session |
| K17 | **Detail** by-id | `get_submission` BFF:547: `_precheck_any(view)` → fetch → bergate-tersembunyi 403 → `monitoring:edit` lolos → approver-view + monitoring:view lolos → fallback `_check_dynamic_menu(view)` pada menu entity (inputer) | role_menu |
| K18 | Edit/hapus/submit DRAFT | BFF `_precheck_any` + `_check_dynamic_menu` (aksi `edit`/`hapus`/`tambah`) BFF:589-670; ROUTER L93-95/112-114: hanya **pemilik** (`submitted_by`) dan status `DRAFT/REJECTED` | session, `submitted_by` |
| K19 | **Riwayat** `/my-submissions/` | BFF:487: dengan `entity_type` → `view` menu entity; tanpa: `monitoring:view` (sembunyikan entity bergate tersembunyi) **atau** punya `view` ≥1 menu di `_ENTITY_MENU` (`include_entity_type` = entity yang boleh dilihatnya); selalu `submitted_by` = user | role_menu |
| K20 | PII HR | `_ENTITY_VIEW_NEEDS_WRITE` BFF:161: `view` entity `hr_*` butuh `tambah`/`edit` (menu entity juga menu baca umum) | role_menu |

### 5.2 Kapan langsung AUTHORIZED vs PENDING

| # | Keputusan | Diputuskan di | Data |
|---|---|---|---|
| L1 | Kode limit entity | `ENTITY_TRANSACTION_CODE` SVC:538 — hanya `penghimpunan`=SD001, `penyaluran`=DD001, `upload_penghimpunan`=SDULBA, `zis_multi_bank_upload`=SDMULTI, `zis_non_routine_upload`=SDULBA, `uang_muka`=KK, `piutang`=EAR, `amil_income`=CI. Entity lain ⇒ limit 0 ⇒ **selalu PENDING** (`get_user_limit_for_entity` SVC:666) | kode |
| L2 | Nilai limit user | `get_user_limit` REPO:217: `enterprise.limittransaksi.nilai_limit` JOIN `transaction.transactiontype.jenis_limit` untuk `UPPER(user_id)` & `transactioncode`; tak ada/0 ⇒ 0 | tabel DB bisnis |
| L3 | Total nominal | `compute_total_amount` SVC:658 + `ENTITY_AMOUNT_EXTRACTOR` SVC:631 (default `_sum_items_amount`); **dihitung ulang server** (bukan `total_amount` klien); `None`/≤0/NaN/negatif ⇒ fail-closed PENDING | payload |
| L4 | Bypass | `_decide_and_finalize` SVC:683: `limit>0 ∧ 0<total≤limit ∧ entity ∉ HOLD_GUARDED_ENTITIES` | gabungan L1–L3 + hold |
| L5 | Entity ber-hold **tidak pernah** bypass | `HOLD_GUARDED_ENTITIES` SVC:222 (`_decide_and_finalize` SVC:685) | `_HOLD_GUARD_PROVIDERS` |
| L6 | Approver auto | `AUTO_APPROVER='SYSTEM_AUTO'`, `approval_log.level=0`, notes `Dalam limit` SVC:22,704 | — |
| L7 | `authorized_by` ke dispatcher | `register_dispatcher(..., pass_authorizer=True)` (hanya `zis_non_routine_*`) SVC:25,426 → `_last_approver` atau `SYSTEM_AUTO` | registry |

### 5.3 Guard, tampilan, UI

| # | Keputusan | Diputuskan di | Data |
|---|---|---|---|
| G1 | **Hold guard** (1 perubahan tertunda/objek + pra-validasi) | `_submit_guard` SVC:225 di **semua** jalur submit (save-and-submit, submit DRAFT, revisi); 409 bila ada submission lain `PENDING/PROCESSING` untuk objek yang sama | `_HOLD_GUARD_PROVIDERS` SVC:197-221 (16 entity, §6) |
| G2 | `_display` label | `_attach_display` SVC:58: buang `_display` klien, isi dari resolver server; resolver gagal ⇒ lanjut tanpa label (tidak menggagalkan submit) | `DISP._EXTRACTORS` L257 (9 entity) |
| G3 | Tombol/centang approve di FE | `canDecideEntity` FE-T:96 (`menuActions` snapshot login); baris hanya `PENDING` (`isSelectable` AuthorizationView:284); `PROCESSING` tidak bisa dicentang; drawer: tombol hanya `PENDING` dan `!readonly` | `auth.menuActions` |
| G4 | Auto-refresh 5 dtk | `hasProcessing` = ada baris `isActivelyProcessing` (PROCESSING bukan `PERLU_CEK_MANUAL`) AuthorizationView:365-372; centang `PENDING` dipertahankan | state FE |
| G5 | Bulk approve/reject | BFF:393/410 → SVC `bulk_approve` L464 / `bulk_reject` L482: `start_approve`/`reject` **per id** (dedupe), hasil per id (`error` per baris, bukan gagal total); BackgroundTask per `needs_dispatch` ROUTER:264-273. Tolak bulk wajib `notes` (FE) | — |
| G6 | Filter status list | `_parse_statuses` ROUTER:140; nilai di luar allowlist ⇒ 422 | `SUBMISSION_STATUSES` |
| G7 | Pelarangan jalur DRAFT langsung | `_DIRECT_BLOCKED` BFF:449 = GA aset + `hr_*` + `_GLOBAL_ONLY_ENTITIES` ⇒ `POST/PUT /submission/` 400 `DIRECT_SUBMISSION_DISABLED` | kode |
| G8 | Jalur approve **berbeda**: batch upload penghimpunan | Bukan `otorisasi.submission` — lihat §8 | — |

Catatan arsitektur: **hak “lihat Otorisasi” dan “putuskan” sengaja dipisah** dari menu entity. Aksi menu yang dipakai:
`view` (lihat), `edit` (putuskan di menu approver), `tambah/edit/hapus` (maker, via `payload.action`), `detail`.
Menu approver khusus (tanpa halaman/route) hanya berfungsi sebagai “izin”: `fundraising.approval.master|target`,
`hr.approval.employee|payroll_param|salary_slip`, `generalaffair.approval.asset`, `finance.approval.accounting_period|closing`
(BFF:56-69; seed `seed-menu-*`).

---

## 6. Katalog entity

Sumber: dispatcher (`_register_defaults` SVC:91-186) ∪ `otorisasi.entity_config` (DB dev `mziss_laz_dev`, 34 baris, dikueri read-only) ∪ seed.
Kolom **Submit**: `G` = lewat BFF generik (`_ENTITY_MENU` — menu di kolom), `M` = hanya endpoint modul (tak ada di `_ENTITY_MENU`).
**Approver**: `fin` = `finance.monitoring.authorization:edit` (SPVACC/SPVKEU dsb.); lainnya = menu approver dari `_ENTITY_APPROVER_MENU`.
**Hold** = ada di `_HOLD_GUARD_PROVIDERS`. **Limit** = kode di `ENTITY_TRANSACTION_CODE`. **Disp** = ada display-resolver (DISP:257). **FE** = renderer di `PAYLOAD_RENDERERS`
(`inline` = section di drawer, bukan renderer; `—` = tampilan generik).

### 6.1 Finance — transaksi

| entity_type | Submit / menu key | Approver | Limit | Hold | Disp | FE | Catatan |
|---|---|---|---|---|---|---|---|
| `penghimpunan` | G `finance.transactions.fund_collection` | fin | SD001 | – | ✔ | ✔ `FundCollectionPayload` | |
| `penyaluran` | G `finance.transactions.fund_distribution` | fin | DD001 | – | ✔ | ✔ | |
| `transaksi_umum` | G `finance.transactions.general` + modul | fin | – | – | ✔ | ✔ | config di `seed-menu-transaksi-umum.sql` |
| `transfer_antar_rekening` | M | fin | – | – | ✔ | ✔ | ⚠ **tidak ada baris `entity_config` di DB dev** (§12 T3) |
| `uang_muka` | M | fin | KK | – | ✔ | ✔ `CashAdvancePayload` | config `menu_key` legacy `keuangan.monitoring.otorisasi` |
| `uang_muka_pengembalian` | M | fin | – | – | ✔ | ✔ | idem |
| `piutang` | M | fin | EAR | – | ✔ | ✔ | config di `seed-menu-piutang.sql` |
| `amil_income` | M | fin | CI | – | ✔ | ✔ `AmilTransactionPayload` | |
| `amil_expense` | M | fin | – | – | ✔ | ✔ | |
| `upload_penghimpunan` | G `finance.upload.collection` (DRAFT only) | fin | SDULBA | – | – | inline | ⚠ **tanpa dispatcher** — vestigial (§12 T2) |

### 6.2 Finance — upload batch ZIS

| entity_type | Submit | Approver | Limit | Hold | Disp | FE | Catatan |
|---|---|---|---|---|---|---|---|
| `hc_zis_upload` / `hc_zis_delete` / `hc_zis_update_date` | M (`finance.upload.zis_routine`) | fin | – | – | – | `hc_zis_upload` ✔ `HcZisPayload`; dua lainnya — | seed `seed-otorisasi-hc-zis-config.sql` |
| `zis_multi_bank_upload` / `_delete` | M | fin | SDMULTI (upload) | – (sengaja, SVC:110-113) | – | upload ✔ `ZisMultiBankPayload`; delete inline | `menu_key` config legacy |
| `zis_non_routine_upload` / `_delete` | M | fin | SDULBA (upload; delete sengaja tanpa → selalu PENDING, SVC:543) | – (sengaja, ADR-0005) | – | ✔ `ZisNonRoutinePayload` | `pass_authorizer` |

### 6.3 Finance — master & anggaran & periode

| entity_type | Submit / menu key | Approver | Limit | Hold | Disp | FE | Catatan |
|---|---|---|---|---|---|---|---|
| `bank` | G `finance.bank` (`payload.action`) | fin | – | – | – | inline | dispatcher `bank_service.create_from_payload` |
| `coa` | G `finance.coa` (aksi dari `payload.action`; **global**: hanya kantor pusat 001 / akses seluruh cabang) | fin | – | ✔ `submit_guard` | ✔ (+`before`) | `CoaPayload` | `[COA-KAS]` dispatcher `master/coa/authorization.create_from_payload` (create/edit nama/delete): `account` + `accounthierarchy` (leluhur+self) + `accountinstance` semua cabang×valuta (detail); hapus = guard referensial + hapus instance, tolak `is_system='T'`; lock advisory `coa:tree` + `FOR UPDATE`; tanpa limit ⇒ selalu PENDING |
| `cash_branch` | G `finance.cash` (aksi dari `payload.action`) | fin | – | ✔ | ✔ | ✔ `CashAccountPayload` | **[COA-KAS]** Kas Besar/Cabang (`cashaccounttype='R'`): 1 per cabang×valuta, edit mengunci cabang & valuta, hapus ditolak bila ada `accounttransactionitem`/saldo ≠ 0; dispatcher `master/cash_branch/service.py` → `master/cash_authz.py` (advisory lock + `FOR UPDATE`); seed `seed-entity-config-cash.sql` |
| `petty_cash` | G `finance.petty_cash` (aksi dari `payload.action`) | fin | – | ✔ | ✔ | ✔ `CashAccountPayload` | **[COA-KAS]** Kas Kecil (`'P'`): pemegang (`username`) + `fundcategory` Z/I/W/A/N/T; jalur tulis langsung dihapus (hanya save-and-submit); seed sama |
| `budget_owner` | G `finance.parameter.budget_owner` | fin | – | – | – | — | seed ada di `seed-otorisasi-entity-config-wakaf.sql` + migrasi 008 (cek zakat) |
| `budget` / `budget_update` / `budget_delete` / `budget_import` | M | fin | – | `budget_update`, `budget_delete` | – | — | ⚠ tak ada baris `entity_config` di DB dev (§12 T3); extractor `_top_level_amount` / rows tapi tanpa kode limit ⇒ selalu PENDING |
| `accounting_year_create` / `accounting_day_update` | G `finance.parameter.accounting_period.create_year` / `.edit_day` | `finance.approval.accounting_period` (SPVACC, ADM) | – | ✔ | – | ✔ `AccountingPeriodPayload` | global-only (K5), `_DIRECT_BLOCKED` |
| `accounting_close_day` / `accounting_backdate` | G `finance.closing.close_day` / `.backdate` | `finance.approval.closing` (ADM; SPVACC = maker) | – | ✔ (hold bersama) | – | ✔ `ClosingPayload` | global-only, selalu PENDING |

### 6.4 Fundraising, GA, HR

| entity_type | Submit / menu key | Approver menu | Limit | Hold | Disp | FE |
|---|---|---|---|---|---|---|
| `donor_individual` / `donor_corporate` | G `fundraising.donor.individual|corporate` | `fundraising.approval.master` (SPVPHP) | – | ✔ | – | ✔ `DonorPayload` |
| `zisam_internal` / `zisam_external` | G `fundraising.account-manager.internal|external` | `fundraising.approval.master` | – | ✔ | – | ✔ `AccountManagerPayload` |
| `collection_target` | G `fundraising.target.collection` | `fundraising.approval.target` (SPVADM) | – | ✔ | – | ✔ |
| `ga_asset_depreciation` / `ga_asset_mutation` | G `generalaffair.asset.depreciation` / `.list` | `generalaffair.approval.asset` (SPVGA) | – | ✔ | – | ✔ `GaAssetPayload` |
| `hr_employee` | G `hr.employees` | `hr.approval.employee` (SPVGA) | – | ✔ | – | ✔ |
| `hr_payroll_param` | G per kind (K4) | `hr.approval.payroll_param` | – | ✔ | – | ✔ |
| `hr_salary_slip` | G `hr.payroll.slips` | `hr.approval.salary_slip` | – | ✔ | – | ✔ |

Semua entity di §6.3–6.4 yang `G` dengan hold berada di `_DIRECT_BLOCKED`/`_GLOBAL_ONLY` sesuai K5/G7 bila payload di-server-compute
(GA aset, HR, periode, tutup buku).

**Rekonsiliasi (dihitung dari kode + DB dev):** 36 entity punya dispatcher; 34 punya baris `entity_config`.
Dispatcher tanpa config: `budget`, `budget_update`, `budget_delete`, `budget_import`, `transfer_antar_rekening`.
Config tanpa dispatcher: `coa`, `upload_penghimpunan` (`kas` dipecah menjadi `cash_branch` + `petty_cash`, kini ber-dispatcher) — kini ditolak fail-closed (lihat §12 T1). Renderer FE: sejak AUTHZ-DISPLAY P1–P3 semua entity ber-dispatcher punya renderer (`scripts/check-authz-renderers.mjs`); daftar berikut historis: Tanpa renderer FE khusus: `bank`/`coa`/`kas` (inline), `budget*`,
`budget_owner`, `hc_zis_delete`, `hc_zis_update_date`, `upload_penghimpunan` (inline), `zis_multi_bank_delete` (inline).

---

## 7. Display & renderer (`payload._display`)

Server mengisi `payload._display = {v:1, resolved_at, labels:{namespace:{kode:nama}}}` saat submit
(SVC:58-85; namespace DISP:19). Klien tidak dipercaya: `_display` kiriman dibuang. Resolver gagal ⇒ submit lanjut tanpa label
(FE degrade ke kode). Renderer FE mengutamakan label server atas nama kiriman klien (`nameMismatch`, kontrak di `FE-P/display.ts`).
Dispatcher mengabaikan key `_display`. Entity tanpa resolver/renderer **tetap berfungsi**; hanya tampil mentah.

---

## 8. Jalur terpisah: upload batch (bukan `otorisasi.submission`)

Upload penghimpunan massal (`/finance/upload/fund-collection/...`) memakai status batch di `transaction.batchupload.authstatus`:

```mermaid
stateDiagram-v2
  [*] --> P: parse + simpan batch (pending)
  P --> Q: POST batches/{id}/approve (claim_batch_processing)
  F --> Q: approve ulang (hanya item belum A yang diproses)
  Q --> A: approve_batch selesai (semua item diposting)
  Q --> F: exception (set_batch_failed) atau sweeper
  A --> [*]
```

| Aspek | Nilai | Sumber |
|---|---|---|
| Approve | BFF `require_menu('finance.upload.collection.approve', action='edit')` | `bff-api/app/modules/finance/upload.py:116` |
| Maker≠checker | `uploaduser` vs `authorized_user` (case-insens.) → 403 `FORBIDDEN`, dicek **sebelum** klaim P/F→Q | `api-python/.../upload/collection/router.py:117-124` |
| Klaim atomik | `claim_batch_processing`: `authstatus IN ('P','F')` → `'Q'`; gagal ⇒ 409 `ALREADY_APPROVED` / `ALREADY_PROCESSING` | `…/transaction/_shared/repository.py:146-160`; router:125-130 |
| Eksekusi | `BackgroundTask approve_batch_background`; inputer transaksi = pembuat batch | `…/_shared/commit.py:514`; router:131-135 |
| Sweeper | `Q` tanpa heartbeat `otorisasi.batch_processing` > **30 menit** → `F` + pesan; tiap 300 dtk + startup | `commit.py:536-562`, `repository.py:209-240`, `main.py:139` |
| Tidak ada limit | tidak ada bypass; tidak ada `level_required` | — |
| UI | Bukan halaman Otorisasi; halaman upload/riwayat batch | — |

Upload **ZIS** (`hc_zis_*`, `zis_multi_bank_*`, `zis_non_routine_*`) justru memakai `otorisasi.submission` (§6.2), bukan `authstatus`.

---

## 9. Checklist: menambah entity / menu baru yang butuh otorisasi

**Jawaban singkat untuk pemilik:** halaman/menu **Otorisasi tidak perlu diubah** — daftar, detail, approve/reject, bulk,
auto-refresh, status badge semuanya generik per `entity_type`. Entity baru otomatis muncul di sana begitu `entity_config`
+ dispatcher ada dan user punya hak. Perubahan di sisi Otorisasi hanya **wajib** bila approver-nya bukan pemegang
`finance.monitoring.authorization:edit` (butuh gate approver + cermin FE), dan **opsional/kosmetik** untuk ringkasan,
filter, dan renderer. Agar menu Otorisasi bisa dibuka, approver tetap perlu `finance.monitoring.authorization:view`
(route `routes.ts:526`).

| # | Langkah | Lokasi | Wajib? | Akibat bila lupa |
|---|---|---|---|---|
| 1 | **Dispatcher** `create_from_payload(payload, user_id, branch_code) -> int`: validasi ulang server-side, atomik, idempoten terhadap klaim (jangan percaya field turunan/total dari klien); daftarkan `register_dispatcher('<type>', fn[, pass_authorizer=True])` | `SVC:91-186` (`_register_defaults`) | **Wajib** | Fail-closed (sejak 2026-12-18): zakat 422 di submit/draft/submit-ulang/approve (`_require_dispatcher`); wakaf 400 “belum didukung” di submit, 422 di approve. Dulu zakat: approve → `AUTHORIZED` tanpa efek |
| 2 | **Seed `otorisasi.entity_config`** (`entity_type`, `module`, `level_required`, `label`, `menu_key`) — idempoten, apply ke DB bisnis tiap lingkungan | `infra/db/migrations/seed/seed-entity-config-<slug>.sql` | **Wajib** | `save_and_submit`/`save_draft` → **400 “entity_type tidak dikenal”** (SVC:241-243, 727-729); baris tanpa label di daftar |
| 3 | **BFF `_ENTITY_MENU[<type>] = '<menu maker>'`** | `BFF:16-47` | **Wajib** bila submit lewat route generik, atau bila inputer perlu lihat detail/riwayat sendiri; opsional bila *hanya* route modul | Route generik → 403 `MENU_DENIED`; inputer tanpa `monitoring:view` **tidak melihat** submission-nya di riwayat dan detail 403 (K17, K19) |
| 4 | **Gate approver** bila approver ≠ approver finance: `_APPROVER_MENU_*` + `_ENTITY_APPROVER_MENU[<type>]` (BFF:56-91) **dan cermin** `ENTITY_APPROVER_MENU` (FE-T:74) | BFF + FE-T | **Wajib** untuk entity non-finance/PII | **Fail-open**: entity tak terdaftar dianggap “finance” ⇒ pemegang `monitoring:edit` (SPVACC/SPVKEU) bisa menyetujui & dispatcher berjalan. Lupa cermin FE ⇒ tombol approve salah muncul/hilang (lihat §12 T5, `hr_employee`) |
| 5 | **Seed menu approver + `role_menu_permission`** (`view`, `edit`, `detail`) di `isf_auth_*`; daftarkan di `menu-keys.ts` | `seed-menu-<slug>.sql`; `shared/constants/menu-keys.ts` | **Wajib** bila langkah 4 | Approver 403 `MENU_DENIED` saat approve / daftar kosong. Efektif di FE setelah **logout + login** (snapshot `menuActions`) |
| 6 | **Menu maker** (sub-key per aksi bila `create/edit/delete` berbeda) + `role_menu_permission` + `menu-keys.ts` + route `meta.menu_key` | seed + `routes.ts` + `menu.ts` | **Wajib** | Maker 403 saat submit; halaman input tak muncul |
| 7 | **Limit nominal**: `ENTITY_TRANSACTION_CODE[<type>]` (SVC:538), `register_amount_extractor`/`ENTITY_AMOUNT_EXTRACTOR` (SVC:631) bila payload tak berbentuk `items[].amount`; pastikan `transactiontype.jenis_limit` & `limittransaksi` user terisi | SVC + data DB | Opsional | Tanpa kode ⇒ limit 0 ⇒ **selalu PENDING** (aman). Extractor salah ⇒ `None` ⇒ PENDING (fail-closed) |
| 8 | **Hold guard** `_HOLD_GUARD_PROVIDERS['<type>'] = 'modul:fungsi'` (async context manager `(payload, branch_code, exclude_submission_id)`; kunci objek + 409 bila ada submission aktif) | `SVC:197-221` (+ indeks bila perlu, mis. migrasi 007/008) | **Wajib** untuk edit/hapus objek existing; tak perlu untuk “buat baru” | Dua pengajuan paralel atas objek sama (race); entity tanpa hold **boleh bypass limit** |
| 9 | **Server-computed / global**: `_DIRECT_BLOCKED` (via `_GA_SERVER_COMPUTED_ENTITIES`/`_HR_SAVE_AND_SUBMIT_ONLY`/`_GLOBAL_ONLY_ENTITIES`), `_GLOBAL_ONLY_ENTITIES`, `_ENTITY_VIEW_NEEDS_WRITE` | `BFF:96,161,444` | Kondisional | Payload mentah dari `POST /submission/` bisa lolos tanpa penghitungan ulang server; PII terbaca pemegang `view` |
| 10 | **Display-resolver** `_w_<entity>` + entri `_EXTRACTORS` | `DISP:257` | Opsional | Detail menampilkan kode, bukan nama (degrade) |
| 11 | **Renderer FE** `<Nama>Payload.vue` (props `{submission, payload}`) + `PAYLOAD_RENDERERS` (+ `WIDE_PAYLOAD_ENTITIES` bila tabel lebar) | `FE-P/index.ts:30,73` | Opsional | Detail tampil generik (section dasar + tabel `items` bila ada) |
| 12 | **Ringkasan/filter di halaman Otorisasi**: `summaryFor`, `rowTotal`, `entityTypes` (AuthorizationView:53,92,108), `SubmissionHistoryView.entityTypes` L35 | Vue | Opsional (kosmetik) | Kolom ringkasan/total “—”; entity tak ada di dropdown filter (tetap tampil di “Semua”) |
| 13 | **Tes**: E2E `testing/api-e2e/e2e-<slug>.sh` (submit→PENDING→approve→PROCESSING→AUTHORIZED, maker≠checker, cabang lain 404, role non-approver 403) + `/nuwis-security <slug>` | `testing/api-e2e/` | **Wajib** (konvensi) | Regresi gate tak terdeteksi |

Urutan aman: 1 → 2 → (8) → 6 → 3 → 4 → 5 → 7 → 10/11/12 → 13. **Jangan** menandai selesai sebelum langkah 1, 2, 4(bila perlu), 5 lengkap.

---

## 10. Perbedaan portal wakaf (ADR 0001)

| Aspek | Zakat | Wakaf |
|---|---|---|
| Core | `service.py` + `_register_defaults()` mengimpor modul entity | Core **generik** tanpa impor entity; semua di `registry.py` (`register_defaults()`: `register_dispatcher`, `register_validator`, `register_submit_guard`) — `apps_wakaf/api-python/.../authorization/registry.py` |
| Entity aktif | 36 dispatcher | `budget_owner` saja |
| Dispatcher tak ada | 422 fail-closed (`_require_dispatcher`, sejak 2026-12-18; dulu senyap → `AUTHORIZED`) | `_require_config_and_dispatcher` ⇒ 400 “belum didukung” (wakaf `service.py:54-58`) — **fail-closed** |
| `_ENTITY_MENU` | `entity → menu_key` (aksi dari `payload.action` → peta global) | `entity → {payload.action → (menu_key, aksi)}`, plus `_view`; sub-key `finance.parameter.budget_owner.{create,edit,delete}` (wakaf BFF:39-46) |
| Approver | `monitoring:edit` + gate per entity (`_ENTITY_APPROVER_MENU`, allow/deny) | `monitoring:edit` saja; **tanpa** gate approver per entity (wakaf BFF:337-355) |
| Limit/bypass | `ENTITY_TRANSACTION_CODE` + extractor | `ENTITY_TRANSACTION_CODE = {}` (wakaf `service.py:315`) ⇒ **selalu PENDING** |
| Display `_display` | Ada | Tidak ada |
| Endpoint | Lengkap | `POST /submission/`, `PUT /submission/{id}`, `/submit`, `/user-limit/` **tidak di-port** (wakaf BFF docstring) |
| Migrasi | 001–008 | 001–006 + 008 (lewati 007) |
| Entity baru | §9 | Dispatcher (+validator/guard) di `registry.py` + `_ENTITY_MENU` BFF wakaf + seed `entity_config` (`mziss_wakaf`) + renderer FE |

---

## 11. Keamanan (ringkas)

- **Identitas pelaku** selalu dari session BFF (`_session`, `session_json`); BFF membuang field identitas dari payload (wakaf: `IDENTITY_FIELDS`).
- **Maker≠checker** dan **satu approval per putaran** ditegakkan di api-python dalam transaksi terkunci (SVC:315,320), bukan hanya BFF/FE.
- **Scope cabang**: by-id → 404 di luar scope; bulk difilter per id; submission baru dipaksa ke cabang efektif (`resolve_branch`).
- **PII**: entity bergate tersembunyi dari daftar/detail bagi yang tak berhak (K7-K8, K20).
- **Tanpa secret** di dokumen. `dispatch_error` diringkas lewat `safe_error` (SVC:435).

---

## 12. Temuan / risiko (tidak diperbaiki; verifikasi sebelum bertindak)

| ID | Tingkat | Temuan | Bukti |
|---|---|---|---|
| T1 | **Tinggi** | `coa` & `kas`: `entity_config` ada, BFF `_ENTITY_MENU` ada, FE aktif mengirim (`CoaCreateView.vue:35`, `CashCreateView.vue:26`), tetapi **tidak ada dispatcher** (komentar SVC:183 “ditambahkan saat modul master tersedia”). Approve ⇒ `AUTHORIZED` tanpa menulis master — pengguna melihat “berhasil” padahal data tak tercipta. | SVC:346-348 (`authorize_tx` tanpa dispatcher); SVC:91-186 **Status 2026-12-18:** dimitigasi — core zakat & wakaf fail-closed (submit 422 / approve 422, tidak AUTHORIZED); form Tambah COA/Kas dinonaktifkan; dispatcher `coa` SELESAI (2026-12-18); `kas` dipecah jadi `cash_branch`/`petty_cash` (`docs/todos/2026-12-18-002-coa-kas-dispatcher/`). |
| T2 | Sedang | `upload_penghimpunan`: config + `_ENTITY_MENU` + kode limit `SDULBA`, FE `UploadCollectionView.vue:99` memakai `POST /submission/` (DRAFT; per `CLAUDE.md` “tidak muncul di Otorisasi”), tanpa dispatcher. Jalur batch sebenarnya = §8. Entity vestigial. | BFF:19,452; SVC:538 |
| T3 | Sedang | Drift seed ↔ DB: `budget`, `budget_update`, `budget_delete`, `budget_import`, `transfer_antar_rekening` punya dispatcher + seed di repo, tetapi **tidak ada baris** di `otorisasi.entity_config` `mziss_laz_dev` (34 baris). Di DB seperti itu `save_and_submit` ⇒ 400 “tidak dikenal”. Verifikasi di tiap lingkungan (dev/prod). | kueri read-only; `seed-entity-config-budget*.sql`, `seed-otorisasi-entity-config.sql` |
| T4 | Sedang | Entity yang hanya lewat route modul tak ada di BFF `_ENTITY_MENU` (amil_*, uang_muka*, piutang, transfer, budget*, hc_zis_*, zis_multi_bank_*, zis_non_routine_*): inputer **tanpa** `monitoring:view` tak melihat submission-nya di riwayat (`include_entity_type` hanya dari `_ENTITY_MENU`) dan detailnya 403 (fallback K17). Bergantung konfigurasi role. | BFF:242-247, 487-544, 578-586 |
| T5 | Sedang | **Drift cermin FE↔BFF**: BFF `_ENTITY_APPROVER_MENU` memuat `hr_employee → hr.approval.employee` (BFF:81), `ENTITY_APPROVER_MENU` FE **tidak** (FE-T:74-90; komentar FE-T:66-72 usang). Akibatnya `canDecideEntity('hr_employee')` jatuh ke `monitoring:edit`: approver SPVGA (tanpa `monitoring:edit`) melihat checkbox/tombol nonaktif, sementara approver finance melihat tombol yang pasti 403 dari BFF. | BFF:70-91 vs FE-T:74-100 |
| T6 | Rendah | `entity_config.menu_key` **tidak dipakai** untuk gating (hanya di-SELECT, REPO:29/31); nilai tidak konsisten (`keuangan.monitoring.otorisasi` legacy pada `penghimpunan`, `penyaluran`, `uang_muka*`, `zis_multi_bank_*`, dll; `finance.monitoring.authorization` pada lainnya). Sumber kebenaran gating = `_ENTITY_MENU`/`_ENTITY_APPROVER_MENU` di BFF. | REPO:29,31; kueri DB |
| T7 | Rendah | `reject` tidak melarang maker menolak submission sendiri (`start_approve` melarang approve sendiri). Mungkin disengaja (tarik-balik), perlu keputusan kebijakan/ADR. Selain itu parameter `branch_access` diterima `start_approve` tetapi tak dipakai di badan fungsi. | SVC:293-352 vs 440-457 |
| T8 | Rendah | Jalur bypass: `approval_log` SYSTEM_AUTO ditulis **setelah** dispatcher sukses (SVC:704). Bila insert gagal, submission tertinggal `PROCESSING` dengan `dispatch_started_at` terisi ⇒ jadi `PERLU_CEK_MANUAL` padahal transaksi sudah terposting. Dispatcher gagal di bypass ⇒ baris kembali `DRAFT` yatim (SVC:702) yang tetap tampil di riwayat pemilik. | SVC:691-705 |
| T9 | Info | Dropdown filter jenis di `AuthorizationView.vue:53-74` & `SubmissionHistoryView.vue:35` hard-coded dan tidak memuat banyak entity (`transaksi_umum`, `amil_*`, `uang_muka*`, `piutang`, `transfer_antar_rekening`, `budget*`, `donor_*`, `zisam_*`, `hr_employee`, `collection_target`, `budget_owner`, `hc_zis_delete/update_date`). Endpoint `entity-config` (BFF:427) tak dipakai halaman. Kosmetik. | file tsb |
| T10 | Info | Entity tanpa kode limit (mis. `amil_expense`, `transaksi_umum`, `transfer_antar_rekening`, `uang_muka_pengembalian`, `hc_zis_*`) **selalu PENDING**; wajar bila disengaja, tetapi tidak terdokumentasi per entity. | SVC:538-548 |

---

## 13. Rujukan cepat perintah

```bash
# Daftar entity_config (read-only, dev) — DSN dibaca dari infra/.env, jangan di-echo
bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -At -c \
  "SELECT entity_type, module, level_required FROM otorisasi.entity_config ORDER BY module, entity_type"'

# Tes service otorisasi (di worktree: lihat memory "Worktree test commands")
sudo -n docker exec isf-zakat-api-python python -m pytest tests/ -k authoriz -v
```
