# Analisis Keamanan & Pattern — isf-app (Zakat + Wakaf)

**Tanggal audit**: 2026-12-03 (perbaikan kritis di-merge ke `dev` pada 2026-12-03, commit `78626ec`)
**Cakupan**: `apps_{zakat,wakaf}/{web-vue,bff-api,api-python,report-api}`
**Metode**: pembacaan kode oleh 3 agent paralel (FE, BFF, backend Python), temuan berat diverifikasi
manual di kode, lalu cek tambahan (XSS, secret, CORS, upload). Tidak ada penetration test aktif.
**Checklist lanjutan**: [`plan.md`](plan.md)

> Nomor baris adalah posisi saat audit (sebelum merge perbaikan) dan bisa sudah bergeser.
> Cari ulang dengan `grep` sebelum mengerjakan.

---

## 1. Ringkasan

Arsitektur di atas kertas sudah benar: browser → BFF (session, `require_menu`, branch) →
api-python / report-api, dengan otorisasi maker-checker untuk transaksi. Frontend zakat disiplin
terhadap konvensi proyek. Masalah utama ada di:

1. **Keamanan BFF**: izin tulis, identitas dari body, scoping branch.
2. **Alur otorisasi api-python**: race condition dan bypass limit.
3. **Wakaf tertinggal dari zakat**: build gagal, path tidak cocok, kode `shared/` disalin dan menyimpang.

Sembilan temuan kritis sudah diperbaiki (lihat §2). Sisa celah ada di §3, konvensi di §4.

---

## 2. Sudah diperbaiki (merge ke `dev`, 2026-12-03)

| Temuan | Perbaikan | Commit |
|---|---|---|
| Approve ganda: status dicek di Python, `UPDATE ... WHERE id=$1` tanpa syarat status → jurnal dobel | Approve/reject dalam satu transaksi + `SELECT ... FOR UPDATE` + transisi bersyarat `RETURNING`; bentrok → 409; bulk di-dedupe | `2336d10` |
| Tidak ada cek maker ≠ checker | Approve ditolak 403 jika `authorizer_id == submitted_by` | `2336d10` |
| Cek limit menjumlah `payload['items']`; payload tanpa `items` (`uang_muka`, `piutang`, `zis_multi_bank_upload`) total 0 → selalu auto-AUTHORIZED | `ENTITY_AMOUNT_EXTRACTOR` per entity; total tidak bisa dihitung → tetap PENDING (fail-closed) | `2336d10`, `78626ec` |
| PROCESSING macet selamanya bila server restart; dispatcher tidak idempoten | Sweeper (startup + tiap 5 menit, ambang 15 menit); tidak pernah kembali ke PENDING setelah dispatch sukses | `2336d10` |
| Approve batch upload: check-then-set race; `approve_batch` menolak `'Q'` sehingga setiap batch berakhir `'F'` | Klaim atomik `P/F → Q`; `approve_batch` mewajibkan `'Q'` | `2336d10` |
| `require_menu` hanya cek `view` → 127 route tulis bisa dipakai role read-only | `require_menu(menu_key, action)`, aksi diturunkan dari HTTP method; backfill `role_menu_permission` | `603a899` |
| 39 route tulis meneruskan body mentah (identitas & `branch_code` dari client) | `services/session_ctx.py` menimpa field identitas + resolve branch; single-branch → 403 `BRANCH_DENIED` | `603a899` |
| 12 route dashboard zakat hanya cek login | `require_any_menu("dashboard.*")` | `603a899` |
| Open redirect `redirect=` di login Google; session tidak di-clear | `safe_post_login_path()`, `session.clear()`, set `branch_access` | `603a899`, `c1b5e82` |
| Port api-python/report-api dev terbuka di semua interface | Bind `127.0.0.1` di `infra/docker-compose.{zakat,wakaf}.yml` | `603a899` |
| web-vue wakaf gagal build; BFF wakaf memanggil path yang 404; api-python wakaf gagal start | Port komponen, selaraskan prefix `/api`, lepas import modul yang tidak ada | `c1b5e82` |

**Data yang sudah diubah**: `infra/db/migrations/seed/backfill-role-menu-actions.sql` sudah dijalankan
ke `isf_auth_zakat` dan `isf_auth_wakaf` **dev**. Setiap (role, menu) yang punya `view` kini juga punya
`tambah/edit/hapus/detail`, sehingga akses hari ini tidak berubah. **Production belum.**

**Hasil test setelah merge**: api-python zakat 100 lulus / 23 gagal (23 gagal sama dengan baseline);
BFF zakat 80 lulus / 12 gagal / 1 error (sama dengan baseline); test baru: otorisasi 31, BFF zakat 42,
BFF wakaf 21, semuanya lulus.

---

## 3. Celah keamanan yang masih terbuka

### 🔴 Tinggi

**S1. Akses data cabang lain lewat ID (IDOR antar-cabang).**
Sekitar 85 dari 102 route `/{id}` di BFF zakat tidak meneruskan scope branch/user ke downstream.
Contoh: `modules/finance/transaction.py:84,185,304,461,573,709,846`, sekitar 30 route di
`modules/distribution/*`, `modules/fundraising/donors.py:109,200`. User single-branch cukup mengganti ID
di URL untuk membaca, mengubah, atau menghapus data cabang lain. Penegakan saat ini sepenuhnya
bergantung pada api-python, yang tidak memfilter branch.

**S2. Role yang dicabut tetap berlaku sampai user logout.**
`roles` disimpan di cookie session (Starlette `SessionMiddleware`, signed cookie). `max_age` tidak diset,
jadi default 14 hari, tanpa batas idle. Logout tidak bisa mencabut cookie dari sisi server. Role admin
yang dicabut atau user yang dipindah cabang tetap punya akses lama sampai 2 minggu. Status user nonaktif
sudah dicek per request (aman).

**S3. Maker-checker antar level belum dicegah.**
Orang yang sama bisa menyetujui level 1 lalu level 2 di
`api-python/.../finance/monitoring/authorization/service.py` (`start_approve`). Approval bertingkat bisa
diselesaikan satu orang.

### 🟠 Sedang

**S4. Tidak ada pembatasan percobaan login.**
`bff-api/app/modules/core/auth.py` (login password) tidak punya rate limit atau lockout, sehingga
brute force password tidak dibatasi.

**S5. Upload file tanpa batas ukuran.**
Tujuh endpoint `UploadFile` di BFF zakat membaca isi file penuh ke memori dengan `await file.read()`
(`modules/finance/upload.py`). File sangat besar bisa menghabiskan memori. Tipe file juga tidak divalidasi.

**S6. Pembuatan Excel memblokir event loop (DoS).**
24 `Workbook()` di `report-api/.../reports/service.py` (hingga `CAP=50_000` baris) dan `load_workbook`
pada parse upload (`hc_zis/parse.py:52`, `_shared/parse.py:103`) berjalan di `async def` tanpa
`asyncio.to_thread`. Beberapa export bersamaan bisa membuat service berhenti merespons.

**S7. api-python dan report-api tanpa autentikasi antar-service.**
Identitas (`user_id`, `authorizer_id`, `inputer_id`, `is_spv` di `transaction_history/router.py:40,64`)
diterima dari query/body; 18 tempat fallback ke `'SYSTEM'`. Dari internet sudah aman (prod tidak membuka
port, dev bind `127.0.0.1`), tapi container lain di jaringan docker/EasyPanel yang sama bisa memanggilnya
sebagai user siapa saja.

**S8. Pesan error database bocor ke client.**
157 tempat di api-python mengembalikan `str(e)` (contoh: `realization_return/router.py:65`), sehingga nama
tabel, kolom, dan constraint terlihat. Tidak ada handler `RequestValidationError` maupun exception handler
global di api-python, report-api, dan BFF.

**S9. Koneksi DB dipaksa tanpa SSL.**
`sslmode=disable` ditambahkan otomatis di `apps_zakat/api-python/app/shared/db.py:24,91` dan
`apps_zakat/bff-api/app/shared/db.py:32`. Aman selama DB satu host; berisiko bila DB dipindah.

### 🟡 Rendah

- **S10. CSRF**: hanya mengandalkan `SameSite=lax` (`bff-api/app/main.py:149`), tanpa token CSRF.
  `allow_methods=["*"]` + `allow_credentials=True`. Origin prod sudah dibatasi lewat `CORS_ORIGIN`.
- **S11. Dokumentasi API terbuka**: `/docs` dan `/openapi.json` aktif di semua environment, termasuk prod
  (tidak ada `docs_url=None`).
- **S12. Email di log audit**: login Google mencatat alamat email di payload audit (`auth_google.py`).
- **S13. Cache menu per proses**: `invalidate_menu_cache()` hanya membersihkan proses yang menerima
  request; worker lain menunggu TTL 5 menit.
- **S14. Approve ganda pada kegagalan DB total**: bila dispatcher sukses tapi semua penulisan status gagal
  dan dispatcher tidak mengembalikan id, sweeper me-reset ke PENDING sehingga approve ulang bisa memposting
  ulang. Butuh kolom idempotency (`dispatched_at`/key) yang ditulis dalam transaksi dispatcher.
- **S15. Batch upload `'Q'` macet**: tidak ada sweeper untuk `transaction.batchupload.authstatus='Q'`
  (masih recovery manual sesuai CLAUDE.md).
- **S16. `branch_access='all'` default `'001'`**: 16 tempat di `transaction.py`, `budget.py:264`,
  `monitoring.py:171,335` memakai `'001'` hard-coded untuk user all-access.

### ✅ Sudah dicek aman

- Tidak ada `v-html` / `innerHTML` di `apps_*/web-vue/src`, jadi tidak ada XSS yang jelas.
- Tidak ada secret yang ter-commit; hanya nilai dummy di test (`test-secret-12345`, `admin123`).
- Semua query SQL memakai parameter `$n`; kolom dinamis lewat allowlist. Tidak ditemukan SQL injection.
- Session secret prod wajib (`${SESSION_SECRET_ZAKAT:?...}`), cookie HttpOnly + Secure di prod,
  Google SSO memakai state + PKCE + allowlist email/domain.
- CORS prod dibatasi ke `https://isf-zakat.ekyqmp.easypanel.host`.
- report-api read-only (tidak ada DML), export dibatasi 50 ribu baris.
- BFF tidak mengakses DB bisnis secara langsung (hanya `isf_auth`).

---

## 4. Pelanggaran konvensi & kualitas (non-keamanan)

### Frontend (`web-vue`)
- 55 `toISOString().slice/split` di 44 file → tanggal UTC, mundur sehari sebelum 07:00 WIB.
- 8 halaman memakai page size selain 25; `TablePagination.vue:20` tidak punya opsi 25;
  `ReportFundCollectionView.vue:179` pagination di bawah tabel; 2 inquiry tanpa pagination.
- 277 `<button>`, 308 `<input>`, 85 `<select>` mentah; 12 modal buatan sendiri, bukan `Modal.vue`.
- 40 inline `style=` di 7 file.
- 11 route berbahasa Indonesia (`generalaffair/routes.ts`, `fundraising/routes.ts:70,76`);
  link rusak `/keuangan/upload/penghimpunan/list` (`UploadCollectionView.vue:281`);
  18 nama file, 36 interface TS, dan 146 binding field berbahasa Indonesia.
- 3 file > 800 baris (`GeneralTransactionCreateView.vue` 1123, `MonitoringVisitView.vue` 1008,
  `RealizationReturnView.vue` 962).
- Interface disalin berulang (`ListResponse` 34×, `BranchOption` 20×); formatter angka lokal di 54 file.

### BFF
- 11 salinan `_resolve_branch`, 10 `_session` di `transaction.py`.
- Kode error tidak konsisten (`MENU_FORBIDDEN`/`MENU_DENIED`, `BRANCH_FORBIDDEN`/`NO_BRANCH`/`BRANCH_DENIED`);
  `meta.request_id` tidak pernah sama dengan `X-Request-ID`.
- 35 `httpx.AsyncClient` dibuat per request (tanpa pooling); timeout hard-coded.
- 93 export xlsx dimuat penuh ke memori, bukan di-stream.
- `distribution/mustahiq.py` update/delete/status memanggil path tanpa prefix `/api`.

### api-python / report-api
- Tulis multi-tabel tanpa transaksi: `finance/budget/service.py` (18 write),
  `distribution/realization/service.py` (16 write, delete + re-insert detail), `realization_memo` (7),
  `petty_cash`, `bank`, `parameter` (6), `appadmin/branch` (4).
- Logika posting batch/jurnal/saldo diduplikasi di 11 modul.
- 126 cast `::` (mayoritas report-api); 173 endpoint memanggil `ping()` per request; 0 logging statement.
- Test: report-api 0 test; test lama usang (`tests/otorisasi/*`, `test_identity.py` gagal collect).
- Kode mati: `finance/zakat|waqf/*` kosong, `apps_*/api-go` scaffold kosong, `apps_wakaf/bff-api/app/routers/*`.

### Wakaf vs zakat
- `shared/` disalin, bukan dibagikan; wakaf tidak punya `date.ts`/`dmy()`, 8 `<input type="date">`.
- api-python wakaf: 42 file vs 223; endpoint appadmin branch/user/role belum ada (BFF → 404).
- Login password wakaf (`core/auth.py`) belum `session.clear()`.
