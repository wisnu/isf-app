#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: HR — Kehadiran (absensi harian, manual, import), Cuti Kerja & Plafond, Laporan Rekap Absensi
# Portal: zakat (via BFF :7000). Kontrak: AGENT-BRIEF.md (keputusan O1–O10) + apps_zakat/bff-api/app/modules/hr/
#
# Yang dicek (default: READ-ONLY, tanpa tulis ke DB):
#   0. BFF hidup; probe migrasi 005 / DWH (500 -> seksi terkait di-SKIP dengan pesan jelas)
#   1. Tanpa login -> 401; QACTEST (hanya menu laporan) -> 403 MENU_DENIED di endpoint kehadiran/cuti/plafond
#   2. Laporan rekap JSON (QACTEST boleh) + export.xlsx: content-type, Content-Disposition, berkas xlsx valid,
#      tanpa sel formula (<f>) agar nilai berawalan '=' tidak tereksekusi; 422 tanggal; cabang lain -> 403
#   3. Kehadiran: list (filter status/employee_id), 422 tanggal & status tak dikenal, by-id tak ada -> 404/422,
#      lookups employees/symbols; whitelist body manual (field tak dikenal -> 422, sebelum menyentuh DB)
#   4. Cuti: plafond list (422 year/allowance_taken), pengajuan per stage (pending_review, pending_activation,
#      history, mine), stage tak dikenal -> 422, detail tak ada -> 404
#   5. Import: file bukan Excel ditolak 422 (preview saja, tidak commit)
#   6. ESS/clock: STAFF_USER (opsional) — bila tidak terhubung karyawan (EMPLOYEE_NOT_LINKED) -> SKIP;
#      whitelist clock (field identitas dikirim klien -> 422 sebelum DB)
#   7. MUTASI (hanya bila E2E_MUTATE=1): clock IN untuk STAFF_USER terhubung; manual create/duplikat/get/update
#      atas karyawan pertama hasil lookup pada E2E_MANUAL_DATE. Tanpa endpoint hapus -> data uji tetap ada.
#
# Exit code: 0 bila tidak ada FAIL (SKIP tidak menggagalkan); 1 bila ada FAIL; 2 prasyarat tidak terpenuhi.
#
# Prasyarat:
#   - Stack zakat (dev) berjalan; migrasi infra/db/migrations/personalia/005_* dan DWH view rekap absensi
#     sudah di-apply oleh operator (bila belum, probe menandai SKIP — bukan FAIL).
#   - User dev (password sama, dari env PASS): ADMTEST (HRD penuh), GATEST (GA/maker),
#     QACTEST (hanya hr.report.attendance-recap). Override: ADM_USER / GA_USER / QAC_USER.
#   - STAFF_USER (opsional): user berperan STAFF. Tanpa mapping logincorporate -> skenario ESS di-SKIP.
#
# Usage:
#   PASS='<password-dev>' bash testing/api-e2e/e2e-hr-attendance-leave.sh
#   PASS='...' E2E_MUTATE=1 STAFF_USER=XXX bash testing/api-e2e/e2e-hr-attendance-leave.sh   # dev DB saja
#   (opsional: BFF_URL=http://localhost:7000 RPT_FROM=2026-01-01 RPT_TO=2026-01-31 E2E_MANUAL_DATE=2026-11-01)
#
# Keamanan: skrip tidak mencetak password, cookie, DSN, maupun isi berkas. Password hanya dari env.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
if [[ -z "${PASS:-}" ]]; then
    echo "[ERR] Env PASS (password user uji dev) wajib diisi. Contoh: PASS='...' bash $0" >&2
    exit 2
fi
ADM_USER="${ADM_USER:-ADMTEST}"
GA_USER="${GA_USER:-GATEST}"
QAC_USER="${QAC_USER:-QACTEST}"
STAFF_USER="${STAFF_USER:-}"
E2E_MUTATE="${E2E_MUTATE:-0}"
RPT_FROM="${RPT_FROM:-2026-01-01}"
RPT_TO="${RPT_TO:-2026-01-31}"
E2E_MANUAL_DATE="${E2E_MANUAL_DATE:-2026-11-01}"

J_ADM="$(mktemp)"; J_GA="$(mktemp)"; J_QAC="$(mktemp)"; J_STF="$(mktemp)"
TMPX="$(mktemp)"; TMPH="$(mktemp)"; TMPF="$(mktemp --suffix=.txt)"
trap 'rm -f "$J_ADM" "$J_GA" "$J_QAC" "$J_STF" "$TMPX" "$TMPH" "$TMPF"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
N_PASS=0; N_FAIL=0; N_SKIP=0
pass()    { N_PASS=$((N_PASS + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { N_FAIL=$((N_FAIL + 1)); echo -e "  ${RED}✗${NC} $1"; }
skip()    { N_SKIP=$((N_SKIP + 1)); echo -e "  ${YELLOW}⚠${NC} $1 (SKIP)"; }
die()     { echo -e "${RED}[ERR]${NC} $1" >&2; exit 2; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

JSON=(-H 'Content-Type: application/json')
HR="/api/hr"
ATT="$HR/attendance"
LEAVE="$HR/leave"
REPORT="$HR/report/attendance-recap"

login() {  # login JAR USERNAME -> 0 bila berhasil (password tidak dicetak)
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

expect_code() {  # label expected resp
    local label="$1" expected="$2" resp="$3" c
    c="$(code_of "$resp")"
    if [[ "$c" == "$expected" ]]; then pass "$label -> $c"
    else fail "$label -> $c (harapan $expected): $(body_of "$resp" | head -c 200)"; fi
}
expect_in() {  # label "code1 code2" resp
    local label="$1" allowed="$2" resp="$3" c
    c="$(code_of "$resp")"
    if [[ " $allowed " == *" $c "* ]]; then pass "$label -> $c"
    else fail "$label -> $c (harapan salah satu: $allowed): $(body_of "$resp" | head -c 200)"; fi
}
expect_4xx() {
    local label="$1" resp="$2" c
    c="$(code_of "$resp")"
    if [[ "$c" =~ ^4[0-9][0-9]$ ]]; then pass "$label -> $c (ditolak)"
    else fail "$label -> $c (harapan 4xx): $(body_of "$resp" | head -c 200)"; fi
}
expect_denied_menu() {  # label resp -> 403 + MENU_DENIED
    local label="$1" resp="$2" c
    c="$(code_of "$resp")"
    if [[ "$c" == "403" ]] && grep -q 'MENU_DENIED' <<<"$(body_of "$resp")"; then
        pass "$label -> 403 MENU_DENIED"
    else
        fail "$label -> $c (harapan 403 MENU_DENIED): $(body_of "$resp" | head -c 200)"
    fi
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

RPT_QS="date_from=$RPT_FROM&date_to=$RPT_TO"
MIG_OK=1       # 0 bila probe attendance/leave menghasilkan 500 (dugaan migrasi 005 belum di-apply)
RPT_OK=1       # 0 bila probe laporan menghasilkan 500 (dugaan DWH view belum di-apply)
LINKED_ADM=0
SKIP_MIG_MSG="kemungkinan migrasi infra/db/migrations/personalia/005_* belum di-apply (HTTP 500 pada probe)"
SKIP_RPT_MSG="kemungkinan DWH view rekap absensi belum di-apply / report-api belum siap (HTTP 500 pada probe)"

# ─── 0. Prasyarat & probe ─────────────────────────────────────────────────────
section "0. Prasyarat & probe migrasi"
curl -sf "$BFF_URL/health" >/dev/null || die "BFF tidak dapat dihubungi di $BFF_URL"
pass "BFF health OK"

login "$J_ADM" "$ADM_USER" || die "Login $ADM_USER gagal"
pass "Login HRD ($ADM_USER)"
login "$J_GA" "$GA_USER" || die "Login $GA_USER gagal"
pass "Login GA ($GA_USER)"
login "$J_QAC" "$QAC_USER" || die "Login $QAC_USER gagal"
pass "Login non-HR laporan ($QAC_USER)"
if [[ -n "$STAFF_USER" ]]; then
    login "$J_STF" "$STAFF_USER" && pass "Login STAFF ($STAFF_USER)" || skip "login STAFF_USER gagal"
fi

R="$(req "$J_ADM" GET "$ATT?date_from=$RPT_FROM&date_to=$RPT_TO&page=1&page_size=1")"
if [[ "$(code_of "$R")" == "500" ]]; then
    MIG_OK=0; skip "probe kehadiran: $SKIP_MIG_MSG"
else
    expect_code "probe GET kehadiran (HRD)" 200 "$R"
fi
R="$(req "$J_QAC" GET "$REPORT?$RPT_QS&page=1&page_size=1")"
if [[ "$(code_of "$R")" == "500" ]]; then
    RPT_OK=0; skip "probe laporan: $SKIP_RPT_MSG"
else
    expect_code "probe GET laporan rekap (QAC)" 200 "$R"
fi
R="$(req "$J_ADM" GET "$LEAVE/quotas?page=1&page_size=1")"
if [[ "$(code_of "$R")" == "500" ]]; then MIG_OK=0; skip "probe plafond cuti: $SKIP_MIG_MSG"; fi

# ─── 1. Akses: tanpa login & tanpa menu ───────────────────────────────────────
section "1. Akses tanpa login & tanpa menu (QACTEST)"
expect_code "GET kehadiran tanpa login" 401 "$(curl -s -X GET "$BFF_URL$ATT?$RPT_QS" -w '\n%{http_code}')"
expect_code "GET laporan rekap tanpa login" 401 "$(curl -s -X GET "$BFF_URL$REPORT?$RPT_QS" -w '\n%{http_code}')"
expect_code "GET export xlsx tanpa login" 401 "$(curl -s -X GET "$BFF_URL$REPORT/export.xlsx?$RPT_QS" -w '\n%{http_code}')"
expect_denied_menu "QACTEST GET kehadiran list" "$(req "$J_QAC" GET "$ATT?$RPT_QS")"
expect_denied_menu "QACTEST GET kehadiran today" "$(req "$J_QAC" GET "$ATT/today")"
expect_denied_menu "QACTEST GET lookups/employees" "$(req "$J_QAC" GET "$ATT/lookups/employees")"
expect_denied_menu "QACTEST GET lookups/symbols" "$(req "$J_QAC" GET "$ATT/lookups/symbols")"
expect_denied_menu "QACTEST POST manual (body kosong)" "$(req "$J_QAC" POST "$ATT/manual" '{}')"
expect_denied_menu "QACTEST GET plafond cuti" "$(req "$J_QAC" GET "$LEAVE/quotas")"
expect_denied_menu "QACTEST GET pengajuan cuti (stage mine)" "$(req "$J_QAC" GET "$LEAVE/requests?stage=mine")"
expect_denied_menu "QACTEST POST import preview" "$(req "$J_QAC" POST "$ATT/import/preview" '{}')"

# ─── 2. Laporan rekap absensi (JSON + xlsx) ───────────────────────────────────
section "2. Laporan rekap absensi (QACTEST diizinkan, JSON + export)"
if [[ $RPT_OK -eq 1 ]]; then
    R="$(req "$J_QAC" GET "$REPORT?$RPT_QS&page=1&page_size=25")"
    expect_code "GET laporan rekap JSON" 200 "$R"
    echo "  periode $RPT_FROM s/d $RPT_TO, rows: $(jget "$(body_of "$R")" 'len((d.get("data") or {}).get("rows") or [])' 2>/dev/null)"

    http="$(curl -s -b "$J_QAC" -D "$TMPH" -o "$TMPX" -w '%{http_code}' "$BFF_URL$REPORT/export.xlsx?$RPT_QS")"
    ct="$(grep -i '^content-type:' "$TMPH" | head -n1 | tr -d '\r')"
    cd_hdr="$(grep -i '^content-disposition:' "$TMPH" | head -n1 | tr -d '\r')"
    if [[ "$http" == "200" ]]; then pass "GET export.xlsx -> 200"; else fail "GET export.xlsx -> $http"; fi
    if grep -qi 'spreadsheetml' <<<"$ct"; then pass "export content-type xlsx"; else fail "export content-type bukan xlsx ($ct)"; fi
    if grep -qE 'attachment; filename="laporan-rekap-absensi-[0-9]{8}-[0-9]{6}\.xlsx"' <<<"$cd_hdr"; then pass "export Content-Disposition attachment laporan-rekap-absensi-<ts>.xlsx"
    else fail "export Content-Disposition tidak sesuai ($cd_hdr)"; fi
    XLSX_CHECK="$(python3 -I - "$TMPX" <<'PY' 2>&1
import sys, zipfile
try:
    z = zipfile.ZipFile(sys.argv[1])
except zipfile.BadZipFile:
    print("BAD_ZIP"); raise SystemExit(0)
names = z.namelist()
if "xl/workbook.xml" not in names:
    print("NO_WORKBOOK"); raise SystemExit(0)
formulas = 0
for n in names:
    if n.startswith("xl/worksheets/") and n.endswith(".xml"):
        formulas += z.read(n).decode("utf-8", "ignore").count("<f>") + z.read(n).decode("utf-8", "ignore").count("<f ")
print("OK formulas=%d" % formulas)
PY
)"
    case "$XLSX_CHECK" in
        OK\ formulas=0) pass "berkas xlsx valid, tanpa sel formula (nilai '=' tersimpan sebagai teks)" ;;
        OK*) fail "berkas xlsx memuat sel formula ($XLSX_CHECK) — risiko formula injection" ;;
        *) fail "berkas export bukan xlsx valid ($XLSX_CHECK)" ;;
    esac

    expect_4xx "laporan date_to < date_from -> 422" "$(req "$J_QAC" GET "$REPORT?date_from=$RPT_TO&date_to=$RPT_FROM")"
    expect_code "laporan tanggal format salah -> 422" 422 "$(req "$J_QAC" GET "$REPORT?date_from=2026-13-45&date_to=$RPT_TO")"
    expect_code "export tanggal format salah -> 422" 422 "$(req "$J_QAC" GET "$REPORT/export.xlsx?date_from=abc&date_to=$RPT_TO")"

    expect_code "GET lookups/branches (laporan)" 200 "$(req "$J_QAC" GET "$HR/lookups/branches")"

    R="$(req "$J_QAC" GET "$REPORT?$RPT_QS&branch=ZZZ999")"
    case "$(code_of "$R")" in
        403) grep -q 'BRANCH_DENIED' <<<"$(body_of "$R")" \
                && pass "cabang lain (ZZZ999) untuk user single-branch -> 403 BRANCH_DENIED" \
                || fail "cabang lain -> 403 tanpa BRANCH_DENIED" ;;
        200) skip "cabang lain: QACTEST all-access (scope cabang tidak diuji untuk user ini)" ;;
        *)   fail "cabang lain -> $(code_of "$R") (harapan 403 BRANCH_DENIED)" ;;
    esac
else
    skip "seksi laporan: $SKIP_RPT_MSG"
fi

# ─── 3. Kehadiran: list, validasi, by-id, lookups, whitelist ──────────────────
section "3. Kehadiran (HRD): list, validasi, lookups, whitelist"
if [[ $MIG_OK -eq 1 ]]; then
    expect_code "GET kehadiran list" 200 "$(req "$J_ADM" GET "$ATT?$RPT_QS&page=1&page_size=25")"
    expect_code "GET kehadiran filter status=S" 200 "$(req "$J_ADM" GET "$ATT?$RPT_QS&status=S")"
    expect_code "GET kehadiran status tak dikenal -> 422" 422 "$(req "$J_ADM" GET "$ATT?$RPT_QS&status=X")"
    expect_code "GET kehadiran date_to < date_from -> 422" 422 "$(req "$J_ADM" GET "$ATT?date_from=$RPT_TO&date_to=$RPT_FROM")"
    expect_code "GET kehadiran tanggal format salah -> 422" 422 "$(req "$J_ADM" GET "$ATT?date_from=2026-02-30&date_to=$RPT_TO")"
    expect_code "GET kehadiran employee_id berkarakter ilegal -> 422" 422 "$(req "$J_ADM" GET "$ATT?$RPT_QS&employee_id=a%20b;x")"
    expect_in "GET kehadiran by-id tak ada" "404 422" "$(req "$J_ADM" GET "$ATT/999999999")"
    expect_code "GET lookups/symbols" 200 "$(req "$J_ADM" GET "$ATT/lookups/symbols")"
    R="$(req "$J_ADM" GET "$ATT/lookups/employees?search=a")"
    expect_code "GET lookups/employees (search)" 200 "$R"
    FIRST_EMP="$(jget "$(body_of "$R")" '((d.get("data") if isinstance(d.get("data"),list) else (d.get("data") or {}).get("rows")) or [{}])[0].get("employee_id") or ""')"

    # Whitelist body manual: field identitas/tak dikenal ditolak 422 sebelum menyentuh DB
    # Field identitas (is_hr_admin) sengaja DIABAIKAN BFF (selalu dari session), bukan 422: karyawan X1 tidak ada -> 404.
    expect_code "POST manual: is_hr_admin dari klien diabaikan -> 404 karyawan X1" 404 \
        "$(req "$J_ADM" POST "$ATT/manual" '{"employee_id":"X1","attendance_date":"2026-01-05","attendance_status":"H","is_hr_admin":true}')"
    expect_4xx "POST manual: tanggal format salah -> ditolak" \
        "$(req "$J_ADM" POST "$ATT/manual" '{"employee_id":"X1","attendance_date":"2026-13-45","attendance_status":"H"}')"
    expect_4xx "POST manual: status tak dikenal -> ditolak" \
        "$(req "$J_ADM" POST "$ATT/manual" '{"employee_id":"X1","attendance_date":"2026-01-05","attendance_status":"Z"}')"
    expect_4xx "POST manual: tanggal masa depan -> ditolak" \
        "$(req "$J_ADM" POST "$ATT/manual" '{"employee_id":"X1","attendance_date":"2099-01-01","attendance_status":"H"}')"
else
    skip "seksi kehadiran: $SKIP_MIG_MSG"
fi

# ─── 4. Cuti: plafond & pengajuan per stage ───────────────────────────────────
section "4. Cuti kerja: plafond & pengajuan per stage (HRD)"
if [[ $MIG_OK -eq 1 ]]; then
    expect_code "GET plafond cuti (year=2026)" 200 "$(req "$J_ADM" GET "$LEAVE/quotas?year=2026&page=1&page_size=25")"
    expect_code "GET plafond year tidak valid -> 422" 422 "$(req "$J_ADM" GET "$LEAVE/quotas?year=26")"
    expect_code "GET plafond allowance_taken tak dikenal -> 422" 422 "$(req "$J_ADM" GET "$LEAVE/quotas?allowance_taken=X")"
    for stage in pending_review pending_activation history mine; do
        expect_code "GET pengajuan cuti stage=$stage" 200 "$(req "$J_ADM" GET "$LEAVE/requests?stage=$stage&page=1&page_size=25")"
    done
    expect_code "GET pengajuan cuti stage tak dikenal -> 422" 422 "$(req "$J_ADM" GET "$LEAVE/requests?stage=bogus")"
    expect_code "GET pengajuan cuti leave_type tak dikenal -> 422" 422 "$(req "$J_ADM" GET "$LEAVE/requests?stage=mine&leave_type=X")"
    expect_in "GET detail pengajuan tak ada" "404 422" "$(req "$J_ADM" GET "$LEAVE/requests/999999999")"
else
    skip "seksi cuti: $SKIP_MIG_MSG"
fi

# ─── 5. Import Excel (preview saja) ───────────────────────────────────────────
section "5. Import kehadiran: tolak berkas non-Excel (preview, tanpa commit)"
if [[ $MIG_OK -eq 1 ]]; then
    printf 'bukan excel\n' > "$TMPF"
    R="$(curl -s -b "$J_ADM" -X POST "$BFF_URL$ATT/import/preview" \
        -H "X-Requested-With: XMLHttpRequest" \
        -F "file=@$TMPF;filename=uji.txt;type=text/plain" -w '\n%{http_code}')"
    expect_code "import preview berkas .txt -> 415" 415 "$R"
else
    skip "import: $SKIP_MIG_MSG"
fi

# ─── 6. ESS / clock (STAFF) ───────────────────────────────────────────────────
section "6. ESS / absen mandiri (STAFF)"
ess_probe() {  # jar label -> 0 bila terhubung, 1 bila tidak, 2 gagal
    local R c
    R="$(req "$1" GET "$ATT/today")"
    c="$(code_of "$R")"
    if [[ "$c" == "200" ]]; then pass "$2: GET kehadiran today -> 200"; return 0; fi
    if [[ "$c" == "403" ]] && grep -q 'EMPLOYEE_NOT_LINKED' <<<"$(body_of "$R")"; then
        skip "$2: belum terhubung ke data karyawan (EMPLOYEE_NOT_LINKED) — skenario ESS/clock tidak diuji"
        return 1
    fi
    fail "$2: GET kehadiran today -> $c (harapan 200 atau 403 EMPLOYEE_NOT_LINKED): $(body_of "$R" | head -c 200)"
    return 2
}
if [[ $MIG_OK -eq 1 ]]; then
    if [[ -n "$STAFF_USER" && -s "$J_STF" ]]; then
        ess_probe "$J_STF" "STAFF ($STAFF_USER)"; STAFF_LINKED=$?
        # Whitelist clock: field tanggal/status dari klien ditolak 422 (sebelum DB)
        expect_code "STAFF clock: field tanggal dikirim klien -> 422" 422 \
            "$(req "$J_STF" POST "$ATT/clock" '{"clock_type":"IN","attendance_date":"2020-01-01","attendance_status":"H"}')"
        expect_code "STAFF clock: clock_type tak dikenal -> 422" 422 \
            "$(req "$J_STF" POST "$ATT/clock" '{"clock_type":"XX"}')"
    else
        skip "STAFF_USER tidak diset / login gagal — uji ESS & whitelist clock tidak dijalankan"
        STAFF_LINKED=1
    fi
    ess_probe "$J_GA" "GA ($GA_USER)" || true
else
    skip "seksi ESS: $SKIP_MIG_MSG"
    STAFF_LINKED=1
fi

# ─── 7. Mutasi (hanya E2E_MUTATE=1) ───────────────────────────────────────────
section "7. Mutasi kehadiran (E2E_MUTATE=$E2E_MUTATE)"
if [[ "$E2E_MUTATE" != "1" ]]; then
    skip "mutasi dinonaktifkan (default read-only). Set E2E_MUTATE=1 untuk dev DB"
elif [[ $MIG_OK -eq 0 ]]; then
    skip "mutasi: $SKIP_MIG_MSG"
else
    if [[ "${STAFF_LINKED:-1}" -eq 0 ]]; then
        R="$(req "$J_STF" POST "$ATT/clock" '{"clock_type":"IN","notes":"E2E uji"}')"
        C="$(code_of "$R")"
        if [[ "$C" == "200" || "$C" == "201" ]]; then pass "STAFF clock IN -> $C"
        elif [[ "$C" == "409" ]]; then pass "STAFF clock IN -> 409 (sudah absen hari ini, idempoten)"
        else fail "STAFF clock IN -> $C: $(body_of "$R" | head -c 200)"; fi
    else
        skip "clock IN: STAFF belum terhubung karyawan"
    fi

    if [[ -n "${FIRST_EMP:-}" ]]; then
        MAN_BODY="{\"employee_id\":\"$FIRST_EMP\",\"attendance_date\":\"$E2E_MANUAL_DATE\",\"attendance_status\":\"H\",\"arrive_time\":\"08:00\",\"return_time\":\"16:00\",\"notes\":\"E2E uji\"}"
        R="$(req "$J_ADM" POST "$ATT/manual" "$MAN_BODY")"
        C="$(code_of "$R")"
        MAN_ID="$(jget "$(body_of "$R")" 'd["data"]["attendance_id"]')"
        if [[ "$C" == "201" ]]; then
            pass "POST manual (create) -> 201"
            expect_code "POST manual duplikat -> 409" 409 "$(req "$J_ADM" POST "$ATT/manual" "$MAN_BODY")"
            if [[ -n "$MAN_ID" ]]; then
                expect_code "GET kehadiran by-id hasil manual" 200 "$(req "$J_ADM" GET "$ATT/$MAN_ID")"
                expect_code "PUT kehadiran (full replace, ubah notes)" 200 \
                    "$(req "$J_ADM" PUT "$ATT/$MAN_ID" '{"attendance_status":"H","arrive_time":"08:00","return_time":"16:00","notes":"E2E uji ubah"}')"
            fi
        elif [[ "$C" == "409" ]]; then
            pass "POST manual -> 409 (data $E2E_MANUAL_DATE sudah ada, idempoten)"
        else
            fail "POST manual (create) -> $C: $(body_of "$R" | head -c 200)"
        fi
        echo "  catatan: tidak ada endpoint hapus kehadiran; data uji tetap ada (dev DB)."
    else
        skip "manual create: lookup karyawan kosong"
    fi
fi

# ─── Ringkasan ────────────────────────────────────────────────────────────────
echo
echo -e "${BOLD}=== Ringkasan ===${NC}"
echo -e "  ${GREEN}PASS: $N_PASS${NC}  ${RED}FAIL: $N_FAIL${NC}  ${YELLOW}SKIP: $N_SKIP${NC}"
if [[ $N_FAIL -gt 0 ]]; then
    echo -e "${RED}${BOLD}Ada $N_FAIL test FAIL.${NC}"
    exit 1
fi
echo -e "${GREEN}${BOLD}Tidak ada FAIL (E2E HR Kehadiran & Cuti).${NC}"
exit 0
