# Plan: Security Hardening Lanjutan
**Dibuat**: 2026-12-04
**Analisis**: [`analysis.md`](analysis.md) (ID temuan `S1`–`S16` merujuk ke sana)
**Deploy**: [`deploy-runbook.md`](deploy-runbook.md) — urutan migrasi, env, kode, seed, verifikasi
**Target**: portal zakat dulu, lalu wakaf
**Status**: Fase 0 tersisa deploy prod; Fase 1–6 belum mulai

## Cara melanjutkan

1. Kerjakan per fase. Setiap item punya **kriteria selesai**; centang `[x]` hanya bila kriteria terpenuhi
   dan test lulus.
2. Paralel aman: satu agent per fase/layer di git worktree terpisah
   (`git worktree add ../isf-app-wt/<nama> -b fix/<nama> dev`), lalu merge ke `dev` setelah test.
3. Setelah tiap fase: jalankan test (lihat §Verifikasi), bandingkan dengan baseline, tulis commit hash di
   kolom item.
4. Commit: `[SECURITY] fix(<scope>): ...` (lihat Commit Convention di CLAUDE.md).

**Baseline test (2026-12-03, `dev` @ `78626ec`)**
- api-python zakat: 100 lulus, 23 gagal (test lama: `test_branch`, `test_budget`, `test_dashboard`, `test_histori_transaksi`)
- BFF zakat: 80 lulus, 12 gagal, 1 error (test lama dengan path usang)
- BFF wakaf `test_security_fixes.py`: 21 lulus

---

## Fase 0 — Perbaikan kritis (selesai di dev)

- [x] Approve atomik, maker ≠ checker, limit fail-closed, sweeper PROCESSING — `2336d10`
- [x] Extractor nominal `zis_multi_bank_upload` — `78626ec`
- [x] `require_menu` per aksi + session-injected identity/branch + dashboard gating + open redirect — `603a899`
- [x] Wakaf: build web-vue, path BFF ↔ api-python, hardening BFF — `c1b5e82`
- [x] Port dev api-python/report-api bind `127.0.0.1` — `603a899`
- [x] Backfill `role_menu_permission` di `isf_auth_zakat` & `isf_auth_wakaf` **dev**
- [ ] **Deploy prod**: jalankan `infra/db/migrations/seed/backfill-role-menu-actions.sql` ke `isf_auth_zakat`
      dan `isf_auth_wakaf` prod **sebelum** BFF baru jalan.
      *Selesai bila*: jumlah row `tambah/edit/hapus/detail` = jumlah row `view`; endpoint tulis tidak 403.
- [ ] **Uji manual**: approve batch upload penghimpunan di UI berakhir `A`, bukan `F`.
- [ ] **Uji manual**: smoke test approve/reject/bulk approve/sweeper terhadap DB dev (approve dua tab
      bersamaan → satu sukses, satu 409).
- [ ] Review keputusan: menu key admin ber-suffix aksi (`appadmin.roles.create`, dll.) kini juga butuh aksi
      turunan method. Pertahankan atau sederhanakan ke key induk + aksi.

---

## Fase 1 — Session & login (BFF) · S2, S4, S12

Scope: `apps_{zakat,wakaf}/bff-api/app/`

- [x] **S2a** Set `max_age` session (usul 8 jam) di `SessionMiddleware` (`app/main.py`), dikonfigurasi via env.
      *Selesai bila*: cookie punya `Max-Age`; test memverifikasi.
- [x] **S2b** Idle timeout: simpan `last_seen` di session, tolak (401) bila idle > N menit (usul 30), perbarui per request.
- [x] **S2c** Roles dibaca ulang dari auth DB per request (lewat cache singkat ≤ 60 dtk), bukan dari cookie,
      sehingga pencabutan role/branch berlaku tanpa logout. Termasuk `branch_access` & `primary_branch`.
      *Selesai bila*: test mencabut role di DB → request berikutnya (setelah TTL) 403.
- [x] **S2d** Session versioning: kolom/nilai `session_version` per user di `isf_auth.users`; naik saat
      password diubah, role diubah, atau admin klik "force logout"; session dengan versi lama → 401.
      (Butuh migrasi `infra/db/migrations/` — koordinasikan dengan `nuwis-db-migrator`.)
- [x] **S4** Rate limit login: maksimal 5 gagal per username + IP per 15 menit → 429 dengan pesan Indonesia;
      catat `login_rate_limited` di audit. Penyimpanan: tabel `isf_auth` atau in-memory per proses (pilih
      dan tulis alasannya). Berlaku juga untuk callback Google.
- [x] **S12** Hapus/mask email dari payload audit login Google.
- [x] Wakaf: `session.clear()` di login password (`apps_wakaf/bff-api/app/modules/core/auth.py`).
- Catatan implementasi (branch `fix/fase1-session`):
  - Titik tunggal: `services/auth.py:current_user_id_or_401` (dipakai `require_menu`/`require_any_menu`
    dan route core) — cek `iat` (absolut), `last_seen` (idle), `session_version`, lalu segarkan
    roles/branch dari **identity store api-python** (sumber roles = `enterprise.*`, bukan auth DB) dengan
    cache per user `SESSION_PROFILE_TTL_SECONDS` (60) dan tulis ulang ke `request.session`.
  - Migrasi `infra/db/migrations/isf_auth/add-session-version-and-login-failure.sql` (sudah diterapkan
    ke `isf_auth_zakat` & `isf_auth_wakaf` dev; **prod belum**). Endpoint baru
    `POST /api/appadmin/users/{id}/force-logout` (menu `appadmin.users.edit`, aksi `edit`); tombol FE belum.
  - S4 memakai tabel `isf_auth.login_failure` (konsisten lintas worker/container, tahan restart).
- Tindak lanjut Fase 1 (branch `fix/fase1-followup`):
  - [x] IP asli di balik Traefik: uvicorn `--proxy-headers` + env `FORWARDED_ALLOW_IPS`
        (default image `172.16.0.0/12,10.0.0.0/8,127.0.0.1`; compose dev `127.0.0.1`; jangan `*`).
  - [x] Rate limit kedua per username saja (`LOGIN_RATE_LIMIT_USER_MAX`, default 20 / 15 menit, 0 = mati);
        trade-off lockout didokumentasikan di `modules/core/login_rate_limit.py`.
  - [x] FE: 401 `UNAUTHORIZED` → bersihkan auth store + ke login (`reason=session_expired`) — zakat & wakaf.
  - [x] FE: LoginView pesan 429 `TOO_MANY_ATTEMPTS` + `sso_error=too_many_attempts` — zakat & wakaf.
  - [x] FE zakat: tombol "Paksa Logout" di admin users (wakaf: halaman users masih placeholder).

## Fase 2 — Scoping branch untuk route `/{id}` · S1, S16

Scope: `apps_zakat/bff-api/` + `apps_zakat/api-python/` (urut: api-python dulu, lalu BFF)

- [ ] Inventaris semua route `/{id}` BFF (GET/PUT/PATCH/DELETE + POST `.../{id}/...`) beserta tabel target
      dan kolom branch-nya; simpan sebagai tabel di file ini atau `scoping-inventory.md`.
  - [x] Finance: [`scoping-inventory-finance.md`](scoping-inventory-finance.md) (40 route; 38 di-scope,
        2 master global/sudah terfilter) — branch `fix/fase2-finance`
- [ ] api-python: setiap endpoint by-id menerima `branch_code` (opsional = all) dan menambahkan
      `AND <kolom_branch> = $n` pada SELECT/UPDATE/DELETE; data cabang lain → 404 (jangan bocorkan keberadaan).
      Mulai dari `finance/transaction/*`, lalu `distribution/*`, `fundraising/donors`, `generalaffair/document`.
  - [x] Finance (transaction, inquiry, budget, master, upload, monitoring/authorization termasuk
        approve/reject/bulk): `scope_branch` + `add_branch_filter` → 404 `NOT_FOUND`.
- [ ] BFF: semua route `/{id}` meneruskan branch hasil `session_ctx.resolve_branch` (single → `primary_branch`,
      all → kosong). Gunakan satu dependency bersama, bukan salinan `_resolve_branch`.
  - [x] Finance: semua route by-id meneruskan `session_ctx.branch_scope` (route ber-body lewat
        `modules/finance/_forward.py::forward_scoped`); path by-id usang ikut diperbaiki.
- [x] **S16** Ganti default `'001'` hard-coded untuk user all-access dengan `primary_branch` session atau
      pilihan eksplisit dari request. (finance: `transaction.py`, `budget.py`, `monitoring.py` →
      `resolve_branch`; branch `fix/fase2-finance`)
- [ ] Hapus salinan `_resolve_branch` / `_session` yang tidak dipakai lagi.
      *Selesai bila*: test E2E user single-branch (`RAIS`, branch 001) mengakses ID milik cabang lain →
      404 di semua modul; `testing/api-e2e/e2e-branch-scoping.sh` dibuat.
- Per domain (agent paralel):
  - [x] **distribution + fundraising + generalaffair** — inventaris
        [`scoping-inventory-distribution.md`](scoping-inventory-distribution.md): 57 route BFF / 50 endpoint
        api-python di-scope (guard `app/modules/distribution/scope_guard.py`, 404 untuk cabang lain);
        14 route master nasional (parameter distribusi, jenis dokumen) sengaja tidak di-scope.
        Create mustahiq/mitra kini menyimpan `branchcode`. Test: `tests/test_branch_scoping_distribution.py`
        (api-python & BFF), E2E `testing/api-e2e/e2e-branch-scoping-distribution.sh`. Branch `fix/fase2-other`.
        ~~Terbuka: list mustahiq/donatur/mitra/monitoring belum difilter branch~~
  - [x] List & lookup mustahiq/donatur/mitra/monitoring difilter branch untuk user single-branch
        (SELECT + COUNT; NULL tidak terlihat; 12 route). Branch `fix/list-scope`; detail & sisa terbuka di
        [`scoping-inventory-distribution.md`](scoping-inventory-distribution.md#list--lookup-branch-fixlist-scope).
  - [x] Celah sisa (branch `fix/scope-gaps`): donation-confirm list (scope dari session, `is_all_branch`
        client tidak diteruskan), list BSZ, lookup donatur form transaksi umum, ID lewat query param
        (`bsz/available-transactions?donor_id=`, `proposal/total-by-mustahiq?mustahiq_id=` → 404).
        Test `tests/test_scope_gaps.py` (api-python & BFF). Detail di
        [`scoping-inventory-distribution.md`](scoping-inventory-distribution.md#celah-sisa-branch-fixscope-gaps).
  - [x] Celah terbuka putaran 5 (branch `fix/open-gaps`): lookup donatur penghimpunan
        (`fund-collection/lookup/donor`, dulu selalu 500 + param BFF ≠ api-python) kini `search` +
        `scope_branch`; `POST /fundraising/bsz` cek `in_scope(DONOR)` + `TRANSACTION_ITEM` → 404.
        Test `tests/test_open_gaps.py` (api-python & BFF).
  - [x] Finance: `testing/api-e2e/e2e-branch-scoping-finance.sh` (RAIS; lulus terhadap kode branch ini).
        Salinan `_session`/`_resolve_receivable_branch` finance masih dipakai route list — belum dihapus.

## Fase 3 — Otorisasi lanjutan (api-python) · S3, S14, S15

Scope: `apps_zakat/api-python/app/modules/finance/monitoring/authorization/`, `.../transaction/_shared/`

- [x] **S3** Tolak approver yang sudah menyetujui level sebelumnya pada submission yang sama
      (cek `otorisasi.approval_log`). *Selesai bila*: test multi-level user sama → 403. — `f7e018f`
- [x] **S14** Kolom idempotency `dispatched_at` (atau `dispatch_key`) di `otorisasi.submission`, ditulis oleh
      dispatcher dalam transaksi yang sama dengan posting; sweeper hanya me-reset bila kolom kosong.
      (Migrasi `infra/db/migrations/otorisasi/`.) — `f7e018f`
- [x] **S15** Sweeper untuk `transaction.batchupload.authstatus='Q'` lebih tua dari N menit → `'F'` + pesan. — `f7e018f`
- [x] Perbarui `tests/otorisasi/*` ke path modul baru (`app.modules.finance.monitoring.authorization`)
      agar bisa di-collect lagi. — `f7e018f`

## Fase 4 — Upload & beban server · S5, S6

- [x] **S5** Batas ukuran upload (usul 10 MB, konfigurasi env) di BFF sebelum `file.read()`: baca bertahap,
      tolak 413 bila melebihi. Validasi ekstensi/MIME (`.xlsx`, `.xls`, `.csv` sesuai endpoint).
      Terapkan di zakat & wakaf.
      → `services/upload.py:read_upload` (zakat + wakaf), env `UPLOAD_MAX_BYTES` (default 10 MB);
      413 `PAYLOAD_TOO_LARGE`, 415 `UNSUPPORTED_MEDIA_TYPE` (ekstensi/MIME/signature), 422 file kosong.
      5 endpoint zakat (`finance/upload.py` ×4, `finance/budget.py` import); wakaf belum punya endpoint upload.
- [x] **S6** Bungkus pembuatan/parse workbook dengan `await asyncio.to_thread(...)` di report-api
      (`reports/service.py`, `distribution/service.py`) dan parse upload api-python (`hc_zis/parse.py`,
      `_shared/parse.py`, `zis_multi_bank/parse.py`).
      *Selesai bila*: dua export 50 ribu baris bersamaan tidak menghambat `/health`.
      → report-api zakat + wakaf: 33 `build_*_xlsx` di router lewat `asyncio.to_thread` ✔
        (`tests/test_export_offload.py`: 2 export bersamaan, `/health` & loop gap < ½ durasi build sinkron).
      → api-python: wrapper `parse_file_async` / `parse_hc_zis_file_async` / `parse_excel_bytes_async` ✔;
        3 `upload/{collection,hc_zis,zis_multi_bank}/service.py` kini memanggil versi async ✔.
- [x] BFF: stream response xlsx (`StreamingResponse`) alih-alih memuat penuh ke memori.
      → `proxy.stream_report_export` dipakai 32 export report-api (zakat finance/distribution/generalaffair,
      wakaf finance). Export dari api-python (`stream_api_python`) belum di-stream.
- [x] BFF: `params=` di `post_api_python` (+ `post_multipart_api_python` wakaf) — backward compatible.

## Fase 5 — Autentikasi antar-service & error handling · S7, S8, S9

- [x] **S7** Shared secret header (`X-Internal-Token`, dari env, wajib di prod) dikirim BFF ke api-python &
      report-api; middleware di kedua service menolak (401) tanpa token yang valid (kecuali `/health`).
      Hapus fallback `'SYSTEM'` untuk `user_id` di jalur tulis → 400 bila tidak ada.
- [x] **S8** Exception handler global di api-python, report-api, BFF: log detail di server (dengan
      → env `INTERNAL_API_TOKEN` (compose: `${INTERNAL_API_TOKEN_{ZAKAT,WAKAF}:-}`, prod `:?`); prod tanpa
        token ≥ 16 karakter → startup gagal (BFF `create_app`, api-python & report-api saat import); dev kosong =
        middleware nonaktif + warning log ✔
      → api-python & report-api (zakat + wakaf): `app/shared/internal_auth.py` — middleware ASGI murni,
        `hmac.compare_digest`, 401 `UNAUTHORIZED`, bebas token hanya `/health` & `/ready` ✔
      → BFF: factory `proxy.internal_client()` dipakai semua helper proxy + 28 `httpx.AsyncClient(` inline di
        `modules/finance/*` (zakat); `IdentityClient(internal_token=...)` ✔ (Google OAuth tetap client biasa).
      → api-python zakat: 18 fallback `'SYSTEM'` → `app/shared/actor.require_actor` → 400 `VALIDATION_ERROR`
        (role/user `created_by`/`updated_by`, branch `user_input`, amil income/expense/GT/piutang `inputer_id`,
        dispatcher & posting piutang). Jalur sistem sah yang tersisa: `'SYSTEM_AUTO'` eksplisit di approval log
        auto-otorisasi (`authorization/service.py`); sweeper tidak menulis identitas user.
      → `testing/api-e2e/_internal-token.sh` di-source 12 script E2E yang curl langsung ke :8000/:8010.
      → commit `82c90c4` (branch `fix/fase5-internal-auth`).
      → Histori transaksi (`fix/open-gaps`): `is_spv`/`user_id` hanya dari session di BFF
        (`modules/finance/inquiry.py::is_finance_spv`; **definisi SPV = session `roles` memuat `SPVKEU` atau `SPVACC`** (keputusan 2026-12-04),
        bukan aksi permission — semua role dengan menu histori punya aksi `hapus`/`edit`); nilai client
        diabaikan; api-python mewajibkan `user_id` non-kosong (422). Path export BFF diperbaiki
        (`/api/finance/inquiry/transaction-history/search/export.xlsx`, dulu 404).
- [ ] **S8** Exception handler global di api-python, report-api, BFF: log detail di server (dengan
      `request_id`), kirim pesan generik ke client. Ganti 157 `str(e)`. Tambah handler
      `RequestValidationError` → `VALIDATION_ERROR` dengan envelope standar. — `a542d21`
      (`app/shared/errors.py`: `safe_error`, `install_error_handling`; ±170 `str(e)` api-python zakat
      diganti `safe_error(e)` termasuk `dispatch_error`, batch gagal, error import anggaran)
- [x] Satukan kode error: `MENU_DENIED` vs `MENU_FORBIDDEN`, `BRANCH_DENIED` (sesuai CLAUDE.md);
      `meta.request_id` = `X-Request-ID`. — `a542d21` (`NO_BRANCH`/`BRANCH_FORBIDDEN`/
      `MENU_FORBIDDEN` → `BRANCH_DENIED`/`MENU_DENIED`; FE tidak bergantung pada kode lama; BFF meneruskan
      `X-Request-ID` lewat `services/proxy.py` + `_forward.py` — klien httpx langsung di modul finance belum)
- [x] **S9** `sslmode` dari env (default `prefer`, prod sesuai lokasi DB) alih-alih memaksa `disable`.
      — `a542d21` (`DB_SSLMODE`, `with_sslmode()` di semua `shared/db.py`)
- [x] Tambahkan logging terstruktur minimal (error + audit) di api-python (saat ini 0 log statement).
      — `a542d21` (`setup_logging()`, format key=value + `request_id`, level `LOG_LEVEL`;
      audit belum)

## Fase 6 — Hardening rendah · S10, S11, S13 — `ec40fa6` (branch `fix/fase6-hardening`)

- [x] **S11** `docs_url=None, redoc_url=None, openapi_url=None` bila `APP_ENV=production` (BFF, api-python, report-api).
      Helper `docs_kwargs(app_env)` di tiap `app/main.py`; `app.openapi()` tetap bisa dipanggil (test parity aman).
- [x] **S10** CSRF: tolak request mutasi tanpa header `X-Requested-With`/custom header yang dikirim
      `shared/api/client.ts`, atau token double-submit. Batasi `allow_methods`/`allow_headers` ke yang dipakai.
      `bff-api/app/shared/csrf.py` (ASGI, paling dalam) → POST/PUT/PATCH/DELETE `/api/*` tanpa
      `X-Requested-With: XMLHttpRequest` = 403 `CSRF_REJECTED`. GET (termasuk callback Google) & `/health` bebas.
      CORS: methods GET/POST/PUT/PATCH/DELETE/OPTIONS, headers Content-Type/X-Requested-With/X-Request-ID.
      `client.ts` zakat & wakaf kirim header di semua request (JSON, upload, blob). `testing/api-e2e/_internal-token.sh`
      kini selalu menambah header ini dan di-source oleh semua `testing/api-e2e/e2e-*.sh`.
- [x] **S13** Invalidasi cache menu lintas worker (TTL lebih pendek atau versi di DB).
      Migrasi `infra/db/migrations/isf_auth/add-menu-cache-version.sql` (tabel `isf_auth.menu_cache_version` id=1 +
      trigger statement-level di `role_menu_permission`; sudah diterapkan ke `isf_auth_zakat` & `isf_auth_wakaf`
      **dev**; **prod belum**). BFF cek versi ≤ 1×/5 dtk per proses, buang cache bila berubah; gagal baca → fallback
      TTL 5 menit. `PUT /api/appadmin/role-menu-permission` (zakat & wakaf) memanggil `bump_menu_cache_version`.

---

## Temuan baru (putaran 6) — belum dikerjakan

- [x] **Keamanan**: BFF `finance/inquiry.py` `ca_history` & `ar_history` meneruskan `account_no` dari client tanpa
      `branch_scope`/`resolve_branch` → user single-branch berpotensi melihat mutasi rekening uang muka/piutang
      cabang lain; `/accounts` masih `_branch_from_session` lokal. Cek api-python, terapkan `scope_branch`.
      → BFF `/accounts`, `/history`, `/history/export.xlsx` (uang muka + piutang) kirim `branch_scope`; api-python
        filter `fa.branchcode` (list) + rekening cabang lain → 404; history kini juga dibatasi jenis rekening
        (uang muka `C`, piutang `E`/`D`). (branch `fix/finance-scope2`)
- [x] **Keamanan**: `POST /api/finance/budget/revise` api-python tidak cek scope cabang per `budget_id`.
      → `budgets_in_scope` (semua ID ada & dalam scope, else 404 tanpa tulis); BFF kirim `branch_scope`.
        Sekalian `parent_item_id` di `POST|PUT /budget/parameter/items` dicek scope. (branch `fix/finance-scope2`)
- [x] Hapus endpoint api-python yang memposting langsung tanpa maker-checker (tidak dipanggil BFF):
      `POST /api/finance/fund-collection/`, `POST /api/finance/fund-distribution/`,
      `POST /api/finance/transaction/fund-collection/save-and-submit`.
      → dihapus. **Bug ditemukan & diperbaiki**: dispatcher otorisasi `penghimpunan`/`penyaluran`
        (`create_from_payload`) memanggil `create_penghimpunan`/`create_penyaluran` yang sudah tidak ada sejak
        rename 10d2894 → NameError, approve selalu gagal. (branch `fix/finance-scope2`)
- [x] Lookup amil (`next-number`, `kas-account`) untuk all-access tidak mengirim `branch_code` → `resolve_branch`.
      → 7 lookup amil-income/expense (`next-number`, `kas-account`, `bank-account`, `petty-cash-account`,
        `gl-account`) terima `branch_code` opsional → `resolve_branch`. (branch `fix/finance-scope2`)
- [x] Keputusan: hanya SPV yang boleh hapus/repost histori lintas cabang; non-SPV (termasuk all-access) dikunci ke
      `primary_branch` (BFF `finance/inquiry.py::_action_branch`).
- [x] Keputusan: diperbaiki — `parameter._delete` memakai `transaction.budget.ownerid`; owner yang masih punya
      anggaran → 409.
- [x] Keputusan: import anggaran all-or-nothing — satu baris error → seluruh file batal (`budget/service.py::import_budgets`,
      respons `rolled_back`; semua baris error tetap dilaporkan).
- [x] Import anggaran BFF (multipart → path tidak ada) butuh parser Excel. (branch `fix/budget-import`)
      → api-python `budget/parse.py` (openpyxl/xlrd via `to_thread`, header by name, error per baris) +
        `template.py`; `GET /finance/budget/import/template`, `POST .../import/preview` (tanpa tulis),
        `POST .../import/submit` (validasi ulang → submission otorisasi `budget_import`); route tulis langsung
        `POST /finance/budget/import` dihapus. Dispatcher `budget_import` → `import_budgets` (all-or-nothing;
        gagal → PENDING + `dispatch_error`), extractor Σ `rows[*].amount`, tanpa kode limit (selalu PENDING).
        BFF `/import/template|preview` (`read_upload`, `resolve_branch`) + `/import` JSON (identitas/branch
        session). FE preview + pagination atas + "Simpan" nonaktif bila ada error. **Seed
        `seed/seed-entity-config-budget-import.sql` belum diterapkan** — terapkan SETELAH api-python baru
        ter-deploy (tanpa dispatcher, approve → AUTHORIZED tanpa menulis).
- [x] Seed `infra/db/migrations/seed/update-menu-route-path-english.sql` (dev sudah; prod belum) → `isf_auth_zakat` (dev lalu prod), user
      logout + login.
- [x] Wakaf: port modul appadmin branch/user/role ke api-python wakaf (ditunda dari putaran 6).
      → `apps_wakaf/api-python/app/modules/appadmin/{branch,user,role}` + `app/shared/actor.py` + handler
        `MissingIdentityError`→400 di `main.py`. Skema `mziss_wakaf` = zakat kecuali
        `transaction.transactiontype.jenis_limit` (tidak ada → `entity_labels=[]`). Tak ada endpoint 501.
        Tulis multi-tabel/dua-DB dalam transaksi (isf_auth bersarang di transaksi enterprise); isf_auth
        dicari via `username`; role/cabang tak dikenal → 400. BFF reset password kini kirim `updated_by`.
        Test: `tests/test_appadmin_admin.py`, paritas `tests/test_bff_appadmin_path_parity.py`. UI List User
        wakaf di-port (tanpa Limit Transaksi). Seed `seed-menu-appadmin-wakaf.sql` → **belum diterapkan**.
        (branch `fix/wakaf-appadmin`)
- [ ] Terapkan `infra/db/migrations/seed/seed-menu-appadmin-wakaf.sql` ke `isf_auth_wakaf` (dev lalu prod) +
      logout/login — tanpa ini tombol tulis List User wakaf tersembunyi / BFF 403.
- [ ] **Bug zakat**: `user/service.py` INSERT `enterprise.limittransaksi` tanpa `id_limit_transaksi` (NOT NULL,
      tanpa default) → create user & simpan limit baru gagal (500). Wakaf memakai
      `nextval('enterprise.seq_limittransaksi')`. Juga zakat `isf_auth.users` di-update `WHERE id=$user_id`
      (seed ADMIN/FINANCE.A/FINANCE.B punya id `usr_…` → reset password FK violation 500, update display_name/status no-op).
- [x] Sisa 227 error vue-tsc zakat → **6** (semuanya di `amil-income/amil-expense` ListView, dikerjakan
      branch lain). Akar: `useToast().add` kompat PrimeVue, `SearchSelect` generic `string | number`,
      variant Button/Alert valid (+ Alert `warning`/`message`), `api.get(path, params)`, `DateField` terima null,
      menu generalaffair ke bentuk `NavGroup`. Sekalian bug runtime nyata (toast.add TypeError, picker uang muka/LPJ,
      pagination `page.value` di template, `auth.roles`, `api.blob`) — lihat laporan `vue-tsc-zakat.md`.
      (branch `fix/vue-tsc-zakat`)

## Tindak lanjut putaran 7

- [x] Seed `infra/db/migrations/seed/seed-menu-appadmin-wakaf.sql`: keputusan ADM + SPVADM (termasuk `appadmin.users`);
      diterapkan ke `isf_auth_wakaf` dev. Prod belum; user perlu logout/login.
- [x] Wakaf: halaman BranchesView/RolesView (API sudah siap; route/menu belum ada).
      → `/appadmin/branches` (`appadmin.branch.list`) + `/appadmin/roles` (`appadmin.roles`), sidebar
        "Manajemen Cabang" + "List Role", tombol tulis via `usePermission` (`.create`→canAdd, `.edit`→canEdit,
        sama dengan aksi BFF). Seed wakaf kini mengisi `route_path` kedua menu (**belum dijalankan**). (branch `fix/wakaf-admin-ui`)
- [x] **Bug zakat** (diperbaiki, `tests/test_user_service_fixes.py`): `appadmin/user/service.py` INSERT `limittransaksi` tanpa `id_limit_transaksi` (NOT NULL tanpa
      default) → create user & simpan limit baru 500; reset password user seed `usr_…` → FK violation. Backport
      perbaikan dari wakaf.
- [ ] Submission `penghimpunan`/`penyaluran` PENDING dengan `dispatch_error` NameError (sebelum `14e382e`) di prod →
      boleh di-approve ulang setelah deploy (dispatcher gagal sebelum menulis).
- [x] All-access di form amil: FE belum punya pemilih cabang (lookup/create memakai `primary_branch`).
      → `shared/components/BranchSelect.vue` di form create amil income/expense (hanya `branch_access='all'`,
        default `primary_branch`); lookup + payload kirim `branch_code`, ganti cabang → rekening/akun di-reset &
        lookup dimuat ulang. BFF: `GET .../amil-{income,expense}/lookup/branches` (menu amil; single → hanya
        primary). Test `bff-api/tests/test_amil_branch_select.py`. (branch `fix/amil-branch`)

## Tindak lanjut putaran 8

- [ ] Seed `infra/db/migrations/seed/seed-entity-config-budget-import.sql` → `mziss_laz(_dev)` **setelah** api-python baru jalan
      (seed duluan + kode lama → approve AUTHORIZED tanpa menulis anggaran).
- [x] Seed ulang `seed-menu-appadmin-wakaf.sql` ke `isf_auth_wakaf` dev (route_path halaman Branches/Roles) + logout/login.
- [x] **Bug**: anggaran tunggal — BFF `POST /api/finance/budget/` & `PUT /{budget_id}` mengirim `entity_type='budget'`
      yang tidak ada di `entity_config` (→ 400) dan tanpa dispatcher; `PUT` memakai `budget_id` sebagai `submission_id`.
      → (branch `fix/budget-single`) Tambah = entity `budget` (TRANS038), Edit = entity `budget_update` (TRANS037,
        sesuai legacy fBudgetEdit; Revisi nominal tetap langsung). api-python `POST /finance/budget/submit` &
        `POST /finance/budget/{id}/submit-edit` (validasi + scope_branch; cabang submission = cabang budget);
        tulis langsung `POST /finance/budget` & `PUT /finance/budget/{id}` dihapus. Dispatcher `create_from_payload` /
        `update_from_payload` memvalidasi ulang payload + menegakkan cabang submission; extractor = `amount`;
        tanpa kode limit (selalu PENDING). BFF create kini `finance.budget.revise`+`tambah` (form ada di halaman Revisi).
- [ ] Seed `infra/db/migrations/seed/seed-entity-config-budget.sql` → `mziss_laz(_dev)` **setelah** api-python baru jalan.
- [ ] Bug kecil: filter "Semua Status" di BranchesView zakat = "Aktif" (api-python default `status_aktif='T'`).
- [ ] Opsional: kode limit `budget_import` (bypass limit), tampilan tabel baris import di drawer otorisasi.

## Tindak lanjut anggaran tunggal (`9e259bc`)

- [ ] Seed `seed-entity-config-budget.sql` (+ `seed-entity-config-budget-import.sql`) → `mziss_laz(_dev)` **setelah**
      kode baru jalan.  Kini termasuk `budget_delete` — jalankan setelah api-python `fix/budget-delete-hold` jalan.
- [x] Keputusan: hapus anggaran tetap langsung (legacy) tapi teks modal di `BudgetReviseListView.vue` menyebut
      "setelah disetujui supervisor" — perbaiki teks atau buat entity `budget_delete`?
      → (keputusan user 2026-12-04, branch `fix/budget-delete-hold`) entity `budget_delete`: BFF `DELETE /{id}`
        → api-python `POST /finance/budget/{id}/submit-delete` (scope_branch, cabang submission = cabang budget,
        budget berealisasi → 422). Dispatcher `delete_from_payload` → `delete_budget` satu transaksi:
        `FOR UPDATE ... AND branchcode = <cabang submission>`, cek ulang realisasi/`budgettransaction`, hapus anak
        + budget. Extractor = `amount` budget (tanpa kode limit → selalu PENDING). `DELETE /finance/budget/{id}`
        langsung dihapus. FE: "Ajukan Penghapusan" + banner "Lihat Otorisasi", baris tidak hilang sebelum approve.
        Seed: baris `budget_delete` di `seed-entity-config-budget.sql` (belum dijalankan).
- [x] Keputusan: edit PENDING + revisi nominal langsung sebelum approve → nilai edit menimpa revisi. Blokir revisi
      saat ada edit PENDING?
      → (keputusan user 2026-12-04) **hold**: selama budget punya `budget_update`/`budget_delete` PENDING/PROCESSING,
        `POST /finance/budget/revise` (seluruh batch) dan submit edit/hapus baru → 409 `BUDGET_ON_HOLD`. Guard
        `budget.service.hold_guard` mengunci baris budget `FOR UPDATE` selama submission dibuat; dipasang di SEMUA
        jalur submit otorisasi (save-and-submit, submit DRAFT, revisi REJECTED) untuk kedua entity; entity ber-hold
        tidak pernah bypass limit. List api-python kini punya `on_hold` → FE badge "Menunggu otorisasi" +
        ubah/hapus nonaktif. Migrasi index `otorisasi/007_submission_budget_hold_index.sql` (opsional, belum dijalankan).
- [ ] Opsional: kode limit `budget`/`budget_update` (TRANS038/037); tampilan drawer otorisasi lama → baru (`previous`).
- [ ] Cek `role_menu_permission`: tambah anggaran tunggal kini butuh `finance.budget.revise` + `tambah`.

## Tindak lanjut hapus anggaran + hold (`ce14b78`)

- [ ] Seed `seed-entity-config-budget.sql` (kini juga `budget_delete`) → `mziss_laz(_dev)` setelah kode jalan; opsional
      migrasi `otorisasi/007_submission_budget_hold_index.sql`.
- [x] Dikonfirmasi user: budget yang sudah punya realisasi/`budgettransaction` tidak boleh dihapus.
- [x] Keputusan user: `transaction.budgetrevision` milik budget yang dihapus TIDAK dihapus (riwayat dipertahankan).

## Lanjutan non-keamanan (backlog, dari analysis.md §4)

- [x] Transaksi DB untuk tulis multi-tabel: `budget/service.py`, `distribution/realization/service.py`,
      `realization_memo`, `petty_cash`, `bank`, `parameter`, `appadmin/branch`.
      Helper `app/shared/db.py:transaction()` + `conn=` opsional di `fetch_one/fetch_all/execute`.
      Import budget: satu transaksi per baris (semantik import parsial tetap). `parameter` delete: cek
      `budgetownerid` di SAVEPOINT. Sekalian: GET budget detail 500 (`parentitemid` tidak ada di
      `transaction.budget`) → subquery `GROUP BY b2.itemid`. Test: `tests/test_db_transactions.py`
      (gagal di statement ke-k → rollback), `tests/test_budget.py` diselaraskan dengan API service.
      (branch `fix/db-transactions`)
- [x] Perbaiki path tanpa `/api` di `bff-api/.../distribution/mustahiq.py` (update/delete/status)
      — juga seluruh `generalaffair/document.py` (branch `fix/fase2-other`).
- [x] Endpoint finance zakat yang rusak sejak sebelumnya (catatan 1, 2, 7 `scoping-inventory-finance.md`):
      route mati fund-collection/distribution dihapus (BFF → router `upload/collection`), ±30 path BFF usang
      diselaraskan + test paritas AST BFF finance ↔ `app.openapi()` api-python
      (`api-python/tests/test_bff_finance_path_parity.py`), create cash-advance/settlement/transfer tidak lagi
      membaca `request.state.session`, amil-expense detail `ti.accountname`, histori delete/repost all-access
      mengirim branch transaksi. Sisa: import anggaran (multipart vs JSON) butuh keputusan → selesai di `fix/budget-import`.
      (branch `fix/finance-broken`)
- [x] Wakaf: port modul appadmin branch/user/role ke api-python wakaf. (lihat putaran 6, branch `fix/wakaf-appadmin`)
- [x] FE: helper tanggal lokal (ganti 55 `toISOString().slice`), page size 25 + opsi 25 di `TablePagination`,
      link rusak `UploadCollectionView.vue:281`, route berbahasa Indonesia (branch `fix/fe-cleanup`):
      `todayIso()`/`toIsoDate()` di `shared/utils/date.ts` (zakat+wakaf, 62 tempat; termasuk bug `DateField`
      yang menolak semua tanggal ketikan di WIB), pagination 25 + paginator atas di Laporan Penghimpunan &
      2 inquiry (Piutang, Uang Muka — paginasi sisi klien), 11 route → English + redirect path lama,
      seed `update-menu-route-path-english.sql` (**belum dijalankan**), `env.d.ts` zakat (vue-tsc 245 → 227),
      cari donatur server-side (`SearchSelect` mode `remote`).
- [x] Perbarui `.claude/skills/nuwis-skill-bff-proxy.md` (dan salinan di `docs/nuwis-agents/claude/skills/`)
      ke aturan `require_menu(menu_key, action)` + `session_ctx`.
      → + `internal_client`/proxy, CSRF, `read_upload`, `stream_report_export`, kode error; `nuwis-skill-fastapi-isf.md`
        + `scope_branch`/`add_branch_filter`, `safe_error`, `require_actor`, `asyncio.to_thread`. AGY diregenerasi
        (`agy/convert.py`). (branch `fix/cleanup-tests`)
- [x] Bersihkan test usang (BFF 12 + 1, api-python 23, wakaf) atau tandai `xfail` dengan alasan.
      → diperbaiki ke API sekarang, tanpa xfail: api-python test_branch (fake DB), test_histori_transaksi
        (field English), test_identity (zakat+wakaf, modul `appadmin.identity`); test_dashboard api-python
        dipindah ke report-api `tests/test_dashboard_summary.py`; BFF zakat+wakaf test_admin/test_auth/
        test_coa_gating/test_dashboard ke path & menu `role_menu_permission` (fixture `grant_menus`);
        conftest BFF wakaf kini Postgres (dulu sqlite). **Sisa: `test_budget.py` (10) — milik agent DB-TX.**
- [x] Hapus kode mati: `finance/zakat|waqf/*`, `apps_*/api-go`, `apps_wakaf/bff-api/app/routers/*`.
      → + repo otorisasi `advance_level`, `authorize_submission`, `set_processing`,
        `revert_to_pending_with_error`, `claim_status` (tanpa pemakai). (branch `fix/cleanup-tests`)
- [x] Wakaf: laporan & dashboard 404 — BFF memanggil `/api/report/*` & `/api/dashboard/*`, report-api
      melayani `/api/finance/{report,dashboard}/*` (sama dengan zakat). BFF wakaf diselaraskan (31 path);
      `apps_wakaf/report-api/tests/test_bff_path_parity.py` membandingkan path BFF (AST) dengan `app.openapi()`.
      (branch `fix/wakaf-report-ui`)
- [x] UI otorisasi zakat: `PROCESSING` + `PERLU_CEK_MANUAL` → badge/alert "Perlu cek manual" + `dispatch_error`
      di drawer; auto-refresh 5 detik mengabaikan baris tersebut; BFF meneruskan `dispatch_*` (test).
      (branch `fix/wakaf-report-ui`)
- [x] Keputusan: list `/pending/` (AuthorizationView) hanya `status=PENDING`, sehingga baris `PROCESSING`
      (termasuk `PERLU_CEK_MANUAL`) tidak pernah tampil di halaman Otorisasi; Riwayat Submission juga tidak
      punya opsi filter `PROCESSING`. → Diputuskan: tampilkan `PENDING`+`PROCESSING`. api-python
      `submissions/` menerima daftar status (koma/berulang) + allowlist (lainnya 422); BFF `/pending/`
      mengirim `PENDING,PROCESSING`; baris PROCESSING tak bisa dicentang, auto-refresh kini terpicu;
      Riwayat punya filter "Diproses". (branch `fix/otorisasi-processing`)
- [x] CLAUDE.md "Recovery Manual": SQL reset massal diganti prosedur aman per-submission (sesuai 006) +
      batch `'Q'` diserahkan ke sweeper. (branch `fix/wakaf-report-ui`)

---

## Verifikasi

Kredensial hanya dibaca runtime dari `infra/.env` (jangan ditulis ke file/log). Bila proses belum punya
grup `docker` aktif, jalankan perintah dengan `sg docker -c "<perintah>"`.

```bash
# api-python zakat (pakai container dev yang berjalan) — test_identity kini lulus, tak perlu --ignore
docker exec isf-zakat-api-python python -m pytest -q --ignore=tests/otorisasi

# BFF zakat — butuh DB test; jalankan di container sekali pakai
bash -c 'set -a && source infra/.env && set +a && BASE="${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" && \
  docker run --rm --network host \
    -e ISF_AUTH_TEST_DATABASE_URL="${BASE%/*}/isf_auth_test_zakat" -e PG_ADMIN_DATABASE_URL="${BASE%/*}/postgres" \
    -v "$PWD/apps_zakat/bff-api:/app" -w /app isf-zakat-bff-api:dev python -m pytest -q'

# BFF wakaf (tanpa DB) — hanya file yang tidak memakai fixture `client`
docker run --rm --network none -v "$PWD/apps_wakaf/bff-api:/app" -w /app isf-zakat-bff-api:dev \
  python -m pytest -q tests/test_security_fixes.py
# BFF wakaf penuh — conftest Postgres seperti zakat: perintah BFF zakat di atas dengan
#   apps_wakaf/bff-api + ISF_AUTH_TEST_DATABASE_URL=".../isf_auth_test_wakaf" (nama DB unik per worktree)

# web-vue type-check
docker exec isf-zakat-web-vue npx vue-tsc --noEmit
```

## Log progres

| Tanggal | Fase/Item | Commit | Catatan |
|---|---|---|---|
| 2026-12-03 | Fase 0 | `2336d10`, `603a899`, `c1b5e82`, `78626ec` | Merge ke `dev`, test sama dengan baseline |
| 2026-12-04 | Fase 2 finance (S1, S16) | branch `fix/fase2-finance` | api-python 160/23 (+60 test), BFF 177/12/1 (+97 test); gagal = baseline |
| 2026-12-04 | Fase 1 (S2, S4, S12) | `dd94067` | Migrasi `add-session-version-and-login-failure.sql` sudah di DB dev zakat+wakaf; prod belum |
| 2026-12-04 | Fase 2 distribution/fundraising/generalaffair (S1) | `c998603` | 57 route by-id di-scope; list mustahiq/donatur/mitra belum |
| 2026-12-04 | Merge Fase 1+2 ke `dev` | `b4ca493` + fix test | api-python 170/23, BFF zakat 215/11/1, BFF wakaf 34 lulus; gagal = baseline |
| 2026-12-04 | Fase 3 (S3, S14, S15) | `f7e018f` | Migrasi `otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql` sudah di `mziss_laz_dev`; prod belum |
| 2026-12-04 | Fase 4 (S5, S6) + stream export | `bd209e9` + wiring S6 | Upload 10 MB + validasi tipe; 33 export report-api via `to_thread` |
| 2026-12-04 | List scoping distribution/fundraising | `a2c5587` | 12 route list/lookup; 7 `program.partner` NULL branch di dev |
| 2026-12-04 | Tindak lanjut Fase 1 | `af2f89c` | IP asli via `FORWARDED_ALLOW_IPS`, limit per username 20/15 mnt, FE 401/429/Paksa Logout |
| 2026-12-04 | Merge putaran 3 ke `dev` | lihat git log | api-python 257/23/13 skip, BFF zakat 273/11/1, BFF wakaf 47, report-api 7+5; gagal = baseline |
| 2026-12-04 | Celah scoping tersisa (S1) | `852e003` | donation-confirm list, lookup donatur finance, list BSZ, cek ID total-by-mustahiq/available-transactions |
| 2026-12-04 | Laporan wakaf + PERLU_CEK_MANUAL UI | `c0a1938` | 31 path BFF wakaf → `/api/finance/{report,dashboard}`; CLAUDE.md Recovery Manual aman |
| 2026-12-04 | Fase 5 S8, S9 | `a542d21` | handler error global, `safe_error`, `MENU_DENIED`/`BRANCH_DENIED`, `DB_SSLMODE` (default prefer) |
| 2026-12-04 | Fase 5 S7 | `82c90c4` | `X-Internal-Token` (wajib prod), identitas wajib di jalur tulis; `internal_client()` juga meneruskan `X-Request-ID` |
| 2026-12-04 | Merge putaran 4 ke `dev` | `07f6466` | api-python 346/23/13 skip, BFF zakat 306/11/1, BFF wakaf 69, report-api 35+33; gagal = baseline |
| 2026-12-04 | Keputusan | — | List pending Otorisasi = PENDING + PROCESSING; `INTERNAL_API_TOKEN` TIDAK diisi di dev/EasyPanel dev (middleware nonaktif), wajib di prod |
| 2026-12-04 | Fase 6 (S10, S11, S13) | `ec40fa6` | Docs off di prod, CSRF `X-Requested-With`, CORS dipersempit, versi cache menu; migrasi `isf_auth/add-menu-cache-version.sql` di dev, prod belum |
| 2026-12-04 | Otorisasi PROCESSING tampil | `bc1e737` | list pending PENDING+PROCESSING, filter "Diproses", CLAUDE.md UI Otorisasi |
| 2026-12-04 | Celah terbuka | `680e57a` | lookup donatur penghimpunan (500 → jalan, scoped), BSZ create scoped, histori transaksi is_spv/user_id dari session |
| 2026-12-04 | Merge putaran 5 ke `dev` | lihat git log | api-python 373/23/14 skip, BFF zakat 347/11/1, BFF wakaf 91, report-api 39+37; gagal = baseline |
| 2026-12-04 | Keputusan | — | SPVACC termasuk SPV histori transaksi (`e75faba`) |
| 2026-12-04 | Backlog putaran 6 | `1b52387`, `5a6ad08`, `b5719f9`, `8b16b8a` | DB-TX, endpoint finance rusak, FE cleanup, test usang + kode mati + skill docs |
| 2026-12-04 | Merge putaran 6 ke `dev` | `a4717fd` | **Semua hijau**: api-python zakat 476/0 (14 skip), wakaf 42/0; BFF zakat 401/0, wakaf 139/0; report-api 42 + 40 (1 skip); vue-tsc zakat 227 (dari 245) |
| 2026-12-04 | Keputusan histori/owner/import | lihat git log | non-SPV hapus/repost hanya cabang utama; delete owner cek `ownerid` (409); import anggaran all-or-nothing. api-python 479/0, BFF zakat 405/0 |
| 2026-12-04 | Seed route path English | — | `update-menu-route-path-english.sql` diterapkan ke `isf_auth_zakat` dev (verifikasi 0 baris path lama); prod belum |
| 2026-12-04 | Putaran 7 | `14e382e`, `95de239` | finance: scope inquiry uang muka/piutang + budget revise, hapus 3 route posting langsung, lookup amil branch, fix NameError dispatcher penghimpunan/penyaluran; wakaf: appadmin branch/user/role + List User UI |
| 2026-12-04 | Merge putaran 7 ke `dev` | `8e18987` | **Semua hijau**: api-python zakat 503/0, wakaf 79/0; BFF zakat 430/0, wakaf 140/0; report-api 42 + 40; vue-tsc zakat 227 |
| 2026-12-04 | Keputusan + perbaikan | `6b2afdc`, `6f53363` | SPVADM dapat appadmin wakaf (seed dev diterapkan); zakat create user/limit (sequence) + isf_auth by username |
| 2026-12-04 | Putaran 8 | `dc271ff`, `ddd0b74`, `b2e331e`, `3cab126` | wakaf Branches/Roles UI; pemilih cabang amil all-access; import anggaran Excel via maker-checker `budget_import`; vue-tsc zakat 227 → 0 (+9 bug runtime) |
| 2026-12-04 | Anggaran tunggal (BUDGET) | branch `fix/budget-single` | api-python zakat 556/0 (14 skip, +29); BFF zakat 458/0 (+9); vue-tsc zakat 0 |
| 2026-12-04 | Merge putaran 8 ke `dev` | lihat git log | **Semua hijau**: api-python zakat 527/0, wakaf 79/0; BFF zakat 449/0, wakaf 140/0; report-api 42 + 40; vue-tsc zakat 0, wakaf 0; vite build OK |
| 2026-12-04 | Seed menu appadmin wakaf (ulang) | — | route_path `/appadmin/branches`, `/appadmin/roles` di `isf_auth_wakaf` dev |
| 2026-12-04 | Anggaran tunggal | `9e259bc` | create = entity `budget`, edit = entity `budget_update` (legacy TRANS037, bukan revisi); kontrak PUT diperbaiki; seed `seed-entity-config-budget.sql` belum dijalankan. api-python 556/0, BFF zakat 458/0, vue-tsc 0 |
| 2026-12-04 | Hapus anggaran via otorisasi + hold | `ce14b78` | entity `budget_delete`; revisi/edit/hapus ditolak 409 `BUDGET_ON_HOLD` selama ada `budget_update`/`budget_delete` PENDING/PROCESSING. api-python 590/0, BFF zakat 463/0, vue-tsc 0 |
| 2026-12-04 | Celah scoping sisa (S1) | branch `fix/scope-gaps` | api-python 274/23/13 skip (+17), BFF zakat 287/11/1 (+14); gagal = baseline |
| 2026-12-04 | Celah terbuka putaran 5 (S1, S7) | branch `fix/open-gaps` | api-python 358/23/13 skip (+12), BFF zakat 321/11/1 (+15); gagal = baseline |
| 2026-12-04 | Endpoint finance rusak (FINANCE-FIX) | branch `fix/finance-broken` | api-python 397/23/14 skip (+24), BFF zakat 387/11/1 (+40); gagal = baseline |
| 2026-12-04 | Cleanup test usang + kode mati + skill docs | branch `fix/cleanup-tests` | api-python zakat 393/10 (sisa = test_budget), wakaf 42; BFF zakat 361/0, wakaf 139/0; report-api 42 + 40/1 skip |
