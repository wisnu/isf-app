# plan — fund-parameter-master

Workflow: CRUD · Kompleksitas RENDAH · Portal zakat · Urutan: (db) → api-python → bff → seed → web-vue → e2e → verify.
Jangan commit sebelum diminta; format commit `[FUND-PARAMETER] feat(scope): subject`.

## 0. Keputusan awal (blokir bila belum dijawab — lihat SUMMARY.md)
- [ ] D1 Strategi ID (advisory-lock+MAX+1 **rekomendasi** vs migration setval+nextval)
- [ ] D2 Hak tulis ADM-only (parity) vs tambah SPVADM/PHP/SPVPHP
- [ ] D3 Tampilkan/izinkan edit `code`/`npwz_code`? (default: tampil read-only, tak bisa diedit)
- [ ] D4 Larang nama duplikat (rekomendasi ya) & cek `workareaidinitial` saat hapus (rekomendasi ya)

## 1. db-migration (nuwis-db-migrator)
- [ ] Tidak ada tabel/kolom baru → **tidak ada migration** bila D1 = advisory lock.
- [ ] (hanya jika D1 = sequence) `infra/db/migrations/fund/…setval-workarea-fieldofwork.sql`, idempotent, zakat only.

## 2. api-python (nuwis-python-builder) — `apps_zakat/api-python/app/modules/fundraising/parameter/`
- [ ] `work_area/{schema,service,router}.py`: list/get/create/update/delete (§4.1), Pydantic `name` trim 1–100
- [ ] `field_of_work/{schema,service,router}.py`: idem, name 1–60; update TIDAK menyentuh `fnpwzcode`/`fworkcode`
- [ ] `_next_id()` helper (advisory lock + MAX+1) di dalam transaksi
- [ ] Delete guard in-use + duplikat check; pesan Indonesia, tanpa bocor error DB
- [ ] Daftarkan router di `app/main.py` (prefix `/api`) — jangan ubah `donors/router.py` lookup
- [ ] pytest `tests/fundraising/test_parameter_master.py`: create→list→update→delete, duplikat, in-use (id dipakai donor), id bukan 0, panjang >100/60 → 422, update tidak meng-NULL fnpwzcode

## 3. bff-api (nuwis-bff-builder) — `apps_zakat/bff-api/app/modules/fundraising/parameter.py`
- [ ] Router `/api/fundraising/parameter/work-areas` & `/field-of-work` (GET list/detail, POST, PUT, DELETE) + `require_menu`
- [ ] Audit_log create/update/delete
- [ ] Register di `bff-api/app/main.py`
- [ ] Test wrapper: 403 `MENU_DENIED` untuk PHP/SPVPHP pada POST/PUT/DELETE; 401 tanpa sesi

## 4. seed (nuwis-seed-gen) — `infra/db/migrations/seed/seed-menu-fundraising-parameter.sql`
- [ ] `isf_auth.menu` ×2 (group_label 'Penghimpunan', route_path, sort_order setelah bsz)
- [ ] `isf_auth.role_menu_permission`: ADM {view,tambah,edit,hapus}; PHP/SPVPHP/SPVADM {view}; `ON CONFLICT DO NOTHING`
- [ ] Terapkan ke `isf_auth_zakat` (hanya ke DB dev oleh orchestrator); login ulang agar `menus[]` ter-update
- [ ] 3-way sync: `menu-keys.ts` ↔ route `meta.menu_key` ↔ seed

## 5. web-vue (nuwis-ui-builder) — `apps_zakat/web-vue/src/modules/fundraising/`
- [ ] `shared/constants/menu-keys.ts`: tambah 2 key
- [ ] `routes.ts`: 2 route (name English, `meta.menu_key`, `domain:'fundraising'`)
- [ ] `menu.ts`: grup "Parameter" + 2 item
- [ ] `views/parameter/WorkAreaView.vue`, `FieldOfWorkView.vue` (+ composable/type bila perlu)
- [ ] Paginator di atas, default 25, "Showing X–Y of Z"; modal form; konfirmasi hapus via Modal; toast/loading; `v-if` aksi dari `auth.menus`
- [ ] `vue-tsc --noEmit` bersih (`sudo -n docker exec isf-zakat-web-vue npx vue-tsc --noEmit`)

## 6. e2e (nuwis-test-gen)
- [ ] `testing/api-e2e/e2e-fund-parameter-master.sh` (curl): login ADM → CRUD kedua master → delete in-use (ambil id yang dipakai donor) = 409 → login PHP: GET 200, POST 403 → bersihkan data uji
- [ ] Jangan menaruh password/DSN di skrip (baca dari env runtime)

## 7. verify & docs
- [ ] `/nuwis-verify fund-parameter-master --portal=zakat` (parity: validasi nama kosong, hapus in-use, ADM-only tulis, fnpwzcode terjaga)
- [ ] `/nuwis-security fund-parameter-master` (authz per aksi, SQLi, audit)
- [ ] (opsional) `/nuwis-userguide` panduan operator "Parameter Penghimpunan"
- [ ] Smoke manual: form donor individu masih memuat dropdown Kantor Wilayah & Bidang Pekerjaan setelah CRUD

## Ketergantungan
- Form Donor Individu (`donor/…`, lookup) — hanya konsumen; tidak diubah.
- Tidak bergantung pada grup 013 lain; menu grup "Parameter" mungkin juga dipakai todo fund lain (target penghimpunan `fDaftarTarget*`, `fParamKorporat` di folder Parameter yang sama) → koordinasikan agar tidak membuat grup "Parameter" ganda di `menu.ts`.
