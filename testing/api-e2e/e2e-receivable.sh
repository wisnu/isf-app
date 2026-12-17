#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Piutang (Receivable — Pinjam EAR / Bayar PEAR)
# Portal: zakat (BFF port 7000, cookie-based auth)
# User default: HADI (ACC role, branch_access=all)
# Usage: bash testing/api-e2e/e2e-receivable.sh [BFF_PORT]
# Requires: isf-app stack running (bff-api :7000, api-python :8000)

set -euo pipefail

# ── Config ────────────────────────────────────────────────────────────────────
BFF_PORT="${1:-7000}"
BASE_URL="${BASE_URL:-http://localhost:${BFF_PORT}}"
API="${BASE_URL}/api/finance/transaction/receivable"
USERNAME="${TEST_USER:-HADI}"
PASSWORD="${TEST_PASS:-test1234}"
TODAY="${TEST_DATE:-$(date +%Y-%m-%d)}"

COOKIE_JAR="$(mktemp)"
trap 'rm -f "$COOKIE_JAR"' EXIT

# ── Utils ─────────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

HTTP_STATUS=""
HTTP_BODY=""

# Execute curl and populate HTTP_STATUS + HTTP_BODY without aborting on 4xx/5xx.
http_call() {
  local method="$1"
  local url="$2"
  local use_cookie="${3:-yes}"
  local payload="${4:-}"
  local raw

  local -a args=(-sS -X "$method" -w $'\n%{http_code}')
  if [ "$use_cookie" = "yes" ]; then
    args+=(-b "$COOKIE_JAR")
  elif [ "$use_cookie" = "save" ]; then
    args+=(-c "$COOKIE_JAR")
  fi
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

build_receivable_payload() {
  python3 - "$@" <<'PY'
import json
import sys

debtor_id, debtor_type, actual_date, tx_type, channel_type, cash_acc, amount, ref_no, desc = sys.argv[1:10]
payload = {
    "debtor_id": int(debtor_id),
    "actual_date": actual_date,
    "transaction_type": tx_type,
    "channel_type": channel_type,
    "amount": float(amount),
    "reference_no": ref_no,
    "description": desc,
}
if debtor_type:
    payload["debtor_type"] = debtor_type
if cash_acc != "__OMIT__":
    payload["cash_account_no"] = cash_acc
print(json.dumps(payload))
PY
}

parse_submission_result() {
  printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin).get("data", {})
sub_id = d.get("submission_id")
status = d.get("status", "")
tx_id = d.get("transaction_id")
tx_no = d.get("transaction_no") or ""
if not sub_id or status not in ("AUTHORIZED", "PENDING"):
    sys.exit(1)
tx_id_str = "" if tx_id is None else str(tx_id)
print(f"{sub_id}|{status}|{tx_id_str}|{tx_no}")
PY
}

echo -e "${BOLD}=== E2E Receivable (Piutang) ===${NC}"
echo "BFF: $BASE_URL | User: $USERNAME | Date: $TODAY"

# ── 1. Unauthorized check ─────────────────────────────────────────────────────
section "1. Unauthorized Check (tanpa cookie)"

http_call GET "$API" "no"
assert_status "401" "GET /api/finance/transaction/receivable tanpa cookie"
pass "Unauthorized tanpa cookie ditolak (HTTP 401)"

# ── 2. Login BFF ──────────────────────────────────────────────────────────────
section "2. Login BFF (cookie-based auth)"

LOGIN_PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"username": sys.argv[1], "password": sys.argv[2]}))' "$USERNAME" "$PASSWORD")"
http_call POST "$BASE_URL/api/auth/login" "save" "$LOGIN_PAYLOAD"
assert_status "200" "POST /api/auth/login ($USERNAME)"
pass "Login berhasil sebagai $USERNAME (cookie disimpan)"

# ── 3. Lookup: debtors, cash-accounts, gl-accounts ────────────────────────────
section "3. Lookup Debtors, Cash Accounts, GL Accounts"

http_call GET "$API/debtors?limit=50" "yes"
assert_status "200" "GET /debtors"
DEBTOR_INFO="$(printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin)
rows = d.get("data", {}).get("rows", [])
if not rows:
    sys.exit(1)
r = rows[0]
print(f"{r['debtor_id']}|{r.get('debtor_type', '')}|{r.get('debtor_code', '')}|{r.get('debtor_name', '')}")
PY
)" || fail "GET /debtors tidak mengembalikan row: $HTTP_BODY"
IFS='|' read -r DEBTOR_ID DEBTOR_TYPE DEBTOR_CODE DEBTOR_NAME <<< "$DEBTOR_INFO"
pass "GET /debtors OK — picked debtor_id=$DEBTOR_ID ($DEBTOR_TYPE, $DEBTOR_CODE - $DEBTOR_NAME)"

http_call GET "$API/cash-accounts" "yes"
assert_status "200" "GET /cash-accounts"
CASH_INFO="$(printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin)
rows = d.get("data", {}).get("rows", [])
if not rows:
    sys.exit(1)
r = rows[0]
acc = r.get("cash_account_no") or r.get("account_no") or ""
if not acc:
    sys.exit(1)
print(f"{acc}|{r.get('account_name', '')}")
PY
)" || fail "GET /cash-accounts tidak mengembalikan row valid: $HTTP_BODY"
IFS='|' read -r CASH_ACCOUNT_NO CASH_ACCOUNT_NAME <<< "$CASH_INFO"
pass "GET /cash-accounts OK — picked cash_account_no=$CASH_ACCOUNT_NO ($CASH_ACCOUNT_NAME)"

http_call GET "$API/gl-accounts" "yes"
assert_status "200" "GET /gl-accounts"
GL_INFO="$(printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin)
rows = d.get("data", {}).get("rows", [])
if rows:
    r = rows[0]
    print(f"{r.get('account_code', '')}|{r.get('account_name', '')}")
PY
)"
if [ -n "$GL_INFO" ]; then
  IFS='|' read -r GL_ACCOUNT_CODE GL_ACCOUNT_NAME <<< "$GL_INFO"
  pass "GET /gl-accounts OK — sample=$GL_ACCOUNT_CODE ($GL_ACCOUNT_NAME)"
else
  warn "GET /gl-accounts OK (HTTP 200) tetapi rows kosong"
fi

# ── 4. External Debtors ───────────────────────────────────────────────────────
section "4. List External Debtors"

http_call GET "$API/external-debtors?page=1&limit=25" "yes"
assert_status "200" "GET /external-debtors?page=1&limit=25"
EXT_SUMMARY="$(printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin).get("data", {})
rows = d.get("rows")
pag = d.get("pagination")
assert isinstance(rows, list) and isinstance(pag, dict), "invalid shape"
print(f"rows={len(rows)}, total={pag.get('total', 0)}")
PY
)" || fail "Response /external-debtors tidak valid: $HTTP_BODY"
pass "GET /external-debtors OK — $EXT_SUMMARY"

# ── 5. List Receivable + Filters ──────────────────────────────────────────────
section "5. List Receivable & Filters"

http_call GET "$API?page=1&limit=25" "yes"
assert_status "200" "GET /api/finance/transaction/receivable"
LIST_SUMMARY="$(printf '%s' "$HTTP_BODY" | python3 - <<'PY'
import json
import sys

d = json.load(sys.stdin).get("data", {})
rows = d.get("rows", [])
pag = d.get("pagination", {})
print(f"rows={len(rows)}, total={pag.get('total', 0)}")
PY
)" || fail "Response list receivable tidak valid: $HTTP_BODY"
pass "GET list receivable OK — $LIST_SUMMARY"

for tx_type in P B; do
  http_call GET "$API?page=1&limit=25&transaction_type=${tx_type}" "yes"
  assert_status "200" "GET list filter transaction_type=${tx_type}"
  pass "Filter transaction_type=${tx_type} OK (HTTP 200)"
done

for d_type in E X; do
  http_call GET "$API?page=1&limit=25&debtor_type=${d_type}" "yes"
  assert_status "200" "GET list filter debtor_type=${d_type}"
  pass "Filter debtor_type=${d_type} OK (HTTP 200)"
done

# ── 6. Negative Validations ───────────────────────────────────────────────────
section "6. Negative Validations (422)"

NEG_AMOUNT_PAYLOAD="$(build_receivable_payload "$DEBTOR_ID" "$DEBTOR_TYPE" "$TODAY" "P" "C" "$CASH_ACCOUNT_NO" "-1000" "E2E-NEG-AMT" "Negative amount test")"
http_call POST "$API" "yes" "$NEG_AMOUNT_PAYLOAD"
assert_status "422" "POST amount=-1000"
pass "Validasi amount=-1000 ditolak (HTTP 422)"

NEG_CHAN_PAYLOAD="$(build_receivable_payload "$DEBTOR_ID" "$DEBTOR_TYPE" "$TODAY" "P" "C" "__OMIT__" "50000" "E2E-NEG-CHAN" "Missing cash_account_no test")"
http_call POST "$API" "yes" "$NEG_CHAN_PAYLOAD"
assert_status "422" "POST channel_type=C tanpa cash_account_no"
pass "Validasi channel_type=C tanpa cash_account_no ditolak (HTTP 422)"

# ── 7. Create EAR (Pinjam, channel C) ─────────────────────────────────────────
section "7. Create EAR (Pinjam, channel C)"

EAR_PAYLOAD="$(build_receivable_payload "$DEBTOR_ID" "$DEBTOR_TYPE" "$TODAY" "P" "C" "$CASH_ACCOUNT_NO" "50000" "E2E-EAR-${TODAY}" "E2E test piutang EAR (Pinjam)")"
http_call POST "$API" "yes" "$EAR_PAYLOAD"
assert_status "200" "POST create EAR"

EAR_RESULT="$(parse_submission_result)" || fail "Response create EAR tidak valid: $HTTP_BODY"
IFS='|' read -r EAR_SUB_ID EAR_STATUS EAR_TX_ID EAR_TX_NO <<< "$EAR_RESULT"
pass "Create EAR OK — submission_id=$EAR_SUB_ID, status=$EAR_STATUS, transaction_id=${EAR_TX_ID:-none}, transaction_no=${EAR_TX_NO:-none}"

# ── 8. Create PEAR (Bayar, channel C) ─────────────────────────────────────────
section "8. Create PEAR (Bayar, channel C)"

PEAR_PAYLOAD="$(build_receivable_payload "$DEBTOR_ID" "$DEBTOR_TYPE" "$TODAY" "B" "C" "$CASH_ACCOUNT_NO" "25000" "E2E-PEAR-${TODAY}" "E2E test piutang PEAR (Bayar)")"
http_call POST "$API" "yes" "$PEAR_PAYLOAD"
assert_status "200" "POST create PEAR"

PEAR_RESULT="$(parse_submission_result)" || fail "Response create PEAR tidak valid: $HTTP_BODY"
IFS='|' read -r PEAR_SUB_ID PEAR_STATUS PEAR_TX_ID PEAR_TX_NO <<< "$PEAR_RESULT"
pass "Create PEAR OK — submission_id=$PEAR_SUB_ID, status=$PEAR_STATUS, transaction_id=${PEAR_TX_ID:-none}, transaction_no=${PEAR_TX_NO:-none}"

# ── 9. Get Detail & Update (if auto-authorized) ───────────────────────────────
section "9. Detail & Update (jika auto-authorized)"

if [ "$EAR_STATUS" = "AUTHORIZED" ] && [ -n "${EAR_TX_ID:-}" ]; then
  http_call GET "$API/$EAR_TX_ID" "yes"
  assert_status "200" "GET /$EAR_TX_ID"
  DETAIL_CHECK="$(printf '%s' "$HTTP_BODY" | python3 - "$EAR_TX_ID" <<'PY'
import json
import sys

d = json.load(sys.stdin).get("data", {})
expected_id = int(sys.argv[1])
if int(d.get("id", -1)) != expected_id:
    sys.exit(1)
print(f"id={d['id']}, tx_no={d.get('transaction_no', '')}, amount={d.get('amount', '')}")
PY
)" || fail "Response GET /$EAR_TX_ID tidak sesuai: $HTTP_BODY"
  pass "GET /$EAR_TX_ID OK — $DETAIL_CHECK"

  UPDATE_PAYLOAD="$(build_receivable_payload "$DEBTOR_ID" "$DEBTOR_TYPE" "$TODAY" "P" "C" "$CASH_ACCOUNT_NO" "55000" "E2E-EAR-UPD-${TODAY}" "E2E test piutang EAR updated")"
  http_call PUT "$API/$EAR_TX_ID" "yes" "$UPDATE_PAYLOAD"
  assert_status "200" "PUT /$EAR_TX_ID"
  UPD_RESULT="$(parse_submission_result)" || fail "Response PUT /$EAR_TX_ID tidak valid: $HTTP_BODY"
  IFS='|' read -r UPD_SUB_ID UPD_STATUS UPD_TX_ID UPD_TX_NO <<< "$UPD_RESULT"
  pass "PUT /$EAR_TX_ID OK — submission_id=$UPD_SUB_ID, status=$UPD_STATUS, transaction_id=${UPD_TX_ID:-none}, transaction_no=${UPD_TX_NO:-none}"
else
  warn "EAR status=$EAR_STATUS (transaction_id=${EAR_TX_ID:-none}) — skip GET /{id} & PUT /{id} karena belum auto-authorized"
fi

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓          ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Piutang (Receivable)       ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat (BFF :${BFF_PORT})        ║${NC}"
echo -e "${GREEN}${BOLD}╚════════════════════════════════════╝${NC}"
