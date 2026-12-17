#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
# E2E Smoke Test: Aset Tetap & Depresiasi (generalaffair, Portal Zakat)
# Usage: bash testing/api-e2e/e2e-ga-fixed-asset.sh
#        MAKER_USER=... MAKER_PASS=... CHECKER_USER=... CHECKER_PASS=... bash testing/api-e2e/e2e-ga-fixed-asset.sh

set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
MAKER_USER="${MAKER_USER:-GA1}"
MAKER_PASS="${MAKER_PASS:-test1234}"
CHECKER_USER="${CHECKER_USER:-SPVGA1}"
CHECKER_PASS="${CHECKER_PASS:-test1234}"
PROCESS_YEAR="${PROCESS_YEAR:-2026}"

MAKER_COOKIE="$(mktemp)"
CHECKER_COOKIE="$(mktemp)"
EXPORT_FILE="$(mktemp --suffix=.xlsx)"
trap 'rm -f "$MAKER_COOKIE" "$CHECKER_COOKIE" "$EXPORT_FILE"' EXIT

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

# ── 1. Login Maker (GA/ADM) ──────────────────────────────────────────────────
section "Login Maker"
curl -sf -c "$MAKER_COOKIE" -X POST "$BASE_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\": \"$MAKER_USER\", \"password\": \"$MAKER_PASS\"}" \
  >/dev/null || fail "Login gagal untuk $MAKER_USER"
pass "Login maker OK ($MAKER_USER)"

# ── 2. Asset Types CRUD ──────────────────────────────────────────────────────
section "Jenis Asset: List & Create"
TYPE_LIST=$(curl -sf -b "$MAKER_COOKIE" "$BASE_URL/api/generalaffair/asset-types?page=1&page_size=10")
TYPE_TOTAL=$(echo "$TYPE_LIST" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['pagination']['total'])")
pass "List Jenis Asset OK — total=$TYPE_TOTAL"

UNIQUE_SUFFIX="$(date +%s)"
CREATE_TYPE=$(curl -sf -b "$MAKER_COOKIE" -X POST "$BASE_URL/api/generalaffair/asset-types" \
  -H "Content-Type: application/json" \
  -d "{
    \"name\": \"E2E PERALATAN $UNIQUE_SUFFIX\",
    \"parent_type_id\": 6,
    \"depreciation_months\": 48,
    \"is_depreciable\": \"T\",
    \"gl_interfaces\": [
      {\"code\": \"ASSET_T\", \"account_code\": \"120203\"},
      {\"code\": \"DEPR_T\", \"account_code\": \"120203\"},
      {\"code\": \"COST_T\", \"account_code\": \"510121\"}
    ]
  }")
ASSET_TYPE_ID=$(echo "$CREATE_TYPE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['asset_type_id'])")
[ -n "$ASSET_TYPE_ID" ] && pass "Create Jenis Asset OK — id=$ASSET_TYPE_ID" || fail "Create Jenis Asset gagal"

# ── 3. Fixed Assets CRUD + O4 d>15 + O2 Hybrid ───────────────────────────────
section "Aset Tetap: Create, Detail, Direct Update & Mutasi Otorisasi"
CREATE_ASSET=$(curl -sf -b "$MAKER_COOKIE" -X POST "$BASE_URL/api/generalaffair/assets" \
  -H "Content-Type: application/json" \
  -d "{
    \"register_number\": \"E2E-$UNIQUE_SUFFIX\",
    \"asset_type_id\": $ASSET_TYPE_ID,
    \"name\": \"E2E LAPTOP $UNIQUE_SUFFIX\",
    \"model\": \"THINKPAD\",
    \"category\": \"T\",
    \"register_date\": \"${PROCESS_YEAR}-01-20\",
    \"init_value\": 12000000,
    \"is_insured\": \"F\",
    \"description\": \"e2e test - safe to delete\"
  }")
ASSET_ID=$(echo "$CREATE_ASSET" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['asset_id'])")
[ -n "$ASSET_ID" ] && pass "Create Asset OK — id=$ASSET_ID" || fail "Create Asset gagal"

DETAIL=$(curl -sf -b "$MAKER_COOKIE" "$BASE_URL/api/generalaffair/assets/$ASSET_ID")
NEXT_DEPR=$(echo "$DETAIL" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['next_depr_date'])")
LAST_DEPR=$(echo "$DETAIL" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['last_depr_date'])")
[ "$NEXT_DEPR" = "${PROCESS_YEAR}-02-15" ] && [ "$LAST_DEPR" = "None" ] \
  && pass "O4 d>15 fix OK — next_depr_date=$NEXT_DEPR, last_depr_date=None" \
  || fail "O4 d>15 tidak sesuai: next=$NEXT_DEPR, last=$LAST_DEPR"

# Direct metadata update (200)
DIRECT_STATUS=$(curl -s -b "$MAKER_COOKIE" -o /dev/null -w "%{http_code}" -X PUT \
  "$BASE_URL/api/generalaffair/assets/$ASSET_ID" \
  -H "Content-Type: application/json" \
  -d "{
    \"register_number\": \"E2E-$UNIQUE_SUFFIX\",
    \"asset_type_id\": $ASSET_TYPE_ID,
    \"name\": \"E2E LAPTOP UPDATED $UNIQUE_SUFFIX\",
    \"model\": \"THINKPAD X1\",
    \"category\": \"T\",
    \"register_date\": \"${PROCESS_YEAR}-01-20\",
    \"init_value\": 12000000,
    \"is_insured\": \"F\",
    \"status\": \"1\"
  }")
[ "$DIRECT_STATUS" = "200" ] && pass "Direct non-financial update OK (200)" || fail "Direct update status=$DIRECT_STATUS"

# Mutation init_value -> 202 PENDING + hold 409 on second submit
MUT_CODE=$(curl -s -b "$MAKER_COOKIE" -o /dev/null -w "%{http_code}" -X PUT \
  "$BASE_URL/api/generalaffair/assets/$ASSET_ID" \
  -H "Content-Type: application/json" \
  -d "{
    \"register_number\": \"E2E-$UNIQUE_SUFFIX\",
    \"asset_type_id\": $ASSET_TYPE_ID,
    \"name\": \"E2E LAPTOP UPDATED $UNIQUE_SUFFIX\",
    \"category\": \"T\",
    \"register_date\": \"${PROCESS_YEAR}-01-20\",
    \"init_value\": 15000000,
    \"is_insured\": \"F\",
    \"status\": \"1\"
  }")
[ "$MUT_CODE" = "202" ] && pass "O2 hybrid mutation submit OK (202)" || fail "Mutation submit status=$MUT_CODE"

MUT_DUP_CODE=$(curl -s -b "$MAKER_COOKIE" -o /dev/null -w "%{http_code}" -X PUT \
  "$BASE_URL/api/generalaffair/assets/$ASSET_ID" \
  -H "Content-Type: application/json" \
  -d "{
    \"register_number\": \"E2E-$UNIQUE_SUFFIX\",
    \"asset_type_id\": $ASSET_TYPE_ID,
    \"name\": \"E2E LAPTOP UPDATED $UNIQUE_SUFFIX\",
    \"category\": \"T\",
    \"register_date\": \"${PROCESS_YEAR}-01-20\",
    \"init_value\": 16000000,
    \"is_insured\": \"F\",
    \"status\": \"1\"
  }")
[ "$MUT_DUP_CODE" = "409" ] && pass "Hold guard mutasi aset 409 OK" || fail "Expected 409 hold conflict, got $MUT_DUP_CODE"

# ── 4. Depreciation Preview, Submit, Hold 409, Self-Approve 403, Checker Approve ──
section "Proses Depresiasi & Otorisasi"
PREVIEW=$(curl -sf -b "$MAKER_COOKIE" "$BASE_URL/api/generalaffair/assets/depreciation/preview?year=$PROCESS_YEAR")
TOTAL_TX=$(echo "$PREVIEW" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['summary']['total_transactions'])")
pass "Preview Depresiasi OK — total_transactions=$TOTAL_TX"

if [ "$TOTAL_TX" -gt 0 ]; then
  SUB_RESP=$(curl -s -b "$MAKER_COOKIE" -w "\n%{http_code}" -X POST \
    "$BASE_URL/api/generalaffair/assets/depreciation" \
    -H "Content-Type: application/json" \
    -d "{\"year\": $PROCESS_YEAR}")
  SUB_HTTP=$(echo "$SUB_RESP" | tail -n1)
  SUB_BODY=$(echo "$SUB_RESP" | sed '$d')
  [ "$SUB_HTTP" = "202" ] && pass "Submit Depresiasi OK (202)" || fail "Submit Depresiasi status=$SUB_HTTP"
  SUB_ID=$(echo "$SUB_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['submission_id'])")

  DUP_DEPR_HTTP=$(curl -s -b "$MAKER_COOKIE" -o /dev/null -w "%{http_code}" -X POST \
    "$BASE_URL/api/generalaffair/assets/depreciation" \
    -H "Content-Type: application/json" \
    -d "{\"year\": $PROCESS_YEAR}")
  [ "$DUP_DEPR_HTTP" = "409" ] && pass "Hold guard depresiasi 409 OK" || fail "Expected 409, got $DUP_DEPR_HTTP"

  SELF_HTTP=$(curl -s -b "$MAKER_COOKIE" -o /dev/null -w "%{http_code}" -X POST \
    "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" \
    -H "Content-Type: application/json" -d "{}")
  [ "$SELF_HTTP" = "403" ] && pass "Maker self-approve blocked (403)" || fail "Expected 403 self-approve, got $SELF_HTTP"

  curl -sf -c "$CHECKER_COOKIE" -X POST "$BASE_URL/api/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\": \"$CHECKER_USER\", \"password\": \"$CHECKER_PASS\"}" \
    >/dev/null || fail "Login checker gagal untuk $CHECKER_USER"

  APP_HTTP=$(curl -s -b "$CHECKER_COOKIE" -o /dev/null -w "%{http_code}" -X POST \
    "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" \
    -H "Content-Type: application/json" -d "{}")
  [ "$APP_HTTP" = "200" ] && pass "Checker approve depresiasi OK (200)" || fail "Checker approve status=$APP_HTTP"
else
  warn "Tidak ada transaksi depresiasi jatuh tempo pada tahun $PROCESS_YEAR; lewati submit/approve depresiasi"
fi

# ── 5. Report & Export XLSX ──────────────────────────────────────────────────
section "Laporan Daftar Aset & Export XLSX"
RPT=$(curl -sf -b "$MAKER_COOKIE" "$BASE_URL/api/generalaffair/report/assets?category=A&page=1&page_size=10")
RPT_TOT=$(echo "$RPT" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['summary']['total_assets'])")
pass "Report Daftar Aset OK — total_assets=$RPT_TOT"

EXP_HTTP=$(curl -s -b "$MAKER_COOKIE" -o "$EXPORT_FILE" -w "%{http_code}" \
  "$BASE_URL/api/generalaffair/report/assets/export.xlsx?category=A")
EXP_SIZE=$(wc -c < "$EXPORT_FILE" 2>/dev/null || echo 0)
if [ "$EXP_HTTP" = "200" ] && [ "$EXP_SIZE" -gt 1000 ]; then
  pass "Export XLSX OK — size=${EXP_SIZE} bytes"
else
  fail "Export XLSX gagal — HTTP=$EXP_HTTP, size=$EXP_SIZE"
fi

echo ""
echo -e "${GREEN}${BOLD}╔══════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓                    ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Aset Tetap & Depresiasi (GA)         ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat                               ║${NC}"
echo -e "${GREEN}${BOLD}╚══════════════════════════════════════════════╝${NC}"
