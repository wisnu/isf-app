#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With
# E2E Smoke Test: Parameter Organisasi & Master HR (`hr`, Grup 4)
# Portal: Zakat (BFF :7000)
# Prasyarat: seed-menu-hr-org-master.sql sudah diterapkan ke isf_auth_zakat[_dev] (lalu logout+login),
#            migrasi personalia/002 diterapkan ke mziss_laz[_dev], api-python punya volume JOBDESK_REPO_DIR.
# Kredensial via environment (JANGAN ditulis di script):
#   HR_USER / HR_PASS (atau TEST_USER / TEST_PASS) — role ADM
#   opsional: NONADM_USER / NONADM_PASS — role GA/SPVGA (uji view-only & mapping ADM-only)
# Usage: HR_USER=... HR_PASS=... bash testing/api-e2e/e2e-hr-org-master.sh

set -euo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
USERNAME="${HR_USER:-${TEST_USER:-}}"
PASSWORD="${HR_PASS:-${TEST_PASS:-}}"
if [[ -z "$USERNAME" || -z "$PASSWORD" ]]; then
  echo "HR_USER/HR_PASS (atau TEST_USER/TEST_PASS) wajib diisi di environment." >&2
  exit 1
fi

COOKIE_JAR="$(mktemp)"
COOKIE_NA="$(mktemp)"
TMP_DIR="$(mktemp -d)"
STAMP="$(date +%s)"
SUF="${STAMP: -6}"
WU_PARENT="E2EP$SUF"
WU_CHILD="E2EC$SUF"
POS="E2EJ$SUF"
SYM="E${STAMP: -4}"
ORIG_START=""
ORIG_END=""

GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'; BOLD='\033[1m'
PASS=0; FAIL=0
pass()    { echo -e "  ${GREEN}✓${NC} $1"; PASS=$((PASS + 1)); }
fail()    { echo -e "  ${RED}✗${NC} $1"; FAIL=$((FAIL + 1)); exit 1; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }
code()    { curl -s -o /dev/null -w '%{http_code}' "$@"; }
jget()    { python3 -c "import sys,json; d=json.load(sys.stdin); print(d$1)" 2>/dev/null || echo ""; }
expect()  { [[ "$1" == "$2" ]] && pass "$3 -> $1" || fail "$3: diharapkan $2, dapat $1"; }

JSON_H=(-H "Content-Type: application/json")
M="$BFF_URL/api/hr/master"
P="$BFF_URL/api/hr/parameter"

cleanup() {
  set +e
  curl -s -b "$COOKIE_JAR" -X DELETE "$M/work-unit-positions/$WU_CHILD/$POS" >/dev/null 2>&1
  curl -s -b "$COOKIE_JAR" -X DELETE "$P/attendance-codes/detail?symbol=$SYM" >/dev/null 2>&1
  if [[ -n "$ORIG_START" && -n "$ORIG_END" ]]; then
    curl -s -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d "{\"start_time\":\"$ORIG_START\",\"end_time\":\"$ORIG_END\"}" "$P/work-hours" >/dev/null 2>&1
  fi
  # bidang kerja/jabatan uji tidak punya DELETE (hanya nonaktif) → nonaktifkan agar tidak muncul di lookup
  for w in "$WU_CHILD" "$WU_PARENT"; do
    curl -s -b "$COOKIE_JAR" "${JSON_H[@]}" -X PATCH -d "{\"nonactive_date\":\"$(date +%F)\"}" "$M/work-units/$w/deactivate" >/dev/null 2>&1
  done
  curl -s -b "$COOKIE_JAR" "${JSON_H[@]}" -X PATCH -d "{\"nonactive_date\":\"$(date +%F)\"}" "$M/positions/$POS/deactivate" >/dev/null 2>&1
  rm -f "$COOKIE_JAR" "$COOKIE_NA"; rm -rf "$TMP_DIR"
}
trap cleanup EXIT

login() { # $1=user $2=pass $3=jar
  printf '{"username":"%s","password":"%s"}' "$1" "$2" | \
    curl -s -o /dev/null -w '%{http_code}' -c "$3" "${JSON_H[@]}" -d @- "$BFF_URL/api/auth/login"
}

# ── 1. Auth ───────────────────────────────────────────────────────────────────
section "Auth & 401 Check"
expect "$(code "$M/work-units")" 401 "Unauthenticated GET /work-units"
expect "$(code "$P/work-hours")" 401 "Unauthenticated GET /work-hours"
expect "$(login "$USERNAME" "$PASSWORD" "$COOKIE_JAR")" 200 "Login ADM"

# ── 2. Bidang Kerja ───────────────────────────────────────────────────────────
section "Bidang Kerja (work-units)"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"work_unit_id\":\"$WU_PARENT\",\"description\":\"E2E Induk $SUF\"}" "$M/work-units")" 201 "Create induk"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"work_unit_id\":\"$WU_PARENT\",\"description\":\"dup\"}" "$M/work-units")" 409 "Create duplikat ditolak"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"work_unit_id\":\"$WU_CHILD\",\"description\":\"E2E Anak $SUF\",\"parent_id\":\"$WU_PARENT\"}" "$M/work-units")" 201 "Create anak"
TOTAL=$(curl -sf -b "$COOKIE_JAR" "$M/work-units?search=$WU_CHILD&page=1&page_size=25" | jget "['data']['pagination']['total']")
[[ "$TOTAL" -ge 1 ]] && pass "List/search OK (total=$TOTAL)" || fail "List/search kosong"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d "{\"description\":\"x\",\"parent_id\":\"$WU_CHILD\"}" "$M/work-units/$WU_PARENT")" 422 "Induk melingkar ditolak"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d "{\"description\":\"x\",\"parent_id\":\"$WU_PARENT\"}" "$M/work-units/$WU_PARENT")" 422 "Induk = diri sendiri ditolak"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PATCH -d "{\"nonactive_date\":\"$(date +%F)\"}" "$M/work-units/$WU_PARENT/deactivate")" 409 "Nonaktif induk ber-anak aktif ditolak (O4)"
expect "$(code -b "$COOKIE_JAR" "$M/work-units/bad%20id")" 422 "Path param tidak valid"
D=$(curl -sf -b "$COOKIE_JAR" "$M/work-units/$WU_CHILD" | jget "['data']['parent_id']")
[[ "$D" == "$WU_PARENT" ]] && pass "Detail anak memuat induk" || fail "Detail induk salah ($D)"

# ── 3. Level Jabatan + Job Desk ───────────────────────────────────────────────
section "Level Jabatan (positions) & Job Desk"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"position_id\":\"$POS\",\"description\":\"E2E Jabatan $SUF\"}" "$M/positions")" 201 "Create jabatan"
printf '%%PDF-1.4\n%% e2e jobdesk\n' > "$TMP_DIR/ok.pdf"
printf 'MZ not a pdf' > "$TMP_DIR/fake.pdf"
printf '%%PDF-1.4\n' > "$TMP_DIR/evil.exe"
expect "$(code -b "$COOKIE_JAR" -F "file=@$TMP_DIR/ok.pdf;type=application/pdf" "$M/positions/$POS/jobdesk")" 200 "Upload PDF valid"
expect "$(code -b "$COOKIE_JAR" -F "file=@$TMP_DIR/fake.pdf;type=application/pdf" "$M/positions/$POS/jobdesk")" 415 "Upload magic bytes salah ditolak"
expect "$(code -b "$COOKIE_JAR" -F "file=@$TMP_DIR/evil.exe;type=application/pdf" "$M/positions/$POS/jobdesk")" 415 "Upload ekstensi .exe ditolak"
curl -s -b "$COOKIE_JAR" -D "$TMP_DIR/h.txt" -o "$TMP_DIR/dl.pdf" "$M/positions/$POS/jobdesk"
grep -qi '^content-disposition: attachment' "$TMP_DIR/h.txt" && pass "Download: Content-Disposition attachment" || fail "Download tanpa attachment"
grep -qi '^x-content-type-options: nosniff' "$TMP_DIR/h.txt" && pass "Download: nosniff" || fail "Download tanpa nosniff"
head -c5 "$TMP_DIR/dl.pdf" | grep -q '%PDF-' && pass "Isi download = file yang diunggah" || fail "Isi download tidak cocok"
# %2F didekode → path tak cocok route (404) atau ditolak validasi IdPath (422); keduanya aman.
TRV="$(code -b "$COOKIE_JAR" "$M/positions/..%2F..%2Fetc%2Fpasswd/jobdesk")"
[[ "$TRV" == "404" || "$TRV" == "422" ]] && pass "Traversal di path ditolak -> $TRV" || fail "Traversal di path: diharapkan 404/422, dapat $TRV"

# ── 4. Jabatan Bidang Kerja ───────────────────────────────────────────────────
section "Jabatan Bidang Kerja (work-unit-positions)"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"work_unit_id\":\"$WU_CHILD\",\"position_id\":\"$POS\"}" "$M/work-unit-positions")" 201 "Assign pasangan"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"work_unit_id\":\"$WU_CHILD\",\"position_id\":\"$POS\"}" "$M/work-unit-positions")" 409 "Assign duplikat ditolak"
expect "$(code -b "$COOKIE_JAR" -F "file=@$TMP_DIR/ok.pdf;type=application/pdf" "$M/work-unit-positions/$WU_CHILD/$POS/jobdesk")" 200 "Upload Job Desk khusus"
expect "$(code -b "$COOKIE_JAR" "$M/work-unit-positions/$WU_CHILD/$POS/jobdesk")" 200 "Download Job Desk khusus"
expect "$(code -b "$COOKIE_JAR" -X DELETE "$M/work-unit-positions/$WU_CHILD/$POS")" 200 "Hapus pasangan (belum dipakai karyawan)"

# ── 5. Jam Kerja ──────────────────────────────────────────────────────────────
section "Jam Kerja (work-hours)"
WH=$(curl -sf -b "$COOKIE_JAR" "$P/work-hours")
ORIG_START=$(echo "$WH" | jget "['data']['start_time']"); ORIG_END=$(echo "$WH" | jget "['data']['end_time']")
[[ "$ORIG_START" =~ ^[0-9]{2}:[0-9]{2}$ ]] && pass "GET jam kerja format HH:MM ($ORIG_START–$ORIG_END)" || fail "Format jam kerja salah ($ORIG_START)"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d '{"start_time":"07:30","end_time":"16:30"}' "$P/work-hours")" 200 "PUT jam kerja valid"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d '{"start_time":"17:00","end_time":"08:00"}' "$P/work-hours")" 422 "Jam pulang <= jam masuk ditolak"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d '{"start_time":"25:00","end_time":"26:00"}' "$P/work-hours")" 422 "Format jam tidak valid ditolak"

# ── 6. Kode Absensi ───────────────────────────────────────────────────────────
section "Kode Absensi (attendance-codes)"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"symbol\":\"$SYM\",\"description\":\"E2E kode\",\"attendance_status\":\"H\"}" "$P/attendance-codes")" 201 "Create kode"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d "{\"symbol\":\"$SYM\",\"description\":\"dup\",\"attendance_status\":\"H\"}" "$P/attendance-codes")" 409 "Create duplikat ditolak"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X POST -d '{"symbol":"ZZ9","description":"x","attendance_status":"Q"}' "$P/attendance-codes")" 422 "Status absensi tidak valid"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d '{"description":"E2E kode ubah","attendance_status":"I"}' "$P/attendance-codes/detail?symbol=$SYM")" 200 "Update kode"
# Kode legacy ber-karakter khusus ('*' = Bebas/Libur, dipakai ribuan baris attendance)
# harus bisa dibuka & dijaga guard hapus — dikirim sebagai query param (urlencode).
for LEG in '*' 'I/PC'; do
  ENC=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1], safe=""))' "$LEG")
  RESP=$(curl -s -b "$COOKIE_JAR" -w '\n%{http_code}' "$P/attendance-codes/detail?symbol=$ENC")
  HC=$(tail -n1 <<<"$RESP"); UC=$(head -n -1 <<<"$RESP" | jget "['data']['usage_count']")
  expect "$HC" 200 "Detail kode legacy '$LEG'"
  if [[ "${UC:-0}" -gt 0 ]]; then
    expect "$(code -b "$COOKIE_JAR" -X DELETE "$P/attendance-codes/detail?symbol=$ENC")" 409 "Hapus kode legacy terpakai ('$LEG', $UC baris) ditolak"
  fi
done
expect "$(code -b "$COOKIE_JAR" -X DELETE "$P/attendance-codes/detail?symbol=$SYM")" 200 "Hapus kode belum terpakai"

# ── 7. Pemetaan login ↔ karyawan (appadmin/users) ─────────────────────────────
section "Pemetaan karyawan (appadmin/users)"
expect "$(code -b "$COOKIE_JAR" "${JSON_H[@]}" -X PUT -d '{"employee_id":"X1"}' "$BFF_URL/api/appadmin/users/$USERNAME/employee")" 403 "Self-change ditolak (FORBIDDEN_SELF_CHANGE)"
expect "$(code -b "$COOKIE_JAR" "$BFF_URL/api/appadmin/users/lookup/employees")" 200 "Lookup karyawan aktif"

if [[ -n "${NONADM_USER:-}" && -n "${NONADM_PASS:-}" ]]; then
  section "Non-ADM (view-only & mapping ADM-only)"
  expect "$(login "$NONADM_USER" "$NONADM_PASS" "$COOKIE_NA")" 200 "Login non-ADM"
  expect "$(code -b "$COOKIE_NA" "$M/work-units")" 200 "Non-ADM boleh lihat bidang kerja"
  expect "$(code -b "$COOKIE_NA" "${JSON_H[@]}" -X POST -d '{"work_unit_id":"NOPE1","description":"x"}' "$M/work-units")" 403 "Non-ADM tidak boleh tambah bidang kerja"
  expect "$(code -b "$COOKIE_NA" "${JSON_H[@]}" -X PUT -d '{"employee_id":"X1"}' "$BFF_URL/api/appadmin/users/$USERNAME/employee")" 403 "Non-ADM tidak boleh ubah pemetaan"
fi

echo ""
echo -e "${GREEN}${BOLD}Semua E2E tests PASSED ✓ (${PASS} cek) — Fitur: Parameter Organisasi & Master HR (zakat)${NC}"
