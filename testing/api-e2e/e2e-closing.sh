#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test (TEMPLATE): Tutup Buku & BackDate (maker-checker, menu finance.closing)
# Portal: zakat
# Spesifikasi: docs/todos/2026-12-09-001-tutup-buku-backdate/specs.md
# Status: template dari nuwis-doc-gen — nuwis-test-gen melengkapi assert detail setelah P2 (api-python) + P4 (BFF) merge.
#
# Usage:
#   MAKER_USER=<SPVACC all/001> CHECKER_USER=<ADM, orang lain> NOMENU_USER=HADI \
#   E2E_PASS=<password-dev> bash testing/api-e2e/e2e-closing.sh
#
# Env WAJIB (tanpa default; kosong → exit 2). Password HANYA dari env — tidak ditulis/dicetak di script:
#   MAKER_USER   / MAKER_PASS     SPVACC; branch_access='all' ATAU primary_branch='001'
#   CHECKER_USER / CHECKER_PASS   ADM (approver), BEDA orang dari maker
#   NOMENU_USER  / NOMENU_PASS    user tanpa menu finance.closing (uji MENU_DENIED)
#   *_PASS kosong memakai E2E_PASS.
# Env OPSIONAL:
#   SPVACC2_USER / SPVACC2_PASS   SPVACC lain (bukan ADM) → uji SPVACC tidak boleh approve. Kosong → skip + warn.
#   SINGLE_USER  / SINGLE_PASS    SPVACC akses cabang tunggal non-001 (uji BRANCH_DENIED). Kosong → skip + warn.
#   BASE_URL                      default http://localhost:7000
#                                 ⚠ di host dev ini cookie login hanya jalan lewat https://isf-zakat.ekyqmp.easypanel.host
#   E2E_ALLOW_CLOSE=1             DESTRUKTIF: approve Tutup Buku 1 hari (hari aktif) lalu approve BackDate kembali ke
#                                 tanggal itu sehingga data pulih. Hanya berjalan bila status.enabled=true DAN precheck ok.
#                                 Default: alur berhenti di TOLAK (non-destruktif).
#   WAIT_SECONDS                  batas tunggu dispatcher (default 180).
# Idempotensi: semua submission PENDING buatan script ditolak di trap EXIT. Bila tutup buku sudah AUTHORIZED tetapi
#   BackDate gagal, script mencetak instruksi pemulihan manual (BackDate ke tanggal awal) — TIDAK melakukan SQL.
# Perlu: curl, jq, date (GNU). Sengaja TANPA `set -e` — kegagalan dihitung (FAILS) agar cleanup tetap jalan.

set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
DEFAULT_PASS="${E2E_PASS:-}"
MAKER_USER="${MAKER_USER:-}"; MAKER_PASS="${MAKER_PASS:-$DEFAULT_PASS}"
CHECKER_USER="${CHECKER_USER:-}"; CHECKER_PASS="${CHECKER_PASS:-$DEFAULT_PASS}"
NOMENU_USER="${NOMENU_USER:-}"; NOMENU_PASS="${NOMENU_PASS:-$DEFAULT_PASS}"
SPVACC2_USER="${SPVACC2_USER:-}"; SPVACC2_PASS="${SPVACC2_PASS:-$DEFAULT_PASS}"
SINGLE_USER="${SINGLE_USER:-}"; SINGLE_PASS="${SINGLE_PASS:-$DEFAULT_PASS}"
ALLOW_CLOSE="${E2E_ALLOW_CLOSE:-0}"
WAIT_SECONDS="${WAIT_SECONDS:-180}"
CL="$BASE_URL/api/finance/closing"
AUTHZ="$BASE_URL/api/finance/monitoring/authorization"

for v in MAKER_USER MAKER_PASS CHECKER_USER CHECKER_PASS NOMENU_USER NOMENU_PASS; do
  [ -n "${!v}" ] || { echo "ERROR: env $v wajib diisi (password: *_PASS atau E2E_PASS)" >&2; exit 2; }
done
[ "$MAKER_USER" != "$CHECKER_USER" ] || { echo "ERROR: MAKER_USER dan CHECKER_USER harus berbeda" >&2; exit 2; }
command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }

MAKER_CK="$(mktemp)"; CHECKER_CK="$(mktemp)"; NOMENU_CK="$(mktemp)"; SPV2_CK="$(mktemp)"; SINGLE_CK="$(mktemp)"
CLEAN_IDS=()
CLOSED_DATE=""        # terisi bila Tutup Buku E2E sudah AUTHORIZED (butuh BackDate pemulihan)
RESTORED=0

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
FAILS=0
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; FAILS=$((FAILS+1)); }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

# req <cookie> <METHOD> <url> [json-body] → $CODE, $BODY. Body lewat stdin (tidak di argv).
req() {
  local ck="$1" method="$2" url="$3" data="${4:-}" out
  if [ -n "$data" ]; then
    out=$(printf '%s' "$data" | curl -s -b "$ck" -X "$method" -H "Content-Type: application/json" -d @- -w '\n%{http_code}' "$url")
  else
    out=$(curl -s -b "$ck" -X "$method" -w '\n%{http_code}' "$url")
  fi
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
expect() { [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — dapat HTTP $CODE: $(echo "$BODY" | head -c 200)"; }
login() {
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BASE_URL/api/auth/login" \
        -H "Content-Type: application/json" -d @-
}
sub_id()     { echo "$BODY" | jq -r '(.data.submission_id // .data.data.submission_id) // empty'; }
sub_status() { echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty'; }

# wait_status <id> <STATUS> [timeout] — poll sebagai approver.
wait_status() {
  local id="$1" want="$2" t="${3:-$WAIT_SECONDS}" i=0 st=""
  while [ "$i" -lt "$t" ]; do
    req "$CHECKER_CK" GET "$AUTHZ/submission/$id"
    st=$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')
    [ "$st" = "$want" ] && return 0
    [ "$st" = "REJECTED" ] && return 1
    if [ "$st" = "PENDING" ] && [ "$want" = "AUTHORIZED" ]; then
      echo "  dispatch_error: $(echo "$BODY" | jq -r '(.data.dispatch_error // .data.data.dispatch_error) // "-"' | head -c 200)"
      return 1
    fi
    sleep 2; i=$((i+2))
  done
  return 1
}

status_field() { req "$MAKER_CK" GET "$CL/status"; echo "$BODY" | jq -r "$1 // empty"; }

cleanup() {
  local id
  for id in "${CLEAN_IDS[@]:-}"; do
    [ -n "$id" ] || continue
    req "$CHECKER_CK" GET "$AUTHZ/submission/$id"
    if [ "$CODE" = "200" ] && [ "$(sub_status)" = "PENDING" ]; then
      req "$CHECKER_CK" POST "$AUTHZ/submission/$id/reject" '{"notes":"E2E cleanup"}'
      echo "  cleanup: submission $id ditolak (HTTP $CODE)"
    fi
  done
  if [ -n "$CLOSED_DATE" ] && [ "$RESTORED" != "1" ]; then
    echo -e "${RED}  PERHATIAN: Tutup Buku E2E untuk $CLOSED_DATE sudah tercatat tetapi BackDate pemulihan GAGAL.${NC}" >&2
    echo "  Pulihkan via UI: menu Tutup Buku → BackDate ke $CLOSED_DATE (SPVACC) → approve (ADM). Jangan SQL manual." >&2
  fi
  rm -f "$MAKER_CK" "$CHECKER_CK" "$NOMENU_CK" "$SPV2_CK" "$SINGLE_CK"
}
trap cleanup EXIT

# ── 1. Login ────────────────────────────────────────────────────────────────
section "Login (BASE_URL=$BASE_URL)"
[ "$(login "$MAKER_CK" "$MAKER_USER" "$MAKER_PASS")" = "200" ] && pass "maker login ($MAKER_USER)" || { fail "maker login gagal"; exit 1; }
[ "$(login "$CHECKER_CK" "$CHECKER_USER" "$CHECKER_PASS")" = "200" ] && pass "checker login ($CHECKER_USER)" || { fail "checker login gagal"; exit 1; }
[ "$(login "$NOMENU_CK" "$NOMENU_USER" "$NOMENU_PASS")" = "200" ] && pass "no-menu login ($NOMENU_USER)" || { fail "no-menu login gagal"; exit 1; }
HAVE_SPV2=0; HAVE_SINGLE=0
if [ -n "$SPVACC2_USER" ]; then
  [ "$(login "$SPV2_CK" "$SPVACC2_USER" "$SPVACC2_PASS")" = "200" ] && { pass "SPVACC kedua login"; HAVE_SPV2=1; } || fail "SPVACC kedua login gagal"
else warn "SPVACC2_USER kosong → uji 'SPVACC tidak boleh approve' dilewati"; fi
if [ -n "$SINGLE_USER" ]; then
  [ "$(login "$SINGLE_CK" "$SINGLE_USER" "$SINGLE_PASS")" = "200" ] && { pass "single-branch login"; HAVE_SINGLE=1; } || fail "single-branch login gagal"
else warn "SINGLE_USER kosong → uji BRANCH_DENIED dilewati"; fi

# ── 2. Baca: status, pending, precheck ──────────────────────────────────────
section "Baca (status, pending, precheck)"
req "$MAKER_CK" GET "$CL/status"; expect 200 "status"
ENABLED=$(echo "$BODY" | jq -r '.data.enabled')
ACTIVE_DATE=$(echo "$BODY" | jq -r '.data.active_date // empty')
LAST_CLOSED=$(echo "$BODY" | jq -r '.data.last_closed_date // empty')
TODAY=$(echo "$BODY" | jq -r '.data.today // empty')
[ -n "$ACTIVE_DATE" ] && [ -n "$LAST_CLOSED" ] || { fail "status tidak memuat active_date/last_closed_date"; exit 1; }
[ "$(date -d "$ACTIVE_DATE - 1 day" +%F)" = "$LAST_CLOSED" ] && pass "last_closed_date = hari aktif − 1" || fail "last_closed_date ≠ hari aktif − 1"
echo "  enabled=$ENABLED hari aktif=$ACTIVE_DATE tutup terakhir=$LAST_CLOSED today=$TODAY"
req "$CHECKER_CK" GET "$CL/status"; expect 200 "approver (ADM) boleh lihat status"
req "$MAKER_CK" GET "$CL/pending"; expect 200 "pending"

req "$MAKER_CK" GET "$CL/precheck?process_date=$ACTIVE_DATE"; expect 200 "precheck hari aktif"
PRE_OK=$(echo "$BODY" | jq -r '.data.ok')
echo "  precheck ok=$PRE_OK isu: $(echo "$BODY" | jq -r '[.data.issues[]?.code]|join(",")')"
req "$MAKER_CK" GET "$CL/precheck?process_date=$(date -d "$TODAY + 1 day" +%F)"; expect 422 "precheck > hari ini ditolak"
req "$MAKER_CK" GET "$CL/precheck?process_date=$LAST_CLOSED"; expect 422 "precheck ≤ tanggal tutup terakhir ditolak"
req "$MAKER_CK" GET "$CL/precheck?process_date=bukan-tanggal"; expect 422 "precheck format salah ditolak"

# ── 3. Negatif akses & validasi ─────────────────────────────────────────────
section "Negatif: akses & validasi"
C_BODY=$(jq -nc --arg p "$ACTIVE_DATE" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e,notes:"E2E tutup buku"}')
req "$NOMENU_CK" GET "$CL/status"; expect 403 "tanpa menu ditolak (MENU_DENIED)"
req "$NOMENU_CK" POST "$CL/close-day" "$C_BODY"; expect 403 "tanpa menu ditolak ajukan tutup buku"
req "$CHECKER_CK" POST "$CL/close-day" "$C_BODY"; expect 403 "ADM (bukan maker) ditolak ajukan"
req "$MAKER_CK" POST "$CL/close-day" "$(jq -nc --arg p "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$p,run_token:"x"}')"; expect 422 "field asing (run_token) ditolak"
req "$MAKER_CK" POST "$CL/close-day" "$(jq -nc --arg p "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$p,branch_code:"999"}')"; expect 422 "branch_code dari klien ditolak"
req "$MAKER_CK" POST "$CL/backdate" "$(jq -nc --arg p "$LAST_CLOSED" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e}')"; expect 422 "BackDate tanpa alasan ditolak"
req "$MAKER_CK" POST "$CL/backdate" "$(jq -nc --arg p "$LAST_CLOSED" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e,reason:"pendek"}')"; expect 422 "BackDate alasan < 10 karakter ditolak"
req "$NOMENU_CK" POST "$AUTHZ/save-and-submit/" \
  "$(jq -nc --arg p "$ACTIVE_DATE" '{entity_type:"accounting_close_day",module:"keuangan",payload:{action:"close_day",process_date:$p,expected_active_date:$p}}')"
expect 403 "jalur generik save-and-submit ditolak untuk user tanpa menu"
if [ "$HAVE_SINGLE" = "1" ]; then
  req "$SINGLE_CK" POST "$CL/close-day" "$C_BODY"; expect 403 "single-branch non-001 ditolak (BRANCH_DENIED)"
fi

if [ "$ENABLED" != "true" ]; then
  section "Saklar ACCOUNTING_CLOSE_ENABLED=false"
  req "$MAKER_CK" POST "$CL/close-day" "$C_BODY"; expect 409 "ajukan tutup buku ditolak saat saklar off"
  req "$MAKER_CK" POST "$CL/backdate" "$(jq -nc --arg p "$LAST_CLOSED" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e,reason:"E2E backdate saklar off"}')"
  expect 409 "ajukan BackDate ditolak saat saklar off"
  warn "saklar off → alur maker-checker dilewati"
  echo; [ "$FAILS" -eq 0 ] && echo -e "${GREEN}SEMUA LULUS${NC}" || echo -e "${RED}$FAILS GAGAL${NC}"; exit "$FAILS"
fi

req "$MAKER_CK" POST "$CL/close-day" "$(jq -nc --arg p "$ACTIVE_DATE" --arg e "$LAST_CLOSED" '{process_date:$p,expected_active_date:$e}')"
expect 409 "expected_active_date basi ditolak"
req "$MAKER_CK" POST "$CL/close-day" "$(jq -nc --arg p "$(date -d "$TODAY + 1 day" +%F)" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e}')"
expect 422 "process_date > hari ini ditolak"

# ── 4. Tutup Buku: submit → hold → self-approve → SPVACC approve → (tolak | approve) ──
section "Tutup Buku $ACTIVE_DATE"
if [ "$PRE_OK" != "true" ]; then
  req "$MAKER_CK" POST "$CL/close-day" "$C_BODY"; expect 422 "ajukan ditolak karena precheck gagal"
  warn "precheck hari aktif tidak ok → alur submit/approve dilewati (bereskan isu precheck di data dev dulu)"
else
  req "$MAKER_CK" POST "$CL/close-day" "$C_BODY"; expect "200|201|202" "ajukan tutup buku"
  CLOSE_SUB=$(sub_id); [ -n "$CLOSE_SUB" ] && CLEAN_IDS+=("$CLOSE_SUB")
  [ "$(sub_status)" = "PENDING" ] && pass "status PENDING (tidak auto)" || fail "status bukan PENDING"
  req "$MAKER_CK" POST "$CL/close-day" "$C_BODY"; expect 409 "pengajuan kedua ditolak (hold bersama)"
  req "$MAKER_CK" POST "$CL/backdate" "$(jq -nc --arg p "$LAST_CLOSED" --arg e "$ACTIVE_DATE" '{process_date:$p,expected_active_date:$e,reason:"E2E hold bersama dengan tutup buku"}')"
  expect 409 "BackDate ditolak selama tutup buku PENDING (hold bersama)"
  req "$MAKER_CK" POST "$AUTHZ/submission/$CLOSE_SUB/approve" '{}'; expect "403" "maker tidak boleh approve sendiri"
  if [ "$HAVE_SPV2" = "1" ]; then
    req "$SPV2_CK" POST "$AUTHZ/submission/$CLOSE_SUB/approve" '{}'; expect "403" "SPVACC (bukan ADM) tidak boleh approve"
  fi

  if [ "$ALLOW_CLOSE" != "1" ]; then
    req "$CHECKER_CK" POST "$AUTHZ/submission/$CLOSE_SUB/reject" '{"notes":"E2E non-destruktif"}'; expect 200 "approver menolak (non-destruktif)"
    [ "$(status_field '.data.active_date')" = "$ACTIVE_DATE" ] && pass "hari aktif tidak berubah" || fail "hari aktif berubah setelah tolak!"
    warn "E2E_ALLOW_CLOSE≠1 → Tutup Buku/BackDate tidak dieksekusi"
  else
    # ── 5. DESTRUKTIF: tutup 1 hari lalu BackDate kembali ──────────────────
    req "$CHECKER_CK" POST "$AUTHZ/submission/$CLOSE_SUB/approve" '{}'; expect "200|202" "approver menyetujui tutup buku"
    if wait_status "$CLOSE_SUB" AUTHORIZED; then
      pass "tutup buku AUTHORIZED"; CLOSED_DATE="$ACTIVE_DATE"
      NEW_ACTIVE=$(status_field '.data.active_date')
      [ "$NEW_ACTIVE" \> "$ACTIVE_DATE" ] && pass "hari aktif maju ke $NEW_ACTIVE" || fail "hari aktif tidak maju ($NEW_ACTIVE)"
      [ "$(status_field '.data.last_dailybalance_date')" = "$ACTIVE_DATE" ] && pass "daily balance terbentuk s.d. $ACTIVE_DATE" \
        || warn "last_dailybalance_date ≠ $ACTIVE_DATE (wajar bila tidak ada jurnal di tanggal itu)"
      req "$MAKER_CK" GET "$CL/status"
      echo "$BODY" | jq -e '.data.runs[0] | select(.action=="CLOSE" and .status=="DONE")' >/dev/null && pass "run CLOSE DONE tercatat" || fail "run CLOSE tidak tercatat DONE"
      # TODO(nuwis-test-gen): posting bertanggal $ACTIVE_DATE kini harus ditolak cek periode (mis. transaksi umum via save-and-submit).

      B_BODY=$(jq -nc --arg p "$ACTIVE_DATE" --arg e "$NEW_ACTIVE" '{process_date:$p,expected_active_date:$e,reason:"E2E pemulihan setelah uji tutup buku"}')
      req "$MAKER_CK" POST "$CL/backdate" "$B_BODY"; expect "200|201|202" "ajukan BackDate ke $ACTIVE_DATE"
      BD_SUB=$(sub_id); [ -n "$BD_SUB" ] && CLEAN_IDS+=("$BD_SUB")
      req "$CHECKER_CK" POST "$AUTHZ/submission/$BD_SUB/approve" '{}'; expect "200|202" "approver menyetujui BackDate"
      if wait_status "$BD_SUB" AUTHORIZED; then
        pass "BackDate AUTHORIZED"
        [ "$(status_field '.data.active_date')" = "$ACTIVE_DATE" ] && { pass "hari aktif pulih ke $ACTIVE_DATE"; RESTORED=1; } || fail "hari aktif tidak pulih"
        [ "$(status_field '.data.last_dailybalance_date')" \< "$ACTIVE_DATE" ] && pass "daily balance ≥ $ACTIVE_DATE terhapus" || fail "daily balance ≥ $ACTIVE_DATE masih ada"
        # TODO(nuwis-test-gen): bandingkan TB report-api tanggal $LAST_CLOSED sebelum vs sesudah (harus identik).
      else
        fail "BackDate tidak AUTHORIZED dalam ${WAIT_SECONDS}s"
      fi
    else
      fail "tutup buku tidak AUTHORIZED dalam ${WAIT_SECONDS}s"
    fi
  fi
fi

echo
[ "$FAILS" -eq 0 ] && echo -e "${GREEN}SEMUA LULUS${NC}" || echo -e "${RED}$FAILS GAGAL${NC}"
exit "$FAILS"
