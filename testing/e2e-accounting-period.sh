#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
# E2E (TEMPLATE) — Periode Akuntansi tahap 2: Buat Tahun + Tandai Hari Libur/Kerja (maker-checker), Portal Zakat.
# Spesifikasi: docs/todos/2026-12-08-001-periode-akuntansi-tahap2/specs.md
# nuwis-test-gen akan melengkapi bagian bertanda TODO.
#
# Env WAJIB (tanpa default; kosong → exit 2). Jangan menulis password di script:
#   MAKER_USER/MAKER_PASS     ACC/KEU, branch_access='all'
#   CHECKER_USER/CHECKER_PASS SPVACC/ADM, BEDA user dari maker
#   SINGLE_USER/SINGLE_PASS   ACC/KEU berakses cabang tunggal (uji BRANCH_DENIED)
# Env opsional:
#   BASE_URL (default http://localhost:7000)
#   E2E_ALLOW_CREATE_YEAR=1   jalankan approve Buat Tahun — PERMANEN di DB dev (belum ada fitur hapus tahun).
#                             Default: alur Buat Tahun berhenti di TOLAK.
#   DAY_OFFSET_DAYS (default 30) hari target = hari aktif + offset (harus dalam tahun yang sudah ada)
# Perlu: curl, jq.
# Prasyarat: seed menu + entity_config tahap 2 sudah di-apply di DB dev; user logout/login setelah seed.

set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
MAKER_USER="${MAKER_USER:-}"; MAKER_PASS="${MAKER_PASS:-}"
CHECKER_USER="${CHECKER_USER:-}"; CHECKER_PASS="${CHECKER_PASS:-}"
SINGLE_USER="${SINGLE_USER:-}"; SINGLE_PASS="${SINGLE_PASS:-}"
ALLOW_YEAR="${E2E_ALLOW_CREATE_YEAR:-0}"
DAY_OFFSET_DAYS="${DAY_OFFSET_DAYS:-30}"
AP="$BASE_URL/api/finance/master/accounting-period"
AUTHZ="$BASE_URL/api/finance/monitoring/authorization"

for v in MAKER_USER MAKER_PASS CHECKER_USER CHECKER_PASS SINGLE_USER SINGLE_PASS; do
  [ -n "${!v}" ] || { echo "ERROR: env $v wajib diisi" >&2; exit 2; }
done
[ "$MAKER_USER" != "$CHECKER_USER" ] || { echo "ERROR: MAKER_USER dan CHECKER_USER harus berbeda" >&2; exit 2; }
command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }

MAKER_CK="$(mktemp)"; CHECKER_CK="$(mktemp)"; SINGLE_CK="$(mktemp)"
trap 'rm -f "$MAKER_CK" "$CHECKER_CK" "$SINGLE_CK"' EXIT

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
FAILS=0
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; FAILS=$((FAILS+1)); }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

# req <cookie> <METHOD> <url> [json-body] → set $CODE (HTTP status) dan $BODY
req() {
  local ck="$1" method="$2" url="$3" data="${4:-}" out
  if [ -n "$data" ]; then
    out=$(curl -s -b "$ck" -X "$method" -H "Content-Type: application/json" -d "$data" -w '\n%{http_code}' "$url")
  else
    out=$(curl -s -b "$ck" -X "$method" -w '\n%{http_code}' "$url")
  fi
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
expect() { # expect <status-regex> <label>
  [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — dapat HTTP $CODE: $(echo "$BODY" | head -c 200)"
}
login() { # login <cookie> <user> <pass>
  curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BASE_URL/api/auth/login" \
    -H "Content-Type: application/json" \
    -d "$(jq -n --arg u "$2" --arg p "$3" '{username:$u,password:$p}')"
}
wait_status() { # wait_status <submission_id> <STATUS> [timeout_s]
  local id="$1" want="$2" t="${3:-30}" i=0 st=""
  while [ "$i" -lt "$t" ]; do
    req "$CHECKER_CK" GET "$AUTHZ/submission/$id"
    st=$(echo "$BODY" | jq -r '.data.status // empty')
    [ "$st" = "$want" ] && return 0
    sleep 1; i=$((i+1))
  done
  return 1
}

# ── 1. Login ────────────────────────────────────────────────────────────────
section "Login"
[ "$(login "$MAKER_CK" "$MAKER_USER" "$MAKER_PASS")" = "200" ] && pass "maker login" || { fail "maker login gagal"; exit 1; }
[ "$(login "$CHECKER_CK" "$CHECKER_USER" "$CHECKER_PASS")" = "200" ] && pass "checker login" || { fail "checker login gagal"; exit 1; }
[ "$(login "$SINGLE_CK" "$SINGLE_USER" "$SINGLE_PASS")" = "200" ] && pass "single-branch login" || { fail "single-branch login gagal"; exit 1; }

# ── 2. Baca: overview, next-year, pending ───────────────────────────────────
section "Baca (next-year, pending)"
req "$MAKER_CK" GET "$AP/"; expect 200 "overview"
ACTIVE_DATE=$(echo "$BODY" | jq -r '.data.active.active_date')
MAX_YEAR=$(echo "$BODY" | jq -r '[.data.years[].year|tonumber]|max')
req "$MAKER_CK" GET "$AP/next-year"; expect 200 "next-year"
NEXT_YEAR=$(echo "$BODY" | jq -r '.data.year')
[ "$NEXT_YEAR" = "$((MAX_YEAR+1))" ] && pass "next-year = max+1 ($NEXT_YEAR)" || fail "next-year $NEXT_YEAR ≠ max+1 ($((MAX_YEAR+1)))"
req "$MAKER_CK" GET "$AP/pending"; expect 200 "pending"
req "$SINGLE_CK" GET "$AP/next-year"; expect 200 "single-branch boleh baca next-year"

# ── 3. Negatif akses ────────────────────────────────────────────────────────
section "Negatif: akses"
Y_BODY=$(jq -n --argjson y "$NEXT_YEAR" '{year:$y,description:"E2E",holiday_dates:[]}')
req "$SINGLE_CK" POST "$AP/years" "$Y_BODY"; expect 403 "single-branch ditolak submit tahun (BRANCH_DENIED)"
req "$CHECKER_CK" POST "$AP/years" "$Y_BODY"; expect 403 "approver tanpa sub-key create_year ditolak (MENU_DENIED)"
req "$MAKER_CK" POST "$AP/years" '{"year":'"$NEXT_YEAR"',"inputer_id":"X"}'; expect 422 "field asing ditolak (extra=forbid)"
req "$MAKER_CK" POST "$AP/years" "$(jq -n --argjson y "$((NEXT_YEAR+1))" '{year:$y}')"; expect "422" "tahun bukan max+1 ditolak"
# jalur generik tidak boleh menjadi celah branch_access
req "$SINGLE_CK" POST "$AUTHZ/save-and-submit/" \
  "$(jq -n --argjson y "$NEXT_YEAR" '{entity_type:"accounting_year_create",module:"finance",payload:{action:"create",year:$y}}')"
expect 403 "jalur generik save-and-submit juga ditolak untuk single-branch"

# ── 4. Buat Tahun: submit → hold → self-approve → (tolak | approve) ─────────
section "Buat Tahun"
HOL1="${NEXT_YEAR}-01-01"; HOL2="${NEXT_YEAR}-03-31"
req "$MAKER_CK" POST "$AP/years" "$(jq -n --argjson y "$NEXT_YEAR" --arg a "$HOL1" --arg b "$HOL2" \
  '{year:$y,description:"E2E tahap 2",holiday_dates:[$a,$b]}')"
expect "200|201|202" "submit buat tahun $NEXT_YEAR"
YEAR_SUB=$(echo "$BODY" | jq -r '.data.submission_id // empty')
[ "$(echo "$BODY" | jq -r '.data.status')" = "PENDING" ] && pass "status PENDING" || fail "status bukan PENDING"
[ "$(echo "$BODY" | jq -r '.data.bypassed_auth')" = "false" ] && pass "tidak bypass otorisasi" || fail "bypassed_auth bukan false"
[ -n "$YEAR_SUB" ] || { fail "submission_id kosong"; exit 1; }

req "$MAKER_CK" POST "$AP/years" "$Y_BODY"; expect 409 "submit kedua ditolak (hold)"
req "$MAKER_CK" GET "$AP/pending"
echo "$BODY" | jq -e --argjson id "$YEAR_SUB" '.data[]|select(.submission_id==$id)' >/dev/null \
  && pass "pending memuat submission tahun" || fail "pending tidak memuat submission"
req "$MAKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/approve" '{}'; expect 403 "maker tidak boleh approve submission sendiri"

if [ "$ALLOW_YEAR" = "1" ]; then
  warn "E2E_ALLOW_CREATE_YEAR=1 → tahun $NEXT_YEAR akan dibuat PERMANEN di DB dev"
  req "$CHECKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/approve" '{}'; expect "200|202" "approver menyetujui"
  wait_status "$YEAR_SUB" AUTHORIZED 30 && pass "AUTHORIZED" || fail "tidak AUTHORIZED dalam 30 dtk"
  # TODO(nuwis-test-gen): verifikasi hasil
  #   - GET $AP/years/$NEXT_YEAR/periods → 12 bulan, bulan 12 is_last_period=true, nama "Januari $NEXT_YEAR"
  #   - total hari = 365/366 (jumlahkan day_count), hari libur = 2 (day_count - workday_count)
  #   - GET $AP/years/$NEXT_YEAR/periods/1/days → 1 Jan: is_workday=false status=C; 2 Jan: true/O
  #   - budget period tahun ada 12 anak, periodvalue 1..12 (endpoint Periode Anggaran: GET /api/finance/budget/parameter/periods — cek path BFF)
  #   - submit ulang tahun yang sama → 422 (sudah ada)
else
  req "$CHECKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/reject" '{"notes":"E2E: dibatalkan (mode aman)"}'
  expect "200|202" "approver menolak (mode aman, tahun tidak dibuat)"
  req "$CHECKER_CK" GET "$AP/years/$NEXT_YEAR/periods"; expect 404 "tahun $NEXT_YEAR tidak terbentuk"
  warn "approve Buat Tahun dilewati — set E2E_ALLOW_CREATE_YEAR=1 untuk menguji (PERMANEN)"
fi

# ── 5. Tandai hari libur/kerja (reversibel) ─────────────────────────────────
section "Tandai hari"
DAY=$(date -d "$ACTIVE_DATE + $DAY_OFFSET_DAYS days" +%F)
req "$MAKER_CK" PATCH "$AP/days/$ACTIVE_DATE" '{"is_workday":false}'; expect 422 "hari aktif tidak boleh diubah"
req "$MAKER_CK" PATCH "$AP/days/$(date -d "$ACTIVE_DATE - 1 day" +%F)" '{"is_workday":false}'; expect 422 "hari lampau tidak boleh diubah"
req "$SINGLE_CK" PATCH "$AP/days/$DAY" '{"is_workday":false}'; expect 403 "single-branch ditolak ubah hari"
req "$MAKER_CK" PATCH "$AP/days/$DAY" '{"is_workday":false,"description":"E2E libur"}'
expect "200|201|202" "submit jadikan libur $DAY"
DAY_SUB=$(echo "$BODY" | jq -r '.data.submission_id // empty')
[ "$(echo "$BODY" | jq -r '.data.status')" = "PENDING" ] && pass "status PENDING" || fail "status bukan PENDING"
req "$MAKER_CK" PATCH "$AP/days/$DAY" '{"is_workday":false,"description":"E2E libur"}'; expect 409 "submit kedua hari yang sama (hold)"
if [ -n "$DAY_SUB" ]; then
  req "$CHECKER_CK" POST "$AUTHZ/submission/$DAY_SUB/approve" '{}'; expect "200|202" "approve libur"
  wait_status "$DAY_SUB" AUTHORIZED 30 && pass "AUTHORIZED" || fail "tidak AUTHORIZED"
  # TODO(nuwis-test-gen): GET days bulan terkait → $DAY is_workday=false status=C, deskripsi "E2E libur"
  #   TODO: kasus T→F ditolak bila ada jurnal pada tanggal itu (butuh tanggal berjurnal masa depan — mungkin hanya di pytest)
  # Kembalikan ke hari kerja (cleanup reversibel)
  req "$MAKER_CK" PATCH "$AP/days/$DAY" '{"is_workday":true}'; expect "200|201|202" "submit kembalikan hari kerja"
  BACK_SUB=$(echo "$BODY" | jq -r '.data.submission_id // empty')
  if [ -n "$BACK_SUB" ]; then
    req "$CHECKER_CK" POST "$AUTHZ/submission/$BACK_SUB/approve" '{}'; expect "200|202" "approve kembali kerja"
    wait_status "$BACK_SUB" AUTHORIZED 30 && pass "AUTHORIZED (hari kembali kerja, status O)" || fail "tidak AUTHORIZED"
  fi
fi

# ── Ringkasan ───────────────────────────────────────────────────────────────
section "Ringkasan"
if [ "$FAILS" -eq 0 ]; then echo -e "${GREEN}SEMUA CEK LULUS${NC}"; exit 0; fi
echo -e "${RED}$FAILS cek GAGAL${NC}"; exit 1
