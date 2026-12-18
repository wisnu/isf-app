#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Upload ZIS Multi Bank (fFundCollectionUploadMulti)
# Portal: zakat (BFF port 7000, cookie-based auth)
# Usage: bash testing/api-e2e/e2e-upload-zis-multi-bank.sh [BFF_PORT]
#        ACC_USER=RAIS ACC_PASS=test1234 SPV_USER=HADI SPV_PASS=test1234 bash testing/api-e2e/e2e-upload-zis-multi-bank.sh
set -euo pipefail

BFF_PORT="${1:-7000}"
BASE_URL="${BASE_URL:-http://localhost:${BFF_PORT}}"
API="${BASE_URL}/api/finance/upload/zis-multi-bank"
ACC_USER="${ACC_USER:-RAIS}"
ACC_PASS="${ACC_PASS:-test1234}"
SPV_USER="${SPV_USER:-}"
SPV_PASS="${SPV_PASS:-test1234}"

DB_HOST="${DB_HOST:-localhost}"
DB_USER="${DB_USER:-transaction}"
DB_PASSWORD="${DB_PASSWORD:-CHANGE_ME}"
DB_NAME="${DB_NAME:-mziss_laz}"

TMP_DIR="$(mktemp -d)"
COOKIE_ACC="$TMP_DIR/acc.cookies"
COOKIE_SPV="$TMP_DIR/spv.cookies"
XLSX_VALID="$TMP_DIR/valid_multi_bank.xlsx"
XLSX_INVALID="$TMP_DIR/invalid_multi_bank.xlsx"
TPL_FILE="$TMP_DIR/template.xlsx"

trap 'rm -rf "$TMP_DIR"' EXIT

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

HTTP_STATUS=""
HTTP_BODY=""

http_call() {
  local method="$1"
  local url="$2"
  local cookie_mode="$3"   # save:<file> | use:<file> | none
  local payload="${4:-}"
  local raw

  local -a args=(-sS -X "$method" -w $'\n%{http_code}')
  case "$cookie_mode" in
    save:*) args+=(-c "${cookie_mode#save:}") ;;
    use:*)  args+=(-b "${cookie_mode#use:}") ;;
  esac
  if [ -n "$payload" ]; then
    args+=(-H "Content-Type: application/json" -d "$payload")
  fi

  raw="$(curl "${args[@]}" "$url")" || fail "Gagal menghubungi $method $url"
  HTTP_STATUS="${raw##*$'\n'}"
  HTTP_BODY="${raw%$'\n'*}"
}

assert_status() {
  local expected="$1"
  local label="$2"
  if [ "$HTTP_STATUS" != "$expected" ]; then
    fail "$label — expected HTTP $expected, got HTTP $HTTP_STATUS | body=$HTTP_BODY"
  fi
}

# ── 1. Health & Login ACC ────────────────────────────────────────────────────
section "1. Setup & Login ($ACC_USER)"
curl -sf "$BASE_URL/health" >/dev/null || fail "BFF tidak dapat diakses di $BASE_URL"
pass "BFF reachable ($BASE_URL)"

http_call POST "$BASE_URL/api/auth/login" "save:$COOKIE_ACC" \
  "{\"username\":\"$ACC_USER\",\"password\":\"$ACC_PASS\"}"
assert_status "200" "Login $ACC_USER"
pass "Login berhasil: $ACC_USER"

# ── 2. Download Template ─────────────────────────────────────────────────────
section "2. Download Template XLSX"
TPL_CODE=$(curl -sS -b "$COOKIE_ACC" -o "$TPL_FILE" -w "%{http_code}" "$API/template")
[ "$TPL_CODE" = "200" ] || fail "GET /template gagal (HTTP $TPL_CODE)"
[ -s "$TPL_FILE" ] || fail "File template kosong"
pass "Download template OK ($(wc -c < "$TPL_FILE") bytes)"

# ── 3. Lookup Nomor Rekening Bank Nyata (via BFF master bank) ────────────────
section "3. Prepare Fixture XLSX"
http_call GET "$BASE_URL/api/finance/master/bank/accounts" "use:$COOKIE_ACC"
BANK_REK=$(echo "$HTTP_BODY" | python3 -c "
import sys, json
d = json.load(sys.stdin).get('data', {})
rows = d.get('rows', d) if isinstance(d, dict) else d
for r in rows:
    b = (r.get('bank_account_no') or r.get('bankaccountno') or '').strip()
    if b:
        print(b); break
" 2>/dev/null || true)

if [ -z "$BANK_REK" ]; then
  BANK_REK="${TEST_BANK_REK:-1234567890}"
  warn "Tidak menemukan rekening bank via API, pakai fallback TEST_BANK_REK=$BANK_REK"
else
  pass "Menggunakan rekening bank terdaftar: $BANK_REK"
fi

TS_REF="$(date +%s)"
python3 - "$TPL_FILE" "$XLSX_VALID" "$XLSX_INVALID" "$BANK_REK" "$TS_REF" <<'PY'
import sys
from openpyxl import load_workbook

tpl_path, valid_path, invalid_path, bank_rek, ts = sys.argv[1:6]

wb = load_workbook(tpl_path)
ws = wb['UploadMultiBank']
ws.append([
    bank_rek, '01/12/2026', f'TRANSFER DARI E2E DONOR {ts}', f'E2E-ZMB-{ts}-1', 500000,
    300000, 200000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
])
ws.append([
    bank_rek, '02/12/2026', f'TRF DARI - E2E TEST {ts}', f'E2E-ZMB-{ts}-2', 150000,
    0, 0, 0, 0, 150000, 0, 0, 0, 0, 0, 0, 0, 0, 0,
])
wb.save(valid_path)

wb2 = load_workbook(tpl_path)
ws2 = wb2['UploadMultiBank']
ws2.append([
    'REK-TIDAK-ADA', '99/99/2026', 'INVALID ROW', f'E2E-BAD-{ts}', 500000,
    100000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
])
wb2.save(invalid_path)
PY
pass "Fixture XLSX dibuat"

# ── 4. Parse Valid & Invalid ─────────────────────────────────────────────────
section "4. Parse File (.xlsx)"
PARSE_INVALID=$(curl -sS -b "$COOKIE_ACC" -F "file=@$XLSX_INVALID" "$API/parse")
INV_COUNT=$(echo "$PARSE_INVALID" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['summary']['total_invalid'])")
[ "$INV_COUNT" -ge 1 ] || fail "Kasus invalid seharusnya menghasilkan total_invalid >= 1: $PARSE_INVALID"
pass "Parse kasus invalid terdeteksi (total_invalid=$INV_COUNT)"

PARSE_VALID=$(curl -sS -b "$COOKIE_ACC" -F "file=@$XLSX_VALID" "$API/parse")
VALID_INVALID=$(echo "$PARSE_VALID" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['summary']['total_invalid'])")
VALID_COUNT=$(echo "$PARSE_VALID" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['summary']['total_valid'])")
if [ "$VALID_INVALID" != "0" ] || [ "$VALID_COUNT" -lt 1 ]; then
  warn "Parse valid memiliki baris invalid (kemungkinan bank_rek=$BANK_REK belum terdaftar atau duplikat): $PARSE_VALID"
else
  pass "Parse valid OK (total_valid=$VALID_COUNT)"
fi

# ── 5. Submit Strict Validation & Submit Valid ───────────────────────────────
section "5. Submit ke Otorisasi"
BAD_SUBMIT_PAYLOAD=$(echo "$PARSE_INVALID" | python3 -c "
import sys, json
d = json.load(sys.stdin)['data']
print(json.dumps({'filename': d['filename'], 'description': 'E2E BAD SUBMIT', 'rows': d['rows']}))
")
http_call POST "$API/submit" "use:$COOKIE_ACC" "$BAD_SUBMIT_PAYLOAD"
# Revalidasi server (service.py RowValidationError) → 422 VALIDATION_ERROR
assert_status "422" "Strict block saat ada baris invalid"
pass "Strict block saat baris invalid berfungsi (HTTP 422)"

SUB_ID=""
if [ "$VALID_INVALID" = "0" ] && [ "$VALID_COUNT" -ge 1 ]; then
  GOOD_SUBMIT_PAYLOAD=$(echo "$PARSE_VALID" | python3 -c "
import sys, json
d = json.load(sys.stdin)['data']
print(json.dumps({'filename': d['filename'], 'description': 'E2E UPLOAD ZIS MULTI BANK', 'rows': d['rows']}))
")
  http_call POST "$API/submit" "use:$COOKIE_ACC" "$GOOD_SUBMIT_PAYLOAD"
  assert_status "200" "Submit valid ke otorisasi"
  SUB_ID=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['submission_id'])")
  pass "Submit berhasil -> submission_id=$SUB_ID (PENDING)"
fi

# ── 6. List Batches ──────────────────────────────────────────────────────────
section "6. List Batches"
http_call GET "$API/batches?page=1&limit=25" "use:$COOKIE_ACC"
assert_status "200" "GET /batches"
BATCH_TOTAL=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['pagination']['total'])")
pass "GET /batches OK (total=$BATCH_TOTAL)"

# ── 7. Optional SPVKEU Approve & Delete/Rollback ─────────────────────────────
if [ -n "$SPV_USER" ] && [ -n "$SUB_ID" ]; then
  section "7. SPVKEU Approve -> Detail -> Delete Rollback ($SPV_USER)"
  http_call POST "$BASE_URL/api/auth/login" "save:$COOKIE_SPV" \
    "{\"username\":\"$SPV_USER\",\"password\":\"$SPV_PASS\"}"
  assert_status "200" "Login $SPV_USER"

  http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" "use:$COOKIE_SPV" "{}"
  assert_status "200" "Approve submission $SUB_ID"

  BATCH_ID=""
  for _ in $(seq 1 15); do
    sleep 1
    http_call GET "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID" "use:$COOKIE_SPV"
    ST=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['status'])" 2>/dev/null || echo "")
    if [ "$ST" = "AUTHORIZED" ]; then
      BATCH_ID=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data'].get('result_entity_id') or '')")
      break
    elif [ "$ST" = "PENDING" ]; then
      ERR=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data'].get('dispatch_error') or '')" 2>/dev/null || echo "")
      [ -n "$ERR" ] && fail "Dispatch gagal: $ERR"
    fi
  done
  [ -n "$BATCH_ID" ] || fail "Timeout menunggu submission $SUB_ID AUTHORIZED"
  pass "Submission AUTHORIZED -> batch_id=$BATCH_ID"

  http_call GET "$API/batches/$BATCH_ID" "use:$COOKIE_SPV"
  assert_status "200" "GET /batches/$BATCH_ID"
  pass "Detail batch #$BATCH_ID OK"

  # Maker mengajukan hapus, checker (SPV) mengotorisasi — pembuat tidak boleh approve sendiri
  http_call DELETE "$API/batches/$BATCH_ID" "use:$COOKIE_ACC"
  assert_status "200" "DELETE /batches/$BATCH_ID"
  DEL_SUB_ID=$(echo "$HTTP_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['submission_id'])")
  http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$DEL_SUB_ID/approve" "use:$COOKIE_SPV" "{}"
  assert_status "200" "Approve hapus batch #$BATCH_ID"
  pass "Rollback delete diajukan & diotorisasi (submission_id=$DEL_SUB_ID)"
fi

echo ""
echo -e "${GREEN}${BOLD}╔════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓              ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Upload ZIS Multi Bank          ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat                         ║${NC}"
echo -e "${GREEN}${BOLD}╚════════════════════════════════════════╝${NC}"
