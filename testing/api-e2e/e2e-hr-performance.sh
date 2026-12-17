#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: HR — Kinerja & Pengembangan (Parameter PA, Bobot Unit, Sasaran/Pencapaian,
#                 PPK/EDP, Penilaian Kinerja PA, Tinjauan & File Legal)
# Portal: zakat (via BFF :7000). Spec: docs/todos/2026-12-06-009-hr-performance-development/specs.md
#
# Yang dicek:
#   0. 401 tanpa cookie; login ADMTEST (ADM), GATEST (GA/maker), SPVGATEST (SPVGA), QACTEST (non-HR)
#   1. Gate menu: QACTEST ditolak 403 MENU_DENIED pada parameter PA (list & create)
#   2. Parameter PA: create -> detail; circular parent (A->B->A) -> 422; hapus parent yang dipakai -> 409;
#      cleanup (hapus child lalu parent)
#   3. Bobot unit kerja: weight 101 -> 422 (validasi skema); kumulatif > 100% -> 422 (butuh WORK_UNIT_ID)
#   4. Template Sasaran (target) & PPK (edp) xlsx -> 200 (butuh TARGET_EMP_ID)
#   5. Upload target: ekstensi .exe -> 415; magic bytes salah -> 415; slot path traversal -> 404/422
#   6. Penilaian PA: list 200 (ADMTEST); form-items 200 (butuh APPR_EMP_ID); self-appraisal -> 403
#      (butuh SELF_EMP_ID, dikirim GATEST); review oleh HR (ADM/GA/SPVGA) -> 403 (HR tak boleh setujui)
#   7. File legal PA tanpa PDF valid (ekstensi/magic salah) -> 415
#   8. Skenario ESS STAFF/MGR: SKIP bila ESS_STAFF_USER / ESS_MGR_USER belum di-set (belum ada user
#      ber-mapping personalia.logincorporate). Bila di-set: STAFF tidak boleh membuat PA (403).
#
# Prasyarat (WAJIB, operator yang menerapkan ke dev — skrip ini TIDAK mengubah DB):
#   - Migrasi 007 (tabel & kolom PA/PPK/Target) BELUM di-apply ke dev:
#       infra/db/migrations/007_*.sql                         (mziss_laz_dev)
#   - Seed menu & role (BELUM di-apply ke dev):
#       infra/db/migrations/seed/seed-roles-hr-parity.sql      (mziss_laz_dev)
#       infra/db/migrations/seed/seed-menu-hr-performance.sql  (isf_auth_zakat_dev)
#   - Setelah seed: user uji logout + login ulang (menus[] adalah snapshot sesi).
#   - Stack zakat dev berjalan dengan kode fitur ini (BFF :7000, api-python, HR_FILES_REPO_DIR ter-mount).
#
# Env:
#   PASS (WAJIB)            password user uji dev — jangan di-hardcode
#   BFF_URL                 default http://localhost:7000
#   ADM_USER / GA_USER / SPVGA_USER / QAC_USER  default ADMTEST / GATEST / SPVGATEST / QACTEST
#   TARGET_EMP_ID           employee_id karyawan dalam cabang ADMTEST (template target/PPK)
#   WORK_UNIT_ID            work_unit_id aktif untuk uji bobot unit (opsional; tanpa ini uji unit di-SKIP)
#   APPR_EMP_ID             employee_id untuk form-items PA (opsional)
#   SELF_EMP_ID             employee_id milik GATEST sendiri (uji self-appraisal; opsional)
#   APPR_ID                 appraisal_id untuk uji review (default 1; uji 403 tetap valid walau tak ada)
#   APPR_PARAM_ID           parameter_id untuk body PA (default E2EDUMMY)
#   ESS_STAFF_USER / ESS_MGR_USER  user ESS ber-logincorporate (opsional)
#
# Usage:
#   PASS='<password-dev>' bash testing/api-e2e/e2e-hr-performance.sh
#   PASS=... TARGET_EMP_ID=... WORK_UNIT_ID=... bash testing/api-e2e/e2e-hr-performance.sh
#
# CATATAN DATA: parameter & bobot uji diberi prefix E2E + timestamp dan dibersihkan di akhir
# (hapus bobot -> hapus child -> hapus parent). Tidak ada dokumen yang di-upload oleh skrip ini.
set -uo pipefail

if [[ -z "${PASS:-}" ]]; then
    echo "[ERR] Env PASS (password user uji dev) wajib diisi. Contoh: PASS='...' bash $0" >&2
    exit 2
fi
BFF_URL="${BFF_URL:-http://localhost:7000}"
ADM_USER="${ADM_USER:-ADMTEST}"
GA_USER="${GA_USER:-GATEST}"
SPVGA_USER="${SPVGA_USER:-SPVGATEST}"
QAC_USER="${QAC_USER:-QACTEST}"
TARGET_EMP_ID="${TARGET_EMP_ID:-}"
WORK_UNIT_ID="${WORK_UNIT_ID:-}"
APPR_EMP_ID="${APPR_EMP_ID:-}"
SELF_EMP_ID="${SELF_EMP_ID:-}"
APPR_ID="${APPR_ID:-1}"
APPR_PARAM_ID="${APPR_PARAM_ID:-E2EDUMMY}"
ESS_STAFF_USER="${ESS_STAFF_USER:-}"
ESS_MGR_USER="${ESS_MGR_USER:-}"

TS="$(date +%s | tail -c 9)"
P_A="E2EP${TS}A"
P_B="E2EP${TS}B"
P_W1="E2EP${TS}W"
P_W2="E2EP${TS}X"
# Placeholder untuk uji negatif yang ditolak sebelum menyentuh DB (415 di BFF)
DUMMY_EMP="${TARGET_EMP_ID:-E2EDUMMY}"

TMPDIR_E2E="$(mktemp -d)"
J_ADM="$TMPDIR_E2E/adm.jar"; J_GA="$TMPDIR_E2E/ga.jar"; J_SPV="$TMPDIR_E2E/spv.jar"
J_QAC="$TMPDIR_E2E/qac.jar"; J_STF="$TMPDIR_E2E/stf.jar"; J_MGR="$TMPDIR_E2E/mgr.jar"
trap 'rm -rf "$TMPDIR_E2E"' EXIT

# File uji (isi tidak penting; validasi terjadi di BFF sebelum proxy)
printf 'MZ\x90\x00 fake-exe' > "$TMPDIR_E2E/fake.exe"
printf 'hanya teks biasa, bukan xlsx' > "$TMPDIR_E2E/fake.xlsx.txt"
printf 'bukan pdf sama sekali' > "$TMPDIR_E2E/fake.pdf.txt"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
N_PASS=0; N_FAIL=0; N_SKIP=0
pass()    { N_PASS=$((N_PASS + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { N_FAIL=$((N_FAIL + 1)); echo -e "  ${RED}✗${NC} $1"; }
skip()    { N_SKIP=$((N_SKIP + 1)); echo -e "  ${YELLOW}⚠${NC} $1 (SKIP)"; }
die()     { echo -e "${RED}[ERR]${NC} $1" >&2; exit 2; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

JSON=(-H 'Content-Type: application/json')
PA="/api/hr/performance"
DEV="/api/hr/development"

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
expect_2xx() {
    local label="$1" resp="$2" c
    c="$(code_of "$resp")"
    if [[ "$c" =~ ^2[0-9][0-9]$ ]]; then pass "$label -> $c"
    else fail "$label -> $c (harapan 2xx): $(body_of "$resp" | head -c 200)"; fi
}

# Upload multipart; hanya mengembalikan HTTP code
upload_code() {
    local jar="$1" path="$2" src="$3" fname="$4" date_field="${5:-}"
    local -a extra=()
    [[ -n "$date_field" ]] && extra=(--form-string "document_date=$date_field")
    curl -s -b "$jar" -X PUT "$BFF_URL$path" -F "file=@$src;filename=$fname" "${extra[@]}" \
        -o /dev/null -w '%{http_code}'
}

# ── 0. Prasyarat & login ─────────────────────────────────────────────────────
section "0. Konektivitas & Login"

curl -sf "$BFF_URL/health" >/dev/null || die "BFF tidak dapat dihubungi di $BFF_URL"
pass "BFF hidup ($BFF_URL)"

NOCOOKIE="$(req "$TMPDIR_E2E/none.jar" GET "$PA/parameters")"
expect_code "GET parameters tanpa login" 401 "$NOCOOKIE"

login "$J_ADM" "$ADM_USER" || die "Login $ADM_USER gagal — cek PASS & seed (lihat Prasyarat di header)"
pass "Login $ADM_USER (ADM)"
login "$J_GA"  "$GA_USER"  || die "Login $GA_USER gagal — cek PASS & seed"
pass "Login $GA_USER (GA maker)"
HAVE_SPV=0; login "$J_SPV" "$SPVGA_USER" && HAVE_SPV=1 && pass "Login $SPVGA_USER (SPVGA)" \
    || skip "Login $SPVGA_USER gagal — uji review oleh SPVGA dilewati"
HAVE_QAC=0; login "$J_QAC" "$QAC_USER" && HAVE_QAC=1 && pass "Login $QAC_USER (non-HR)" \
    || skip "Login $QAC_USER gagal — uji gate menu dilewati"

# ── 1. Gate menu ─────────────────────────────────────────────────────────────
section "1. Gate Menu (non-HR)"

if [[ $HAVE_QAC -eq 1 ]]; then
    R="$(req "$J_QAC" GET "$PA/parameters?page=1&page_size=5")"
    expect_code "QACTEST list parameter PA (tanpa izin)" 403 "$R"
    if [[ "$(code_of "$R")" == "403" ]] && grep -q "MENU_DENIED" <<<"$(body_of "$R")"; then
        pass "Kode error MENU_DENIED"
    else
        fail "Kode error bukan MENU_DENIED: $(body_of "$R" | head -c 160)"
    fi
    R="$(req "$J_QAC" POST "$PA/parameters" "{\"parameter_id\":\"${P_A}Q\",\"parameter_name\":\"E2E gate\"}")"
    expect_code "QACTEST create parameter PA (tanpa izin)" 403 "$R"
else
    skip "Gate menu QACTEST"
fi

# ── 2. Parameter PA: CRUD, circular, delete guard ────────────────────────────
section "2. Parameter PA: CRUD + circular + delete guard"

R="$(req "$J_ADM" POST "$PA/parameters" "{\"parameter_id\":\"$P_A\",\"parameter_name\":\"E2E Parameter A $TS\"}")"
expect_code "Create parameter A ($P_A)" 201 "$R"

R="$(req "$J_ADM" POST "$PA/parameters" "{\"parameter_id\":\"$P_B\",\"parameter_name\":\"E2E Parameter B $TS\",\"parent_id\":\"$P_A\"}")"
expect_code "Create parameter B (child of A)" 201 "$R"

R="$(req "$J_ADM" GET "$PA/parameters/$P_A")"
expect_code "Detail parameter A" 200 "$R"

R="$(req "$J_ADM" GET "$PA/parameters?page=1&page_size=25&search=E2E")"
expect_code "List parameter (search=E2E)" 200 "$R"

# Circular: A -> parent B (B sudah anak A) -> A->B->A
R="$(req "$J_ADM" PUT "$PA/parameters/$P_A" "{\"parameter_name\":\"E2E Parameter A\",\"parent_id\":\"$P_B\",\"is_active\":\"T\",\"is_detail_level\":\"F\"}")"
expect_code "Update A dengan parent B (circular A->B->A)" 422 "$R"

# Delete guard: A masih dipakai sebagai parent oleh B
R="$(req "$J_ADM" DELETE "$PA/parameters/$P_A")"
expect_code "Delete parameter A yang masih dipakai (parent B)" 409 "$R"

R="$(req "$J_ADM" DELETE "$PA/parameters/$P_B")"
expect_2xx "Cleanup: delete parameter B (child)" "$R"
R="$(req "$J_ADM" DELETE "$PA/parameters/$P_A")"
expect_2xx "Cleanup: delete parameter A (parent)" "$R"

R="$(req "$J_GA" GET "$PA/parameters?page=1&page_size=5")"
expect_code "GATEST list parameter PA (view)" 200 "$R"

# ── 3. Bobot unit kerja ──────────────────────────────────────────────────────
section "3. Bobot Unit Kerja"

R="$(req "$J_ADM" POST "$PA/unit-weights" "{\"work_unit_id\":\"${WORK_UNIT_ID:-E2EDUMMY}\",\"parameter_id\":\"$P_W1\",\"weight_percentage\":101}")"
expect_code "Unit weight 101% (di luar 1..100)" 422 "$R"

if [[ -z "$WORK_UNIT_ID" ]]; then
    skip "Bobot kumulatif > 100% (set WORK_UNIT_ID untuk menjalankan)"
else
    # Parameter uji (detail-level F, aktif) untuk bobot
    req "$J_ADM" POST "$PA/parameters" "{\"parameter_id\":\"$P_W1\",\"parameter_name\":\"E2E Bobot 1 $TS\"}" >/dev/null
    req "$J_ADM" POST "$PA/parameters" "{\"parameter_id\":\"$P_W2\",\"parameter_name\":\"E2E Bobot 2 $TS\"}" >/dev/null
    # Kumulatif: isi 100% pada P_W1 (bila unit sudah berisi bobot lain, langkah ini sudah 422 — tetap sah)
    R1="$(req "$J_ADM" POST "$PA/unit-weights" "{\"work_unit_id\":\"$WORK_UNIT_ID\",\"parameter_id\":\"$P_W1\",\"weight_percentage\":100}")"
    c1="$(code_of "$R1")"
    if [[ "$c1" == "201" ]]; then pass "Unit weight P_W1=100% -> 201"; else
        echo "    (info) langkah pengisian 100% -> $c1 (unit sudah berisi bobot; uji tetap dilanjutkan)"; fi
    R2="$(req "$J_ADM" POST "$PA/unit-weights" "{\"work_unit_id\":\"$WORK_UNIT_ID\",\"parameter_id\":\"$P_W2\",\"weight_percentage\":1}")"
    expect_code "Unit weight kumulatif > 100% (P_W2=1%)" 422 "$R2"
    [[ "$c1" == "201" ]] && { R="$(req "$J_ADM" DELETE "$PA/unit-weights/$WORK_UNIT_ID/$P_W1")"; expect_2xx "Cleanup: unassign P_W1 dari unit" "$R"; }
    req "$J_ADM" DELETE "$PA/parameters/$P_W1" >/dev/null
    req "$J_ADM" DELETE "$PA/parameters/$P_W2" >/dev/null
fi

# ── 4. Template xlsx (target & PPK) ──────────────────────────────────────────
section "4. Template Sasaran & PPK (xlsx)"

if [[ -z "$TARGET_EMP_ID" ]]; then
    skip "Template target & PPK (set TARGET_EMP_ID)"
else
    for pair in "$PA/targets/template|Template Sasaran (target)" "$DEV/template|Template PPK (edp)"; do
        url="${pair%%|*}"; label="${pair#*|}"
        CODE="$(curl -s -b "$J_ADM" -G "$BFF_URL$url" --data-urlencode "employee_id=$TARGET_EMP_ID" \
            --data-urlencode "period_year=2026" -o "$TMPDIR_E2E/tpl.xlsx" -w '%{http_code}')"
        SZ="$(wc -c < "$TMPDIR_E2E/tpl.xlsx" 2>/dev/null || echo 0)"
        MAGIC="$(head -c 2 "$TMPDIR_E2E/tpl.xlsx" 2>/dev/null || true)"
        if [[ "$CODE" == "200" && "$SZ" -gt 0 && "$MAGIC" == "PK" ]]; then
            pass "$label -> 200 (xlsx, ${SZ} bytes)"
        else
            fail "$label -> $CODE (size=$SZ, magic='$MAGIC')"
        fi
    done
fi

# ── 5. Upload target: validasi ekstensi, magic, path ─────────────────────────
section "5. Upload Target: ekstensi, magic bytes, path traversal"

# Negatif ini ditolak di BFF sebelum proxy; placeholder employee aman.
CODE="$(upload_code "$J_ADM" "$PA/targets/$DUMMY_EMP/2026/files/target" "$TMPDIR_E2E/fake.exe" "malware.exe" "2026-01-15")"
[[ "$CODE" == "415" ]] && pass "Upload target .exe -> 415" || fail "Upload target .exe -> $CODE (harapan 415)"

CODE="$(upload_code "$J_ADM" "$PA/targets/$DUMMY_EMP/2026/files/target" "$TMPDIR_E2E/fake.xlsx.txt" "sasaran.xlsx" "2026-01-15")"
[[ "$CODE" == "415" ]] && pass "Upload target .xlsx dengan isi bukan xlsx (magic salah) -> 415" \
    || fail "Upload target magic salah -> $CODE (harapan 415)"

CODE="$(upload_code "$J_ADM" "$PA/targets/$DUMMY_EMP/2026/files/target_legal" "$TMPDIR_E2E/fake.xlsx.txt" "legal.pdf" "2026-01-15")"
[[ "$CODE" == "415" ]] && pass "Upload target_legal .pdf dengan isi bukan PDF (magic salah) -> 415" \
    || fail "Upload target_legal magic salah -> $CODE (harapan 415)"

# Path traversal pada slot (% 2F didecode router -> bukan slot valid)
CODE="$(curl -s -b "$J_ADM" -X GET "$BFF_URL$PA/targets/1/files/..%2F..%2Fetc%2Fpasswd" -o /dev/null -w '%{http_code}')"
expect_in() { [[ " $2 " == *" $1 "* ]] && pass "$3 -> $1" || fail "$3 -> $1 (harapan salah satu: $2)"; }
expect_in "$CODE" "404 422" "Download slot path traversal (GET)"

CODE="$(upload_code "$J_ADM" "$PA/targets/$DUMMY_EMP/2026/files/..%2F..%2Fetc" "$TMPDIR_E2E/fake.exe" "x.xlsx" "2026-01-15")"
expect_in "$CODE" "404 422" "Upload slot path traversal (PUT)"

# ── 6. Penilaian Kinerja (PA) ────────────────────────────────────────────────
section "6. Penilaian Kinerja (PA)"

R="$(req "$J_ADM" GET "$PA/appraisals?page=1&page_size=25")"
expect_code "ADMTEST list PA" 200 "$R"

if [[ -n "$APPR_EMP_ID" ]]; then
    R="$(req "$J_ADM" GET "$PA/appraisals/form-items?employee_id=$APPR_EMP_ID")"
    expect_code "ADMTEST form-items PA (employee=$APPR_EMP_ID)" 200 "$R"
else
    skip "Form-items PA (set APPR_EMP_ID)"
fi

if [[ -n "$SELF_EMP_ID" ]]; then
    # GATEST menilai dirinya sendiri -> ditolak (SELF_APPRAISAL_FORBIDDEN)
    R="$(req "$J_GA" POST "$PA/appraisals" "{\"employee_id\":\"$SELF_EMP_ID\",\"initial_period\":\"2026-01-01\",\"ending_period\":\"2026-12-31\",\"appraisal_date\":\"2026-12-06\",\"items\":[{\"parameter_id\":\"$APPR_PARAM_ID\",\"value\":3}]}")"
    expect_code "Self-appraisal (GATEST menilai diri sendiri)" 403 "$R"
else
    skip "Self-appraisal (set SELF_EMP_ID — employee_id milik GATEST)"
fi

# HR (ADM/GA/SPVGA) tidak punya edit pada appraisal-reviews -> 403 (O2)
R="$(req "$J_ADM" POST "$PA/appraisals/$APPR_ID/review" '{"employee_opinion":"ST"}')"
expect_code "Review PA oleh ADMTEST (HR tak boleh setujui)" 403 "$R"
R="$(req "$J_GA" POST "$PA/appraisals/$APPR_ID/review" '{"employee_opinion":"ST"}')"
expect_code "Review PA oleh GATEST (HR tak boleh setujui)" 403 "$R"
if [[ $HAVE_SPV -eq 1 ]]; then
    R="$(req "$J_SPV" POST "$PA/appraisals/$APPR_ID/review" '{"employee_opinion":"ST"}')"
    expect_code "Review PA oleh SPVGATEST (HR tak boleh setujui)" 403 "$R"
fi

# ── 7. File legal PA ─────────────────────────────────────────────────────────
section "7. File Legal PA"

CODE="$(upload_code "$J_GA" "$PA/appraisals/$APPR_ID/legal-file" "$TMPDIR_E2E/fake.pdf.txt" "legal.pdf")"
[[ "$CODE" == "415" ]] && pass "Upload legal-file bukan PDF valid (magic salah) -> 415" \
    || fail "Upload legal-file non-PDF -> $CODE (harapan 415)"

CODE="$(upload_code "$J_GA" "$PA/appraisals/$APPR_ID/legal-file" "$TMPDIR_E2E/fake.exe" "legal.exe")"
[[ "$CODE" == "415" ]] && pass "Upload legal-file ekstensi .exe -> 415" \
    || fail "Upload legal-file .exe -> $CODE (harapan 415)"

# ── 8. Skenario ESS (STAFF / MGR) ────────────────────────────────────────────
section "8. Skenario ESS (STAFF / MGR)"

if [[ -z "$ESS_STAFF_USER" ]]; then
    skip "ESS STAFF: belum ada user uji ber-mapping personalia.logincorporate (set ESS_STAFF_USER)"
elif login "$J_STF" "$ESS_STAFF_USER"; then
    R="$(req "$J_STF" POST "$PA/appraisals" "{\"employee_id\":\"${TARGET_EMP_ID:-E2EDUMMY}\",\"initial_period\":\"2026-01-01\",\"ending_period\":\"2026-12-31\",\"appraisal_date\":\"2026-12-06\",\"items\":[{\"parameter_id\":\"$APPR_PARAM_ID\",\"value\":3}]}")"
    expect_code "STAFF ($ESS_STAFF_USER) buat PA -> ditolak" 403 "$R"
else
    skip "Login ESS STAFF ($ESS_STAFF_USER) gagal"
fi

if [[ -z "$ESS_MGR_USER" ]]; then
    skip "ESS MGR: belum ada user uji ber-mapping logincorporate (set ESS_MGR_USER; keputusan O7 belum final)"
elif login "$J_MGR" "$ESS_MGR_USER"; then
    R="$(req "$J_MGR" GET "$PA/appraisals?page=1&page_size=25")"
    expect_code "MGR ($ESS_MGR_USER) list PA (scope bawahan)" 200 "$R"
else
    skip "Login ESS MGR ($ESS_MGR_USER) gagal"
fi

# ── Summary ──────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}Hasil: ${GREEN}${N_PASS} pass${NC}, ${RED}${N_FAIL} fail${NC}, ${YELLOW}${N_SKIP} skip${NC}"
if [[ $N_FAIL -gt 0 ]]; then
    echo -e "${RED}${BOLD}E2E HR Kinerja GAGAL${NC}"
    exit 1
fi
echo -e "${GREEN}${BOLD}E2E HR Kinerja passed (skip = prasyarat data/user belum tersedia)${NC}"
exit 0
