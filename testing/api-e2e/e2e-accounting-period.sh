#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Periode Akuntansi tahap 2 — Buat Tahun + Tandai Hari Libur/Kerja (maker-checker)
# Portal: zakat
# Spesifikasi: docs/todos/2026-12-08-001-periode-akuntansi-tahap2/specs.md
# Usage:
#   MAKER_USER=RAIS CHECKER_USER=SPVACCTEST NOMENU_USER=HADI \
#   E2E_PASS=<password-dev> bash testing/api-e2e/e2e-accounting-period.sh
#
# Env WAJIB (tanpa default; kosong → exit 2). Password HANYA dari env — tidak ditulis/dicetak di script:
#   MAKER_USER   / MAKER_PASS     ACC/KEU; branch_access='all' ATAU primary_branch='001'   (contoh dev: RAIS)
#   CHECKER_USER / CHECKER_PASS   approver SPVACC/ADM (ADM hanya approver), BEDA dari maker (contoh dev: SPVACCTEST)
#   NOMENU_USER  / NOMENU_PASS    user tanpa menu Periode Akuntansi (uji MENU_DENIED)       (contoh dev: HADI)
#   *_PASS yang kosong memakai E2E_PASS (satu password dev untuk semua).
# Env OPSIONAL:
#   SINGLE_USER / SINGLE_PASS     ACC/KEU berakses cabang tunggal NON-001 (uji BRANCH_DENIED). Kosong → skip + warn.
#   BASE_URL                      default http://localhost:7000.
#                                 ⚠ Di host dev ini cookie login hanya berfungsi lewat
#                                 BASE_URL=https://isf-zakat.ekyqmp.easypanel.host (bukan localhost:7000).
#   DAY_DATE                      hari kerja masa depan TANPA jurnal yang dipakai uji Tandai Hari (YYYY-MM-DD).
#                                 Kosong → dicari otomatis (>= hari aktif + DAY_OFFSET_DAYS, maks 8 kandidat).
#   DAY_OFFSET_DAYS               default 30.
#   E2E_ALLOW_CREATE_YEAR=1       approve Buat Tahun — PERMANEN di DB dev (belum ada fitur hapus tahun).
#                                 Default: alur Buat Tahun berhenti di TOLAK.
# Idempotensi: hari uji dikembalikan menjadi hari kerja (+ keterangan asal) dan semua submission PENDING
#   buatan script ditolak di trap EXIT. Perlu: curl, jq.
# Prasyarat: seed menu + entity_config tahap 2 sudah di-apply di DB dev; user logout/login setelah seed.
# Catatan: sengaja TANPA `set -e` — kegagalan dihitung (FAILS) agar cleanup tetap jalan.

set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
DEFAULT_PASS="${E2E_PASS:-}"
MAKER_USER="${MAKER_USER:-}"; MAKER_PASS="${MAKER_PASS:-$DEFAULT_PASS}"
CHECKER_USER="${CHECKER_USER:-}"; CHECKER_PASS="${CHECKER_PASS:-$DEFAULT_PASS}"
NOMENU_USER="${NOMENU_USER:-}"; NOMENU_PASS="${NOMENU_PASS:-$DEFAULT_PASS}"
SINGLE_USER="${SINGLE_USER:-}"; SINGLE_PASS="${SINGLE_PASS:-$DEFAULT_PASS}"
ALLOW_YEAR="${E2E_ALLOW_CREATE_YEAR:-0}"
DAY_OFFSET_DAYS="${DAY_OFFSET_DAYS:-30}"
DAY_DATE="${DAY_DATE:-}"
AP="$BASE_URL/api/finance/master/accounting-period"
AUTHZ="$BASE_URL/api/finance/monitoring/authorization"

for v in MAKER_USER MAKER_PASS CHECKER_USER CHECKER_PASS NOMENU_USER NOMENU_PASS; do
  [ -n "${!v}" ] || { echo "ERROR: env $v wajib diisi (password: *_PASS atau E2E_PASS)" >&2; exit 2; }
done
[ "$MAKER_USER" != "$CHECKER_USER" ] || { echo "ERROR: MAKER_USER dan CHECKER_USER harus berbeda" >&2; exit 2; }
command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }

MAKER_CK="$(mktemp)"; CHECKER_CK="$(mktemp)"; NOMENU_CK="$(mktemp)"; SINGLE_CK="$(mktemp)"
CLEAN_IDS=()          # submission PENDING buatan script → ditolak di trap
DAY_DIRTY=0           # 1 = hari uji sedang berstatus libur hasil script → coba dikembalikan di trap
DAY_ORIG_DESC=""

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
FAILS=0
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; FAILS=$((FAILS+1)); }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

# req <cookie> <METHOD> <url> [json-body] → set $CODE (HTTP status) dan $BODY. Body lewat stdin (tidak di argv).
req() {
  local ck="$1" method="$2" url="$3" data="${4:-}" out
  if [ -n "$data" ]; then
    out=$(printf '%s' "$data" | curl -s -b "$ck" -X "$method" -H "Content-Type: application/json" -d @- -w '\n%{http_code}' "$url")
  else
    out=$(curl -s -b "$ck" -X "$method" -w '\n%{http_code}' "$url")
  fi
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
expect() { # expect <status-regex> <label>
  [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — dapat HTTP $CODE: $(echo "$BODY" | head -c 200)"
}
login() { # login <cookie> <user> <pass> → cetak HTTP status; kredensial lewat env+stdin, bukan argv
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BASE_URL/api/auth/login" \
        -H "Content-Type: application/json" -d @-
}
sub_id() { echo "$BODY" | jq -r '(.data.submission_id // .data.data.submission_id) // empty'; }
sub_status() { echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty'; }

# wait_status <submission_id> <STATUS> [timeout_s] — poll status submission (approver). Bila approver tidak
# boleh GET submission, fallback: submission hilang dari /pending (maker) dianggap selesai.
wait_status() {
  local id="$1" want="$2" t="${3:-45}" i=0 st=""
  while [ "$i" -lt "$t" ]; do
    req "$CHECKER_CK" GET "$AUTHZ/submission/$id"
    if [ "$CODE" = "200" ]; then
      st=$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')
      [ "$st" = "$want" ] && return 0
      [ "$st" = "REJECTED" ] && return 1
    else
      req "$MAKER_CK" GET "$AP/pending"
      if [ "$CODE" = "200" ] && ! echo "$BODY" | jq -e --argjson id "$id" '.data[]|select(.submission_id==$id)' >/dev/null; then
        [ "$want" = "AUTHORIZED" ] && return 0
      fi
    fi
    sleep 1; i=$((i+1))
  done
  return 1
}

# get_day <YYYY-MM-DD> → set $DAY_JSON (objek hari) atau kosong. Mencari bulan lewat periods (start/end_date).
get_day() {
  local d="$1" y="${1:0:4}" p
  DAY_JSON=""
  req "$MAKER_CK" GET "$AP/years/$y/periods"; [ "$CODE" = "200" ] || return 1
  p=$(echo "$BODY" | jq -r --arg d "$d" '[.data[]|select(.start_date<=$d and .end_date>=$d)|.period][0] // empty')
  [ -n "$p" ] || return 1
  req "$MAKER_CK" GET "$AP/years/$y/periods/$p/days"; [ "$CODE" = "200" ] || return 1
  DAY_JSON=$(echo "$BODY" | jq -c --arg d "$d" '[.data[]|select(.date==$d)][0] // empty')
  [ -n "$DAY_JSON" ]
}

cleanup() {
  local id
  # 1) hari uji masih libur hasil script → kembalikan (maker submit, checker approve)
  if [ "$DAY_DIRTY" = "1" ] && [ -n "$DAY_DATE" ]; then
    local body='{"is_workday":true}'
    [ -n "$DAY_ORIG_DESC" ] && body=$(jq -nc --arg d "$DAY_ORIG_DESC" '{is_workday:true,description:$d}')
    req "$MAKER_CK" PATCH "$AP/days/$DAY_DATE" "$body"
    id=$(sub_id)
    if [ -n "$id" ] && [[ "$CODE" =~ ^(200|201|202)$ ]]; then
      req "$CHECKER_CK" POST "$AUTHZ/submission/$id/approve" '{}'
      wait_status "$id" AUTHORIZED 45 && echo "  cleanup: $DAY_DATE dikembalikan jadi hari kerja" \
        || echo "  cleanup: GAGAL mengembalikan $DAY_DATE — periksa manual (submission $id)" >&2
    else
      echo "  cleanup: GAGAL submit balik $DAY_DATE (HTTP $CODE) — periksa manual" >&2
    fi
  fi
  # 2) tolak semua submission PENDING buatan script (error diabaikan: sudah diputuskan/tidak ada)
  for id in "${CLEAN_IDS[@]:-}"; do
    [ -n "$id" ] || continue
    req "$CHECKER_CK" GET "$AUTHZ/submission/$id"
    if [ "$CODE" = "200" ] && [ "$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')" = "PENDING" ]; then
      req "$CHECKER_CK" POST "$AUTHZ/submission/$id/reject" '{"notes":"E2E cleanup"}'
      echo "  cleanup: submission $id ditolak (HTTP $CODE)"
    fi
  done
  rm -f "$MAKER_CK" "$CHECKER_CK" "$NOMENU_CK" "$SINGLE_CK"
}
trap cleanup EXIT

# ── 1. Login ────────────────────────────────────────────────────────────────
section "Login (BASE_URL=$BASE_URL)"
[ "$(login "$MAKER_CK" "$MAKER_USER" "$MAKER_PASS")" = "200" ] && pass "maker login ($MAKER_USER)" || { fail "maker login gagal"; exit 1; }
[ "$(login "$CHECKER_CK" "$CHECKER_USER" "$CHECKER_PASS")" = "200" ] && pass "checker login ($CHECKER_USER)" || { fail "checker login gagal"; exit 1; }
[ "$(login "$NOMENU_CK" "$NOMENU_USER" "$NOMENU_PASS")" = "200" ] && pass "no-menu login ($NOMENU_USER)" || { fail "no-menu login gagal"; exit 1; }
HAVE_SINGLE=0
if [ -n "$SINGLE_USER" ] && [ -n "$SINGLE_PASS" ]; then
  [ "$(login "$SINGLE_CK" "$SINGLE_USER" "$SINGLE_PASS")" = "200" ] && { pass "single-branch login ($SINGLE_USER)"; HAVE_SINGLE=1; } || fail "single-branch login gagal"
else
  warn "SINGLE_USER kosong → uji BRANCH_DENIED cabang non-001 dilewati"
fi

# ── 2. Baca: overview, next-year, pending ───────────────────────────────────
section "Baca (overview, next-year, pending)"
req "$MAKER_CK" GET "$AP/"; expect 200 "overview"
ACTIVE_DATE=$(echo "$BODY" | jq -r '.data.active.active_date // empty')
MAX_YEAR=$(echo "$BODY" | jq -r '[.data.years[].year|tonumber]|max // empty')
[ -n "$ACTIVE_DATE" ] && [ -n "$MAX_YEAR" ] || { fail "overview tidak memuat active_date/years"; exit 1; }
echo "  hari aktif: $ACTIVE_DATE, tahun terakhir: $MAX_YEAR"
OVERVIEW="$BODY"
req "$MAKER_CK" GET "$AP/next-year"; expect 200 "next-year"
NEXT_YEAR=$(echo "$BODY" | jq -r '.data.year')
[ "$NEXT_YEAR" = "$((MAX_YEAR+1))" ] && pass "next-year = max+1 ($NEXT_YEAR)" || fail "next-year $NEXT_YEAR ≠ max+1 ($((MAX_YEAR+1)))"
req "$MAKER_CK" GET "$AP/pending"; expect 200 "pending"
req "$CHECKER_CK" GET "$AP/"; expect 200 "approver (SPVACC) boleh baca halaman"

# ── 3. Negatif akses ────────────────────────────────────────────────────────
section "Negatif: akses & validasi"
Y_BODY=$(jq -nc --argjson y "$NEXT_YEAR" '{year:$y,description:"E2E",holiday_dates:[]}')
req "$NOMENU_CK" GET "$AP/"; expect 403 "user tanpa menu ditolak baca (MENU_DENIED)"
[ "$(echo "$BODY" | jq -r '.error.code // empty')" = "MENU_DENIED" ] && pass "kode error MENU_DENIED" || fail "kode error bukan MENU_DENIED"
req "$NOMENU_CK" POST "$AP/years" "$Y_BODY"; expect 403 "user tanpa menu ditolak submit tahun"
req "$NOMENU_CK" PATCH "$AP/days/${ACTIVE_DATE}" '{"is_workday":false}'; expect 403 "user tanpa menu ditolak tandai hari"
req "$CHECKER_CK" POST "$AP/years" "$Y_BODY"; expect 403 "approver tanpa sub-key create_year ditolak (bukan maker)"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" '{year:$y,inputer_id:"X"}')"; expect 422 "field asing ditolak (extra=forbid)"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" '{year:$y,branch_code:"999"}')"; expect 422 "branch_code dari klien ditolak"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$((NEXT_YEAR+1))" '{year:$y}')"; expect 422 "tahun bukan max+1 ditolak"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$MAX_YEAR" '{year:$y}')"; expect 422 "tahun yang sudah ada ditolak"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" '{year:$y,holiday_dates:["bukan-tanggal"]}')"; expect 422 "format tanggal libur salah ditolak"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" --argjson o "$MAX_YEAR" '{year:$y,holiday_dates:["\($o)-01-01"]}')"; expect 422 "tanggal libur di luar tahun ditolak"
req "$MAKER_CK" PATCH "$AP/days/$ACTIVE_DATE" '{"is_workday":false}'; expect 422 "hari aktif tidak boleh diubah"
req "$MAKER_CK" PATCH "$AP/days/$(date -d "$ACTIVE_DATE - 1 day" +%F)" '{"is_workday":false}'; expect 422 "hari lampau tidak boleh diubah"
req "$MAKER_CK" PATCH "$AP/days/$(date -d "$ACTIVE_DATE + 1 day" +%F)" '{"is_workday":false,"x":1}'; expect 422 "field asing pada tandai hari ditolak"
req "$MAKER_CK" PATCH "$AP/days/$(date -d "$ACTIVE_DATE + 1 day" +%F)" '{"is_workday":false,"description":""}'; expect 422 "keterangan kosong ditolak"
req "$MAKER_CK" PATCH "$AP/days/2026-13-45" '{"is_workday":false}'; expect 422 "tanggal tidak valid ditolak"
# jalur generik tidak boleh menjadi celah (user tanpa menu / tanpa hak maker)
req "$NOMENU_CK" POST "$AUTHZ/save-and-submit/" \
  "$(jq -nc --argjson y "$NEXT_YEAR" '{entity_type:"accounting_year_create",module:"keuangan",payload:{action:"create",year:$y}}')"
expect 403 "jalur generik save-and-submit ditolak untuk user tanpa menu"
if [ "$HAVE_SINGLE" = "1" ]; then
  req "$SINGLE_CK" GET "$AP/next-year"; expect 200 "single-branch boleh baca next-year"
  req "$SINGLE_CK" POST "$AP/years" "$Y_BODY"; expect 403 "single-branch non-001 ditolak submit tahun (BRANCH_DENIED)"
  req "$SINGLE_CK" PATCH "$AP/days/$(date -d "$ACTIVE_DATE + 1 day" +%F)" '{"is_workday":false}'; expect 403 "single-branch non-001 ditolak tandai hari"
  req "$SINGLE_CK" POST "$AUTHZ/save-and-submit/" \
    "$(jq -nc --argjson y "$NEXT_YEAR" '{entity_type:"accounting_year_create",module:"keuangan",payload:{action:"create",year:$y}}')"
  expect 403 "jalur generik save-and-submit juga ditolak untuk single-branch non-001"
fi

# ── 4. Buat Tahun: submit → hold → self-approve → (tolak | approve) ─────────
section "Buat Tahun $NEXT_YEAR"
HOL1="${NEXT_YEAR}-01-01"; HOL2="${NEXT_YEAR}-03-31"
req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" --arg a "$HOL1" --arg b "$HOL2" \
  '{year:$y,description:"E2E tahap 2",holiday_dates:[$a,$b]}')"
expect "200|201|202" "submit buat tahun $NEXT_YEAR"
YEAR_SUB=$(sub_id)
[ -n "$YEAR_SUB" ] && CLEAN_IDS+=("$YEAR_SUB")
[ "$(sub_status)" = "PENDING" ] && pass "status PENDING (tidak auto-AUTHORIZED)" || fail "status bukan PENDING"
[ "$(echo "$BODY" | jq -r 'if (.data | has("bypassed_auth")) then .data.bypassed_auth else .data.data.bypassed_auth end')" = "false" ] && pass "bypassed_auth=false" || fail "bypassed_auth bukan false"
[ -n "$YEAR_SUB" ] || { fail "submission_id kosong"; exit 1; }

req "$MAKER_CK" POST "$AP/years" "$Y_BODY"; expect 409 "submit kedua ditolak (hold)"
req "$MAKER_CK" GET "$AP/pending"
echo "$BODY" | jq -e --argjson id "$YEAR_SUB" '.data[]|select(.submission_id==$id and .entity_type=="accounting_year_create")' >/dev/null \
  && pass "pending memuat submission tahun" || fail "pending tidak memuat submission"
req "$MAKER_CK" GET "$AP/next-year"
[ "$(echo "$BODY" | jq -r '.data.pending_submission_id // empty')" = "$YEAR_SUB" ] && pass "next-year.pending_submission_id terisi" || fail "pending_submission_id tidak terisi"
req "$MAKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/approve" '{}'; expect 403 "maker tidak boleh approve submission sendiri"

if [ "$ALLOW_YEAR" = "1" ]; then
  warn "E2E_ALLOW_CREATE_YEAR=1 → tahun $NEXT_YEAR dibuat PERMANEN di DB dev"
  req "$CHECKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/approve" '{}'; expect "200|202" "approver menyetujui"
  [ "$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')" = "PROCESSING" ] && pass "approve langsung PROCESSING" || warn "respons approve bukan PROCESSING"
  if wait_status "$YEAR_SUB" AUTHORIZED 60; then
    pass "AUTHORIZED"
    req "$MAKER_CK" GET "$AP/years/$NEXT_YEAR/periods"; expect 200 "periods tahun baru"
    [ "$(echo "$BODY" | jq '.data|length')" = "12" ] && pass "12 bulan" || fail "jumlah bulan ≠ 12"
    [ "$(echo "$BODY" | jq '[.data[]|select(.is_last_period)]|length')" = "1" ] && \
    [ "$(echo "$BODY" | jq -r '.data[]|select(.is_last_period)|.period')" = "12" ] && pass "hanya bulan 12 is_last_period" || fail "is_last_period salah"
    TOTAL=$(echo "$BODY" | jq '[.data[].day_count]|add'); HOLS=$(echo "$BODY" | jq '[.data[]|(.day_count-.workday_count)]|add')
    { [ "$TOTAL" = "365" ] || [ "$TOTAL" = "366" ]; } && pass "total hari $TOTAL" || fail "total hari $TOTAL"
    [ "$HOLS" = "2" ] && pass "2 hari libur sesuai daftar" || fail "hari libur $HOLS ≠ 2"
    get_day "$HOL1" && [ "$(echo "$DAY_JSON" | jq -r '.is_workday')" = "false" ] && pass "$HOL1 libur" || fail "$HOL1 bukan libur"
    get_day "${NEXT_YEAR}-01-02" && [ "$(echo "$DAY_JSON" | jq -r '.is_workday')" = "true" ] && pass "${NEXT_YEAR}-01-02 hari kerja" || fail "${NEXT_YEAR}-01-02 bukan hari kerja"
    req "$MAKER_CK" POST "$AP/years" "$(jq -nc --argjson y "$NEXT_YEAR" '{year:$y}')"; expect 422 "submit ulang tahun yang sama ditolak"
  else
    fail "tidak AUTHORIZED dalam 60 dtk"
  fi
else
  req "$CHECKER_CK" POST "$AUTHZ/submission/$YEAR_SUB/reject" '{"notes":"E2E: dibatalkan (mode aman)"}'
  expect "200|202" "approver menolak (mode aman, tahun tidak dibuat)"
  req "$CHECKER_CK" GET "$AP/years/$NEXT_YEAR/periods"; expect 404 "tahun $NEXT_YEAR tidak terbentuk"
  req "$MAKER_CK" GET "$AP/pending"
  echo "$BODY" | jq -e --argjson id "$YEAR_SUB" '.data[]|select(.submission_id==$id)' >/dev/null \
    && fail "submission tahun masih di pending setelah ditolak" || pass "submission ditolak hilang dari pending"
  warn "approve Buat Tahun dilewati — set E2E_ALLOW_CREATE_YEAR=1 untuk menguji (PERMANEN)"
fi

# ── 5. Tandai hari libur/kerja (reversibel) ─────────────────────────────────
section "Tandai hari"

# Pilih hari kerja masa depan tanpa jurnal. DAY_DATE dari env, atau cari kandidat dan coba submit sampai lolos.
find_candidates() { # cetak tanggal hari kerja berstatus O >= hari aktif + offset, urut naik
  local threshold y p
  threshold=$(date -d "$ACTIVE_DATE + $DAY_OFFSET_DAYS days" +%F)
  for y in $(echo "$OVERVIEW" | jq -r '.data.years[].year' | sort -n); do
    [ "$y" -ge "${ACTIVE_DATE:0:4}" ] || continue
    req "$MAKER_CK" GET "$AP/years/$y/periods"; [ "$CODE" = "200" ] || continue
    for p in $(echo "$BODY" | jq -r --arg t "$threshold" '.data[]|select(.end_date>=$t)|.period'); do
      req "$MAKER_CK" GET "$AP/years/$y/periods/$p/days"; [ "$CODE" = "200" ] || continue
      echo "$BODY" | jq -r --arg t "$threshold" '.data[]|select(.date>=$t and .is_workday and .status=="O")|.date'
    done
  done
}

LIBUR_DESC="E2E libur"
DAY_SUB=""
if [ -n "$DAY_DATE" ]; then
  CANDS="$DAY_DATE"
else
  CANDS=$(find_candidates | head -8)
fi
[ -n "$CANDS" ] || { fail "tidak ada hari kerja kandidat (naikkan cakupan / set DAY_DATE)"; CANDS=""; }

for cand in $CANDS; do
  get_day "$cand" || { warn "$cand tidak ada di kalender, lewati"; continue; }
  orig_desc=$(echo "$DAY_JSON" | jq -r '.description')
  req "$MAKER_CK" PATCH "$AP/days/$cand" "$(jq -nc --arg d "$LIBUR_DESC" '{is_workday:false,description:$d}')"
  if [[ "$CODE" =~ ^(200|201|202)$ ]]; then
    DAY_DATE="$cand"; DAY_ORIG_DESC="$orig_desc"; DAY_SUB=$(sub_id)
    [ -n "$DAY_SUB" ] && CLEAN_IDS+=("$DAY_SUB")
    pass "submit jadikan libur $cand (HTTP $CODE)"
    break
  elif [ "$CODE" = "422" ]; then
    warn "$cand ditolak validasi (mis. sudah ada jurnal): $(echo "$BODY" | jq -r '.error.message // .detail // empty' | head -c 120) — coba kandidat berikut"
  else
    fail "submit libur $cand — HTTP $CODE: $(echo "$BODY" | head -c 200)"; break
  fi
done

if [ -z "$DAY_SUB" ]; then
  fail "tidak ada hari yang berhasil diajukan"
else
  [ "$(sub_status)" = "PENDING" ] && pass "status PENDING" || fail "status bukan PENDING"
  req "$MAKER_CK" PATCH "$AP/days/$DAY_DATE" "$(jq -nc --arg d "$LIBUR_DESC" '{is_workday:false,description:$d}')"; expect 409 "submit kedua hari yang sama (hold)"
  req "$MAKER_CK" GET "$AP/pending"
  echo "$BODY" | jq -e --argjson id "$DAY_SUB" --arg d "$DAY_DATE" '.data[]|select(.submission_id==$id and .date==$d and .is_workday==false)' >/dev/null \
    && pass "pending memuat hari $DAY_DATE (is_workday=false)" || fail "pending tidak memuat hari"
  req "$MAKER_CK" POST "$AUTHZ/submission/$DAY_SUB/approve" '{}'; expect 403 "maker tidak boleh approve submission hari sendiri"

  # approve → PROCESSING → AUTHORIZED
  req "$CHECKER_CK" POST "$AUTHZ/submission/$DAY_SUB/approve" '{}'; expect "200|202" "approver menyetujui libur"
  DAY_DIRTY=1
  [ "$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')" = "PROCESSING" ] && pass "approve langsung PROCESSING" || warn "respons approve bukan PROCESSING"
  if wait_status "$DAY_SUB" AUTHORIZED 60; then
    pass "AUTHORIZED"
    if get_day "$DAY_DATE"; then
      [ "$(echo "$DAY_JSON" | jq -r '.is_workday')" = "false" ] && pass "$DAY_DATE is_workday=false" || fail "$DAY_DATE masih hari kerja"
      [ "$(echo "$DAY_JSON" | jq -r '.status')" = "C" ] && pass "status hari = C" || fail "status hari = $(echo "$DAY_JSON" | jq -r '.status') (harapan C)"
      [ "$(echo "$DAY_JSON" | jq -r '.description')" = "$LIBUR_DESC" ] && pass "keterangan hari tersimpan" || fail "keterangan hari tidak sesuai"
    else
      fail "hari $DAY_DATE tidak ditemukan setelah approve"
    fi
  else
    fail "libur tidak AUTHORIZED dalam 60 dtk (cleanup akan tetap mencoba)"
    DAY_DIRTY=0   # tidak pasti berubah; hindari submit balik yang bisa ditolak 'Tidak ada perubahan'
  fi

  # Kembalikan ke hari kerja + keterangan asal → data dev pulih
  if [ "$DAY_DIRTY" = "1" ]; then
    if [ -n "$DAY_ORIG_DESC" ]; then BACK=$(jq -nc --arg d "$DAY_ORIG_DESC" '{is_workday:true,description:$d}'); else BACK='{"is_workday":true}'; fi
    req "$MAKER_CK" PATCH "$AP/days/$DAY_DATE" "$BACK"; expect "200|201|202" "submit kembalikan hari kerja"
    BACK_SUB=$(sub_id)
    if [ -n "$BACK_SUB" ]; then
      CLEAN_IDS+=("$BACK_SUB")
      req "$CHECKER_CK" POST "$AUTHZ/submission/$BACK_SUB/approve" '{}'; expect "200|202" "approve kembali kerja"
      if wait_status "$BACK_SUB" AUTHORIZED 60; then
        pass "AUTHORIZED"
        DAY_DIRTY=0
        if get_day "$DAY_DATE"; then
          [ "$(echo "$DAY_JSON" | jq -r '.is_workday')" = "true" ] && [ "$(echo "$DAY_JSON" | jq -r '.status')" = "O" ] \
            && pass "hari pulih: is_workday=true status=O" || fail "hari belum pulih: $DAY_JSON"
          [ "$(echo "$DAY_JSON" | jq -r '.description')" = "$DAY_ORIG_DESC" ] && pass "keterangan asal pulih" \
            || warn "keterangan asal tidak pulih (asal kosong tidak bisa dikirim: '' ditolak)"
        fi
      else
        fail "kembali-kerja tidak AUTHORIZED dalam 60 dtk"
      fi
    fi
  fi
fi

# ── Ringkasan ───────────────────────────────────────────────────────────────
section "Ringkasan"
if [ "$FAILS" -eq 0 ]; then echo -e "${GREEN}SEMUA CEK LULUS${NC}"; exit 0; fi
echo -e "${RED}$FAILS cek GAGAL${NC}"; exit 1
