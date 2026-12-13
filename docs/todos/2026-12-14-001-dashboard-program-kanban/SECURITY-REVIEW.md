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
E1/E3/F10 testing/e2e-dashboard-program-kanban.sh: kredensial dari env, tanpa default, tidak dicetak,
    tanpa set -x / curl -v ✅

Catatan non-temuan (LOW, tidak dilaporkan sebagai kerentanan):
- BFF memanggil downstream.json() tanpa menangani body non-JSON; paling buruk 500 tanpa kebocoran.

==== END SECURITY REVIEW ====
