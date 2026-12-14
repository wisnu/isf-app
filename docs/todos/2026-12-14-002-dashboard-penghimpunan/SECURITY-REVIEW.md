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
