# Otorisasi FUND — parity legacy (grup 011)

**Portal:** zakat · **Branch/worktree:** `feat/fund-otorisasi` · **Status:** BUILD SELESAI (belum di-apply/merge) · 2026-12-04
ADR final: [`docs/adr/0002-otorisasi-fund-master-data.md`](../../adr/0002-otorisasi-fund-master-data.md)

Keputusan induk (`../2026-12-04-013-fund-legacy-gap/README.md`): K1 role legacy, K2 **hybrid** (tambah/ubah donor via
otorisasi, aktif/nonaktif langsung + audit, gate approve per-entity), K5 opsi rekomendasi untuk sisanya.

## Status implementasi

| Layer | Status | File utama |
|---|---|---|
| api-python | ✅ | `fundraising/donors/authorization.py` (baru: dispatcher, guard, pending), `fundraising/donors/{service,router}.py`, `finance/monitoring/authorization/{service,repo,router}.py` |
| BFF | ✅ | `fundraising/donors.py`, `finance/monitoring.py` |
| DB migrasi | — (tidak ada tabel/kolom baru) | — |
| Seed | ✅ ditulis, **belum di-apply** | `infra/db/migrations/seed/seed-entity-config-donor.sql`, `seed-menu-fund-otorisasi.sql` |
| web-vue | ✅ | form donor (Simpan & Ajukan), list donor (badge pending), `authorization/payload/` (renderer), drawer + `AuthorizationView` (gate UI), `menu-keys.ts` |
| Test | ✅ | pytest api-python (`test_donor_authorization.py`, `finance/test_authorization_entity_gate.py`), pytest BFF (`test_donor_authorization.py`), `testing/api-e2e/e2e-fund-otorisasi.sh` (hanya `bash -n`) |

## Keputusan yang diambil builder (selain K1–K5)

| Topik (specs/ADR draft) | Pilihan |
|---|---|
| D3 approver per entity | Gate BFF `_ENTITY_APPROVER_MENU` + `deny_entity_type` ditegakkan di api-python (di dalam transaksi `FOR UPDATE`); menu izin `fundraising.approval.master` (SPVPHP). Bukan kolom baru di `entity_config` (fail-closed di kode, tanpa migrasi). |
| D4 menu list/histori | Pakai halaman finance yang ada (opsi A); tidak ada menu key/route baru. Donor disembunyikan dari list/detail untuk user tanpa hak (PII). |
| D5 marketer | Ditunda ke grup 008 — pakai pola di bawah. |
| D6 565 entri legacy pending | Tidak dimigrasi (payload blob tak ada di DB). Selesaikan/tolak di legacy sebelum cut-over. |
| D7 feature flag | **Tidak dipakai**: jalur POST/PUT langsung dihapus (hindari bypass). |
| Snapshot `before` di payload | **Tidak dipakai** (bisa dipalsukan inputer): drawer membandingkan payload dengan data donor SAAT INI dari server. Cabang submission update = cabang donor di DB (BFF). |
| Status pada edit | Edit tidak mengubah status aktif/nonaktif (dispatcher mempertahankan status saat ini); form menonaktifkan field Status saat edit. |
| Menu history untuk maker (PHP) | Tidak diberikan: `my-submissions` tanpa filter entity butuh `finance.monitoring.authorization` view. Maker memantau lewat badge "Menunggu otorisasi" di list donor. (Gap kecil, lihat TODO.) |

## File SQL yang perlu di-apply user (urutan)

1. Deploy kode (api-python → BFF → web-vue; restart ketiganya).
2. `infra/db/migrations/seed/seed-entity-config-donor.sql` → **`mziss_laz` / `mziss_laz_dev`** (SETELAH kode baru jalan).
3. `infra/db/migrations/seed/seed-menu-fund-otorisasi.sql` → **`isf_auth_zakat`**; lalu semua user logout + login (snapshot `menus[]`).
4. (opsional) `testing/api-e2e/e2e-fund-otorisasi.sh` di dev dengan akun PHP / SPVPHP / SPVACC.

Tidak ada seed/migrasi untuk wakaf.

## Pola: menambah entity fund baru ke otorisasi (untuk 008 marketer, 009 collection_target)

Contoh nyata: `donor_individual` / `donor_corporate`. `entity_type` English snake_case, FROZEN setelah rilis
(008 → `zisam_internal`, `zisam_external`; 009 → `collection_target`). Checklist, urut:

1. **Dispatcher** — `modules/fundraising/<domain>/authorization.py`:
   `async def create_x_from_payload(payload, user_id, branch_code) -> int` (id entitas hasil).
   `payload.action` = `create|update`. Wajib: validasi ulang di dalam dispatcher (jangan percaya payload),
   cabang dari argumen `branch_code` (submission), update menegakkan cabang objek, isi kolom pelaku dari
   `user_id` (= maker `submitted_by`, **bukan** approver), jangan menimpa kolom yang ditoggle langsung (mis. status).
   Gunakan ulang fungsi tulis yang sudah ada (tambah parameter `input_user`), jangan menyalin SQL.
2. **Submit guard (pre-validasi + hold)** — fungsi di modul yang sama
   `x_submit_guard(payload, branch_code, exclude_submission_id=None)` → async context manager:
   422 untuk payload tak valid, untuk `update` kunci baris target (`FOR UPDATE`, filter cabang) lalu 409 bila ada
   submission PENDING/PROCESSING untuk id yang sama (lihat `_pending_for_donor`). Template: `donors/authorization.py`.
3. **Registrasi core** — `finance/monitoring/authorization/service.py`:
   - `_register_defaults()`: `register_dispatcher('<entity_type>', fn)`;
   - `_HOLD_GUARD_PROVIDERS['<entity_type>'] = 'modul.path:x_submit_guard'` (otomatis masuk `HOLD_GUARDED_ENTITIES`
     → tidak pernah auto-AUTHORIZED walau user punya limit);
   - **jangan** isi `ENTITY_TRANSACTION_CODE` (limit 0 ⇒ selalu PENDING).
4. **BFF** — `finance/monitoring.py`:
   - `_ENTITY_MENU['<entity_type>'] = '<menu key maker>'` (RBAC submit; aksi dari `payload.action`);
   - `_ENTITY_APPROVER_MENU['<entity_type>'] = '<menu izin approver>'` — **wajib** untuk entity fund agar SPVACC/SPVKEU tak
     bisa menyetujui & tak bisa melihat payload (PII). Approver zisam_*: `_APPROVER_MENU_FUND_MASTER`
     (`fundraising.approval.master`, SPVPHP). Approver `collection_target`: menu BARU `fundraising.approval.target`
     (SPVADM) — tambahkan konstanta `_APPROVER_MENU_FUND_TARGET`.
   - Route tulis domain (`fundraising/<domain>.py`): POST/PUT → `save-and-submit` (contoh `_submit_donor` di
     `fundraising/donors.py`): identitas & cabang dari session/DB (bukan body), kunci reserved dibuang dari body,
     balas 202 `{submission_id,status}`. Aktif/nonaktif tetap langsung + `audit.log(...)` (metadata saja).
5. **Seed** (file SQL baru per grup, idempoten):
   - `otorisasi.entity_config` (`module='penghimpunan'`, `level_required=1`, label Indonesia) → `mziss_laz`,
     **setelah** kode baru jalan;
   - menu izin approver di `isf_auth.menu` + `role_menu_permission` (view/edit/detail) → `isf_auth_zakat`; untuk
     marketer **tidak perlu menu baru** (pakai `fundraising.approval.master`); untuk target buat
     `fundraising.approval.target` untuk SPVADM. Tambah key ke `shared/constants/menu-keys.ts` (blok grup sendiri).
6. **Web-vue**:
   - form: "Simpan & Ajukan", toast via `donorSubmitMessage()` (`modules/fundraising/utils/donor-submission.ts`),
     tangani 409 (hold) / 422 lewat `ApiError.message`, redirect ke list (objek baru belum punya id);
   - list: badge "Menunggu otorisasi" dari `GET .../<domain>/pending` (lihat `list_pending`), tombol ubah nonaktif;
   - drawer: komponen `<X>Payload.vue` di `modules/finance/components/authorization/payload/` + **satu baris** di
     `payload/index.ts` (`PAYLOAD_RENDERERS`); diff dengan data saat ini dari server, bukan snapshot payload;
   - gate UI: tambah entity di `ENTITY_APPROVER_MENU` (`types/authorization.ts`) — hanya menyembunyikan aksi, penegakan
     tetap di BFF/api-python; ringkasan baris di `summaryFor()` (`AuthorizationView.vue`, tanpa PII berlebih).
7. **Test wajib**: pytest dispatcher (maker=input_user, cabang submission, validasi ulang, update lintas cabang),
   guard (422/409/exclude-self), registry (tanpa limit-bypass); BFF (payload bersih dari body client, menu tepat,
   `deny_entity_type`, hidden list/detail); e2e curl. Regresi gate entity finance sudah ada
   (`finance/test_authorization_entity_gate.py`) — tambahkan entity baru ke daftar deny di test tersebut.

Titik konflik antar-worktree (tambahan aditif saja, blok bergrup): `_HOLD_GUARD_PROVIDERS`, `_register_defaults`,
`_ENTITY_MENU`, `_ENTITY_APPROVER_MENU`, `PAYLOAD_RENDERERS`, `ENTITY_APPROVER_MENU`, `menu-keys.ts`, `summaryFor`.

## Hasil review in-process

- **Security (nuwis-security-reviewer)**: tidak ada HIGH/MEDIUM. LOW #1 (hold lolos via `donor_id` non-kanonik `"05"`) diperbaiki
  (guard mengkanonikkan `donor_id`, ada test). LOW #2 (revisi submission REJECTED lewat `PUT save-and-submit/{id}` bisa mengubah
  `action` ke `create` hanya dengan `edit`; maker-checker tetap utuh) **belum diperbaiki** → TODO.
- **Parity (nuwis-validator)**: PARTIAL, tanpa CRITICAL. MEDIUM-1 (`donorgroup` tidak ditulis saat edit individu) dan LOW-2 (email
  `lower()` saat edit, FUND008) **diperbaiki**. LOW-1 (default status legacy `'N'` bila kosong; baru `'A'`) dibiarkan: form selalu
  mengirim status eksplisit — keputusan sadar. Prospek donatur (`DonorProspective`) di legacy tidak dibawa (di luar grup 011; konfirmasi).

- **Review orkestrator (BLOCKER eskalasi hak, diperbaiki)**: SPVPHP tidak lagi punya `edit` di `finance.monitoring.authorization`
  (seed mencabut baris yang ada). Gate simetris: approver-only → `allow_entity_type` (fail-closed di api-python), approver finance →
  `deny_entity_type`; pending/detail tanpa `MON:edit` hanya entity yang berhak dilihat. Regresi SPVACC/SPVPHP tercakup test.

## Sisa TODO / catatan

- Revisi REJECTED (`PUT /save-and-submit/{id}` BFF): validasi ulang `_submission_action(payload)` terhadap menu entity (LOW security).

- **Maker (PHP) tanpa menu histori**: `finance.monitoring.history` hanya SPVPHP; maker melihat status lewat badge di list dan toast.
  Bila perlu, izinkan `my-submissions` untuk pemegang menu entity (butuh perubahan BFF `my_submissions` + seed).
- NIP unik tidak atomik antar submission PENDING dengan NIP sama (yang kedua gagal saat dispatch → PENDING + `dispatch_error`).
- Import donor massal & donor hasil HC tetap langsung (parity legacy; risiko diterima).
- Vitest web-vue tidak dijalankan (container `node_modules` read-only; hanya `vue-tsc`).
- Panduan operator (`/nuwis-userguide`) alur ajukan → otorisasi donor: belum dibuat.
- Pengaturan lain di grup 010 (histori transaksi, NPWZ) yang memakai `donor_id` tidak terdampak, tetapi donor baru baru ada setelah AUTHORIZED.
