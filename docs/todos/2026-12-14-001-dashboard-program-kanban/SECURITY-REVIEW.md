==== SECURITY REVIEW ====

LINGKUP:  diff dev...HEAD (branch feat/dashboard-program-kanban)
PORTAL:   zakat (wakaf tidak berubah)
TANGGAL:  2026-12-14
HASIL:    PASS (0 HIGH, 0 MEDIUM; confidence >= 8)

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────
A1  BFF route memakai require_any_menu(memo-regular, memo-non-regular, action='view') ✅
A2  Route GET read-only, action=view sesuai ✅
A3  Cabang: user non-'all' dikunci ke primary_branch via branch_scope; param branch_code klien diabaikan ✅
A5  Tidak ada identitas dari payload (endpoint read-only) ✅
A6  Menu key cocok dengan fitur (memo distribusi) ✅
    Gate any-of: user dengan satu key saja dipaksa memo_type (R/N) lewat has_menu; request memo_type
    lawan ditimpa, bukan ditolak, jadi tidak ada kebocoran tipe lain ✅
A7/A9 Hanya path konstan ke api-python via get_api_python (internal_client) ✅
A11 Dashboard di-scope cabang ✅
B1/B2 _build_query: f-string hanya menyisipkan placeholder $n dan ITEM_LIMIT (konstanta); semua nilai user
    (tanggal, memo_type, branch_code) lewat parameter asyncpg; tidak ada ORDER BY dinamis ✅
B3  api-python menerima scope_branch; effective_branch = scope_branch or branch_code, jadi scope menang atas
    branch_code klien. Klien internal (BFF) yang memegang X-Internal-Token adalah batas kepercayaan,
    sama dengan seluruh endpoint api-python lain ✅
B4/F7 Error 500 memakai safe_error(e) ✅
B11 Router baru di bawah middleware internal_auth, tidak ada pengecualian path ✅
DoS (info, hard exclusion): rentang dibatasi 366 hari, kartu per kolom dibatasi 50, tanggal divalidasi ISO ✅
D1/D2 Tidak ada v-html/innerHTML/href dari data API; router.push memakai nama route konstan, bukan URL dari data ✅
D4  Frontend hanya memanggil /api/distribution/dashboard/memo-pipeline lewat client BFF ✅
F1–F5, F9 Tidak ada logger/print/console/audit payload baru ✅
F6  Response hanya berisi nomor/subjek/jumlah memo; tanpa PII mustahiq ✅
E1/E3/F10 testing/api-e2e/e2e-dashboard-program-kanban.sh: kredensial dari env, tanpa default, tidak dicetak,
    tanpa set -x / curl -v ✅

Catatan non-temuan (LOW, tidak dilaporkan sebagai kerentanan):
- BFF memanggil downstream.json() tanpa menangani body non-JSON; paling buruk 500 tanpa kebocoran.

==== END SECURITY REVIEW ====

## Addendum — detail kartu (commit 1a6d2c18)

Lingkup: `git show 1a6d2c18` (base 0a8dd4e8) — `GET /api/distribution/dashboard/memo-pipeline/{memo_id}`
(api-python `dashboard/router.py`+`service.py`, BFF `modules/distribution/dashboard.py`) + `MemoPipelineDetailModal.vue`.

HASIL: PASS — tidak ada temuan HIGH/MEDIUM (confidence ≥ 8).

── DIPERIKSA, TIDAK ADA TEMUAN ─────────────────────────────
A1/A2/A6  BFF route by-id memakai `require_any_menu(memo-regular, memo-non-regular, action='view')`; GET read-only ✅
A4/A11    BFF meneruskan `branch_scope(request)` untuk user non-'all' (primary_branch dari session; query
          `scope_branch` klien tidak dipakai — test `test_detail_forces_memo_type_and_branch` menimpa 999→001) ✅
B3        api-python memanggil `in_scope(REALIZATION_MEMO, memo_id, scope_branch)` SEBELUM service; cabang lain → 404
          (tidak membocorkan keberadaan); SQL `in_scope` = konstanta + `add_branch_filter` berparameter ✅
IDOR memo_type  `_allowed_memo_type`: user dengan satu menu dipaksa 'R'/'N' (nilai klien ditimpa); service menambah
          `AND rm.realizationmemotype = $2` pada query header → memo non-rutin via id → `None` → 404. Detail & realisasi
          hanya dibaca setelah header lolos filter ✅
B1/B2     f-string hanya menyisipkan `extra` = literal konstan (` AND ... = $2`); memo_id/memo_type lewat parameter
          asyncpg; memo_type juga divalidasi allowlist {R,N} di router; query detail/realisasi `$1` murni; tanpa `::` ✅
B4/F7     500 memakai `safe_error(e)`; tidak ada logger/print baru (F1–F5, F9) ✅
F6 PII    Nama mustahiq (`customername`) kini ada di detail. Gate sama dengan menu memo yang memang menampilkan rincian
          mustahiq (modul `realization_memo`) dan scope cabang identik → tidak ada eskalasi akses; field bebas teks
          (deskripsi/lokasi realisasi) juga hanya setelah lolos scope + tipe ✅
D1/D2     Modal: tidak ada `v-html`/`innerHTML`/`href`/`:src` dari data API; semua lewat interpolasi `{{ }}` ✅
A7/A9     BFF → api-python via `get_api_python`; `memo_id` bertipe `int` (FastAPI 422 untuk non-int) sehingga tidak ada
          path traversal ✅
B11       Router di bawah middleware internal_auth, tanpa pengecualian path ✅

Catatan non-temuan (LOW, tidak dilaporkan sebagai kerentanan):
- `in_scope` tanpa `scope_branch` selalu True (by design: all-access / hanya dipanggil dari BFF tepercaya) — sama dengan semua endpoint by-id lain.
- BFF `downstream.json()` tanpa penanganan body non-JSON (sudah dicatat di review sebelumnya).

==== END ADDENDUM ====
