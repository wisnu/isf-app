# Plan: Pengumuman Setelah Login (Announcement)

Portal: zakat · Spesifikasi: `specs.md` (sama folder) · Urutan: db → python → bff → seed → ui → test → security.
Semua builder: jangan sentuh `infra/.env`, jangan tulis secret/DSN, jangan push/merge, jangan migrasi/apply DB tanpa izin.
Jangan cross-apply ke wakaf. Dev DB = `isf_auth_zakat_dev` (+ `mziss_laz_dev` read-only untuk `enterprise.peran`). **Jangan** `isf_auth_zakat` (prod).
Naming English (CLAUDE.md #11). SQL baru pakai `CAST(x AS type)`, bukan `::`.

## Layer 1 — DB (nuwis-db-migrator, haiku)
- [ ] `infra/db/migrations/isf_auth/add-announcement.sql` — 3 tabel + index persis DDL di specs.md "Model Data" (idempoten `IF NOT EXISTS`, `BEGIN/COMMIT`). Header komentar: portal-neutral, apply ke `isf_auth_*_dev` dahulu.
- [ ] Verifikasi (izin apply ke **dev saja**, DSN dari `infra/.env` tanpa menampilkannya): `\d isf_auth.announcement*`; jalankan dua kali (idempoten).

## Layer 2 — Python API (nuwis-python-builder, haiku) — paralel dgn L1 (kode), uji setelah L1 ter-apply
Brief:
```
PORTAL: zakat
MODULE: apps_zakat/api-python/app/modules/appadmin/announcement/
ENDPOINTS: specs.md §Endpoint API (admin /api/appadmin/announcements + user /api/announcements/{active,{id}/read})
BUSINESS_LOGIC: specs.md (validasi, state turunan, kondisi "terlihat" satu fungsi dipakai ulang)
DB_TABLES: isf_auth.announcement, announcement_role, announcement_read (pool isf_auth); enterprise.peran (pool bisnis, read-only)
DISCRIMINATORS: — (bukan migrasi)
```
- [ ] `.../appadmin/announcement/schema.py` — Pydantic: `AnnouncementIn` (validator panjang/enum/role_ids/periode), `AnnouncementOut`, `ActiveAnnouncementOut`, `StatusIn`.
- [ ] `.../appadmin/announcement/service.py` — `list/get/create/update/set_status/delete`, `lookup_roles`, `list_active(user_id,tenant_id,roles)`, `mark_read(id,user_id,tenant_id,roles)`, `_visible_to`, `derive_state(...)` (pure). Header+role dalam **satu transaksi** (`get_isf_auth_pool().acquire()` + `conn.transaction()`); semua parameter terikat; filter `tenant_id` di setiap query; `require_actor()` untuk `created_by/updated_by`.
- [ ] `.../appadmin/announcement/router.py` — dua router: `router` (prefix `/announcements`, di-include ke `appadmin/router.py`) dan `user_router` (prefix `/announcements`, didaftarkan di `app/main.py` mengikuti pola registrasi router appadmin — baca dulu cara `appadmin` di-mount). `safe_error` untuk error tak terduga.
- [ ] `.../appadmin/announcement/__init__.py`; edit `appadmin/router.py` (`include_router`).
- [ ] `apps_zakat/api-python/tests/appadmin/test_announcement.py` — unit test sesuai specs "Strategi Uji" (pure function + validasi skema; DB-test bila fixture ada).

## Layer 3 — BFF (nuwis-bff-builder, haiku) — setelah L2 path final
- [ ] `apps_zakat/bff-api/app/modules/appadmin/announcement.py` (router prefix `/api/appadmin/announcements`) — CRUD + `PATCH /{id}/status` + `GET /lookup/roles` dengan `Depends(require_menu("appadmin.announcement"))`; suntik `tenant_id` (`active_tenant_id`) & `created_by/updated_by` (user_id) dari session; `seg()`/`Path(pattern=...)` untuk `{id}` (`^[0-9]{1,18}$`); audit `announcement_*` tanpa `body`.
- [ ] `apps_zakat/bff-api/app/modules/announcement/router.py` (+ `__init__.py`; prefix `/api/announcements`) — `GET /active`, `POST /{id}/read`: `current_user_id_or_401`, ambil `user_id/active_tenant_id/roles` dari `request.session` (roles UPPER/strip), **tanpa** field identitas dari klien.
- [ ] `apps_zakat/bff-api/app/main.py` — `include_router` untuk dua router baru (dekat `admin_router`, ~baris 330).
- [ ] Konfirmasi path final ke architect sebelum L5: admin `GET/POST /api/appadmin/announcements`, `GET/PUT/DELETE /api/appadmin/announcements/{id}`, `PATCH .../{id}/status`, `GET .../lookup/roles`; user `GET /api/announcements/active`, `POST /api/announcements/{id}/read`.

## Layer 4 — Seed (nuwis-seed-gen, haiku)
- [ ] `infra/db/migrations/seed/seed-menu-announcement.sql` — `isf_auth.menu` (`appadmin.announcement`, label "Pengumuman", `group_label`/`sort_order` mengikuti baris appadmin existing, route `/appadmin/announcements`) + `isf_auth.role_menu_permission` ADM × `view,tambah,edit,hapus`; `ON CONFLICT` idempoten; blok "3-Way Consistency Check" seperti `seed-menu-cash-advance-monitor.sql`. Hanya zakat.
- [ ] Apply ke `isf_auth_zakat_dev` saja (DSN `ISF_AUTH_DATABASE_URL_ZAKAT` dari `infra/.env`, host `host.containers.internal`→`localhost`; jangan echo DSN). Konfirmasi key ke architect sebelum L5.

## Layer 5 — UI (nuwis-ui-builder, haiku) — setelah L3+L4 terkonfirmasi
Skill: `vue-primevue-zakat-ui`. Brief:
```
PORTAL: zakat
PAGE: apps_zakat/web-vue/src/modules/appadmin/views/announcements/AnnouncementsView.vue
MENU_KEY: appadmin.announcement (terkonfirmasi di seed)
API_ENDPOINT: path admin & user dari L3 (terkonfirmasi di BFF)
FIELDS: specs.md §Endpoint API (item list + body form)
UI_FLOW: specs.md §UI (tabel+pagination atas, form modal, hapus konfirmasi modal, modal post-login antrean)
```
- [ ] `apps_zakat/web-vue/src/modules/appadmin/views/announcements/AnnouncementsView.vue`
- [ ] `.../announcements/components/AnnouncementFormModal.vue` (+ `AnnouncementLevelBadge.vue` bila perlu); tipe di `src/modules/appadmin/types/announcement.ts`.
- [ ] `apps_zakat/web-vue/src/app/stores/announcement.store.ts` — queue, `fetchActive`, `markRead`, `reset`.
- [ ] `apps_zakat/web-vue/src/shared/components/AnnouncementModal.vue` — `Modal.vue`, Lucide, `whitespace-pre-line`, tanpa `v-html`, `critical` tidak dismissable.
- [ ] `apps_zakat/web-vue/src/app/App.vue` — pasang `<AnnouncementModal v-if="showShell && !passkeyOffer" />` + trigger fetch per login & reset saat logout; baca `push-prompt.store.ts`/`PushNotificationsDialog.vue` untuk gate non-tumpang-tindih (tidak mengubah perilaku dialog lama).
- [ ] `apps_zakat/web-vue/src/modules/appadmin/routes.ts` — `/appadmin/announcements`, name `appadmin-announcements`, `meta: { title: 'Pengumuman', menu_key: 'appadmin.announcement', domain: 'appadmin' }` (tanpa `as MenuKey`).
- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah `'appadmin.announcement'`.
- [ ] `apps_zakat/web-vue/src/modules/appadmin/menu.ts` — item "Pengumuman" (`menu_key`) di grup yang sesuai.
- [ ] Verifikasi: `sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit` (untuk worktree: ikuti memory *worktree-test-commands* — `docker run` dengan bind-mount worktree).

## Layer 6 — Test (nuwis-test-gen, haiku)
- [ ] `testing/api-e2e/e2e-announcement.sh` — 11 skenario di specs "Strategi Uji"; pola `e2e-admin-role-menu.sh` (arg `zakat|wakaf`, `_internal-token.sh`, user ADM + user terbatas dari `setup-e2e-users.sh`, cleanup judul `E2E-`).
- [ ] (UI-E2E opsional) skenario modal di `testing/ui-e2e/scenarios/` mengikuti konvensi minimal (satu file per modul; tanpa flag baru).

## Layer 7 — Verifikasi & keamanan
- [ ] Apply migrasi + seed (dev) → restart `api-python bff-api web-vue` (compose dev zakat via perintah di memory *dev-environment*) → logout+login ADM.
- [ ] `bash testing/api-e2e/e2e-announcement.sh zakat` → semua PASS.
- [ ] Pytest: `python -m pytest tests/appadmin/test_announcement.py -v` (api-python, via `docker run` untuk worktree).
- [ ] `nuwis-security-reviewer` pada diff — fokus: anti-IDOR route user, tenant isolation, authz admin, XSS (`v-html`), log/audit tanpa `body`. HIGH wajib diperbaiki.
- [ ] Browser QA (URL https easypanel): modal muncul, urutan critical dulu, "Mengerti" tak muncul lagi setelah reload, user role lain tidak melihat target-role.

## Mirror ke Wakaf (pekerjaan lanjutan, BUKAN bagian build ini)
- [ ] Apply `add-announcement.sql` ke `isf_auth_wakaf_dev`.
- [ ] Seed wakaf terpisah `seed-menu-announcement-wakaf.sql` (jangan reuse file zakat tanpa konfirmasi).
- [ ] Salin modul api-python/BFF/UI ke `apps_wakaf/`; sesuaikan perbedaan `appadmin/admin.py` wakaf.
- [ ] `e2e-announcement.sh wakaf`; catat di CLAUDE.md bila pola bersama berubah.

## File yang disentuh (ringkas)
DB/seed: `infra/db/migrations/isf_auth/add-announcement.sql`, `infra/db/migrations/seed/seed-menu-announcement.sql`
api-python: `app/modules/appadmin/announcement/{__init__,router,service,schema}.py`, `app/modules/appadmin/router.py`, `app/main.py`, `tests/appadmin/test_announcement.py`
BFF: `app/modules/appadmin/announcement.py`, `app/modules/announcement/{__init__,router}.py`, `app/main.py`
UI: `modules/appadmin/{routes,menu}.ts`, `modules/appadmin/views/announcements/**`, `modules/appadmin/types/announcement.ts`, `app/stores/announcement.store.ts`, `shared/components/AnnouncementModal.vue`, `shared/constants/menu-keys.ts`, `app/App.vue`
Test: `testing/api-e2e/e2e-announcement.sh`
