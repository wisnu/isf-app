#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — 8 laporan penghimpunan (FUND-009 B) lewat BFF :7000 (portal zakat). Read-only (GET saja).
#
# Dijalankan SETELAH view DWH (infra/db/migrations/dwh/v_fund_*.sql, v_hc_*.sql) diapply dan seed menu
# fundraising.report.* di-apply (logout + login ulang). Skrip ini tidak mengubah data.
#
# Pemakaian:
#   ./testing/api-e2e/e2e-fundraising-reports.sh
# Env opsional:
#   BFF_URL (http://localhost:7000)
#   E2E_USER (RAIS: single-branch 001) / E2E_PASSWORD (test1234)   — user punya menu fundraising.report.*
#   E2E_NOMENU_USER (opsional; user tanpa menu laporan → harus 403 MENU_DENIED, SKIP bila kosong)
#   E2E_YEAR (tahun target; default tahun berjalan)  E2E_FROM / E2E_TO (rentang tanggal, default 31 hari terakhir)
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-RAIS}"
E2E_PASSWORD="${E2E_PASSWORD:-test1234}"
E2E_NOMENU_USER="${E2E_NOMENU_USER:-}"
YEAR="${E2E_YEAR:-$(date +%Y)}"
TO="${E2E_TO:-$(date +%F)}"
FROM="${E2E_FROM:-$(date -d "$TO -30 days" +%F)}"
BASE="$BFF_URL/api/fundraising/report"
COOKIE="$(mktemp)"; COOKIE2="$(mktemp)"; TMP="$(mktemp -d)"
trap 'rm -f "$COOKIE" "$COOKIE2"; rm -rf "$TMP"' EXIT

PASS=0; FAIL=0; SKIP=0
declare -a RESULTS=()
record() {  # name status [detail]
    case "$2" in
        PASS) PASS=$((PASS + 1)); RESULTS+=("✓ $1") ;;
        SKIP) SKIP=$((SKIP + 1)); RESULTS+=("- $1 — SKIP: ${3:-}") ;;
        *)    FAIL=$((FAIL + 1)); RESULTS+=("✗ $1 — FAIL: ${3:-}") ;;
    esac
}

login() {  # jar user password
    curl -s -o /dev/null -w "%{http_code}" -c "$1" -X POST "$BFF_URL/api/auth/login" \
        -H 'Content-Type: application/json' -d "{\"username\":\"$2\",\"password\":\"$3\"}"
}

jget() {  # jar url → body di $TMP/body, kode HTTP di stdout
    curl -s -b "$1" -o "$TMP/body" -w "%{http_code}" "$2"
}

jfield() {  # python expr terhadap JSON $TMP/body (var d)
    python3 -c "import json,sys; d=json.load(open('$TMP/body')); print($1)" 2>/dev/null
}

echo ">>> Login $E2E_USER ke $BFF_URL"
[[ "$(login "$COOKIE" "$E2E_USER" "$E2E_PASSWORD")" == "200" ]] || { echo "ERROR: login gagal" >&2; exit 1; }
ME=$(curl -s -b "$COOKIE" "$BFF_URL/api/auth/me")
PRIMARY=$(echo "$ME" | python3 -c 'import json,sys; d=json.load(sys.stdin).get("data",{}); print(d.get("primary_branch") or "001")' 2>/dev/null)
ACCESS=$(echo "$ME" | python3 -c 'import json,sys; d=json.load(sys.stdin).get("data",{}); print(d.get("branch_access") or "")' 2>/dev/null)
echo "    primary_branch=$PRIMARY branch_access=${ACCESS:-?} rentang=$FROM..$TO tahun=$YEAR"

# ── 1. Tanpa login → 401 ──────────────────────────────────────────────────────
CODE=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/top-donor?date_from=$FROM&date_to=$TO")
[[ "$CODE" == "401" ]] && record "tanpa login → 401" PASS || record "tanpa login → 401" FAIL "HTTP $CODE"

# ── 2. Tiap laporan: JSON 200 + bentuk {data, meta} + xlsx valid ──────────────
declare -A QS=(
    [donor-data]="donor_type=I&page_size=5"
    [top-donor]="date_from=$FROM&date_to=$TO&limit=10&page_size=5"
    [donor-transaction]="date_from=$FROM&date_to=$TO&page_size=5"
    [collection-target]="year=$YEAR"
    [hc-recap]="date_from=$FROM&date_to=$TO&page_size=5"
    [marketer-data]="marketer_type=I&page_size=5"
    [marketer-target]="year=$YEAR"
)
for name in donor-data top-donor donor-transaction collection-target hc-recap marketer-data marketer-target; do
    CODE=$(jget "$COOKIE" "$BASE/$name?${QS[$name]}")
    if [[ "$CODE" == "200" && "$(jfield "'rows' in d['data'] and 'total' in d['data']")" == "True" ]]; then
        record "$name JSON 200 (rows,total)" PASS
    elif [[ "$name" == "collection-target" && "$CODE" == "404" ]]; then
        record "$name JSON" SKIP "belum ada periode target tahun $YEAR (404 NOT_FOUND sesuai desain)"
        continue
    else
        record "$name JSON 200" FAIL "HTTP $CODE $(head -c 200 "$TMP/body")"
        continue
    fi
    CODE=$(curl -s -b "$COOKIE" -o "$TMP/$name.xlsx" -w "%{http_code}" "$BASE/$name/export.xlsx?${QS[$name]%%&page_size*}")
    if [[ "$CODE" == "200" ]] && python3 -c "import zipfile; zipfile.ZipFile('$TMP/$name.xlsx').testzip()" 2>/dev/null; then
        record "$name export.xlsx valid" PASS
    else
        record "$name export.xlsx" FAIL "HTTP $CODE"
    fi
done

# hc-upload: pilih batch terbaru dari lookup
CODE=$(jget "$COOKIE" "$BASE/lookup/hc-batches")
BATCH=$(jfield "(d['data'] or [{}])[0].get('batch_id','')")
if [[ "$CODE" == "200" && -n "$BATCH" ]]; then
    record "lookup hc-batches 200" PASS
    CODE=$(jget "$COOKIE" "$BASE/hc-upload?batch_id=$BATCH&page_size=5")
    if [[ "$CODE" == "200" && "$(jfield "all(k in d['data'] for k in ('donation_rows','new_donors','resigned_donors','not_yet_si'))")" == "True" ]]; then
        record "hc-upload JSON 4 daftar" PASS
    else
        record "hc-upload JSON" FAIL "HTTP $CODE"
    fi
    CODE=$(curl -s -b "$COOKIE" -o "$TMP/hc.xlsx" -w "%{http_code}" "$BASE/hc-upload/export.xlsx?batch_id=$BATCH")
    SHEETS=$(python3 -c "
import zipfile,re
z=zipfile.ZipFile('$TMP/hc.xlsx'); print(len(re.findall(r'<sheet ', z.read('xl/workbook.xml').decode())))" 2>/dev/null)
    [[ "$CODE" == "200" && "$SHEETS" == "4" ]] && record "hc-upload export 4 sheet" PASS || record "hc-upload export" FAIL "HTTP $CODE sheets=${SHEETS:-?}"
else
    record "lookup hc-batches / hc-upload" SKIP "tidak ada batch HC (HTTP $CODE)"
fi

# lookup donors: min 2 karakter
CODE=$(jget "$COOKIE" "$BASE/lookup/donors?q=a")
[[ "$CODE" == "422" ]] && record "lookup donors q<2 → 422" PASS || record "lookup donors q<2 → 422" FAIL "HTTP $CODE"
CODE=$(jget "$COOKIE" "$BASE/lookup/donors?q=ab")
[[ "$CODE" == "200" ]] && record "lookup donors 200" PASS || record "lookup donors 200" FAIL "HTTP $CODE"

# ── 3. Validasi parameter → 422 VALIDATION_ERROR ──────────────────────────────
CODE=$(jget "$COOKIE" "$BASE/top-donor?date_from=$TO&date_to=$FROM")
[[ "$CODE" == "422" ]] && record "tanggal terbalik → 422" PASS || record "tanggal terbalik → 422" FAIL "HTTP $CODE"
LONG_FROM=$(date -d "$TO -400 days" +%F)
CODE=$(jget "$COOKIE" "$BASE/hc-recap?date_from=$LONG_FROM&date_to=$TO")
[[ "$CODE" == "422" ]] && record "rentang > 366 hari → 422" PASS || record "rentang > 366 hari → 422" FAIL "HTTP $CODE"
CODE=$(jget "$COOKIE" "$BASE/marketer-target?year=1999")
[[ "$CODE" == "422" ]] && record "year di luar 2000–2100 → 422" PASS || record "year di luar 2000–2100 → 422" FAIL "HTTP $CODE"
CODE=$(jget "$COOKIE" "$BASE/donor-data?donor_type=X")
[[ "$CODE" == "422" ]] && record "donor_type tidak valid → 422" PASS || record "donor_type tidak valid → 422" FAIL "HTTP $CODE"
CODE=$(jget "$COOKIE" "$BASE/top-donor?date_from=$FROM&date_to=$TO&limit=1001")
[[ "$CODE" == "422" ]] && record "limit > 1000 → 422" PASS || record "limit > 1000 → 422" FAIL "HTTP $CODE"

# ── 4. Scope cabang: user single minta cabang lain → 403 BRANCH_DENIED ────────
if [[ "$ACCESS" == "all" ]]; then
    record "branch lock (single)" SKIP "$E2E_USER all-access; pakai user single-branch"
else
    for name in donor-data top-donor donor-transaction hc-recap marketer-data; do
        CODE=$(jget "$COOKIE" "$BASE/$name?${QS[$name]}&branch=999")
        [[ "$CODE" == "403" && "$(jfield "d['error']['code']")" == "BRANCH_DENIED" ]] \
            && record "$name branch lain → 403 BRANCH_DENIED" PASS || record "$name branch lain → 403" FAIL "HTTP $CODE"
    done
fi

# ── 5. Tanpa menu laporan → 403 MENU_DENIED ───────────────────────────────────
if [[ -n "$E2E_NOMENU_USER" ]]; then
    [[ "$(login "$COOKIE2" "$E2E_NOMENU_USER" "$E2E_PASSWORD")" == "200" ]] || record "login $E2E_NOMENU_USER" FAIL "login gagal"
    CODE=$(jget "$COOKIE2" "$BASE/top-donor?date_from=$FROM&date_to=$TO")
    [[ "$CODE" == "403" && "$(jfield "d['error']['code']")" == "MENU_DENIED" ]] \
        && record "tanpa menu → 403 MENU_DENIED" PASS || record "tanpa menu → 403 MENU_DENIED" FAIL "HTTP $CODE"
else
    record "tanpa menu → 403 MENU_DENIED" SKIP "set E2E_NOMENU_USER"
fi

echo
printf '%s\n' "${RESULTS[@]}"
echo "PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" == "0" ]]
