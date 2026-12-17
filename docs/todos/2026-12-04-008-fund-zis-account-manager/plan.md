# plan — ZIS Account Manager (Internal & Independen) · Portal Zakat

Rujukan: `MIGRATION_ANALYSIS.md`, `specs.md` (folder ini). Urutan: keputusan → DB/seed → api-python → BFF → web-vue → E2E.
Penamaan commit: `[FUND-ZISAM] feat(scope): …` (tag baru; reuse bila ada) + trailer sesuai konvensi.

## 0. Gate keputusan (sebelum coding) — lihat specs §9
- [ ] Q1 role PHP/SPVPHP/ADM · [ ] Q2 aktif/nonaktif langsung · [ ] Q3 scope cabang · [ ] Q4 semantik grid target
- [ ] Q6 data marketer produksi ada di dev/UAT · [ ] Q7 `module` entity_config · [ ] Q8/Q9/Q10/Q11

## 1. db-migration (nuwis-db-migrator) — minimal
- [ ] Tidak ada tabel baru; **tidak ada ALTER/rename kolom legacy**.
- [ ] Cek: pembangkit ID `MARKETERTARGET` (dev belum ada di `fund.id_gen`) → pakai `_next_id_gen` yang auto-seed dari `MAX(targetid)` (tanpa migrasi) **atau** buat `fund.seq_marketertarget` / `fund.seq_marketer` (pilih satu; konsisten dengan `_SEQ_MAP` donors). Jika pakai sequence: file `infra/db/migrations/fund/V002__marketer_sequences.sql` (portal zakat saja; `setval` ≥ MAX(pk)).
- [ ] Opsional (setelah Q6/Q5): unique partial index `fund.marketer(employeeid) WHERE marketertype='I' AND employeeid IS NOT NULL` — **hanya setelah** query duplikat di data produksi bersih.
- [ ] Tidak ada DWH view (bukan laporan).
- [ ] Jangan menjalankan migrasi dari sesi analisis ini.

## 2. seed (nuwis-seed-gen)
- [ ] `infra/db/migrations/seed/seed-menu-account-manager.sql` (apply ke `isf_auth_zakat`):
  - [ ] `isf_auth.menu`: `fundraising.account-manager.internal`, `fundraising.account-manager.external` (group "Penghimpunan / Kegiatan", route sesuai specs §7)
  - [ ] `isf_auth.role_menu_permission`: ADM/PHP → view, detail, tambah, edit; SPVPHP → view, detail
  - [ ] pastikan SPVPHP punya akses menu otorisasi (`finance.monitoring.authorization` view/edit) — cek `seed-menu-otorisasi.sql`
- [ ] `infra/db/migrations/seed/seed-entity-config-zisam.sql` (business DB `mziss_laz` + `_dev`): `otorisasi.entity_config` baris `zisam_internal`, `zisam_external` (`ON CONFLICT (entity_type) DO UPDATE`), `level_required=1`.
- [ ] 3-way consistency: menu-keys.ts ↔ route `meta.menu_key` ↔ seed (+ `_ENTITY_MENU`).
- [ ] Ingat: `menus[]` baru efektif setelah logout + login.

## 3. api-python (nuwis-python-builder) — `apps_zakat/api-python/app/modules/fundraising/account_manager/`
- [ ] `schema.py`: `AccountManagerOut`, `AccountManagerListItem`, `TargetIn/Out`, `InternalBody`, `ExternalBody` (+ validator panjang/format/Decimal), `StatusBody` (`A|N`), `EmployeeLookupItem`, `SupervisorLookupItem`.
- [ ] `repo.py`/`service.py`: `list_account_managers(kind, search, status, page, page_size, scope_branch)` (self-join supervisor; `ORDER BY marketername`; parameterized; ILIKE nama/kode/HP; WHERE `marketertype` diskriminator), `get_account_manager(kind, id, scope_branch)` (+targets), `lookup_employees`, `lookup_supervisors`, `set_status(kind, id, status, user_id, scope_branch)` (+ audit log, tolak bila submission aktif).
- [ ] `service.create_from_payload(payload, user_id, branch_code)` — dispatcher (specs §6.3): id_gen + kode I/E (`custom_idgen`) + INSERT marketer + targets dalam 1 transaksi; edit dengan `FOR UPDATE`, replace-set target, cek unik `employeeid`, cabang dari submission.
- [ ] `service.hold_guard(payload, branch_code, exclude_submission_id)` (async context manager; 409 jika submission PENDING/PROCESSING lain untuk objek sama).
- [ ] `router.py` (`prefix='/fundraising/account-managers'`): `lookup/*` dulu, lalu `GET/POST /{kind}`, `GET/PUT /{kind}/{id}`, `PATCH /{kind}/{id}/status`; `kind` allowlist; `scope_branch: ScopeBranch`; `ok()/err()`; POST/PUT memanggil `authorization.service.save_and_submit` / `update_and_submit` setelah validasi.
- [ ] Daftarkan router di `app/main.py` (sesuai pola donors) dan dispatcher di `finance/monitoring/authorization/service.py::_register_defaults()` (`zisam_internal`, `zisam_external`).
- [ ] **Core otorisasi (perubahan kecil):** generalisasi `_submit_guard` + `HOLD_GUARDED_ENTITIES` agar mendukung guard per entity (jangan ubah perilaku `budget_update/budget_delete`; tambah regression test).
- [ ] Ekstrak/reuse `_next_id_gen` & pola `custom_idgen` (jangan menyalin ulang; jaga donors tetap hijau).
- [ ] pytest (`tests/fundraising/account_manager/`): validasi create/edit (Internal & External), duplikat karyawan (di submit dan di dispatcher), siklus supervisor, hold-guard race, dispatcher create (kode `I0000001`/`E0000001`, `status='A'`, `branchcode`=cabang submission), edit replace-set (realisasi dipertahankan, `P` mengosongkan CP), set_status idempoten & 409 saat pending, scope cabang (404 lintas cabang), SQL injection payload pada `search`.
- [ ] Perbaiki bug legacy, bukan replikasi: B1 (tanpa flag `statusedit`), B2 (joindate di-update), B3 (target replace-set), B4 (branch inputer), B5 (cek ulang di dispatcher), B7 (parameterized).
- [ ] Jalankan: `sudo -n docker exec isf-zakat-api-python python -m pytest tests/fundraising/account_manager -v`.

## 4. bff-api (nuwis-bff-builder) — `apps_zakat/bff-api/app/modules/fundraising/account_manager.py`
- [ ] Router `/api/fundraising/account-managers`: proxy ke api-python (6.1), `require_menu('fundraising.account-manager.{kind}', action=…)` per metode (view/detail/tambah/edit); branch via `resolve_branch`/`branch_scope`; `user_id` dari session; body tidak boleh membawa `branch_code`/`user_id` (abaikan/hapus).
- [ ] `kind` allowlist di BFF juga (→ pilih menu key); route `lookup/*` sebelum `/{kind}/{id}`.
- [ ] Tambah `_ENTITY_MENU['zisam_internal'|'zisam_external']` di `finance/monitoring.py` (approve/reject/submit cek menu per entity).
- [ ] Daftarkan router di `app/main.py`. Test BFF (`apps_zakat/bff-api/test.sh`): 401 tanpa login, 403 `MENU_DENIED` untuk role tanpa menu, single-branch tidak bisa akses id cabang lain.

## 5. web-vue (nuwis-ui-builder) — skill `vue-primevue-zakat-ui` + `vue-best-practices`
- [ ] `shared/constants/menu-keys.ts`: 2 key (specs §7).
- [ ] `modules/fundraising/routes.ts`: 8 route (list/new/detail/edit × internal/external) dgn `meta.menu_key`; `menu.ts`: 2 item di group "Kegiatan".
- [ ] `modules/fundraising/views/account-manager/`: `AccountManagerListView.vue` (toolbar + Paginator ATAS + DataTable lazy; filter status; aksi baris) & `AccountManagerFormView.vue` (mode create/view/edit; kind internal/external); komponen kecil `TargetGrid.vue`; composable `useAccountManager.ts` (list/get/save/setStatus/lookup) via `shared/api/client.ts`; tipe TS di `types/`.
- [ ] UX: `DateField` (join_date), `SearchSelect` (karyawan, supervisor), `Modal` konfirmasi aktif/nonaktif, toast sukses/gagal + loading `finally`, Lucide icons, `v-if` role dari `auth` store, tanpa `alert/confirm/console.log`, tanpa inline style.
- [ ] Setelah simpan: pesan "menunggu otorisasi"; tangani 409 hold-guard & 422 field-level.
- [ ] Halaman Otorisasi: pastikan `SubmissionDetailDrawer` bisa menampilkan payload `zisam_*` (renderer/fallback) dan label entity.
- [ ] `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit` hijau.

## 6. e2e / test-gen (nuwis-test-gen)
- [ ] `testing/api-e2e/e2e-fund-zis-account-manager.sh` (curl, user dev `HADI`/`RAIS` sesuai role; butuh user PHP & SPVPHP di `isf_auth_zakat` — siapkan manual, jangan commit password):
  1. login PHP → `GET list` internal & external (pagination, filter status, search)
  2. `POST` internal (karyawan valid) → 200 `PENDING`; `POST` duplikat karyawan → 409/422
  3. `PUT` edit saat PENDING sebelumnya → 409 (hold-guard)
  4. login SPVPHP → approve submission → poll status `AUTHORIZED` → `GET detail` (kode `I…`, status `A`, targets)
  5. maker mencoba approve sendiri → 403
  6. `PATCH status` → `N` lalu `A`; role tanpa `edit` → 403; cabang lain → 404
  7. `POST` external `C` (cp_* tersimpan) dan `P` (cp_* kosong); edit `C→P` mengosongkan CP
  8. user role tanpa menu → 403 `MENU_DENIED`
- [ ] Hubungkan ke `apps_zakat/{api-python,bff-api}/test.sh`.

## 7. verifikasi & dokumentasi
- [ ] `/nuwis-verify fund-zis-account-manager` (parity vs `MIGRATION_ANALYSIS.md`: discriminator I/E, C/P, A/N, prefix kode, field list, validasi klien yang dipindah ke server).
- [ ] `/nuwis-security fund-zis-account-manager` (checklist A3/A11, B6, B12–B14; fokus: branch scope, hold-guard race, maker≠checker, parameterized SQL, log PII).
- [ ] `/nuwis-userguide` panduan operator (opsional, setelah stabil).
- [ ] ADR singkat bila core otorisasi diubah (generalisasi hold-guard) → `docs/adr/`.

## 8. Risiko / catatan
- Data produksi marketer (dev kosong) → UAT butuh data; `fund.donor.marketerid` 3.316 baris yatim di dev.
- Perubahan `_submit_guard` menyentuh core yang dipakai finance — wajib regression test budget.
- `employeeid` bertipe varchar(20) di dev (integer di `DDL.sql` legacy) — ikuti dev; verifikasi di DB produksi.
- Role PHP/SPVPHP belum ada di tabel mapping → menunggu keputusan nuwis-architect.
