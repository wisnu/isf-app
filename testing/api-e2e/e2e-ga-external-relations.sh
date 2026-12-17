#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With
# E2E Smoke Test: Hubungan Eksternal (generalaffair)
# Portal: Zakat (BFF :7000)
# Prasyarat: seed-menu-ga-external-relations.sql sudah diterapkan ke isf_auth_zakat[_dev]
# Kredensial via environment (JANGAN ditulis di script):
#   GA_USER / GA_PASS (atau TEST_USER / TEST_PASS) — role ADM, GA, atau SPVGA
# Usage: GA_USER=... GA_PASS=... bash testing/api-e2e/e2e-ga-external-relations.sh

set -euo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
USERNAME="${GA_USER:-${TEST_USER:-}}"
PASSWORD="${GA_PASS:-${TEST_PASS:-}}"
if [[ -z "$USERNAME" || -z "$PASSWORD" ]]; then
  echo "GA_USER/GA_PASS (atau TEST_USER/TEST_PASS) wajib diisi di environment." >&2
  exit 1
fi

COOKIE_JAR="$(mktemp)"
STAMP="$(date +%s)"
CREATED_REGION_ID=""
CREATED_REP_ID=""
CREATED_ISLAM_ID=""
CREATED_ISLAM_CONTACT_ID=""
CREATED_NEWS_ID=""
CREATED_NEWS_CONTACT_ID=""

GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'; BOLD='\033[1m'
PASS=0; FAIL=0

pass()    { echo -e "  ${GREEN}✓${NC} $1"; PASS=$((PASS + 1)); }
fail()    { echo -e "  ${RED}✗${NC} $1"; FAIL=$((FAIL + 1)); exit 1; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }
code()    { curl -s -o /dev/null -w '%{http_code}' "$@"; }
jget()    { python3 -c "import sys,json; d=json.load(sys.stdin); print(d$1)" 2>/dev/null || echo ""; }

cleanup() {
  set +e
  if [[ -n "$CREATED_REP_ID" && -n "$CREATED_REGION_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/regions/$CREATED_REGION_ID/representatives/$CREATED_REP_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$CREATED_REGION_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/regions/$CREATED_REGION_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$CREATED_ISLAM_CONTACT_ID" && -n "$CREATED_ISLAM_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/islamic-organizations/$CREATED_ISLAM_ID/contacts/$CREATED_ISLAM_CONTACT_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$CREATED_ISLAM_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/islamic-organizations/$CREATED_ISLAM_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$CREATED_NEWS_CONTACT_ID" && -n "$CREATED_NEWS_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/news-agencies/$CREATED_NEWS_ID/journalists/$CREATED_NEWS_CONTACT_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$CREATED_NEWS_ID" ]]; then
    curl -sf -b "$COOKIE_JAR" -X DELETE "$BFF_URL/api/generalaffair/external-relations/news-agencies/$CREATED_NEWS_ID" >/dev/null 2>&1 || true
  fi
  rm -f "$COOKIE_JAR"
}
trap cleanup EXIT

BASE="$BFF_URL/api/generalaffair/external-relations"
JSON_H=(-H "Content-Type: application/json")

# ── 1. Auth & Unauthenticated Check ───────────────────────────────────────────
section "Auth & 401 Check"

UNAUTH=$(code "$BASE/regions")
[[ "$UNAUTH" == "401" ]] && pass "Unauthenticated GET /regions -> 401" || fail "Expected 401, got $UNAUTH"

LOGIN_CODE=$(printf '{"username":"%s","password":"%s"}' "$USERNAME" "$PASSWORD" | \
  curl -s -o /dev/null -w '%{http_code}' -c "$COOKIE_JAR" "${JSON_H[@]}" -d @- "$BFF_URL/api/auth/login")
[[ "$LOGIN_CODE" == "200" ]] && pass "Login OK via cookie jar" || fail "Login gagal (HTTP $LOGIN_CODE)"

# ── 2. Wilayah & Perwakilan ───────────────────────────────────────────────────
section "Wilayah & Perwakilan"

RCODE="E2E${STAMP: -5}"
RCREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d "{\"region_area_code\":\"$RCODE\",\"region_area_name\":\"E2E Kanwil $STAMP\"}" \
  "$BASE/regions")
CREATED_REGION_ID=$(echo "$RCREATE" | jget "['data']['region_area_id']")
[[ -n "$CREATED_REGION_ID" && "$CREATED_REGION_ID" != "None" ]] \
  && pass "Create region id=$CREATED_REGION_ID" || fail "Create region gagal"

RLIST=$(curl -sf -b "$COOKIE_JAR" "$BASE/regions?search=$RCODE&page=1&page_size=25")
RTOTAL=$(echo "$RLIST" | jget "['data']['pagination']['total']")
[[ "$RTOTAL" -ge 1 ]] && pass "List/search region OK (total=$RTOTAL)" || fail "List/search region kosong"

curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT \
  -d "{\"region_area_code\":\"$RCODE\",\"region_area_name\":\"E2E Kanwil Updated $STAMP\"}" \
  "$BASE/regions/$CREATED_REGION_ID" >/dev/null && pass "Update region OK"

REP_CREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d '{"name":"E2E Perwakilan","address_street":"Jl. Uji 1","address_city":"Jakarta","phone_number":"08110001"}' \
  "$BASE/regions/$CREATED_REGION_ID/representatives")
CREATED_REP_ID=$(echo "$REP_CREATE" | jget "['data']['region_representation_id']")
[[ -n "$CREATED_REP_ID" && "$CREATED_REP_ID" != "None" ]] \
  && pass "Create representative id=$CREATED_REP_ID" || fail "Create representative gagal"

IN_USE_CODE=$(code -b "$COOKIE_JAR" -X DELETE "$BASE/regions/$CREATED_REGION_ID")
[[ "$IN_USE_CODE" == "409" ]] && pass "Delete region with representative -> 409 IN_USE" || fail "Expected 409, got $IN_USE_CODE"

curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT \
  -d '{"name":"E2E Perwakilan Updated","address_city":"Bandung"}' \
  "$BASE/regions/$CREATED_REGION_ID/representatives/$CREATED_REP_ID" >/dev/null && pass "Update representative OK"

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/regions/$CREATED_REGION_ID/representatives/$CREATED_REP_ID" >/dev/null && pass "Delete representative OK"
CREATED_REP_ID=""

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/regions/$CREATED_REGION_ID" >/dev/null && pass "Delete region OK"
GONE=$(code -b "$COOKIE_JAR" "$BASE/regions/$CREATED_REGION_ID")
[[ "$GONE" == "404" ]] && pass "Region terhapus (404)" || fail "Expected 404 after delete, got $GONE"
CREATED_REGION_ID=""

# ── 3. Organisasi Islam & Contact Person ──────────────────────────────────────
section "Organisasi Islam & Contact Person"

ICREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d "{\"code\":\"ISL-$STAMP\",\"name\":\"E2E Organisasi Islam $STAMP\",\"city\":\"Jakarta\"}" \
  "$BASE/islamic-organizations")
CREATED_ISLAM_ID=$(echo "$ICREATE" | jget "['data']['ext_org_id']")
[[ -n "$CREATED_ISLAM_ID" && "$CREATED_ISLAM_ID" != "None" ]] \
  && pass "Create islamic-org id=$CREATED_ISLAM_ID" || fail "Create islamic-org gagal"

ISOLATED=$(code -b "$COOKIE_JAR" "$BASE/news-agencies/$CREATED_ISLAM_ID")
[[ "$ISOLATED" == "404" ]] && pass "Discriminator isolation: islamic-org hidden from /news-agencies -> 404" || fail "Expected 404, got $ISOLATED"

CCREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d '{"name":"E2E Contact Person","address_city":"Depok","phone_number":"08110002"}' \
  "$BASE/islamic-organizations/$CREATED_ISLAM_ID/contacts")
CREATED_ISLAM_CONTACT_ID=$(echo "$CCREATE" | jget "['data']['ext_contact_id']")
[[ -n "$CREATED_ISLAM_CONTACT_ID" && "$CREATED_ISLAM_CONTACT_ID" != "None" ]] \
  && pass "Create islamic-org contact id=$CREATED_ISLAM_CONTACT_ID" || fail "Create contact gagal"

IN_USE_ISL=$(code -b "$COOKIE_JAR" -X DELETE "$BASE/islamic-organizations/$CREATED_ISLAM_ID")
[[ "$IN_USE_ISL" == "409" ]] && pass "Delete islamic-org with contact -> 409 IN_USE" || fail "Expected 409, got $IN_USE_ISL"

curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT \
  -d '{"name":"E2E Contact Updated","address_city":"Bogor"}' \
  "$BASE/islamic-organizations/$CREATED_ISLAM_ID/contacts/$CREATED_ISLAM_CONTACT_ID" >/dev/null && pass "Update contact OK"

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/islamic-organizations/$CREATED_ISLAM_ID/contacts/$CREATED_ISLAM_CONTACT_ID" >/dev/null && pass "Delete contact OK"
CREATED_ISLAM_CONTACT_ID=""

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/islamic-organizations/$CREATED_ISLAM_ID" >/dev/null && pass "Delete islamic-org OK"
CREATED_ISLAM_ID=""

# ── 4. Kantor Berita & Wartawan ───────────────────────────────────────────────
section "Kantor Berita & Wartawan"

NCREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d "{\"code\":\"NWS-$STAMP\",\"name\":\"E2E Kantor Berita $STAMP\",\"city\":\"Jakarta\"}" \
  "$BASE/news-agencies")
CREATED_NEWS_ID=$(echo "$NCREATE" | jget "['data']['ext_org_id']")
[[ -n "$CREATED_NEWS_ID" && "$CREATED_NEWS_ID" != "None" ]] \
  && pass "Create news-agency id=$CREATED_NEWS_ID" || fail "Create news-agency gagal"

ISOLATED2=$(code -b "$COOKIE_JAR" "$BASE/islamic-organizations/$CREATED_NEWS_ID")
[[ "$ISOLATED2" == "404" ]] && pass "Discriminator isolation: news-agency hidden from /islamic-organizations -> 404" || fail "Expected 404, got $ISOLATED2"

JCREATE=$(curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST \
  -d '{"name":"E2E Wartawan","address_city":"Bekasi","phone_number":"08110003"}' \
  "$BASE/news-agencies/$CREATED_NEWS_ID/journalists")
CREATED_NEWS_CONTACT_ID=$(echo "$JCREATE" | jget "['data']['ext_contact_id']")
[[ -n "$CREATED_NEWS_CONTACT_ID" && "$CREATED_NEWS_CONTACT_ID" != "None" ]] \
  && pass "Create journalist id=$CREATED_NEWS_CONTACT_ID" || fail "Create journalist gagal"

curl -sf -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT \
  -d '{"name":"E2E Wartawan Updated","address_city":"Tangerang"}' \
  "$BASE/news-agencies/$CREATED_NEWS_ID/journalists/$CREATED_NEWS_CONTACT_ID" >/dev/null && pass "Update journalist OK"

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/news-agencies/$CREATED_NEWS_ID/journalists/$CREATED_NEWS_CONTACT_ID" >/dev/null && pass "Delete journalist OK"
CREATED_NEWS_CONTACT_ID=""

curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE/news-agencies/$CREATED_NEWS_ID" >/dev/null && pass "Delete news-agency OK"
CREATED_NEWS_ID=""

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓           ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Hubungan Eksternal (GA)     ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat                      ║${NC}"
echo -e "${GREEN}${BOLD}╚════════════════════════════════════╝${NC}"
