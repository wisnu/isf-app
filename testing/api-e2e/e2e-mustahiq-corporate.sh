#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Mustahiq Lembaga (parity legacy QMustahiq)
# Portal: Zakat — BFF :7000
# Requires: curl, jq
# Dev user: HADI (DIST/SPVDIST) — password: test1234
#
# Covers: list + search criteria (all/id/name/address/city/cp_name/cp_phone),
# invalid criteria → 422, create → read → update → delete (unreferenced),
# delete guard: referenced mustahiq → 400 VALIDATION_ERROR (set REF_ID=<mustahiqid>
# that is used in a proposal/transaction to enable this step).
set -euo pipefail

BFF="${BFF_URL:-http://localhost:7000}"
COOKIE_JAR=$(mktemp)
CREATED_ID=""

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
ok()   { echo -e "${GREEN}[OK]${NC}   $1"; }
fail() { echo -e "${RED}[FAIL]${NC} $1"; cleanup; exit 1; }
info() { echo -e "${YELLOW}[INFO]${NC} $1"; }

bff_get()  { curl -sf -b "$COOKIE_JAR" "$BFF$1"; }
bff_post() { curl -sf -b "$COOKIE_JAR" -X POST -H "Content-Type: application/json" -d "$2" "$BFF$1"; }
bff_put()  { curl -sf -b "$COOKIE_JAR" -X PUT -H "Content-Type: application/json" -d "$2" "$BFF$1"; }
# status-only helpers (no -f) for negative cases
bff_status()     { curl -s -o /dev/null -w '%{http_code}' -b "$COOKIE_JAR" "$BFF$1"; }
bff_del_status() { curl -s -o "$2" -w '%{http_code}' -b "$COOKIE_JAR" -X DELETE "$BFF$1"; }

cleanup() {
  if [ -n "$CREATED_ID" ]; then
    curl -s -o /dev/null -b "$COOKIE_JAR" -X DELETE "$BFF/api/distribution/mustahiq/corporate/$CREATED_ID" || true
  fi
  rm -f "$COOKIE_JAR"
}
trap cleanup EXIT

BASE="/api/distribution/mustahiq/corporate"

# ── 0. Health + login ─────────────────────────────────────────────────────────
bff_get /health | jq -e '.data.status == "ok"' > /dev/null && ok "BFF health" || fail "BFF unreachable"
LOGIN=$(curl -sf -c "$COOKIE_JAR" -X POST "$BFF/api/auth/login" \
  -H "Content-Type: application/json" -d '{"username":"HADI","password":"test1234"}')
echo "$LOGIN" | jq -e '.data.user.username' > /dev/null && ok "Login HADI" || fail "Login failed"

# ── 1. List + columns ─────────────────────────────────────────────────────────
LIST=$(bff_get "$BASE?page=1&page_size=25")
echo "$LIST" | jq -e '.data.rows | type == "array"' > /dev/null && ok "List corporate" || fail "List failed: $LIST"
echo "$LIST" | jq -e '.data.rows[0] | has("city") and has("cp_name") and has("cp_mobile_number")' > /dev/null \
  && ok "Row has city / cp_name / cp_mobile_number" || fail "Row missing parity columns"

# ── 2. Search criteria ────────────────────────────────────────────────────────
for crit in all name address city cp_name cp_phone; do
  R=$(bff_get "$BASE?criteria=$crit&search=a&page_size=5")
  echo "$R" | jq -e '.data.pagination.total >= 0' > /dev/null && ok "criteria=$crit" || fail "criteria=$crit: $R"
done
FIRST_ID=$(echo "$LIST" | jq -r '.data.rows[0].mustahiq_id // empty')
if [ -n "$FIRST_ID" ]; then
  R=$(bff_get "$BASE?criteria=id&search=$FIRST_ID")
  echo "$R" | jq -e --argjson id "$FIRST_ID" '.data.pagination.total == 1 and .data.rows[0].mustahiq_id == $id' > /dev/null \
    && ok "criteria=id exact ($FIRST_ID)" || fail "criteria=id: $R"
fi
R=$(bff_get "$BASE?criteria=id&search=abc")
echo "$R" | jq -e '.data.pagination.total == 0' > /dev/null && ok "criteria=id non-numeric → 0 rows" || fail "criteria=id abc: $R"
[ "$(bff_status "$BASE?criteria=bogus&search=x")" = "422" ] && ok "criteria=bogus → 422" || fail "invalid criteria not rejected"

# ── 3. Create → read → update ─────────────────────────────────────────────────
NAME="E2E LEMBAGA $(date +%s)"
C=$(bff_post "$BASE" "{\"name\":\"$NAME\",\"address\":\"JL E2E 1\",\"address_kelurahan\":\"KEL\",\"address_kecamatan\":\"KEC\",\"cp_name\":\"CP E2E\",\"cp_mobile_number\":\"0800000000\",\"bank_accounts\":[]}")
CREATED_ID=$(echo "$C" | jq -r '.data.mustahiq_id // empty')
[ -n "$CREATED_ID" ] && ok "Create ($CREATED_ID)" || fail "Create failed: $C"

R=$(bff_get "$BASE?criteria=cp_name&search=CP%20E2E")
echo "$R" | jq -e --argjson id "$CREATED_ID" '[.data.rows[].mustahiq_id] | index($id) != null' > /dev/null \
  && ok "Found by criteria=cp_name" || fail "Created row not found by cp_name: $R"

bff_get "$BASE/$CREATED_ID" | jq -e '.data.cp_name == "CP E2E"' > /dev/null && ok "Detail" || fail "Detail failed"
U=$(bff_put "$BASE/$CREATED_ID" "{\"name\":\"$NAME UPD\",\"address\":\"JL E2E 2\",\"cp_name\":\"CP E2E\",\"bank_accounts\":[]}")
echo "$U" | jq -e '.data.mustahiq_id' > /dev/null && ok "Update" || fail "Update failed: $U"

# ── 4. Delete (unreferenced → OK) ─────────────────────────────────────────────
OUT=$(mktemp)
CODE=$(bff_del_status "$BASE/$CREATED_ID" "$OUT")
[ "$CODE" = "200" ] && ok "Delete unreferenced" || fail "Delete unreferenced → $CODE $(cat "$OUT")"
CREATED_ID=""

# ── 5. Delete guard (referenced → 400) ────────────────────────────────────────
if [ -n "${REF_ID:-}" ]; then
  CODE=$(bff_del_status "$BASE/$REF_ID" "$OUT")
  if [ "$CODE" = "400" ] && jq -e '.error.code == "VALIDATION_ERROR"' "$OUT" > /dev/null; then
    ok "Delete referenced $REF_ID blocked: $(jq -r '.error.message' "$OUT")"
  else
    fail "Delete guard failed for $REF_ID → $CODE $(cat "$OUT")"
  fi
  bff_get "$BASE/$REF_ID" | jq -e '.data.mustahiq_id' > /dev/null && ok "Referenced mustahiq still exists" || fail "Referenced mustahiq was deleted!"
else
  info "Skip delete-guard step (set REF_ID=<mustahiqid used in proposal/transaction>)"
fi
rm -f "$OUT"

echo -e "${GREEN}All mustahiq-corporate checks passed.${NC}"
