#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: HR — Karyawan, Karier (penempatan/grade/kontrak), Pelatihan, Prestasi, Laporan
# Portal: zakat (via BFF :7000). Kontrak: docs/todos/2026-12-06-006-hr-employee-career/specs.md §5
#
# Yang dicek:
#   1. 401 tanpa login; QACTEST (non-HR) ditolak 403 MENU_DENIED pada /api/hr/employees
#   2. List karyawan (tanpa kolom PII identity_number/account_no/basic_salary) + detail
#   3. Create karyawan via save-and-submit (PENDING); maker tidak bisa approve sendiri;
#      SPVGA approve -> AUTHORIZED; karyawan baru terbaca
#   4. Edit via PUT + approve; edit duplikat saat PENDING -> 409;
#      POST /submission/ langsung untuk hr_employee ditolak
#   5. Penempatan/grade/kontrak/pelatihan/prestasi CRUD; hapus entri aktif -> 409; end<start -> 422
#   6. Activate/deactivate + 409 ganda
#   7. Laporan employee-list JSON + export.xlsx (tanpa kolom PII) + kartu pelatihan xlsx
#   8. Scope cabang (opsional, butuh SINGLE_USER; di-SKIP bila tidak ada)
#   9. Cleanup: hapus pelatihan/prestasi uji, nonaktifkan karyawan uji
#
# Prasyarat:
#   - Stack zakat (dev) berjalan dengan kode fitur ini; seed menu HR + otorisasi.entity_config
#     (hr_employee) sudah di-apply ke dev oleh operator, lalu logout/login ulang user uji.
#   - User dev (password sama untuk semua, dari env): ADMTEST, GATEST (maker), SPVGATEST (approver),
#     QACTEST (non-HR). Override dengan ADM_USER / GA_USER / SPVGA_USER / QAC_USER.
#   - SINGLE_USER (opsional): user dengan branch_access='single' dan akses menu hr.employees.
#
# Usage:
#   PASS='<password-dev>' bash testing/api-e2e/e2e-hr-employee-career.sh
#   (opsional: BFF_URL=http://localhost:7000 POLL_TIMEOUT=60)
#
# CATATAN DATA: tidak ada hard delete karyawan. Karyawan uji (NIP berawalan E2E + timestamp)
# TETAP ADA dalam status nonaktif setelah script selesai (juga riwayat karier/grade/aktivasi-nya).
# Pembersihan manual (dev DB saja, setelah verifikasi):
#   DELETE dari personalia.{employeeactivehistory,careerhistory,rankhistory,contracthistory,
#   employee,individu} WHERE employeeid LIKE 'E2E%' (urutan child dulu, lewat psql oleh operator).
#   Submission-nya di otorisasi.submission (entity_type='hr_employee') tetap sebagai audit.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
POLL_TIMEOUT="${POLL_TIMEOUT:-60}"
if [[ -z "${PASS:-}" ]]; then
    echo "[ERR] Env PASS (password user uji dev) wajib diisi. Contoh: PASS='...' bash $0" >&2
    exit 2
fi
ADM_USER="${ADM_USER:-ADMTEST}"
GA_USER="${GA_USER:-GATEST}"
SPVGA_USER="${SPVGA_USER:-SPVGATEST}"
QAC_USER="${QAC_USER:-QACTEST}"
SINGLE_USER="${SINGLE_USER:-}"

J_GA="$(mktemp)"; J_SPV="$(mktemp)"; J_QAC="$(mktemp)"; J_ADM="$(mktemp)"; J_SGL="$(mktemp)"
TMPX="$(mktemp)"
trap 'rm -f "$J_GA" "$J_SPV" "$J_QAC" "$J_ADM" "$J_SGL" "$TMPX"' EXIT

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

curl -sf "$BFF_URL/health" >/dev/null || die "BFF tidak dapat dihubungi di $BFF_URL"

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

# ─── Auth ─────────────────────────────────────────────────────────────────────
section "Auth"
login "$J_GA" "$GA_USER"      || die "Login $GA_USER gagal"
pass "Login maker/HR ($GA_USER)"
login "$J_SPV" "$SPVGA_USER"  || die "Login $SPVGA_USER gagal"
pass "Login approver ($SPVGA_USER)"
HAVE_QAC=0; login "$J_QAC" "$QAC_USER" && HAVE_QAC=1 || skip "login $QAC_USER gagal"
HAVE_ADM=0; login "$J_ADM" "$ADM_USER" && HAVE_ADM=1 || skip "login $ADM_USER gagal"

# ─── 1. Akses ─────────────────────────────────────────────────────────────────
section "1. Akses tanpa login & tanpa menu"
R="$(curl -s -X GET "$BFF_URL$HR/employees" -w '\n%{http_code}')"
expect_code "GET /employees tanpa login" 401 "$R"
if [[ $HAVE_QAC -eq 1 ]]; then
    R="$(req "$J_QAC" GET "$HR/employees")"
    expect_code "QACTEST GET /employees" 403 "$R"
    if grep -q 'MENU_DENIED' <<<"$(body_of "$R")"; then pass "kode error MENU_DENIED"; else fail "kode error bukan MENU_DENIED"; fi
    expect_code "QACTEST GET /placements" 403 "$(req "$J_QAC" GET "$HR/placements")"
    expect_code "QACTEST POST /employees" 403 "$(req "$J_QAC" POST "$HR/employees" '{"full_name":"X"}')"
    expect_code "QACTEST GET /report/employee-list" 403 "$(req "$J_QAC" GET "$HR/report/employee-list")"
fi

# ─── 2. List & detail ─────────────────────────────────────────────────────────
section "2. List & detail karyawan (GA)"
R="$(req "$J_GA" GET "$HR/employees?page=1&page_size=25")"
expect_code "GET /employees (GA)" 200 "$R"
LIST_BODY="$(body_of "$R")"
EXISTING_ID="$(jget "$LIST_BODY" '(d["data"]["rows"] or [{}])[0].get("employee_id")')"
echo "  rows: $(jget "$LIST_BODY" 'len(d["data"]["rows"])'), total: $(jget "$LIST_BODY" 'd["data"]["pagination"]["total"]')"
LEAK="$(jget "$LIST_BODY" '",".join(sorted({k for r in d["data"]["rows"] for k in r if k in ("identity_number","account_no","basic_salary")}))')"
[[ -z "$LEAK" ]] && pass "list tanpa kolom identity_number/account_no/basic_salary" || fail "list membocorkan kolom: $LEAK"

if [[ -n "$EXISTING_ID" ]]; then
    R="$(req "$J_GA" GET "$HR/employees/$EXISTING_ID")"
    expect_code "GET detail karyawan existing" 200 "$R"
    [[ "$(jget "$(body_of "$R")" 'd["data"].get("employee_id")')" == "$EXISTING_ID" ]] \
        && pass "detail memuat employee_id" || fail "detail tidak memuat employee_id"
else
    skip "detail karyawan existing (list kosong)"
fi
expect_code "GET karyawan tidak ada -> 404" 404 "$(req "$J_GA" GET "$HR/employees/NOSUCH-E2E-000")"

# Karyawan non-kontrak existing untuk uji penolakan kontrak (tanpa efek tulis)
NONK_ID="$(jget "$LIST_BODY" 'next((r["employee_id"] for r in d["data"]["rows"] if r.get("employment_status")!="K" and r.get("is_active")=="T"),"")')"

# Pasangan unit-jabatan untuk placement
R="$(req "$J_GA" GET "$HR/lookups/work-unit-positions")"
expect_code "GET lookups/work-unit-positions" 200 "$R"
WUP="$(body_of "$R")"
WU1="$(jget "$WUP" "($ROWS_PY)[0]['work_unit_id']")"
POS1="$(jget "$WUP" "($ROWS_PY)[0]['position_id']")"
WU2="$(jget "$WUP" "next((r['work_unit_id'] for r in ($ROWS_PY) if (r['work_unit_id'],r['position_id'])!=(($ROWS_PY)[0]['work_unit_id'],($ROWS_PY)[0]['position_id'])),'')")"
POS2="$(jget "$WUP" "next((r['position_id'] for r in ($ROWS_PY) if (r['work_unit_id'],r['position_id'])!=(($ROWS_PY)[0]['work_unit_id'],($ROWS_PY)[0]['position_id'])),'')")"
expect_code "GET lookups/work-units" 200 "$(req "$J_GA" GET "$HR/lookups/work-units")"
[[ -n "$WU1" && -n "$POS1" ]] || die "Tidak ada kombinasi unit-jabatan di lookup; tidak bisa lanjut"

# ─── 3. Create via otorisasi ──────────────────────────────────────────────────
section "3. Create karyawan (save-and-submit) + maker != approver"
TS="$(date +%s)"
EMP_ID="E2E${TS}"
CREATE_BODY="$(python3 -c 'import json,sys
print(json.dumps({"employee_id":sys.argv[1],"full_name":"E2E Uji Karyawan "+sys.argv[1],"initial_name":"E2E","gender":"L",
 "employment_status":"K","entry_date":"2026-01-01","rank":1,"rank_effective_date":"2026-01-01",
 "work_unit_id":sys.argv[2],"position_id":sys.argv[3],"placement_date":"2026-01-01",
 "mobile_personal":"081200000000","basic_salary":1000000}))' "$EMP_ID" "$WU1" "$POS1")"

R="$(req "$J_GA" GET "$HR/employees/check-availability?employee_id=$EMP_ID")"
expect_code "check-availability NIP uji" 200 "$R"
[[ "$(jget "$(body_of "$R")" 'd["data"]["available"]')" == "True" ]] && pass "NIP uji tersedia" || fail "NIP uji tidak tersedia"

R="$(req "$J_GA" POST "$HR/employees" "$CREATE_BODY")"
expect_code "POST /employees (create)" 200 "$R"
SUB_ID="$(jget "$(body_of "$R")" 'd["data"]["submission_id"]')"
[[ "$(jget "$(body_of "$R")" 'd["data"]["status"]')" == "PENDING" ]] && pass "status PENDING" || fail "status bukan PENDING"
[[ -n "$SUB_ID" ]] || die "submission_id kosong; tidak bisa lanjut"

# Duplikat NIP saat PENDING ditolak
expect_4xx "POST create NIP sama saat PENDING" "$(req "$J_GA" POST "$HR/employees" "$CREATE_BODY")"

# Maker tidak boleh approve sendiri
R="$(req "$J_GA" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
C="$(code_of "$R")"
if [[ "$C" == "403" ]]; then pass "maker approve sendiri -> 403"; else fail "maker approve sendiri -> $C (harapan 403): $(body_of "$R" | head -c 200)"; fi

# Approver SPVGA
expect_code "SPVGA approve create" 200 "$(req "$J_SPV" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
LAST_STATUS=""
if poll_status "$SUB_ID" AUTHORIZED; then pass "submission AUTHORIZED"; else fail "submission tidak AUTHORIZED dalam ${POLL_TIMEOUT}s (status: ${LAST_STATUS:-?})"; fi

R="$(req "$J_GA" GET "$HR/employees/$EMP_ID")"
expect_code "GET karyawan baru" 200 "$R"
[[ "$(jget "$(body_of "$R")" 'd["data"].get("employee_id")')" == "$EMP_ID" ]] \
    && pass "karyawan baru terbaca ($EMP_ID)" || fail "karyawan baru tidak terbaca"
CREATED=0; [[ "$(code_of "$R")" == "200" ]] && CREATED=1

# ─── 4. Edit & guard ──────────────────────────────────────────────────────────
section "4. Edit karyawan + hold guard + blokir submission langsung"
if [[ $CREATED -eq 1 ]]; then
    EDIT_BODY="$(python3 -c 'import json,sys
print(json.dumps({"full_name":"E2E Uji Karyawan EDIT "+sys.argv[1],"initial_name":"E2E","employment_status":"K",
 "entry_date":"2026-01-01","mobile_personal":"081200000001","basic_salary":1100000}))' "$EMP_ID")"
    R="$(req "$J_GA" PUT "$HR/employees/$EMP_ID" "$EDIT_BODY")"
    expect_code "PUT /employees/{id} (edit)" 200 "$R"
    EDIT_SUB="$(jget "$(body_of "$R")" 'd["data"]["submission_id"]')"
    expect_code "PUT edit duplikat saat PENDING -> 409" 409 "$(req "$J_GA" PUT "$HR/employees/$EMP_ID" "$EDIT_BODY")"
    if [[ -n "$EDIT_SUB" ]]; then
        expect_code "SPVGA approve edit" 200 "$(req "$J_SPV" POST "$AUTH/submission/$EDIT_SUB/approve" '{}')"
        if poll_status "$EDIT_SUB" AUTHORIZED; then pass "edit AUTHORIZED"; else fail "edit tidak AUTHORIZED (status: ${LAST_STATUS:-?})"; fi
        NAME="$(jget "$(body_of "$(req "$J_GA" GET "$HR/employees/$EMP_ID")")" 'd["data"].get("full_name")')"
        [[ "$NAME" == *EDIT* ]] && pass "perubahan nama terbaca" || fail "perubahan nama tidak terbaca"
    fi
    # Submission langsung (bypass save-and-submit) harus ditolak
    DIRECT="$(python3 -c 'import json,sys
print(json.dumps({"entity_type":"hr_employee","branch_code":"001","payload":{"action":"create","employee_id":sys.argv[1]+"X","full_name":"x"}}))' "$EMP_ID")"
    expect_4xx "POST /submission/ langsung hr_employee" "$(req "$J_GA" POST "$AUTH/submission/" "$DIRECT")"
    expect_4xx "PUT edit karyawan tidak ada" "$(req "$J_GA" PUT "$HR/employees/NOSUCH-E2E-000" "$EDIT_BODY")"
else
    skip "bagian 4 (karyawan uji tidak terbentuk)"
fi

# ─── 5. Karier / pelatihan / prestasi ─────────────────────────────────────────
section "5. Penempatan, grade, kontrak, pelatihan, prestasi"
TRAIN_ID=""; ACH_ID=""
if [[ $CREATED -eq 1 ]]; then
    # Penempatan
    R="$(req "$J_GA" GET "$HR/placements?employee_id=$EMP_ID")"
    expect_code "GET /placements?employee_id" 200 "$R"
    CUR_PL="$(jget "$(body_of "$R")" "next((r['career_history_id'] for r in ($ROWS_PY) if r.get('is_current')),'')")"
    if [[ -n "$WU2" && -n "$POS2" ]]; then
        R="$(req "$J_GA" POST "$HR/employees/$EMP_ID/placements" "{\"work_unit_id\":\"$WU2\",\"position_id\":\"$POS2\",\"effective_date\":\"2026-06-01\"}")"
        expect_code "POST placement baru" 201 "$R"
        NEW_PL="$(jget "$(body_of "$R")" 'd["data"]["career_history_id"]')"
        expect_code "POST placement tidak berubah -> 409" 409 \
            "$(req "$J_GA" POST "$HR/employees/$EMP_ID/placements" "{\"work_unit_id\":\"$WU2\",\"position_id\":\"$POS2\",\"effective_date\":\"2026-07-01\"}")"
        [[ -n "$NEW_PL" ]] && expect_code "DELETE placement aktif -> 409" 409 "$(req "$J_GA" DELETE "$HR/placements/$NEW_PL")"
        [[ -n "$NEW_PL" ]] && expect_code "PUT placement effective_date" 200 "$(req "$J_GA" PUT "$HR/placements/$NEW_PL" '{"effective_date":"2026-06-15"}')"
    else
        skip "placement baru (hanya satu kombinasi unit-jabatan)"
        [[ -n "$CUR_PL" ]] && expect_code "DELETE placement aktif -> 409" 409 "$(req "$J_GA" DELETE "$HR/placements/$CUR_PL")"
    fi

    # Grade
    R="$(req "$J_GA" POST "$HR/employees/$EMP_ID/grades" '{"rank":2,"effective_date":"2026-06-01"}')"
    expect_code "POST grade baru" 201 "$R"
    NEW_GR="$(jget "$(body_of "$R")" 'd["data"]["rank_history_id"]')"
    expect_code "POST grade sama -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/grades" '{"rank":2,"effective_date":"2026-07-01"}')"
    expect_code "GET grades" 200 "$(req "$J_GA" GET "$HR/employees/$EMP_ID/grades")"
    if [[ -n "$NEW_GR" ]]; then
        expect_code "DELETE grade aktif -> 409" 409 "$(req "$J_GA" DELETE "$HR/grades/$NEW_GR")"
        expect_code "PUT grade effective_date" 200 "$(req "$J_GA" PUT "$HR/grades/$NEW_GR" '{"effective_date":"2026-06-15"}')"
    fi

    # Kontrak (karyawan uji berstatus K)
    CNO="E2E-KTR-$TS"
    expect_code "POST kontrak" 201 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/contracts" "{\"contract_no\":\"$CNO\",\"start_date\":\"2026-01-01\",\"end_date\":\"2026-12-31\"}")"
    expect_code "POST kontrak nomor duplikat -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/contracts" "{\"contract_no\":\"$CNO\",\"start_date\":\"2026-01-01\",\"end_date\":\"2026-12-31\"}")"
    expect_code "POST kontrak end<start -> 422" 422 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/contracts" "{\"contract_no\":\"$CNO-B\",\"start_date\":\"2026-12-31\",\"end_date\":\"2026-01-01\"}")"
    expect_code "GET contracts" 200 "$(req "$J_GA" GET "$HR/employees/$EMP_ID/contracts")"
    if [[ -n "$NONK_ID" ]]; then
        expect_code "POST kontrak karyawan non-K -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$NONK_ID/contracts" "{\"contract_no\":\"$CNO-N\",\"start_date\":\"2026-01-01\",\"end_date\":\"2026-12-31\"}")"
    else
        skip "kontrak non-K (tidak ada karyawan aktif non-K di list)"
    fi

    # Pelatihan
    TR_BODY="{\"employee_id\":\"$EMP_ID\",\"start_date\":\"2026-03-01\",\"end_date\":\"2026-03-02\",\"location\":\"Jakarta\",\"topic\":\"=E2E Topik Uji\",\"cost_amount\":250000,\"certificate\":\"CERT-E2E\",\"institution\":\"Lembaga Uji\"}"
    R="$(req "$J_GA" POST "$HR/trainings" "$TR_BODY")"
    expect_code "POST /trainings" 201 "$R"
    TRAIN_ID="$(jget "$(body_of "$R")" 'd["data"]["training_id"]')"
    expect_code "GET /trainings?employee_id" 200 "$(req "$J_GA" GET "$HR/trainings?employee_id=$EMP_ID")"
    BAD_TR="{\"employee_id\":\"$EMP_ID\",\"start_date\":\"2026-03-05\",\"end_date\":\"2026-03-01\",\"location\":\"J\",\"topic\":\"T\",\"cost_amount\":1,\"institution\":\"L\"}"
    expect_code "POST training end<start -> 422" 422 "$(req "$J_GA" POST "$HR/trainings" "$BAD_TR")"
    if [[ -n "$TRAIN_ID" ]]; then
        expect_code "PUT /trainings/{id}" 200 "$(req "$J_GA" PUT "$HR/trainings/$TRAIN_ID" '{"start_date":"2026-03-01","end_date":"2026-03-03","location":"Bandung","topic":"E2E Topik Uji 2","cost_amount":300000,"institution":"Lembaga Uji"}')"
    fi

    # Prestasi
    R="$(req "$J_GA" POST "$HR/achievements" "{\"employee_id\":\"$EMP_ID\",\"achievement_name\":\"E2E Prestasi\",\"achievement_date\":\"2026-04-01\",\"institution\":\"Lembaga Uji\"}")"
    expect_code "POST /achievements" 201 "$R"
    ACH_ID="$(jget "$(body_of "$R")" 'd["data"]["achievement_id"]')"
    expect_code "GET /achievements?employee_id" 200 "$(req "$J_GA" GET "$HR/achievements?employee_id=$EMP_ID")"
    if [[ -n "$ACH_ID" ]]; then
        expect_code "PUT /achievements/{id}" 200 "$(req "$J_GA" PUT "$HR/achievements/$ACH_ID" '{"achievement_name":"E2E Prestasi 2","achievement_date":"2026-04-02","institution":"Lembaga Uji"}')"
    fi
else
    skip "bagian 5 (karyawan uji tidak terbentuk)"
fi

# ─── 6. Aktivasi ──────────────────────────────────────────────────────────────
section "6. Activate / deactivate"
if [[ $CREATED -eq 1 ]]; then
    expect_code "activate saat sudah aktif -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/activate" '{"effective_date":"2026-08-01"}')"
    expect_code "deactivate tanpa description -> 422" 422 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/deactivate" '{"effective_date":"2026-08-01"}')"
    expect_code "deactivate" 200 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/deactivate" '{"effective_date":"2026-08-01","description":"E2E uji nonaktif"}')"
    expect_code "deactivate ganda -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/deactivate" '{"effective_date":"2026-08-01","description":"E2E ganda"}')"
    expect_code "edit karyawan nonaktif -> 409" 409 "$(req "$J_GA" PUT "$HR/employees/$EMP_ID" "$EDIT_BODY")"
    expect_code "activate" 200 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/activate" '{"effective_date":"2026-08-02","description":"E2E uji aktif"}')"
    expect_code "activate ganda -> 409" 409 "$(req "$J_GA" POST "$HR/employees/$EMP_ID/activate" '{"effective_date":"2026-08-02"}')"
else
    skip "bagian 6 (karyawan uji tidak terbentuk)"
fi

# ─── 7. Laporan ───────────────────────────────────────────────────────────────
section "7. Laporan employee-list & kartu pelatihan"
R="$(req "$J_GA" GET "$HR/report/employee-list?page=1&page_size=25")"
expect_code "GET /report/employee-list (JSON)" 200 "$R"
RLEAK="$(jget "$(body_of "$R")" "\",\".join(sorted({k for r in ((d.get('data') or {}).get('rows') or []) for k in r if k in ('identity_number','account_no','basic_salary')}))")"
[[ -z "$RLEAK" ]] && pass "laporan JSON tanpa kolom PII" || fail "laporan JSON membocorkan: $RLEAK"

check_xlsx() {  # label url
    local label="$1" url="$2" ct http
    http="$(curl -s -b "$J_GA" -o "$TMPX" -D "$TMPX.h" -w '%{http_code}' "$BFF_URL$url")"
    ct="$(grep -i '^content-type:' "$TMPX.h" 2>/dev/null | head -n1)"
    rm -f "$TMPX.h"
    if [[ "$http" != "200" ]]; then fail "$label -> $http"; return; fi
    if grep -qi 'spreadsheetml' <<<"$ct"; then pass "$label content-type xlsx"; else fail "$label content-type bukan xlsx ($ct)"; fi
    python3 -I - "$TMPX" <<'PY' && pass "$label berkas xlsx valid" || fail "$label berkas bukan xlsx valid"
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
assert "xl/workbook.xml" in z.namelist()
PY
}
check_xlsx "export.xlsx employee-list" "$HR/report/employee-list/export.xlsx"
PII_HDR="$(python3 -I - "$TMPX" <<'PY'
import sys, zipfile, re
z = zipfile.ZipFile(sys.argv[1])
txt = " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.startswith("xl/sharedStrings") or n.startswith("xl/worksheets/")).lower()
bad = [w for w in ("identity_number", "account_no", "basic_salary", "no. ktp", "nik", "rekening", "gaji") if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", txt)]
print(",".join(bad))
PY
)"
[[ -z "$PII_HDR" ]] && pass "export tanpa header kolom PII" || fail "export memuat kolom PII: $PII_HDR"
if [[ $CREATED -eq 1 ]]; then
    check_xlsx "kartu pelatihan xlsx" "$HR/employees/$EMP_ID/training-card/export.xlsx"
else
    skip "kartu pelatihan (karyawan uji tidak terbentuk)"
fi

# ─── 8. Scope cabang ──────────────────────────────────────────────────────────
section "8. Scope cabang (opsional)"
if [[ -n "$SINGLE_USER" ]] && login "$J_SGL" "$SINGLE_USER"; then
    R="$(req "$J_SGL" GET "$HR/employees?page=1&page_size=1")"
    MY_BR="$(jget "$(body_of "$R")" '(d["data"]["rows"] or [{}])[0].get("branch_code")')"
    OTHER="$(jget "$(body_of "$(req "$J_GA" GET "$HR/employees?page=1&page_size=200")")" "next((r['employee_id'] for r in d['data']['rows'] if r.get('branch_code') and r.get('branch_code')!='$MY_BR'),'')")"
    if [[ -n "$MY_BR" && -n "$OTHER" ]]; then
        expect_code "single-branch akses karyawan cabang lain -> 404" 404 "$(req "$J_SGL" GET "$HR/employees/$OTHER")"
        C2="$(code_of "$(req "$J_SGL" GET "$HR/employees/$OTHER/grades")")"
        [[ "$C2" == "404" || "$C2" == "403" ]] && pass "grades lintas cabang -> $C2" || fail "grades lintas cabang -> $C2"
        LIST_BR="$(jget "$(body_of "$(req "$J_SGL" GET "$HR/employees?page=1&page_size=200")")" "','.join(sorted({r.get('branch_code') or '' for r in d['data']['rows']}))")"
        [[ "$LIST_BR" == "$MY_BR" ]] && pass "list single-branch hanya cabang sendiri" || fail "list single-branch memuat cabang: $LIST_BR"
    else
        skip "data cabang tidak cukup untuk uji lintas cabang"
    fi
else
    skip "SINGLE_USER tidak diset / login gagal"
fi

# ─── 9. Cleanup ───────────────────────────────────────────────────────────────
section "9. Cleanup"
[[ -n "$TRAIN_ID" ]] && expect_code "DELETE /trainings/{id}" 200 "$(req "$J_GA" DELETE "$HR/trainings/$TRAIN_ID")"
[[ -n "$ACH_ID" ]]   && expect_code "DELETE /achievements/{id}" 200 "$(req "$J_GA" DELETE "$HR/achievements/$ACH_ID")"
if [[ $CREATED -eq 1 ]]; then
    R="$(req "$J_GA" POST "$HR/employees/$EMP_ID/deactivate" '{"effective_date":"2026-12-01","description":"E2E cleanup"}')"
    expect_code "nonaktifkan karyawan uji ($EMP_ID)" 200 "$R"
    echo "  Catatan: karyawan uji $EMP_ID tetap ada (nonaktif); lihat komentar header untuk pembersihan manual."
fi

echo
echo -e "${BOLD}=== Ringkasan ===${NC}"
echo -e "  ${GREEN}passed: $N_PASS${NC}  ${RED}failed: $N_FAIL${NC}  ${YELLOW}skipped: $N_SKIP${NC}"
if [[ $N_FAIL -gt 0 ]]; then
    exit 1
fi
echo -e "${GREEN}${BOLD}Semua test E2E HR Employee Career passed!${NC}"
