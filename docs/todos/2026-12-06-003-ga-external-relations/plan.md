# Plan: Hubungan Eksternal (`generalaffair`)

- **Dibuat**: 2026-12-06
- **Target Portal**: Zakat (`mziss_laz_dev` / `isf_auth_zakat_dev` untuk dev; `mziss_laz` / `isf_auth_zakat` untuk prod — jangan sentuh portal wakaf)
- **Tipe**: Master / CRUD (Master–Detail) · **Kompleksitas**: SEDANG
- **Urutan Eksekusi**: Keputusan D1–D5 → (DB jika perlu) → `api-python` → `bff-api` → `seed` → `web-vue` → `e2e` → `verify` & `security`

---

## 0. Keputusan Awal (Blokir Fase B sebelum dikonfirmasi — lihat `SUMMARY.md` / `specs.md`)

- [ ] **D1**: Strategi ID generation (`nextval('personalia.seq_*')` / advisory lock `MAX+1` vs migration sinkronisasi `personalia.id_gen`)
- [ ] **D2**: Granularitas permission (`ADM`, `GA`, `SPVGA` penuh vs pembatasan `hapus`, serta apakah `ADMIN` ikut di-seed)
- [ ] **D3**: Scope cabang (Master global parity legacy vs migration `branchcode` per tabel)
- [ ] **D4**: Perilaku hapus Wilayah/Organisasi (`409 IN_USE` vs cascade) & guard hapus `personalia.individu`
- [ ] **D5**: Validasi unik (`region_area_code`/`name`, `extorgcode`) & field wajib kontak

---

## 1. Layer DB / Migration (`nuwis-db-migrator`)

- [ ] Tidak ada tabel/kolom baru bila D1 = `seq_*` / advisory lock dan D3 = global.
- [ ] *(Kondisional jika D1/D3 memilih DDL)* `infra/db/migrations/V{NNN}__ga-external-relations.sql` (zakat-only; selalu pakai `CAST(x AS type)`, bukan `::`).
- [ ] Pastikan **4 tabel kosong** (`islamorganization`, `islamorgcontactperson`, `newsagency`, `journalist`) tidak ditulis; gunakan `personalia.externalorganization` & `personalia.externalcontact` + `personalia.regionrepresentation` (PK `regionrepresentionid`).

---

## 2. Layer Python API (`nuwis-python-builder`) — `apps_zakat/api-python`

- [ ] `apps_zakat/api-python/app/modules/generalaffair/external_relations/__init__.py`
- [ ] `apps_zakat/api-python/app/modules/generalaffair/external_relations/schema.py` — Pydantic v2 English snake_case + validasi `Field(min_length, max_length)` & trim
- [ ] `apps_zakat/api-python/app/modules/generalaffair/external_relations/service.py`:
  - CRUD Regions (`personalia.regionarea`) + Representatives (`personalia.regionrepresentation` + `personalia.individu`, PK `regionrepresentionid`)
  - CRUD Islamic Organizations (`extorgtype='I'`) + Contacts (`extcontacttype='O'`, `extorgcontacttype='I'`)
  - CRUD News Agencies (`extorgtype='N'`) + Journalists (`extcontacttype='O'`, `extorgcontacttype='J'`)
  - Proyeksi kolom eksplisit pada `personalia.individu` (larang `SELECT *`)
  - Guard `conn.transaction()`, parameter asyncpg `$1..$n`, escape `%`/`_` di `ILIKE`, `pg_advisory_xact_lock` / `seq_*`, delete guard `personalia.employee` & parent-child ownership
- [ ] `apps_zakat/api-python/app/modules/generalaffair/external_relations/router.py` (`prefix="/generalaffair/external-relations"`, pakai `safe_error()`, tanpa auth/session logic)
- [ ] Daftarkan router di `apps_zakat/api-python/app/main.py` dengan `prefix="/api"`
- [ ] `apps_zakat/api-python/tests/generalaffair/test_external_relations.py` — test CRUD 3 submodul, discriminator isolation (`'I'` tidak muncul di `'N'` & sebaliknya), mismatch parent-child 404, delete guard 409, validasi panjang 422

---

## 3. Layer BFF (`nuwis-bff-builder`) — `apps_zakat/bff-api`

- [ ] `apps_zakat/bff-api/app/modules/generalaffair/external_relations.py`:
  - Prefix `/api/generalaffair/external-relations`
  - `Depends(require_menu(menu_key))` sesuai 3 `menu_key` & HTTP method (`GET`→`view`, `POST`→`tambah`, `PUT`→`edit`, `DELETE`→`hapus`)
  - `current_user_id_or_401` + `resolve_branch` (untuk jejak `branchcode` bila mengisi `individu`)
  - Proxy via `get_api_python` / `post_api_python` (`internal_client`)
  - `AuditWriter.log(...)` hanya mencatat **metadata ID & aksi** (dilarang mencatat nama/alamat/no HP PII ke `isf_auth.audit_log` atau logger)
- [ ] Daftarkan router di `apps_zakat/bff-api/app/main.py`
- [ ] Test BFF (`apps_zakat/bff-api/tests/test_ga_external_relations.py`): 401 tanpa sesi, 403 `MENU_DENIED` untuk role di luar `ADM`/`GA`/`SPVGA`, verifikasi payload `audit_log` bebas PII

---

## 4. Layer Seed (`nuwis-seed-gen`) — `infra/db/migrations/seed/`

- [ ] `infra/db/migrations/seed/seed-menu-ga-external-relations.sql`:
  - `isf_auth.menu` untuk 3 key (`generalaffair.external-relations.region`, `generalaffair.external-relations.islamic-org`, `generalaffair.external-relations.news-agency`), `group_label='Hubungan Eksternal'`, `sort_order` 1006–1008, `status='A'`
  - `isf_auth.role_menu_permission` untuk `ADM`, `GA`, `SPVGA` sesuai Keputusan D2 (`ON CONFLICT DO NOTHING`)
- [ ] Apply **hanya** ke `isf_auth_zakat_dev` (baca DSN runtime dari `infra/.env`, tanpa echo/log DSN)
- [ ] Verifikasi 3-way consistency: `menu-keys.ts` ↔ `modules/generalaffair/routes.ts` ↔ `seed-menu-ga-external-relations.sql`

---

## 5. Layer UI (`nuwis-ui-builder`) — `apps_zakat/web-vue`

- [ ] `apps_zakat/web-vue/src/shared/constants/menu-keys.ts` — tambah 3 menu key `generalaffair.external-relations.*`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/routes.ts` — tambah 3 route dengan `meta: { menu_key }` (English kebab-case)
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/menu.ts` — tambah group `Hubungan Eksternal`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/components/external-relations/ExternalOrgTableModal.vue` & `ContactDrawer.vue`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/views/external-relations/RegionAreaListView.vue`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/views/external-relations/IslamicOrgListView.vue`
- [ ] `apps_zakat/web-vue/src/modules/generalaffair/views/external-relations/NewsAgencyListView.vue`
- [ ] Kepatuhan UI: `<script setup lang="ts">`, `TablePagination` di atas tabel (default 25), `shared/api/client.ts`, `v-if="auth.hasMenu(...)"`, konfirmasi hapus via `Modal`, tanpa `v-html` / `console.log`
- [ ] Jalankan `node scripts/codemod-visual-tokens.mjs --check` dan `npx vue-tsc --noEmit` (nol error)

---

## 6. Layer Test & Security (`nuwis-test-gen` & `nuwis-security-reviewer`)

- [ ] `testing/api-e2e/e2e-ga-external-relations.sh` (curl via BFF `:7000`, baca credential runtime tanpa mencetak password/DSN, login → CRUD 3 entitas + kontak → cleanup data uji)
- [ ] Jalankan `/nuwis-verify` (parity legacy + 3-way consistency)
- [ ] Jalankan security review (`/nuwis-security ga-external-relations`, checklist A1–F11) — **wajib lulus tanpa temuan HIGH** (dan tanpa kebocoran PII di log/`audit_log`/response)

---

## 7. Verifikasi Akhir

- [ ] Restart container dev (`api-python`, `bff-api`, `web-vue`) & jalankan `bash testing/api-e2e/e2e-ga-external-relations.sh`
- [ ] Smoke test UI manual pada 3 halaman (search, pagination di atas, tambah/ubah/hapus master & kontak, dark mode/theme tokens)
