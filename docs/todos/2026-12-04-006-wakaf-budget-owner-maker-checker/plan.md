# Plan — Maker-Checker Pemilik Anggaran Wakaf

**Specs**: [specs.md](specs.md) · **ADR**: [docs/adr/0001-otorisasi-wakaf-port-generik.md](../../adr/0001-otorisasi-wakaf-port-generik.md)
**Branch**: `feat/wakaf-maker-checker` (worktree `isf-app-wt/f2-wakaf-mc`)
**Status**: ✅ Q1–Q5 diputuskan 2026-12-04 (specs §9) — implementasi berjalan
**Commit**: `[OTORISASI-WAKAF] <type>(<scope>): <subject>` + `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; satu commit per layer.
**Larangan**: push/merge, sentuh `infra/.env`, apply migrasi/seed, restart container — tanpa konfirmasi user.

---

## Eksekusi (herdr)

Sesi ini berjalan di herdr (`HC_TERMINAL_ID` terisi) → layer panjang dijalankan sebagai terminal `hc` di worktree turunan
`../isf-app-wt/wkmc-<layer>` (branch `feat/wkmc-<layer>` dari `feat/wakaf-maker-checker`), brief di file scratchpad,
laporan ke `AGENT-REPORT.md`. Orkestrator (sesi ini) me-review diff, menjalankan test, lalu merge ke `feat/wakaf-maker-checker`.

| Gelombang | Terminal (`--name`) | Agent | Bergantung pada |
|---|---|---|---|
| 1 | `wkmc-db` | `nuwis-db-migrator` + `nuwis-seed-gen` | — |
| 1 | `wkmc-api` | `nuwis-python-builder` | kontrak specs §3 |
| 1 | `wkmc-bff` | `nuwis-bff-builder` | kontrak specs §5 (api-python path identik zakat) |
| 2 | `wkmc-ui` | `nuwis-ui-builder` | menu key (wkmc-db) + endpoint (wkmc-bff) ter-merge |
| 2 | `wkmc-test` | `nuwis-test-gen` | wkmc-api + wkmc-bff ter-merge |
| 3 | (in-process, read-only) | `nuwis-security-reviewer` | semua ter-merge; HIGH → kembali ke builder |

Urutan merge: db → api → bff → ui → test (konflik minimal; file disjoint per layer).

---

## Fase 0 — Dokumen (sesi ini)

- [x] Analisis zakat authorization (core, dispatcher `budget_owner`, BFF, UI) + wakaf parameter (M6)
- [x] `specs.md`, `plan.md`, `docs/adr/0001-otorisasi-wakaf-port-generik.md`
- [x] **Konfirmasi user**: Q1 (DB diverifikasi), Q2 sub-key, Q3 peran, Q4 cabang sendiri, Q5 rename API
- [x] Commit `[OTORISASI-WAKAF] docs(otorisasi-wakaf): specs, plan, ADR maker-checker budget owner`

## Fase 1a — DB & Seed (`wkmc-db`) · commit `feat(db)`

- [x] `infra/db/migrations/otorisasi/008_submission_budget_owner_hold_index.sql` — 2 index parsial (`payload->>'owner_id'`, `upper(payload->>'owner_code')`) WHERE `entity_type='budget_owner' AND status IN ('PENDING','PROCESSING')`; header APPLY TO + ROLLBACK; `CAST` bukan `::`
- [x] Header `-- APPLY TO: mziss_laz, mziss_wakaf` di 001–004 (komentar saja)
- [x] `infra/db/migrations/otorisasi/README.md` (atau bagian di `migrations/README.md`): urutan per portal (wakaf lewati 007)
- [x] `seed/seed-otorisasi-entity-config-wakaf.sql` → `mziss_wakaf` (`budget_owner`, menu_key `finance.monitoring.authorization`)
- [x] `seed/seed-menu-otorisasi-wakaf.sql` → `isf_auth_wakaf` (menu `finance.monitoring{,.authorization,.history}` + `role_menu_permission` sesuai Q3), `BEGIN/COMMIT`, idempoten
- [x] Perbaiki komentar salah `seed-pemilik-anggaran.sql` §3 (T4) — tanpa mengubah SQL
- [x] 3-way consistency: `menu-keys.ts` ↔ `routes.ts meta.menu_key` ↔ seed (dicek ulang setelah wkmc-ui)

## Fase 1b — api-python wakaf (`wkmc-api`) · commit `feat(api-python)`

- [x] `app/shared/scope.py` — port identik zakat
- [x] `app/modules/finance/monitoring/__init__.py`, `authorization/{__init__,schema,repo,service,router}.py` — port zakat:
  - core tanpa import modul entity; tambahan generik: `_VALIDATORS` + `register_validator`, `_SUBMIT_GUARDS` + `register_submit_guard` (menggantikan `HOLD_GUARDED_ENTITIES` statis — entity ber-guard tidak pernah bypass), `save_and_submit` menolak entity tanpa dispatcher (400)
  - validator dipanggil di `save_and_submit` & `update_and_submit` **sebelum** guard/insert; payload hasil validator yang disimpan
  - schema: `RejectIn.notes` min 1 max 500; `Bulk*In.ids` 1–100; `ApproveIn.notes` max 500
- [x] `authorization/registry.py` — `register_defaults()`: dispatcher + validator + guard `budget_owner`
- [x] `finance/master/parameter/service.py`:
  - hapus `create_owner/update_owner/delete_owner` langsung; tambah `validate_payload`, `create_from_payload` (+ `_create/_update/_delete` dengan `FOR UPDATE`), `hold_guard`
  - field English (alias SELECT: `ownerid AS owner_id`, …) di list/detail/lookup (T3)
  - delete: `transaction.budget.ownerid` (T2); validator `owner_code` ≤ 10, `owner_name` ≤ 100
- [x] `parameter/router.py` — path `/finance/master/parameter/budget-owner{,/lookup,/{owner_id}}` GET saja; hapus POST/PUT/DELETE; `schema.py` field English
- [x] `app/main.py` — include `authorization_router`; lifespan: `register_defaults()` + `sweep_stale_processing()` sekali + `run_sweeper_forever()` task (cancel saat shutdown)
- [x] Tests `tests/otorisasi/` (port `test_service.py`, `test_repo.py`, `test_list_status_filter.py` zakat + baru):
  - self-approve 403 (case/spasi berbeda), approve ganda → 1 sukses, reject non-PENDING 409
  - execute_dispatch idempoten; dispatcher gagal → PENDING + `dispatch_error` aman; sweeper 3 cabang
  - validator: action asing 422, key asing dibuang, snapshot `before` dari DB, kode duplikat 409, parent detail 422
  - guard: submission kedua untuk owner sama → 409
  - budget_owner tidak pernah `bypassed_auth` meski user punya limit
  - dispatcher: atomik (gagal hierarchy → rollback), `userpengubah == submitted_by`, delete dengan anggaran/child → error
  - router parameter: POST/PUT/DELETE → 405
  - update `tests/test_budget_owner.py` (M6) mengikuti API baru
- [x] `sudo -n docker exec isf-wakaf-api-python python -m pytest tests -q` (nama container: cek `docker ps`; **tidak restart**)

## Fase 1c — BFF wakaf (`wkmc-bff`) · commit `feat(bff)`

- [x] `app/services/session_ctx.py` — port zakat
- [x] `app/services/auth.py` — `has_menu`, `menus_allow`; `require_menu` validasi `action` (`VALID_ACTIONS`)
- [x] `app/modules/finance/monitoring.py` — endpoint specs §5.2; `_ENTITY_MENU` §5.3 (fail-closed); sanitasi payload §5.4; audit §5.5; `quote(str(id), safe="")` untuk path param internal (L-e); timeout 30 dtk
- [x] `app/modules/finance/master.py` — `budget-owner` GET saja; hapus POST/PUT/DELETE + `_with_actor`/`_audit_owner` yang tak terpakai
- [x] `app/main.py` — include router
- [x] Tests `tests/test_authorization_wakaf.py`: 401 tanpa login; 403 tanpa monitoring edit (approve/reject/bulk); 403 entity_type asing; 403 action asing; sub-key create/edit/delete dipetakan benar; `submitted_by`/`user_id` di payload dibuang; `user_id`/`authorizer_id` = session; single-branch → `branch_code` dikunci + `scope_branch` terkirim; bulk `ids` > 100 → 422; method tulis budget-owner lama → 404/405; update `test_budget_owner_actor.py`
- [x] `apps_wakaf/bff-api/test.sh`

## Fase 2a — UI wakaf (`wkmc-ui`) · commit `feat(web-vue)`

- [x] `src/types/authorization.ts`, `components/authorization/{StatusBadge,SubmissionDetailDrawer}.vue`, `components/authorization/payload/BudgetOwnerPayload.vue`
- [x] `views/monitoring/{AuthorizationView,SubmissionHistoryView}.vue` (pagination atas 25, auto-refresh 5 dtk, checkbox PROCESSING nonaktif, bulk approve/tolak, alert PERLU_CEK_MANUAL)
- [x] `routes.ts`, `menu.ts` (grup Monitoring), `menu-keys.ts`
- [x] Budget owner: rename modal → `BudgetOwnerFormModal.vue`/`BudgetOwnerDeleteModal.vue`, `save-and-submit`, path `budget-owner` (T1), field English, banner otorisasi, 409 hold → toast
- [x] Riwayat: "Ubah & Kirim Ulang" REJECTED → `PUT save-and-submit/{id}`
- [x] `sudo -n docker exec isf-wakaf-web-vue npx vue-tsc --noEmit` + vitest bila ada

## Fase 2b — E2E (`wkmc-test`) · commit `test(e2e)`

- [x] `testing/api-e2e/e2e-wakaf-budget-owner-maker-checker.sh` (BFF `:7001`, pola `_internal-token.sh`/`setup-e2e-users.sh`, kredensial dari env — **tanpa password di file**): login maker → create/edit/delete → PENDING; maker approve sendiri → 403; login checker → approve → poll AUTHORIZED → GET owner berubah; reject → REJECTED → update-and-submit; dua edit bersamaan → 409; POST budget-owner langsung → 404/405; cleanup owner uji
- [x] Tambah ke `testing/README.md`

## Fase 3 — Review & integrasi (orkestrator)

- [x] Merge layer → `feat/wakaf-maker-checker`; jalankan seluruh test wakaf + `git diff main -- apps_zakat/` kosong (kecuali disepakati)
- [x] `nuwis-security-reviewer` atas diff branch (B6–B9, B12–B15, identitas, scope, XSS, log). HIGH → kembali ke builder → review ulang
- [x] Update `docs/todos/2026-12-04-002-security-audit-full/plan.md` L-m → selesai di branch (prod pending)
- [x] Update CLAUDE.md bagian Otorisasi: wakaf kini punya otorisasi (entity `budget_owner`), registry per portal
- [ ] Bersihkan worktree turunan (`git worktree remove`, `hc rm`)
- [ ] Tampilkan instruksi apply + verify (specs §10) — **apply menunggu konfirmasi user**

### Catatan hasil (2026-12-04)
- Test: api-python wakaf 193 passed / 1 skipped; BFF wakaf 214 passed (61 error = test butuh DB auth, sama dengan baseline); `vue-tsc` wakaf bersih. Dijalankan di container sekali-pakai image zakat (tidak ada container wakaf berjalan).
- Temuan saat review orkestrator: PK `budgetowner.ownerid` / `budgetownerhierarchy.hierarchyid` tanpa default/identity (mziss_wakaf **dan** mziss_laz_dev) → dispatcher wakaf memakai `nextval('transaction.seq_budgetowner' / 'seq_budgetownerhierarchy')`. **Zakat belum diperbaiki** (todo terpisah).
- Security review: 0 HIGH, 1 MEDIUM (gate manual BFF tidak memvalidasi session penuh) → diperbaiki `dc51e65`; `/pending/` single-branch tanpa cabang utama → 403.
- `apps/bff-api/test.sh` wakaf tidak diubah. E2E belum dijalankan (butuh migrasi + stack wakaf).
## Fase 4 (todo terpisah, bukan cakupan ini)

- [ ] Refactor zakat ke core+registry identik wakaf + parity guard `scripts/check-otorisasi-core-parity.sh` (ADR-0001 Fase 2)
- [ ] Selaraskan RBAC budget owner zakat (T5)
- [ ] Entity wakaf berikutnya (bank, kas, transaksi) cukup registry + `_ENTITY_MENU` + seed entity_config

---

## Risiko

| Risiko | Mitigasi |
|---|---|
| Schema `otorisasi` belum ada di `mziss_wakaf` saat kode dideploy | Urutan deploy DB → kode (specs §10.2); startup sweeper sudah `try/except` (tidak menggagalkan boot) |
| Hold guard memegang koneksi kedua saat insert (pola zakat) → pool habis di beban tinggi | Master data volume rendah; guard memakai advisory lock xact (lepas otomatis) |
| User wakaf kehilangan kemampuan ubah langsung (perubahan proses bisnis) | Disetujui user 2026-12-04 (L-m); banner di UI; panduan operator via `/nuwis-userguide` menyusul |
| Core wakaf ≠ zakat sampai Fase 4 (drift) | Perubahan core tercatat di ADR; parity guard di Fase 4 |

### Aktivasi dev (2026-12-04)
- Migrasi `otorisasi/001–006` + `008` + `seed-otorisasi-entity-config-wakaf.sql` → `mziss_wakaf`; `seed-menu-otorisasi-wakaf.sql` → `isf_auth_wakaf` (diterapkan).
- `infra/.env` (lokal, gitignored): ditambah `DATABASE_URL_WAKAF`, `DWH_DATABASE_URL_WAKAF`, `ISF_AUTH_DATABASE_URL_WAKAF` (server/kredensial sama dengan zakat, nama DB beda).
- Stack wakaf dibangun (`isf-wakaf-*:dev`) dan dijalankan dengan override lokal yang mengikat `bff-api`/`web-vue` ke `127.0.0.1` (7001/5174) — tidak terekspos publik.
- Password dev `test1234` di-set untuk `RAIS` (maker, KEU/ACC) dan `YANITA` (checker, SPVACC/SPVKEU) di `isf_auth_wakaf.user_credentials` atas persetujuan user; hash lama dicadangkan di luar repo.
- E2E `testing/api-e2e/e2e-wakaf-budget-owner-maker-checker.sh`: **50 lulus, 0 gagal**. Data uji (owner `E2E…`) dibuat & dihapus lewat dispatcher; submission/approval_log tersisa sebagai histori.
- Sequence `seq_budgetowner`/`seq_budgetownerhierarchy` di `mziss_wakaf` ≥ MAX(id) (cek read-only).
