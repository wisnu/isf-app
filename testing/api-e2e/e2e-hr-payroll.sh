#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: HR — Penggajian (parameter/skema/variabel, slip gaji, rekap gaji)
# Portal: zakat (via BFF :7000). Kontrak: docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md §7
#
# Yang dicek:
#   1. 401 tanpa login; QACTEST (non-HR) ditolak 403 MENU_DENIED
#   2. Parameter via save-and-submit: grup, item (formula jahat -> 422), variabel, skema:
#      PENDING -> maker approve sendiri 403 -> SPVGATEST approve -> AUTHORIZED -> terbaca di list;
#      POST /submission/ langsung untuk hr_payroll_param/hr_salary_slip ditolak
#   3. Slip: lookup karyawan/skema, calculate-preview, submit (PENDING), duplikat -> 409,
#      self-approve -> 403, approve SPVGATEST -> slip muncul di list/detail, export.xlsx slip
#   4. Rekap gaji: JSON + export.xlsx (month & year wajib -> 422 bila kosong)
#   5. STAFF/ESS (opsional, butuh STAFF_USER): hanya slip sendiri; tulis/rekap 403 -> SKIP bila tidak diberikan
#   6. Cleanup: hapus item/skema/variabel/grup uji via submit + approve
#
# Prasyarat:
#   - Stack zakat (dev) berjalan dengan kode fitur ini; migrasi personalia/006 + seed menu
#     (seed-menu-hr-payroll.sql) + otorisasi.entity_config (hr_payroll_param, hr_salary_slip) sudah
#     di-apply ke dev oleh operator, lalu logout/login ulang user uji.
#   - User dev (password sama untuk semua, dari env): ADMTEST (maker), SPVGATEST (approver),
#     QACTEST (non-HR). Override dengan ADM_USER / SPVGA_USER / QAC_USER; STAFF_USER opsional.
#
# Usage:
#   PASS='<password-dev>' bash testing/api-e2e/e2e-hr-payroll.sh
#   (opsional: BFF_URL=http://localhost:7000 POLL_TIMEOUT=60 STAFF_USER=<user-staff>)
#
# CATATAN DATA: slip gaji terotorisasi TERKUNCI (tidak ada hapus/ubah). Slip uji dibuat pada periode
# tahun berjalan + 1 (batas atas validasi api-python; bulan pertama yang masih bebas) dan TETAP ADA di dev DB. Pembersihan manual (dev saja, psql oleh
# operator): DELETE dari personalia.salaryitemhistory lalu personalia.salaryhistory WHERE yearperiod=<tahun berjalan + 1> AND description='E2E slip uji'.
# Script ini TIDAK mencetak nominal gaji, DSN, atau password.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
POLL_TIMEOUT="${POLL_TIMEOUT:-60}"
if [[ -z "${PASS:-}" ]]; then
    echo "[ERR] Env PASS (password user uji dev) wajib diisi. Contoh: PASS='...' bash $0" >&2
    exit 2
fi
ADM_USER="${ADM_USER:-ADMTEST}"
SPVGA_USER="${SPVGA_USER:-SPVGATEST}"
QAC_USER="${QAC_USER:-QACTEST}"
STAFF_USER="${STAFF_USER:-}"

J_ADM="$(mktemp)"; J_SPV="$(mktemp)"; J_QAC="$(mktemp)"; J_STF="$(mktemp)"; TMPX="$(mktemp)"
trap 'rm -f "$J_ADM" "$J_SPV" "$J_QAC" "$J_STF" "$TMPX"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
N_PASS=0; N_FAIL=0; N_SKIP=0
pass()    { N_PASS=$((N_PASS + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { N_FAIL=$((N_FAIL + 1)); echo -e "  ${RED}✗${NC} $1"; }
skip()    { N_SKIP=$((N_SKIP + 1)); echo -e "  ${YELLOW}⚠${NC} $1 (SKIP)"; }
die()     { echo -e "${RED}[ERR]${NC} $1" >&2; exit 2; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

JSON=(-H 'Content-Type: application/json')

login() {
    curl -sf -c "$1" -X POST "$BFF_URL/api/auth/login" "${JSON[@]}" \
        -d "{\"username\":\"$2\",\"password\":\"$PASS\"}" >/dev/null 2>&1
}

# req JAR METHOD PATH [BODY] -> body + "\n" + http_code
req() {
    local jar="$1" method="$2" path="$3" body="${4:-}"
    if [[ -n "$body" ]]; then
        curl -s -b "$jar" -X "$method" "$BFF_URL$path" "${JSON[@]}" -d "$body" -w '\n%{http_code}'
    else
        curl -s -b "$jar" -X "$method" "$BFF_URL$path" -w '\n%{http_code}'
    fi
}
code_of() { tail -n1 <<<"$1"; }
body_of() { sed '$d' <<<"$1"; }

expect_code() {
    local label="$1" expected="$2" resp="$3" c
    c="$(code_of "$resp")"
    if [[ "$c" == "$expected" ]]; then pass "$label -> $c"
    else fail "$label -> $c (harapan $expected): $(body_of "$resp" | head -c 200)"; fi
}
expect_4xx() {
    local label="$1" resp="$2" c
    c="$(code_of "$resp")"
    if [[ "$c" =~ ^4[0-9][0-9]$ ]]; then pass "$label -> $c (ditolak)"
    else fail "$label -> $c (harapan 4xx): $(body_of "$resp" | head -c 200)"; fi
}

# jget JSON_TEXT 'expr-python-on-d' -> cetak hasil (kosong bila gagal)
jget() {
    python3 -c 'import json,sys
try:
    d=json.loads(sys.stdin.read())
    r=eval(sys.argv[1])
    print("" if r is None else r)
except Exception:
    print("")' "$2" <<<"$1" 2>/dev/null
}

# Ambil array dari data (data berupa list atau {rows:[...]})
ROWS_PY='(d.get("data") if isinstance(d.get("data"),list) else (d.get("data") or {}).get("rows")) or []'

AUTH="/api/finance/monitoring/authorization"
HR="/api/hr"
PAY="$HR/payroll"

curl -sf "$BFF_URL/health" >/dev/null || die "BFF tidak dapat dihubungi di $BFF_URL"

LAST_STATUS=""
# poll_status SUB_ID EXPECTED -> 0 bila tercapai sebelum timeout
poll_status() {
    local id="$1" want="$2" t=0 st=""
    while [[ $t -lt $POLL_TIMEOUT ]]; do
        st="$(jget "$(body_of "$(req "$J_SPV" GET "$AUTH/submission/$id")")" 'd["data"]["status"]')"
        [[ "$st" == "$want" ]] && return 0
        [[ "$st" == "REJECTED" ]] && break
        sleep 2; t=$((t + 2))
    done
    LAST_STATUS="$st"
    return 1
}

# submit_and_approve LABEL METHOD PATH BODY -> set SUB_ID; return 0 bila AUTHORIZED
submit_and_approve() {
    local label="$1" r id
    r="$(req "$J_ADM" "$2" "$3" "$4")"
    if [[ "$(code_of "$r")" != "200" && "$(code_of "$r")" != "201" ]]; then
        fail "$label submit -> $(code_of "$r"): $(body_of "$r" | head -c 200)"; SUB_ID=""; return 1
    fi
    id="$(jget "$(body_of "$r")" 'd["data"]["submission_id"]')"
    SUB_ID="$id"
    [[ -n "$id" ]] || { fail "$label submission_id kosong"; return 1; }
    [[ "$(jget "$(body_of "$r")" 'd["data"]["status"]')" == "PENDING" ]] && pass "$label PENDING (#$id)" || fail "$label status bukan PENDING"
    r="$(req "$J_SPV" POST "$AUTH/submission/$id/approve" '{}')"
    if [[ "$(code_of "$r")" != "200" ]]; then fail "$label approve -> $(code_of "$r"): $(body_of "$r" | head -c 200)"; return 1; fi
    if poll_status "$id" AUTHORIZED; then pass "$label AUTHORIZED"; return 0; fi
    fail "$label tidak AUTHORIZED dalam ${POLL_TIMEOUT}s (status: ${LAST_STATUS:-?})"; return 1
}

# ─── Auth ─────────────────────────────────────────────────────────────────────
section "Auth"
login "$J_ADM" "$ADM_USER"    || die "Login $ADM_USER gagal"
pass "Login maker ($ADM_USER)"
login "$J_SPV" "$SPVGA_USER"  || die "Login $SPVGA_USER gagal"
pass "Login approver ($SPVGA_USER)"
HAVE_QAC=0; login "$J_QAC" "$QAC_USER" && HAVE_QAC=1 || skip "login $QAC_USER gagal"

# ─── 1. Akses ─────────────────────────────────────────────────────────────────
section "1. Akses tanpa login & tanpa menu"
expect_code "GET /payroll/slips tanpa login" 401 "$(curl -s -X GET "$BFF_URL$PAY/slips" -w '\n%{http_code}')"
expect_code "GET /report/payroll-recap tanpa login" 401 "$(curl -s -X GET "$BFF_URL$HR/report/payroll-recap?month=1&year=2026" -w '\n%{http_code}')"
if [[ $HAVE_QAC -eq 1 ]]; then
    R="$(req "$J_QAC" GET "$PAY/parameters")"
    expect_code "QACTEST GET /payroll/parameters" 403 "$R"
    grep -q 'MENU_DENIED' <<<"$(body_of "$R")" && pass "kode error MENU_DENIED" || fail "kode error bukan MENU_DENIED"
    expect_code "QACTEST GET /payroll/slips" 403 "$(req "$J_QAC" GET "$PAY/slips")"
    expect_code "QACTEST POST /payroll/slips" 403 "$(req "$J_QAC" POST "$PAY/slips" '{"employee_id":"X"}')"
    expect_code "QACTEST GET /report/payroll-recap" 403 "$(req "$J_QAC" GET "$HR/report/payroll-recap?month=1&year=2026")"
fi
R="$(req "$J_ADM" POST "$AUTH/submission/" '{"entity_type":"hr_payroll_param","payload":{"kind":"group","action":"create"}}')"
expect_code "POST /submission/ langsung hr_payroll_param -> 400" 400 "$R"
grep -q 'DIRECT_SUBMISSION_DISABLED' <<<"$(body_of "$R")" && pass "kode DIRECT_SUBMISSION_DISABLED" || fail "kode bukan DIRECT_SUBMISSION_DISABLED"
expect_code "POST /submission/ langsung hr_salary_slip -> 400" 400 \
    "$(req "$J_ADM" POST "$AUTH/submission/" '{"entity_type":"hr_salary_slip","payload":{"action":"create"}}')"
expect_code "save-and-submit kind tak dikenal -> 422" 422 \
    "$(req "$J_ADM" POST "$AUTH/save-and-submit/" '{"entity_type":"hr_payroll_param","payload":{"kind":"zzz","action":"create"}}')"

# ─── 2. Parameter: grup, item, variabel, skema ────────────────────────────────
section "2. Parameter gaji via save-and-submit"
TS="$(date +%s)"
GRP_ID="E2EG${TS: -8}"          # <=20 karakter
VAR_CODE="E2V${TS: -6}"         # <=10 karakter

expect_code "GET /parameter-groups" 200 "$(req "$J_ADM" GET "$PAY/parameter-groups?page=1&page_size=25")"
expect_code "GET /parameters" 200 "$(req "$J_ADM" GET "$PAY/parameters?page=1&page_size=25")"
expect_code "GET /schemes" 200 "$(req "$J_ADM" GET "$PAY/schemes?page=1&page_size=25")"
expect_code "GET /variables" 200 "$(req "$J_ADM" GET "$PAY/variables")"

# Grup — maker approve sendiri ditolak
R="$(req "$J_ADM" POST "$PAY/parameter-groups" "{\"parameter_group_id\":\"$GRP_ID\",\"description\":\"E2E grup uji\"}")"
expect_code "POST /parameter-groups" 200 "$R"
GSUB="$(jget "$(body_of "$R")" 'd["data"]["submission_id"]')"
if [[ -n "$GSUB" ]]; then
    C="$(code_of "$(req "$J_ADM" POST "$AUTH/submission/$GSUB/approve" '{}')")"
    [[ "$C" == "403" ]] && pass "maker approve sendiri -> 403" || fail "maker approve sendiri -> $C (harapan 403)"
    expect_code "duplikat grup saat PENDING -> 409" 409 \
        "$(req "$J_ADM" POST "$PAY/parameter-groups" "{\"parameter_group_id\":\"$GRP_ID\",\"description\":\"E2E grup uji\"}")"
    expect_code "SPVGA approve grup" 200 "$(req "$J_SPV" POST "$AUTH/submission/$GSUB/approve" '{}')"
    poll_status "$GSUB" AUTHORIZED && pass "grup AUTHORIZED" || fail "grup tidak AUTHORIZED (status: ${LAST_STATUS:-?})"
else
    fail "submission_id grup kosong"
fi
GFOUND="$(jget "$(body_of "$(req "$J_ADM" GET "$PAY/parameter-groups?search=$GRP_ID")")" "any(r.get('parameter_group_id')=='$GRP_ID' for r in ($ROWS_PY))")"
[[ "$GFOUND" == "True" ]] && pass "grup uji terbaca di list" || fail "grup uji tidak terbaca"

# Item — formula jahat 422, formula valid -> approve
EVIL_ITEM="{\"parameter_group_id\":\"$GRP_ID\",\"parameter_name\":\"E2E jahat\",\"description\":\"M\",\"item_type\":\"F\",\"default_value\":0,\"period\":\"B\",\"default_formula\":\"__import__('os').system('id')\",\"is_active\":\"T\"}"
expect_code "item dg formula jahat -> 422" 422 "$(req "$J_ADM" POST "$PAY/parameters" "$EVIL_ITEM")"
expect_code "item default_value negatif -> 422" 422 "$(req "$J_ADM" POST "$PAY/parameters" "${EVIL_ITEM/\"default_value\":0/\"default_value\":-1}")"
ITEM_BODY="{\"parameter_group_id\":\"$GRP_ID\",\"parameter_name\":\"E2E item $TS\",\"description\":\"M\",\"item_type\":\"F\",\"default_value\":1,\"period\":\"B\",\"default_formula\":\"GP*2\",\"is_active\":\"T\"}"
ITEM_PID=""
if submit_and_approve "item parameter" POST "$PAY/parameters" "$ITEM_BODY"; then
    ITEM_PID="$(jget "$(body_of "$(req "$J_ADM" GET "$PAY/parameters?group_id=$GRP_ID")")" "next((r.get('parameter_id') for r in ($ROWS_PY)),'')")"
    [[ -n "$ITEM_PID" ]] && pass "item uji terbaca (id $ITEM_PID)" || fail "item uji tidak terbaca"
fi

# Variabel
if submit_and_approve "variabel" POST "$PAY/variables" "{\"code\":\"$VAR_CODE\",\"value\":1,\"description\":\"E2E variabel uji\"}"; then
    VF="$(jget "$(body_of "$(req "$J_ADM" GET "$PAY/variables")")" "any(r.get('code')=='$VAR_CODE' for r in ($ROWS_PY))")"
    [[ "$VF" == "True" ]] && pass "variabel uji terbaca" || fail "variabel uji tidak terbaca"
fi

# Skema (butuh position_id dari lookup Grup 5)
WUP="$(body_of "$(req "$J_ADM" GET "$HR/lookups/work-unit-positions")")"
POS1="$(jget "$WUP" "($ROWS_PY)[0]['position_id']")"
SCHEME_ID=""
if [[ -n "$POS1" ]]; then
    SCH_BODY="{\"scheme_name\":\"E2E skema ${TS: -6}\",\"position_id\":\"$POS1\",\"is_active\":\"T\",\"items\":[{\"item_id\":null,\"item_name\":\"E2E Gaji\",\"description\":\"M\",\"item_type\":\"F\",\"item_value\":1,\"formula\":null,\"is_active\":\"T\"}]}"
    if submit_and_approve "skema" POST "$PAY/schemes" "$SCH_BODY"; then
        SCHEME_ID="$(jget "$(body_of "$(req "$J_ADM" GET "$PAY/schemes?search=E2E%20skema%20${TS: -6}")")" "next((r.get('scheme_id') or r.get('salary_scheme_id') for r in ($ROWS_PY)),'')")"
        if [[ -n "$SCHEME_ID" ]]; then
            pass "skema uji terbaca (id $SCHEME_ID)"
            expect_code "GET /schemes/{id}" 200 "$(req "$J_ADM" GET "$PAY/schemes/$SCHEME_ID")"
        else fail "skema uji tidak terbaca"; fi
    fi
else
    skip "skema (lookup work-unit-positions kosong)"
fi

# ─── 3. Slip gaji ─────────────────────────────────────────────────────────────
section "3. Slip gaji: preview, submit, duplikat, approve, export"
R="$(req "$J_ADM" GET "$PAY/slips/lookups/employees?limit=50")"
expect_code "GET lookups/employees" 200 "$R"
LK="$(body_of "$R")"
LEAK="$(jget "$LK" "','.join(sorted({k for r in ($ROWS_PY) for k in r if k in ('basic_salary','account_no','identity_number')}))")"
[[ -z "$LEAK" ]] && pass "lookup karyawan tanpa basic_salary/account_no" || fail "lookup membocorkan kolom: $LEAK"
EMP="$(jget "$LK" "($ROWS_PY)[0]['employee_id']")"
EMP_POS="$(jget "$LK" "($ROWS_PY)[0].get('position_id') or ''")"
SLIP_SCHEME=""
if [[ -n "$EMP_POS" ]]; then
    R="$(req "$J_ADM" GET "$PAY/slips/lookups/schemes?position_id=$EMP_POS")"
    expect_code "GET lookups/schemes" 200 "$R"
    SLIP_SCHEME="$(jget "$(body_of "$R")" "next((r.get('scheme_id') or r.get('salary_scheme_id') for r in ($ROWS_PY)),'')")"
fi
SLIP_SUB=""; SLIP_ID=""; SLIP_M=""; SLIP_Y=$(( $(date +%Y) + 1 ))  # api-python menolak tahun > tahun berjalan + 1
if [[ -n "$EMP" && -n "$SLIP_SCHEME" ]]; then
    for M in 1 2 3 4 5 6 7 8 9 10 11 12; do
        PREV_BODY="{\"employee_id\":\"$EMP\",\"salary_scheme_id\":$SLIP_SCHEME,\"month_period\":$M,\"year_period\":$SLIP_Y}"
        R="$(req "$J_ADM" POST "$PAY/slips/calculate-preview" "$PREV_BODY")"
        [[ $M -eq 1 ]] && expect_code "POST calculate-preview" 200 "$R"
        [[ "$(code_of "$R")" == "200" ]] || break
        ITEMS="$(python3 -c 'import json,sys
d=json.loads(sys.stdin.read())["data"]; seen={}; 
for i in (d.get("income_items") or [])+(d.get("deduction_items") or []):
    seen[i["salary_item_scheme_id"]]={k:i[k] for k in ("salary_item_scheme_id","item_name","direction","item_value","is_active") if k in i}
print(json.dumps(list(seen.values())))' <<<"$(body_of "$R")" 2>/dev/null)"
        [[ -n "$ITEMS" ]] || ITEMS="[]"
        SLIP_BODY="{\"employee_id\":\"$EMP\",\"salary_scheme_id\":$SLIP_SCHEME,\"month_period\":$M,\"year_period\":$SLIP_Y,\"description\":\"E2E slip uji\",\"items\":$ITEMS}"
        R="$(req "$J_ADM" POST "$PAY/slips" "$SLIP_BODY")"
        C="$(code_of "$R")"
        if [[ "$C" == "200" || "$C" == "201" ]]; then
            SLIP_SUB="$(jget "$(body_of "$R")" 'd["data"]["submission_id"]')"; SLIP_M="$M"
            [[ "$(jget "$(body_of "$R")" 'd["data"]["status"]')" == "PENDING" ]] && pass "submit slip PENDING (#$SLIP_SUB, $M/$SLIP_Y)" || fail "status slip bukan PENDING"
            break
        elif [[ "$C" == "409" ]]; then
            continue   # periode sudah terisi -> coba bulan berikut
        else
            fail "POST /payroll/slips -> $C: $(body_of "$R" | head -c 200)"; break
        fi
    done
    if [[ -n "$SLIP_SUB" ]]; then
        expect_code "duplikat slip (karyawan+periode) -> 409" 409 "$(req "$J_ADM" POST "$PAY/slips" "$SLIP_BODY")"
        C="$(code_of "$(req "$J_ADM" POST "$AUTH/submission/$SLIP_SUB/approve" '{}')")"
        [[ "$C" == "403" ]] && pass "maker approve slip sendiri -> 403" || fail "maker approve slip sendiri -> $C (harapan 403)"
        expect_code "SPVGA approve slip" 200 "$(req "$J_SPV" POST "$AUTH/submission/$SLIP_SUB/approve" '{}')"
        if poll_status "$SLIP_SUB" AUTHORIZED; then
            pass "slip AUTHORIZED"
            R="$(req "$J_ADM" GET "$PAY/slips?month=$SLIP_M&year=$SLIP_Y&search=$EMP")"
            expect_code "GET /payroll/slips (filter periode)" 200 "$R"
            LB="$(body_of "$R")"
            SLIP_ID="$(jget "$LB" "next((r.get('salary_history_id') for r in ($ROWS_PY) if r.get('employee_id')=='$EMP'),'')")"
            [[ -n "$SLIP_ID" ]] && pass "slip muncul di list (id $SLIP_ID)" || fail "slip tidak muncul di list"
            AL="$(jget "$LB" "','.join(sorted({k for r in ($ROWS_PY) for k in r if k in ('account_no','identity_number')}))")"
            [[ -z "$AL" ]] && pass "list slip tanpa account_no" || fail "list slip membocorkan: $AL"
        else
            fail "slip tidak AUTHORIZED dalam ${POLL_TIMEOUT}s (status: ${LAST_STATUS:-?})"
        fi
    fi
else
    skip "slip (karyawan/skema lookup tidak tersedia di dev)"
fi
if [[ -n "$SLIP_ID" ]]; then
    R="$(req "$J_ADM" GET "$PAY/slips/$SLIP_ID")"
    expect_code "GET /payroll/slips/{id}" 200 "$R"
    MASK="$(jget "$(body_of "$R")" 'd["data"].get("account_no_masked") or ""')"
    if [[ -z "$MASK" || "$MASK" =~ ^\*+[0-9A-Za-z]{0,4}$ ]]; then pass "rekening ter-mask di detail"; else fail "rekening tidak ter-mask di detail"; fi
    [[ "$(jget "$(body_of "$R")" '"account_no" in d["data"]')" == "False" ]] && pass "detail tanpa account_no mentah" || fail "detail memuat account_no mentah"
    curl -s -b "$J_ADM" -o "$TMPX" -w '%{http_code}' "$BFF_URL$PAY/slips/$SLIP_ID/export.xlsx" >"$TMPX.code" 2>/dev/null
    [[ "$(cat "$TMPX.code")" == "200" ]] && [[ "$(head -c2 "$TMPX")" == "PK" ]] && pass "export.xlsx slip (zip xlsx)" || fail "export.xlsx slip gagal ($(cat "$TMPX.code"))"
    rm -f "$TMPX.code"
    expect_code "slip tidak ada -> 404" 404 "$(req "$J_ADM" GET "$PAY/slips/2147483000")"
fi

# ─── 4. Rekap gaji ────────────────────────────────────────────────────────────
section "4. Rekap gaji (JSON + xlsx)"
expect_code "recap tanpa month/year -> 422" 422 "$(req "$J_ADM" GET "$HR/report/payroll-recap")"
expect_code "recap export tanpa month/year -> 422" 422 "$(req "$J_ADM" GET "$HR/report/payroll-recap/export.xlsx")"
if [[ -n "$SLIP_M" ]]; then
    R="$(req "$J_ADM" GET "$HR/report/payroll-recap?month=$SLIP_M&year=$SLIP_Y&page=1&page_size=25")"
    expect_code "GET recap periode slip uji" 200 "$R"
    N="$(jget "$(body_of "$R")" 'len((d.get("data") or {}).get("rows") or [])')"
    [[ -n "$N" && "$N" -ge 1 ]] 2>/dev/null && pass "recap memuat >=1 baris" || fail "recap kosong untuk periode slip uji"
    PIIK="$(jget "$(body_of "$R")" "','.join(sorted({k for r in ($ROWS_PY) for k in r if k in ('identity_number','account_no','accountno')}))")"
    [[ -z "$PIIK" ]] && pass "recap tanpa NIK/rekening" || fail "recap membocorkan: $PIIK"
    curl -s -b "$J_ADM" -o "$TMPX" -w '%{http_code}' "$BFF_URL$HR/report/payroll-recap/export.xlsx?month=$SLIP_M&year=$SLIP_Y" >"$TMPX.code" 2>/dev/null
    [[ "$(cat "$TMPX.code")" == "200" ]] && [[ "$(head -c2 "$TMPX")" == "PK" ]] && pass "export.xlsx rekap (zip xlsx)" || fail "export.xlsx rekap gagal ($(cat "$TMPX.code"))"
    rm -f "$TMPX.code"
else
    expect_code "GET recap (periode kosong)" 200 "$(req "$J_ADM" GET "$HR/report/payroll-recap?month=1&year=2026")"
    skip "recap periode slip uji + export (slip uji tidak dibuat)"
fi

# ─── 5. STAFF / ESS ───────────────────────────────────────────────────────────
section "5. STAFF/ESS (hanya slip sendiri)"
if [[ -n "$STAFF_USER" ]] && login "$J_STF" "$STAFF_USER"; then
    expect_code "STAFF GET /payroll/slips" 200 "$(req "$J_STF" GET "$PAY/slips")"
    expect_code "STAFF POST /payroll/slips" 403 "$(req "$J_STF" POST "$PAY/slips" '{"employee_id":"X"}')"
    expect_code "STAFF GET /report/payroll-recap" 403 "$(req "$J_STF" GET "$HR/report/payroll-recap?month=1&year=2026")"
    expect_code "STAFF GET /payroll/parameters" 403 "$(req "$J_STF" GET "$PAY/parameters")"
    [[ -n "$SLIP_ID" ]] && expect_code "STAFF baca slip orang lain -> 404" 404 "$(req "$J_STF" GET "$PAY/slips/$SLIP_ID")"
else
    skip "STAFF_USER tidak diberikan/login gagal — uji own-only slip dilewati (set STAFF_USER=<user ber-role STAFF yang ter-map logincorporate>)"
fi

# ─── 6. Cleanup ───────────────────────────────────────────────────────────────
section "6. Cleanup (hapus via submit + approve)"
if [[ -n "$SCHEME_ID" && -n "$SLIP_ID" && "$SLIP_SCHEME" == "$SCHEME_ID" ]]; then
    # Skema uji terpakai slip uji -> guard harus menolak hapus (409 IN_USE); skema dibiarkan.
    expect_code "hapus skema uji yang dipakai slip -> 409 IN_USE" 409 "$(req "$J_ADM" DELETE "$PAY/schemes/$SCHEME_ID" "")"
elif [[ -n "$SCHEME_ID" ]]; then
    submit_and_approve "hapus skema uji" DELETE "$PAY/schemes/$SCHEME_ID" ""
fi
[[ -n "$ITEM_PID" ]]  && submit_and_approve "hapus item uji" DELETE "$PAY/parameters/$ITEM_PID" ""
submit_and_approve "hapus variabel uji" DELETE "$PAY/variables/$VAR_CODE" "" || true
submit_and_approve "hapus grup uji" DELETE "$PAY/parameter-groups/$GRP_ID" "" || true
[[ -n "$SLIP_ID" ]] && echo "  Catatan: slip uji ($SLIP_M/$SLIP_Y) terkunci & tetap ada; lihat komentar header untuk pembersihan manual."

echo
echo -e "${BOLD}=== Ringkasan ===${NC}"
echo -e "  ${GREEN}passed: $N_PASS${NC}  ${RED}failed: $N_FAIL${NC}  ${YELLOW}skipped: $N_SKIP${NC}"
if [[ $N_FAIL -gt 0 ]]; then
    exit 1
fi
echo -e "${GREEN}${BOLD}Semua test E2E HR Payroll passed!${NC}"
