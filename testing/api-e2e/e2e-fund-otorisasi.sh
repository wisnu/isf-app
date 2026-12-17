#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: otorisasi Donatur Individu/Korporat (grup FUND-011, keputusan K2 hybrid)
#   docs/todos/2026-12-04-011-fund-otorisasi-parity/
#
# Yang dicek (portal ZAKAT, via BFF :7000):
#   1. Maker (PHP) POST donatur → 202 PENDING (donor belum ada; tanpa donor_id)
#   2. Maker tidak bisa mengotorisasi (tanpa menu approver) → 403
#   3. Supervisor finance (SPVACC/SPVKEU) tidak bisa approve/reject entity donor → 403
#      dan tidak melihat entity donor di daftar pending
#   4. Edit donatur: pengajuan pertama 202, pengajuan kedua (hold) → 409
#   5. Approver (SPVPHP) approve → PROCESSING → AUTHORIZED; donatur muncul di daftar,
#      input_user = maker (cek DB bila DATABASE_URL di-export)
#   6. Reject → REJECTED
#   7. Aktif/nonaktif tetap langsung (200)
#   8. Regresi: entity finance tetap bisa dilihat supervisor finance (tidak terkena gate)
#
# Prasyarat:
#   - stack zakat jalan; migrasi/seed sudah di-apply user:
#       infra/db/migrations/seed/seed-entity-config-donor.sql   (mziss_laz[_dev], SETELAH kode baru jalan)
#       infra/db/migrations/seed/seed-menu-fund-otorisasi.sql   (isf_auth_zakat) + logout/login
#   - akun dev (password lihat CLAUDE.md / setup-e2e-users.sh); semua cabang 001:
#       MAKER_USER   = user ber-role PHP        (default: PHPTEST)
#       CHECKER_USER = user ber-role SPVPHP     (default: SPVPHPTEST)
#       FIN_SPV_USER = user ber-role SPVACC/SPVKEU (default: SPVACCTEST)
#     Bila akun belum ada, bagian terkait di-SKIP (bukan FAIL).
#   - Script ini MENULIS data dev (donatur uji) — jalankan hanya di DB dev. Tidak dijalankan
#     otomatis oleh pipeline.
#
# Pakai:  ./testing/api-e2e/e2e-fund-otorisasi.sh
#         MAKER_USER=... CHECKER_USER=... FIN_SPV_USER=... PASSWORD=... ./testing/api-e2e/e2e-fund-otorisasi.sh
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7000}"
PASSWORD="${PASSWORD:-test1234}"
MAKER_USER="${MAKER_USER:-PHPTEST}"
CHECKER_USER="${CHECKER_USER:-SPVPHPTEST}"
FIN_SPV_USER="${FIN_SPV_USER:-SPVACCTEST}"
STAMP="$(date +%s)"
DONOR_NAME="E2E FUND DONOR ${STAMP}"
J_MAKER="$(mktemp)"; J_CHECK="$(mktemp)"; J_FIN="$(mktemp)"
trap 'rm -f "$J_MAKER" "$J_CHECK" "$J_FIN"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
die()  { echo -e "${RED}[ERR]${NC} $1"; exit 2; }

JSON=(-H 'Content-Type: application/json')

login() {  # login <jar> <user> → 0 bila sukses
    curl -sf -c "$1" -X POST "$BFF_API/api/auth/login" "${JSON[@]}" \
        -d "{\"username\":\"$2\",\"password\":\"$PASSWORD\"}" >/dev/null 2>&1
}
# req <jar> <METHOD> <path> [json-body] → mencetak "<http_code>\n<body>"
req() {
    local jar="$1" method="$2" path="$3" body="${4:-}"
    if [[ -n "$body" ]]; then
        curl -s -b "$jar" -X "$method" "$BFF_API$path" "${JSON[@]}" -d "$body" -w '\n%{http_code}'
    else
        curl -s -b "$jar" -X "$method" "$BFF_API$path" -w '\n%{http_code}'
    fi
}
code_of() { tail -n1 <<<"$1"; }
body_of() { sed '$d' <<<"$1"; }
jget() {  # jget '<json>' 'expr python atas d' → nilai (kosong bila gagal)
    python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
try:
    print(eval(sys.argv[1]))
except Exception:
    print("")' "$2" <<<"$1" 2>/dev/null
}
expect_code() {  # expect_code "<label>" <expected> "<response>"
    local c; c="$(code_of "$3")"
    if [[ "$c" == "$2" ]]; then pass "$1 → $c"; else fail "$1 → $c (harapan $2): $(body_of "$3" | head -c 200)"; fi
}

curl -sf "$BFF_API/health" >/dev/null || die "BFF tidak bisa dihubungi di $BFF_API"

HAVE_MAKER=0; HAVE_CHECK=0; HAVE_FIN=0
login "$J_MAKER" "$MAKER_USER" && HAVE_MAKER=1 || skip "login maker ($MAKER_USER) gagal — set MAKER_USER/PASSWORD"
login "$J_CHECK" "$CHECKER_USER" && HAVE_CHECK=1 || skip "login approver ($CHECKER_USER) gagal — set CHECKER_USER"
login "$J_FIN" "$FIN_SPV_USER" && HAVE_FIN=1 || skip "login supervisor finance ($FIN_SPV_USER) gagal — set FIN_SPV_USER"
[[ $HAVE_MAKER -eq 1 ]] || { echo "Tanpa maker tidak ada yang bisa diuji."; exit 0; }

AUTH="/api/finance/monitoring/authorization"
NEW_BODY="{\"donor_name\":\"$DONOR_NAME\",\"status\":\"A\",\"is_internal_employee\":\"F\",\"phone_number\":\"0210000\"}"

echo "── 1. Maker mengajukan donatur individu baru"
R="$(req "$J_MAKER" POST /api/fundraising/donors/individual "$NEW_BODY")"
expect_code "POST donor individual (maker)" 202 "$R"
SUB_ID="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
STATUS="$(jget "$(body_of "$R")" "d['data']['status']")"
[[ "$STATUS" == "PENDING" ]] && pass "status submission PENDING (id=$SUB_ID)" || fail "status bukan PENDING: '$STATUS'"
[[ -n "$SUB_ID" ]] || die "submission_id kosong — hentikan"

R="$(req "$J_MAKER" GET "/api/fundraising/donors/individual?search=$(python3 -c 'import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))' "$DONOR_NAME")")"
if [[ "$(jget "$(body_of "$R")" "len(d['data']['rows'])")" == "0" ]]; then
    pass "donatur BELUM ada di daftar sebelum diotorisasi"
else
    fail "donatur sudah muncul sebelum otorisasi"
fi

R="$(req "$J_MAKER" GET /api/fundraising/donors/individual/pending)"
expect_code "GET pending donor (maker)" 200 "$R"

echo "── 2. Maker tidak bisa mengotorisasi submission sendiri"
R="$(req "$J_MAKER" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
expect_code "approve oleh maker (tanpa menu monitoring)" 403 "$R"

echo "── 3. Gate approver per-entity"
if [[ $HAVE_FIN -eq 1 ]]; then
    R="$(req "$J_FIN" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
    expect_code "approve entity donor oleh SPVACC/SPVKEU" 403 "$R"
    R="$(req "$J_FIN" POST "$AUTH/submission/$SUB_ID/reject" '{"notes":"uji gate"}')"
    expect_code "reject entity donor oleh SPVACC/SPVKEU" 403 "$R"
    R="$(req "$J_FIN" POST "$AUTH/bulk/approve" "{\"ids\":[$SUB_ID]}")"
    if grep -q '"error"' <<<"$(body_of "$R")"; then pass "bulk approve donor oleh finance → ditolak per item"; else fail "bulk approve donor oleh finance lolos: $(body_of "$R" | head -c 200)"; fi
    R="$(req "$J_FIN" GET "$AUTH/pending/?page_size=200")"
    if grep -q 'donor_individual' <<<"$(body_of "$R")"; then fail "entity donor terlihat di pending supervisor finance"; else pass "entity donor tidak terlihat di pending supervisor finance"; fi
    R="$(req "$J_FIN" GET "$AUTH/submission/$SUB_ID")"
    expect_code "detail submission donor oleh finance" 403 "$R"
    # Regresi: endpoint finance tetap berfungsi untuk supervisor finance
    R="$(req "$J_FIN" GET "$AUTH/pending/")"
    expect_code "pending finance tetap bisa dibuka (regresi)" 200 "$R"
else
    skip "gate per-entity (butuh FIN_SPV_USER)"
fi

echo "── 4. Hold: satu perubahan tertunda per donatur"
# butuh donor_id nyata → pakai donatur yang disetujui di langkah 5; urutan: approve dulu.
if [[ $HAVE_CHECK -eq 1 ]]; then
    echo "── 5. Approver (SPVPHP) menyetujui"
    R="$(req "$J_CHECK" GET "$AUTH/pending/?page_size=200")"
    grep -q "\"id\": *$SUB_ID\b\|\"id\":$SUB_ID\b" <<<"$(body_of "$R")" && pass "submission terlihat oleh SPVPHP" || fail "submission tidak terlihat oleh SPVPHP"
    R="$(req "$J_CHECK" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
    expect_code "approve oleh SPVPHP" 200 "$R"
    FINAL=""
    for _ in $(seq 1 20); do
        sleep 1
        D="$(req "$J_CHECK" GET "$AUTH/submission/$SUB_ID")"
        FINAL="$(jget "$(body_of "$D")" "d['data']['status']")"
        [[ "$FINAL" == "AUTHORIZED" || "$FINAL" == "PENDING" ]] && break
    done
    [[ "$FINAL" == "AUTHORIZED" ]] && pass "submission AUTHORIZED" || fail "status akhir '$FINAL' (harapan AUTHORIZED): $(jget "$(body_of "$D")" "d['data'].get('dispatch_error')")"
    DONOR_ID="$(jget "$(body_of "$D")" "d['data']['result_entity_id']")"
    [[ -n "$DONOR_ID" ]] && pass "result_entity_id = donor_id $DONOR_ID" || fail "result_entity_id kosong"

    if [[ -n "${DATABASE_URL:-}" && -n "$DONOR_ID" ]] && command -v psql >/dev/null 2>&1; then
        DSN="${DATABASE_URL/postgresql+asyncpg/postgresql}"
        IU="$(PGOPTIONS='-c default_transaction_read_only=on' psql "$DSN" -X -A -t -c "SELECT input_user FROM fund.donor WHERE donorid = $DONOR_ID" 2>/dev/null | head -1)"
        [[ "${IU^^}" == "${MAKER_USER^^}" ]] && pass "input_user = maker ($IU)" || fail "input_user '$IU' bukan maker ($MAKER_USER)"
    else
        skip "cek input_user (export DATABASE_URL untuk membaca DB dev read-only)"
    fi

    if [[ -n "$DONOR_ID" ]]; then
        echo "── 4b. Hold pada edit"
        EDIT_BODY="{\"donor_name\":\"$DONOR_NAME EDIT\",\"is_internal_employee\":\"F\"}"
        R="$(req "$J_MAKER" PUT "/api/fundraising/donors/individual/$DONOR_ID" "$EDIT_BODY")"
        expect_code "edit donatur (pengajuan pertama)" 202 "$R"
        EDIT_SUB="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
        R="$(req "$J_MAKER" PUT "/api/fundraising/donors/individual/$DONOR_ID" "$EDIT_BODY")"
        expect_code "edit donatur (pengajuan kedua = hold)" 409 "$R"

        echo "── 6. Reject → REJECTED"
        if [[ -n "$EDIT_SUB" ]]; then
            R="$(req "$J_CHECK" POST "$AUTH/submission/$EDIT_SUB/reject" '{"notes":"uji e2e"}')"
            expect_code "reject submission edit" 200 "$R"
            D="$(req "$J_CHECK" GET "$AUTH/submission/$EDIT_SUB")"
            [[ "$(jget "$(body_of "$D")" "d['data']['status']")" == "REJECTED" ]] && pass "status REJECTED" || fail "status bukan REJECTED"
        fi

        echo "── 7. Aktif/nonaktif tetap langsung"
        R="$(req "$J_MAKER" PATCH "/api/fundraising/donors/individual/$DONOR_ID/status" '{"status":"N"}')"
        expect_code "nonaktifkan donatur (langsung)" 200 "$R"
        R="$(req "$J_MAKER" PATCH "/api/fundraising/donors/individual/$DONOR_ID/status" '{"status":"A"}')"
        expect_code "aktifkan kembali donatur (langsung)" 200 "$R"
    fi
else
    skip "approve/hold/reject (butuh CHECKER_USER ber-role SPVPHP)"
fi

echo "── Korporat: pengajuan baru"
R="$(req "$J_MAKER" POST /api/fundraising/donors/corporate "{\"donor_name\":\"E2E FUND CORP ${STAMP}\",\"status\":\"A\"}")"
expect_code "POST donor corporate (maker)" 202 "$R"

echo "── Validasi sinkron (422) sebelum masuk antrean"
R="$(req "$J_MAKER" POST /api/fundraising/donors/individual '{"donor_name":"X","is_internal_employee":"T"}')"
expect_code "NIP wajib untuk karyawan internal" 422 "$R"

echo
echo "Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ $FAIL -eq 0 ]]
