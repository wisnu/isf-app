==== SECURITY REVIEW ====

LINGKUP:  diff 7ab9a7f3..dev (fitur dashboard-penghimpunan: report-api + BFF + web-vue + fix useFetch)
PORTAL:   zakat (wakaf tidak berubah)
TANGGAL:  2026-12-14
HASIL:    PASS setelah perbaikan — 0 HIGH, 1 MEDIUM (DIPERBAIKI e34cbd8b: year_target=None + query target dilewati bila cabang ter-scope; diverifikasi E2E PHPTEST → year_target null)

# Vuln 1: data_exposure: target tahunan GLOBAL bocor ke user single-branch — `apps_zakat/report-api/app/modules/fundraising/dashboard/service.py:209-212` (schema `schema.py:16-20`)
* Severity:    MEDIUM
* Confidence:  8/10
* Checklist:   A11 / F6 (plan Layer 7: "target tidak bocor ke single-branch"; specs D6, uji #5)
* Deskripsi:   `get_kpis` selalu menjalankan `SELECT SUM(target_amount) ... WHERE period_year = $1` TANPA filter cabang
  (target global seluruh cabang), lalu mengisi `Target(year_target=ytarget, ...)` meskipun `available=False`.
  Hanya `achievement_pct` yang di-null-kan. Skema `Target.year_target` wajib (float), sehingga nilai global ikut
  di JSON respons `/api/fundraising/dashboard/kpis` ke BFF → browser. UI memang menyembunyikan kartu, tetapi
  kontrol UI bukan batas keamanan; BFF juga meneruskan body apa adanya. Uji
  `test_kpis_target_unavailable_when_branch_selected` hanya menegaskan `available`/`achievement_pct`, tidak `year_target`.
* Skenario:    User single-branch (mis. RAIS, cabang 001) dengan menu `dashboard.collection` memanggil
  `GET /api/fundraising/dashboard/kpis?month=10&year=2026` (atau lihat tab Network). Respons berisi
  `target.year_target` = target penghimpunan seluruh lembaga (mis. 1.000.000.000) walau `available=false` — angka
  yang seharusnya hanya terlihat user branch_access='all'.
* Rekomendasi: Di `get_kpis`, bila `branch is not None` (atau `not available`) set `year_target=0.0`
  (atau jadikan `Optional[float]` = `None`) dan jangan jalankan query target; sesuaikan `types.ts`
  (`year_target: number | null`). Tambah assert `year_target == 0/None` pada uji cabang terpilih.
  (`ytd_realized` sudah ter-scope cabang — aman.)

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────
A1/A2/A6  5 route BFF `require_menu('dashboard.collection', action='view')`; GET read-only ✅
D7        `top-donors` berlapis `Depends(_DASHBOARD)` + `Depends(_TOP_DONOR)` (`fundraising.report.top-donor`);
          user tanpa menu donor → 403 sebelum proxy ✅
D8        `queue`: flag `include_*` ke report-api HANYA diturunkan dari `has_menu(request, menu_key, 'view')` per sumber;
          query param klien (`include_*`) tidak dideklarasikan di route BFF sehingga tidak diteruskan (`_params` hanya
          month/year/branch/limit) ✅
A3/A11    `_resolve_branch`: single → selalu `primary_branch` (kosong/ALL/primary), cabang lain → 403 BRANCH_DENIED,
          primary kosong → 403 (fail-closed, tidak pernah jatuh ke "semua cabang"); all → None atau regex
          `^[A-Za-z0-9]{1,20}$` (422). Dipakai di kpis, trend, composition, top-donors, DAN queue ✅
          Semua klausa query (v_collection, donor baru, submission, batchupload, transaction) memakai cabang efektif ✅
          Trend: `target` null bila cabang terisi (D6) ✅
B1/B2     Nilai user (tanggal, branch, limit) semua `$n`; f-string hanya menyisipkan `{POSTED}` (konstanta 'T'),
          `{clause}` dengan `column` konstanta kode, `_NOT_DEFAULT_DONOR` konstanta; tidak ada ORDER BY dinamis ✅
B4/F7     Tidak ada `str(e)` ke client; BFF 504/502/UPSTREAM_ERROR generik, 503 DB_UNAVAILABLE generik ✅
B11       Router report-api di bawah `install_internal_auth`, tanpa pengecualian path ✅
A7/A9     BFF → report-api via `get_report_api` dengan path konstan; endpoint tidak menyisipkan input ke path ✅
F1–F5     Tidak ada logger/print/audit memuat nama donatur; satu-satunya `logger.warning` di service hanya
          `source` + `type(exc).__name__` ✅; BFF tidak punya logger/audit sama sekali ✅
F6        Top donors memuat `donor_id`, `donor_name`, `donor_type` + angka (tanpa NIK/HP/alamat/rekening); dibatasi menu donor ✅
DoS (info) month 1–12, year 1900–2999, limit 1–10 (BFF & report-api), tren tetap 12 bulan, rentang query terbatas ✅
D1/D2/F9  Komponen collection-dashboard & DashboardView: tidak ada v-html/innerHTML/console/localStorage/href dari data API ✅
D4        Frontend hanya lewat client BFF; tidak ada panggilan langsung ke :8010 ✅
useFetch  Perubahan latest-wins (seq) hanya logika klien, tanpa implikasi keamanan ✅

Catatan non-temuan (LOW, tidak dilaporkan):
- report-api menerima `branch` kosong = seluruh cabang; aman karena hanya dijangkau BFF ber-X-Internal-Token
  (pola sama dengan endpoint report-api lain).

==== END SECURITY REVIEW ====


---

# Review Ulang — Addendum A + B (2026-12-17)


LINGKUP:  diff e34cbd8b..HEAD — fitur dashboard-penghimpunan (Addendum A: agg_collection_daily + refresh + query hybrid; Addendum B: hc-status)
PORTAL:   zakat (wakaf tidak berubah)
TANGGAL:  2026-12-17
HASIL:    PASS — 0 HIGH, 0 MEDIUM (confidence >= 8)

Tidak ada temuan yang lolos ambang. Keputusan user 2026-12-17 (nominal + uploaded_by HC untuk semua pemegang
menu dashboard.collection/finance/overview) tidak dilaporkan sebagai temuan.

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────

ADDENDUM A
B1/B2  SQL hybrid (`_hybrid_source`): teks SQL hanya konstanta kode (`dwh.agg_collection_daily`, `dwh.v_collection`,
       `POSTED`='T', nama kolom `branch_code`). Tanggal & cabang lewat `$n`. Penomoran placeholder diverifikasi
       (agg: n, n+1, cabang n+2; live: geser sesuai len(bargs); kpis mulai $5 setelah $1–$4). Tidak ada ORDER BY dinamis ✅
A11    Scope cabang pada agregat harian: `branch_code = $n` dipasang pada KEDUA cabang UNION (ringkasan & live), jadi
       user single-branch tidak melihat agregat lintas cabang. Grain agregat memuat branch_code → tidak ada kebocoran
       lintas cabang. `branch` tetap hasil `_resolve_branch` BFF (single dipaksa primary_branch) ✅
       Baris NULL branch dipetakan ke '' → tidak cocok filter cabang; konsisten di agg & live (tidak bocor ke single-branch) ✅
SECURITY DEFINER / izin  `dwh.refresh_agg_collection_daily()` = LANGUAGE plpgsql biasa (BUKAN SECURITY DEFINER), tanpa
       GRANT/REVOKE; berjalan dengan hak pemanggil (api-python). Tidak ada eskalasi hak; fungsi tanpa argumen user ✅
       report-api hanya SELECT meta/tabel; bila tak terbaca → fallback ke v_collection (log hanya `type(exc).__name__`) ✅
Refresh job  Tidak ada input user (interval dari env = trusted); advisory lock dilepas di `finally`; log hanya
       rows + durasi (tanpa data donatur); error log `type(exc).__name__` (F1–F3) ✅
       Tidak ada endpoint baru yang memicu refresh (tidak ada vektor DoS dari klien) ✅
F6     `data_as_of` hanya timestamp refresh; `kpis/trend/composition` tidak menambah field sensitif ✅
B11    Tidak ada route baru di api-python; report-api tetap di bawah `install_internal_auth` ✅

ADDENDUM B
A1/A6  BFF `/hc-status`: `Depends(_HC_STATUS)` = `require_any_menu(dashboard.collection, dashboard.finance,
       dashboard.overview, action="view")` — any-of dengan `menus_allow`, 401 bila tak login, 403 MENU_DENIED + audit
       metadata saja (menu_key/action/endpoint). Tidak ada fallback longgar; GET read-only ✅
Param klien  Route hanya mendeklarasikan `year` (ge=1900, le=2999). `include_amounts`/`branch`/lainnya tidak
       dideklarasikan sehingga tidak diteruskan; BFF membuat sendiri `{"year", "include_amounts": 1}` ✅
       Query string klien `include_amounts=0` tidak berefek (sesuai keputusan, bukan celah) ✅
A7/A9  Path ke report-api konstan (`/api/fundraising/dashboard/hc-status`) ✅
B1     `_HC_BATCHES_SQL` konstan tanpa input; `_HC_ITEMS_SQL` memakai `batchid = ANY($1)` (list int dari DB) ✅
       `year` bertipe int tervalidasi; parse `batchperioddesc` via regex ber-anchor (tanpa eval/format SQL) ✅
F6/cakupan data  Respons hanya: periode, status, batch_id, tanggal upload/transaksi, `uploaded_by` (user id operator,
       sesuai keputusan), jumlah karyawan, jumlah donatur baru, total nominal agregat + delta. Tidak ada
       nama/NIK/HP/rekening karyawan, tidak ada data per-individu (hanya COUNT/SUM). Tidak ada data di luar
       keputusan user ✅
       Catatan informatif (bukan temuan): `uploaded_by` ada di JSON walau UI `CollectionHcStatus.vue` tidak menampilkannya;
       masih dalam cakupan keputusan user.
B4/F7  Error ke klien hanya pesan generik BFF (504/502/UPSTREAM_ERROR); service tidak memakai `str(e)` ✅
F1–F5  Tidak ada logger/print/audit baru yang memuat nama uploader/karyawan/nominal HC ✅
D1/D2/F9  `CollectionHcStatus.vue`, `DashboardView.vue`, `DashboardFinanceView.vue`: tidak ada `v-html`/`innerHTML`/
       `console.*`/`localStorage`/`:href`/`window.open` dari data API; semua tampilan via `{{ }}` (auto-escape) ✅
D4     FE hanya memakai client BFF (`api.get`) ke `/api/fundraising/dashboard/hc-status`; tidak ada panggilan :8010 ✅
E3/F10 `testing/api-e2e/e2e-dashboard-penghimpunan.sh`: diff tidak menambah echo DSN/password, `set -x`, `curl -v`, atau psql ✅

Catatan non-temuan (tidak dilaporkan):
- Data agregat harian < cutoff tidak otomatis mengikuti perubahan hari lampau hingga refresh berikutnya (maks. 10 mnt) —
  isu akurasi, bukan keamanan.
- report-api menerima `include_amounts` dari pemanggil internal; hanya dapat dijangkau BFF ber-X-Internal-Token (pola
  proyek yang sama dengan endpoint lain).

