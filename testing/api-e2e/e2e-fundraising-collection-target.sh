#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: Target Penghimpunan via otorisasi (grup FUND-009) — portal ZAKAT, via BFF :7000
#   docs/todos/2026-12-04-009-fund-collection-target-reports/
#
# Yang dicek:
#   1. Maker (ADM) GET periode + detail periode (200)
#   2. Role tanpa edit (PHP) tidak bisa mengajukan → 403; tanpa login → 401
#   3. Maker mengajukan perubahan target → 202 PENDING; nilai di detail BELUM berubah
#   4. Pengajuan kedua untuk periode sama (hold) → 409
#   5. Maker & supervisor finance (SPVACC/SPVKEU) tidak bisa approve entity target → 403
#   6. Approver (SPVADM) approve → PROCESSING → AUTHORIZED; detail berubah, total periode = SUM
#   7. Nilai negatif → 422 (guard sinkron)
#
# Prasyarat (di-apply user, urut):
#   infra/db/migrations/fund/V002__colltarget_sequence_unique.sql          (mziss_laz[_dev])
#   infra/db/migrations/seed/seed-collection-target-period-current-year.sql (opsional)
#   infra/db/migrations/seed/seed-entity-config-collection-target.sql      (SETELAH kode baru jalan)
#   infra/db/migrations/seed/seed-menu-fundraising-target.sql              (isf_auth_zakat) + logout/login
#   Akun dev (cabang 001): MAKER_USER=ADM (ADMTEST), CHECKER_USER=SPVADM (SPVADMTEST),
#   NOPERM_USER=PHP (PHPTEST), FIN_SPV_USER=SPVACC (SPVACCTEST). Akun belum ada → bagian di-SKIP.
#   Script MENULIS target dev (set nilai uji lalu dikembalikan) — hanya DB dev.
#
# Pakai:  ./testing/api-e2e/e2e-fundraising-collection-target.sh
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7000}"
PASSWORD="${PASSWORD:-test1234}"
MAKER_USER="${MAKER_USER:-ADMTEST}"
CHECKER_USER="${CHECKER_USER:-SPVADMTEST}"
NOPERM_USER="${NOPERM_USER:-PHPTEST}"
FIN_SPV_USER="${FIN_SPV_USER:-SPVACCTEST}"
J_MAKER="$(mktemp)"; J_CHECK="$(mktemp)"; J_NOPERM="$(mktemp)"; J_FIN="$(mktemp)"
trap 'rm -f "$J_MAKER" "$J_CHECK" "$J_NOPERM" "$J_FIN"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
die()  { echo -e "${RED}[ERR]${NC} $1"; exit 2; }

JSON=(-H 'Content-Type: application/json')
login() { curl -sf -c "$1" -X POST "$BFF_API/api/auth/login" "${JSON[@]}" -d "{\"username\":\"$2\",\"password\":\"$PASSWORD\"}" >/dev/null 2>&1; }
req() {  # req <jar|-> <METHOD> <path> [json] → "<body>\n<http_code>"
    local jar="$1" method="$2" path="$3" body="${4:-}" args=()
    [[ "$jar" != "-" ]] && args+=(-b "$jar")
    if [[ -n "$body" ]]; then
        curl -s "${args[@]}" -X "$method" "$BFF_API$path" "${JSON[@]}" -d "$body" -w '\n%{http_code}'
    else
        curl -s "${args[@]}" -X "$method" "$BFF_API$path" -w '\n%{http_code}'
    fi
}
code_of() { tail -n1 <<<"$1"; }
body_of() { sed '$d' <<<"$1"; }
jget() { python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
try:
    print(eval(sys.argv[1]))
except Exception:
    print("")' "$2" <<<"$1" 2>/dev/null; }
expect_code() { local c; c="$(code_of "$3")"; if [[ "$c" == "$2" ]]; then pass "$1 → $c"; else fail "$1 → $c (harapan $2): $(body_of "$3" | head -c 200)"; fi; }

curl -sf "$BFF_API/health" >/dev/null || die "BFF tidak bisa dihubungi di $BFF_API"

HAVE_MAKER=0; HAVE_CHECK=0; HAVE_NOPERM=0; HAVE_FIN=0
login "$J_MAKER" "$MAKER_USER" && HAVE_MAKER=1 || skip "login maker ($MAKER_USER) gagal"
login "$J_CHECK" "$CHECKER_USER" && HAVE_CHECK=1 || skip "login approver ($CHECKER_USER) gagal"
login "$J_NOPERM" "$NOPERM_USER" && HAVE_NOPERM=1 || skip "login role tanpa edit ($NOPERM_USER) gagal"
login "$J_FIN" "$FIN_SPV_USER" && HAVE_FIN=1 || skip "login supervisor finance ($FIN_SPV_USER) gagal"
[[ $HAVE_MAKER -eq 1 ]] || { echo "Tanpa maker tidak ada yang bisa diuji."; exit 0; }

T="/api/fundraising/collection-targets"
AUTH="/api/finance/monitoring/authorization"

echo "── 1. Baca periode & detail"
R="$(req "$J_MAKER" GET "$T/periods")"; expect_code "GET periods" 200 "$R"
PERIOD_ID="$(jget "$(body_of "$R")" "d['data']['data'][-1]['period_id']")"
[[ -n "$PERIOD_ID" ]] || die "tidak ada periode target (apply seed periode)"
R="$(req "$J_MAKER" GET "$T/periods/$PERIOD_ID")"; expect_code "GET detail periode $PERIOD_ID" 200 "$R"
PRODUCT_ID="$(jget "$(body_of "$R")" "d['data']['data']['items'][0]['product_id']")"
BEFORE="$(jget "$(body_of "$R")" "d['data']['data']['items'][0]['target_amount']")"
[[ -n "$PRODUCT_ID" ]] || die "periode tanpa produk target"
R="$(req "$J_MAKER" GET "$T/periods/999999")"; expect_code "GET periode tak ada" 404 "$R"
R="$(req - GET "$T/periods")"; expect_code "GET periods tanpa login" 401 "$R"

echo "── 2. Hak ajukan"
if [[ $HAVE_NOPERM -eq 1 ]]; then
    R="$(req "$J_NOPERM" POST "$T/periods/$PERIOD_ID/submit" "{\"items\":[{\"product_id\":$PRODUCT_ID,\"target_amount\":1}]}")"
    expect_code "submit oleh role tanpa edit" 403 "$R"
else skip "role tanpa edit"; fi

echo "── 7. Validasi sinkron"
R="$(req "$J_MAKER" POST "$T/periods/$PERIOD_ID/submit" "{\"items\":[{\"product_id\":$PRODUCT_ID,\"target_amount\":-1}]}")"
expect_code "nilai negatif" 422 "$R"
R="$(req "$J_MAKER" POST "$T/periods/$PERIOD_ID/submit" '{"items":[]}')"
expect_code "items kosong" 422 "$R"

echo "── 3. Maker mengajukan perubahan"
NEW=$(( ${BEFORE%.*} + 1000 ))
R="$(req "$J_MAKER" POST "$T/periods/$PERIOD_ID/submit" "{\"items\":[{\"product_id\":$PRODUCT_ID,\"target_amount\":$NEW}]}")"
expect_code "submit target" 202 "$R"
SUB_ID="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
[[ "$(jget "$(body_of "$R")" "d['data']['status']")" == "PENDING" ]] && pass "status PENDING (id=$SUB_ID)" || fail "status bukan PENDING"
[[ -n "$SUB_ID" ]] || die "submission_id kosong"
R="$(req "$J_MAKER" GET "$T/periods/$PERIOD_ID")"
[[ "$(jget "$(body_of "$R")" "int(float(d['data']['data']['items'][0]['target_amount']))")" == "${BEFORE%.*}" ]] \
    && pass "detail belum berubah sebelum otorisasi" || fail "detail berubah sebelum otorisasi"

echo "── 4. Hold periode yang sama"
R="$(req "$J_MAKER" POST "$T/periods/$PERIOD_ID/submit" "{\"items\":[{\"product_id\":$PRODUCT_ID,\"target_amount\":$NEW}]}")"
expect_code "submit kedua (hold)" 409 "$R"

echo "── 5. Gate approver"
R="$(req "$J_MAKER" POST "$AUTH/submission/$SUB_ID/approve" '{}')"; expect_code "approve oleh maker" 403 "$R"
if [[ $HAVE_FIN -eq 1 ]]; then
    R="$(req "$J_FIN" POST "$AUTH/submission/$SUB_ID/approve" '{}')"; expect_code "approve oleh SPVACC/SPVKEU" 403 "$R"
    R="$(req "$J_FIN" GET "$AUTH/submission/$SUB_ID")"; expect_code "detail oleh finance" 403 "$R"
else skip "gate finance"; fi

echo "── 6. SPVADM menyetujui"
if [[ $HAVE_CHECK -eq 1 ]]; then
    R="$(req "$J_CHECK" POST "$AUTH/submission/$SUB_ID/approve" '{}')"; expect_code "approve oleh SPVADM" 200 "$R"
    for _ in 1 2 3 4 5 6; do
        sleep 2
        R="$(req "$J_CHECK" GET "$AUTH/submission/$SUB_ID")"
        [[ "$(jget "$(body_of "$R")" "d['data']['status']")" == "AUTHORIZED" ]] && break
    done
    [[ "$(jget "$(body_of "$R")" "d['data']['status']")" == "AUTHORIZED" ]] && pass "status AUTHORIZED" || fail "belum AUTHORIZED"
    R="$(req "$J_MAKER" GET "$T/periods/$PERIOD_ID")"
    [[ "$(jget "$(body_of "$R")" "int(float(d['data']['data']['items'][0]['target_amount']))")" == "$NEW" ]] \
        && pass "target berubah menjadi $NEW" || fail "target tidak berubah"
    TOTAL="$(jget "$(body_of "$R")" "int(float(d['data']['data']['total_target']))")"
    SUM="$(jget "$(body_of "$R")" "int(sum(float(i['target_amount']) for i in d['data']['data']['items']))")"
    [[ "$TOTAL" == "$SUM" ]] && pass "total periode = SUM item ($SUM)" || fail "total $TOTAL != SUM $SUM"
    # Kembalikan nilai awal (lewat otorisasi juga) agar data dev tidak bergeser.
    R="$(req "$J_MAKER" POST "$T/periods/$PERIOD_ID/submit" "{\"items\":[{\"product_id\":$PRODUCT_ID,\"target_amount\":${BEFORE%.*}}]}")"
    RID="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
    [[ -n "$RID" ]] && req "$J_CHECK" POST "$AUTH/submission/$RID/approve" '{}' >/dev/null && pass "nilai awal dikembalikan (submission $RID)"
else skip "approve (butuh CHECKER_USER)"; fi

echo "Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ $FAIL -eq 0 ]]
