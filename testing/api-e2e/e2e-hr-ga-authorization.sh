#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Grup 9 — Fondasi Domain HR, Otorisasi HR/GA & Role Parity
# Portal: zakat (via BFF :7000)
#
# Yang dicek:
#   1. SPVGA (/api/auth/me) memiliki izin hr.approval.*, generalaffair.approval.asset,
#      finance.monitoring.authorization (view), dan finance.monitoring.history (view, detail);
#      pending list SPVGA tidak memuat entity keuangan/fund, dan SPVGA ditolak 403 saat
#      mencoba approve submission keuangan (cross-domain).
#   2. Supervisor finance (SPVACC/SPVKEU) tetap bisa membuka pending finance (regresi);
#      bila HR_SUB_ID diset, akses detail/approve/reject oleh SPVACC ditolak 403.
#   3. Maker tanpa finance.monitoring.authorization:view (PHP/GA) dapat membuka
#      /my-submissions/ (O3=A) namun ditolak 403 untuk entity di luar haknya.
#   4. Role parity (O4=A): endpoint appadmin role-menu-permission dapat dibuka oleh ADMIN
#      dan menampilkan role aktif meskipun user_count = 0.
#
# Prasyarat:
#   - Stack zakat berjalan; seed sudah di-apply oleh operator:
#       infra/db/migrations/seed/seed-roles-hr-parity.sql   (mziss_laz[_dev])
#       infra/db/migrations/seed/seed-menu-hr-otorisasi.sql (isf_auth_zakat[_dev]) + logout/login
#   - Akun uji opsional (via env var; akun yang gagal login di-SKIP):
#       SPVGA_USER, FIN_SPV_USER, PHP_MAKER_USER, GA_MAKER_USER, ADMIN_USER, PASSWORD
#       FIN_SUB_ID (opsional, id submission finance PENDING untuk uji 403 cross-domain)
#       HR_SUB_ID  (opsional, id submission HR PENDING untuk uji 403 SPVACC)
#
# Usage: bash testing/api-e2e/e2e-hr-ga-authorization.sh
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7000}"
PASSWORD="${PASSWORD:-test1234}"
SPVGA_USER="${SPVGA_USER:-SPVGATEST}"
FIN_SPV_USER="${FIN_SPV_USER:-SPVACCTEST}"
PHP_MAKER_USER="${PHP_MAKER_USER:-PHPTEST}"
GA_MAKER_USER="${GA_MAKER_USER:-GATEST}"
ADMIN_USER="${ADMIN_USER:-ADMIN}"
FIN_SUB_ID="${FIN_SUB_ID:-}"
HR_SUB_ID="${HR_SUB_ID:-}"

J_SPVGA="$(mktemp)"
J_FIN="$(mktemp)"
J_PHP="$(mktemp)"
J_GA="$(mktemp)"
J_ADMIN="$(mktemp)"
trap 'rm -f "$J_SPVGA" "$J_FIN" "$J_PHP" "$J_GA" "$J_ADMIN"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass()    { PASS=$((PASS + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { FAIL=$((FAIL + 1)); echo -e "  ${RED}✗${NC} $1"; }
skip()    { SKIP=$((SKIP + 1)); echo -e "  ${YELLOW}⚠${NC} $1 (SKIP)"; }
die()     { echo -e "${RED}[ERR]${NC} $1"; exit 2; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

JSON=(-H 'Content-Type: application/json')

login() {
    curl -sf -c "$1" -X POST "$BFF_API/api/auth/login" "${JSON[@]}" \
        -d "{\"username\":\"$2\",\"password\":\"$PASSWORD\"}" >/dev/null 2>&1
}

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

expect_code() {
    local label="$1" expected="$2" resp="$3"
    local c
    c="$(code_of "$resp")"
    if [[ "$c" == "$expected" ]]; then
        pass "$label -> $c"
    else
        fail "$label -> $c (harapan $expected): $(body_of "$resp" | head -c 200)"
    fi
}

has_menu_key() {
    local json_text="$1" key="$2"
    python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
data=d.get("data") or {}
menus=(data.get("user") or {}).get("menus") or data.get("menus") or []
keys={m if isinstance(m,str) else m.get("menu_key") for m in menus}
sys.exit(0 if sys.argv[1] in keys else 1)' "$key" <<<"$json_text" 2>/dev/null
}

curl -sf "$BFF_API/health" >/dev/null || die "BFF tidak dapat dihubungi di $BFF_API"

AUTH="/api/finance/monitoring/authorization"

HAVE_SPVGA=0; HAVE_FIN=0; HAVE_PHP=0; HAVE_GA=0; HAVE_ADMIN=0
login "$J_SPVGA" "$SPVGA_USER"     && HAVE_SPVGA=1 || skip "login $SPVGA_USER gagal"
login "$J_FIN"   "$FIN_SPV_USER"   && HAVE_FIN=1   || skip "login $FIN_SPV_USER gagal"
login "$J_PHP"   "$PHP_MAKER_USER" && HAVE_PHP=1   || skip "login $PHP_MAKER_USER gagal"
login "$J_GA"    "$GA_MAKER_USER"  && HAVE_GA=1    || skip "login $GA_MAKER_USER gagal"
login "$J_ADMIN" "$ADMIN_USER"     && HAVE_ADMIN=1 || skip "login $ADMIN_USER gagal"

section "1. SPVGA Authorization View & Cross-Domain Guard"
if [[ $HAVE_SPVGA -eq 1 ]]; then
    ME_RESP="$(req "$J_SPVGA" GET /api/auth/me)"
    expect_code "GET /api/auth/me (SPVGA)" 200 "$ME_RESP"
    ME_BODY="$(body_of "$ME_RESP")"
    for mk in \
        hr.approval.employee \
        hr.approval.payroll_param \
        generalaffair.approval.asset \
        finance.monitoring.authorization \
        finance.monitoring.history; do
        if has_menu_key "$ME_BODY" "$mk"; then
            pass "SPVGA memiliki menu $mk"
        else
            fail "SPVGA belum memiliki menu $mk (pastikan seed-menu-hr-otorisasi.sql sudah di-apply)"
        fi
    done

    PEND_SPVGA="$(req "$J_SPVGA" GET "$AUTH/pending/?page_size=200")"
    expect_code "GET pending (SPVGA)" 200 "$PEND_SPVGA"
    if grep -qE '"entity_type"\s*:\s*"(penghimpunan|penyaluran|bank|kas|coa|donor_individual|donor_corporate)"' <<<"$(body_of "$PEND_SPVGA")"; then
        fail "pending SPVGA membocorkan entity finance/fund"
    else
        pass "pending SPVGA bersih dari entity finance/fund"
    fi

    MYSUB_SPVGA="$(req "$J_SPVGA" GET "$AUTH/my-submissions/")"
    expect_code "GET my-submissions (SPVGA)" 200 "$MYSUB_SPVGA"
else
    skip "cek SPVGA"
fi

section "2. Cross-Domain 403 (SPVGA -> Finance & SPVACC -> HR)"
if [[ $HAVE_FIN -eq 1 ]]; then
    PEND_FIN="$(req "$J_FIN" GET "$AUTH/pending/?page_size=50")"
    expect_code "GET pending finance (regresi SPVACC)" 200 "$PEND_FIN"
    if [[ -z "$FIN_SUB_ID" ]]; then
        FIN_SUB_ID="$(python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
rows=(d.get("data") or {}).get("rows") or []
fin={"penghimpunan","penyaluran","bank","kas","coa","transaksi_umum","budget_owner","upload_penghimpunan"}
ids=[str(r["id"]) for r in rows if r.get("entity_type") in fin]
print(ids[0] if ids else "")' <<<"$(body_of "$PEND_FIN")" 2>/dev/null)"
    fi
fi

if [[ $HAVE_SPVGA -eq 1 && -n "$FIN_SUB_ID" ]]; then
    R_CROSS="$(req "$J_SPVGA" POST "$AUTH/submission/$FIN_SUB_ID/approve" '{}')"
    expect_code "SPVGA approve submission finance ditolak 403" 403 "$R_CROSS"
else
    skip "cross-domain SPVGA -> finance (butuh FIN_SUB_ID pending)"
fi

if [[ $HAVE_FIN -eq 1 && -n "$HR_SUB_ID" ]]; then
    expect_code "SPVACC detail HR ditolak 403" 403 "$(req "$J_FIN" GET "$AUTH/submission/$HR_SUB_ID")"
    expect_code "SPVACC approve HR ditolak 403" 403 "$(req "$J_FIN" POST "$AUTH/submission/$HR_SUB_ID/approve" '{}')"
    expect_code "SPVACC reject HR ditolak 403" 403 "$(req "$J_FIN" POST "$AUTH/submission/$HR_SUB_ID/reject" '{"notes":"uji"}')"
else
    skip "cross-domain SPVACC -> HR (butuh HR_SUB_ID)"
fi

section "3. Maker my-submissions (O3=A) & Isolasi Entity"
if [[ $HAVE_PHP -eq 1 ]]; then
    expect_code "PHP maker GET my-submissions tanpa entity_type -> 200" 200 "$(req "$J_PHP" GET "$AUTH/my-submissions/")"
    expect_code "PHP maker GET my-submissions?entity_type=penghimpunan -> 403" 403 "$(req "$J_PHP" GET "$AUTH/my-submissions/?entity_type=penghimpunan")"
else
    skip "uji my-submissions PHP maker"
fi

if [[ $HAVE_GA -eq 1 ]]; then
    expect_code "GA maker GET pending -> 403" 403 "$(req "$J_GA" GET "$AUTH/pending/")"
else
    skip "uji akses pending GA maker"
fi

section "4. Appadmin Role Parity Visibility (O4=A)"
if [[ $HAVE_ADMIN -eq 1 ]]; then
    R_ROLE="$(req "$J_ADMIN" GET "/api/appadmin/role-menu-permission?role_id=ADM")"
    expect_code "GET /api/appadmin/role-menu-permission (ADMIN)" 200 "$R_ROLE"
    MISSING_ROLES="$(python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
roles={r.get("role_id") for r in ((d.get("data") or {}).get("roles") or [])}
missing=[r for r in ("MGR","GM","DIR","STAFF") if r not in roles]
print(",".join(missing))' <<<"$(body_of "$R_ROLE")" 2>/dev/null)"
    if [[ -z "$MISSING_ROLES" ]]; then
        pass "Role parity MGR/GM/DIR/STAFF tampil di RoleMenuView"
    else
        skip "Role [$MISSING_ROLES] belum tampil (pastikan seed-roles-hr-parity.sql sudah di-apply)"
    fi
else
    skip "uji appadmin role-menu-permission"
fi

echo
echo -e "${BOLD}=== Ringkasan ===${NC}"
echo "PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ $FAIL -eq 0 ]]
