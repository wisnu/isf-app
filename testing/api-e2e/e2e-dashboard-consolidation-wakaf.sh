#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: Dashboard per cabang + Dashboard Konsolidasi (L-g/L-k, A11) — PORTAL WAKAF (BFF :7001)
# Specs: docs/todos/2026-12-04-005-dashboard-consolidation/specs.md § Wakaf
# Mirror testing/api-e2e/e2e-dashboard-consolidation.sh (zakat).
#
# Prasyarat (setelah apply — lihat plan.md Tahap 8):
#   - dwh/v_dashboard_branch.sql di mziss_wakaf; seed-menu-dashboard-consolidated-wakaf.sql di isf_auth_wakaf
#   - report-api + bff-api wakaf memuat kode branch feat/wakaf-dashboard-consolidation
#   - user dev (logout+login setelah seed):
#       SINGLE_USER (default RAIS)  — wakaf: tipe_akses_cabang=T, cabang 001
#       ALL_USER    (default HADI)  — wakaf: tipe_akses_cabang=S, role dengan dashboard.consolidated
#     Bila ALL_USER tidak punya menu dashboard.consolidated, cek konsolidasi positif → SKIP.
#   - Password dibaca dari env E2E_PASSWORD (tidak di-hard-code).
#
# Pakai:  E2E_PASSWORD=... ./testing/api-e2e/e2e-dashboard-consolidation-wakaf.sh
#         BFF_API=http://localhost:7001 OTHER_BRANCH=002 E2E_PASSWORD=... ./testing/...
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7001}"
SINGLE_USER="${SINGLE_USER:-RAIS}"
ALL_USER="${ALL_USER:-HADI}"
SINGLE_BRANCH="${SINGLE_BRANCH:-001}"
OTHER_BRANCH="${OTHER_BRANCH:-002}"
MONTH="${MONTH:-$(date +%-m)}"
YEAR="${YEAR:-$(date +%Y)}"
[[ -n "${E2E_PASSWORD:-}" ]] || { echo "Set E2E_PASSWORD (password user dev)"; exit 2; }

JAR_S="$(mktemp)"; JAR_A="$(mktemp)"; OUT="$(mktemp)"
trap 'rm -f "$JAR_S" "$JAR_A" "$OUT"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }

login() {  # login JAR USER
    local body code
    body=$(python3 -c 'import json,sys; print(json.dumps({"username": sys.argv[1], "password": sys.argv[2]}))' \
        "$2" "$E2E_PASSWORD")
    code=$(curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_API/api/auth/login" \
        -H 'Content-Type: application/json' --data-binary "$body")
    [[ "$code" == "200" ]] || { echo -e "${RED}[ERR]${NC} login $2 → $code"; exit 2; }
}

get() {  # get JAR PATH → http code; body di $OUT
    curl -s -o "$OUT" -w '%{http_code}' -b "$1" "$BFF_API/api/finance/dashboard$2"
}

jq_py() {  # jq_py 'EXPR atas d (dict JSON)' → stdout
    python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print($1)" "$OUT" 2>/dev/null
}

expect() {  # expect LABEL EXPECTED_CODE ACTUAL_CODE [ERROR_CODE]
    local label="$1" want="$2" got="$3" errc="${4:-}"
    if [[ "$got" != "$want" ]]; then fail "$label → $got (harap $want)"; return 1; fi
    if [[ -n "$errc" ]]; then
        local c; c=$(jq_py 'd["error"]["code"]')
        [[ "$c" == "$errc" ]] || { fail "$label → error.code=$c (harap $errc)"; return 1; }
    fi
    pass "$label → $got${errc:+ $errc}"
}

P="month=${MONTH}&year=${YEAR}"
BRANCHED=(
    "/finance/kpis?$P" "/finance/trend?$P" "/finance/asnaf?$P" "/finance/budget?year=$YEAR"
    "/finance/account?x=1" "/fund-distribution/kpis?$P" "/fund-distribution/budget?year=$YEAR"
    "/fund-distribution/memo?x=1"
)
CONSOLIDATED=(
    "/consolidated/kpis?$P" "/consolidated/trend?$P" "/consolidated/asnaf?$P"
    "/consolidated/budget?year=$YEAR" "/consolidated/by-branch?$P"
)

echo "=== Dashboard Konsolidasi E2E (WAKAF) — $BFF_API (periode $YEAR-$MONTH) ==="
login "$JAR_S" "$SINGLE_USER"
login "$JAR_A" "$ALL_USER"

# ── 1. Single-branch user ───────────────────────────────────────────────────
echo -e "\n[1] $SINGLE_USER (single, $SINGLE_BRANCH)"
for path in "${BRANCHED[@]}"; do
    code=$(get "$JAR_S" "$path")
    if [[ "$code" == "403" ]] && [[ "$(jq_py 'd["error"]["code"]')" == "MENU_DENIED" ]]; then
        skip "$path → MENU_DENIED (role $SINGLE_USER tanpa menu ini)"; continue
    fi
    if expect "$path (tanpa branch)" 200 "$code"; then
        b=$(jq_py 'd["data"]["branch"]')
        [[ "$b" == "$SINGLE_BRANCH" ]] && pass "  data.branch=$b" || fail "  data.branch=$b (harap $SINGLE_BRANCH)"
    fi
    expect "$path&branch=$OTHER_BRANCH" 403 "$(get "$JAR_S" "$path&branch=$OTHER_BRANCH")" BRANCH_DENIED
done
for path in "${CONSOLIDATED[@]}"; do
    code=$(get "$JAR_S" "$path")
    errc=$(jq_py 'd["error"]["code"]')
    [[ "$code" == "403" ]] && pass "$path → 403 $errc (single ditolak)" || fail "$path → $code (harap 403)"
done
code=$(get "$JAR_S" "/branches")
if [[ "$code" == "200" ]]; then
    n=$(jq_py 'len(d["data"]["data"])'); first=$(jq_py 'd["data"]["data"][0]["branch_code"]')
    [[ "$n" == "1" && "$first" == "$SINGLE_BRANCH" ]] && pass "/branches → hanya $SINGLE_BRANCH" \
        || fail "/branches → $n cabang, pertama=$first"
else
    fail "/branches → $code"
fi

# ── 2. All-access user ──────────────────────────────────────────────────────
echo -e "\n[2] $ALL_USER (all-access)"
code=$(get "$JAR_A" "/finance/kpis?$P")
if [[ "$code" == "200" ]]; then
    pass "/finance/kpis default → data.branch=$(jq_py 'd["data"]["branch"]') (primary_branch)"
    expect "/finance/kpis&branch=$OTHER_BRANCH" 200 "$(get "$JAR_A" "/finance/kpis?$P&branch=$OTHER_BRANCH")"
    b=$(jq_py 'd["data"]["branch"]')
    [[ "$b" == "$OTHER_BRANCH" ]] && pass "  data.branch=$b" || fail "  data.branch=$b"
else
    skip "/finance/kpis → $code (role $ALL_USER tanpa dashboard.finance/overview?)"
fi
expect "/finance/kpis&branch=bad;x" 422 "$(get "$JAR_A" "/finance/kpis?$P&branch=bad%3Bx")"
n=$(get "$JAR_A" "/branches" >/dev/null; jq_py 'len(d["data"]["data"])')
[[ "${n:-0}" -ge 1 ]] && pass "/branches → $n cabang" || fail "/branches kosong"

# ── 3. Konsolidasi ──────────────────────────────────────────────────────────
echo -e "\n[3] Konsolidasi ($ALL_USER)"
code=$(get "$JAR_A" "/consolidated/kpis?$P")
if [[ "$code" == "403" ]] && [[ "$(jq_py 'd["error"]["code"]')" == "MENU_DENIED" ]]; then
    skip "konsolidasi — $ALL_USER belum punya menu dashboard.consolidated (apply seed + logout/login)"
else
    expect "/consolidated/kpis" 200 "$code"
    kpi_col=$(jq_py 'd["data"]["kpis"]["collection"]["total"]')
    [[ "$(jq_py '"branch" in d["data"]')" == "False" ]] && pass "  tanpa data.branch (seluruh cabang)" \
        || fail "  data.branch ada pada respons konsolidasi"
    for path in "${CONSOLIDATED[@]:1}"; do
        expect "$path" 200 "$(get "$JAR_A" "$path")"
    done
    get "$JAR_A" "/consolidated/by-branch?$P" >/dev/null
    sum_col=$(jq_py 'sum(r["collection"] for r in d["data"]["branches"])')
    if python3 -c "import sys; a,b=float(sys.argv[1]),float(sys.argv[2]); sys.exit(0 if abs(a-b)<1 else 1)" \
        "${kpi_col:-x}" "${sum_col:-y}" 2>/dev/null; then
        pass "  Σ by-branch penerimaan ($sum_col) = KPI konsolidasi ($kpi_col)"
    else
        fail "  Σ by-branch penerimaan ($sum_col) ≠ KPI konsolidasi ($kpi_col)"
    fi
    # param branch klien diabaikan di konsolidasi
    get "$JAR_A" "/consolidated/kpis?$P&branch=$OTHER_BRANCH" >/dev/null
    k2=$(jq_py 'd["data"]["kpis"]["collection"]["total"]')
    [[ "$k2" == "$kpi_col" ]] && pass "  ?branch= diabaikan di konsolidasi" || fail "  ?branch= mengubah hasil ($k2)"
fi

# ── 4. Route lama dihapus ───────────────────────────────────────────────────
echo -e "\n[4] Route lama"
for path in "/finance" "/fund-distribution" "/finance/anggaran" "/fund-distribution/anggaran" \
            "/keuangan" "/keuangan/kpis" "/keuangan/rekening" "/keuangan/anggaran" \
            "/penyaluran" "/penyaluran/kpis" "/penyaluran/memo" "/penghimpunan/kpis"; do
    code=$(get "$JAR_A" "$path")
    [[ "$code" == "404" || "$code" == "405" ]] && pass "$path → $code (dihapus)" || fail "$path → $code"
done

echo -e "\n=== PASS=$PASS FAIL=$FAIL SKIP=$SKIP ==="
[[ "$FAIL" -eq 0 ]]
