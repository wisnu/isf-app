#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — Monitoring Uang Muka (UM belum LPJ) lewat BFF :7000 (portal zakat).
# Spesifikasi: docs/todos/2026-12-23-001-cash-advance-monitor/specs.md
#
# Mode default (aman, read-only): kontrak response + RBAC + scope cabang.
# Mode data uji (HANYA dev, membuat transaksi nyata lewat jalur resmi save-and-submit):
#   E2E_SEED_CA=1   buat 3 UM (umur 10/45/90 hari), approve sebagai supervisor, cek bucket,
#                   buat LPJ satu UM → kartu hilang, cek paritas dgn lookup/open-cash-advance.
#   E2E_CLEANUP=1   LPJ-kan semua UM outstanding bertanda E2E-CAM (dev kembali kosong).
#   UM tidak bisa dihapus (jejak akuntansi); data uji dibiarkan atau di-LPJ-kan.
#
# Env (password hanya dari env; tidak ditulis ke skrip):
#   BFF_URL            default http://localhost:7000 (mode seed/cleanup ABORT bila bukan localhost)
#   E2E_USER / E2E_PASSWORD        user single-branch dgn menu monitor (default RAIS / test1234; ACC/KEU cabang 001)
#   E2E_ALL_USER / E2E_ALL_PASSWORD  user all-branch dgn menu monitor (default ADMALLTEST / E2E_PASSWORD)
#   E2E_NOMENU_USER / E2E_NOMENU_PASSWORD  user tanpa menu monitor (opsional → SKIP bila kosong)
#   E2E_CHECKER_USER / E2E_CHECKER_PASSWORD  supervisor approver, BEDA dari maker (wajib untuk E2E_SEED_CA)
# Perlu: curl, jq.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-RAIS}"; E2E_PASSWORD="${E2E_PASSWORD:-test1234}"
E2E_ALL_USER="${E2E_ALL_USER:-ADMALLTEST}"; E2E_ALL_PASSWORD="${E2E_ALL_PASSWORD:-$E2E_PASSWORD}"
E2E_NOMENU_USER="${E2E_NOMENU_USER:-}"; E2E_NOMENU_PASSWORD="${E2E_NOMENU_PASSWORD:-$E2E_PASSWORD}"
E2E_CHECKER_USER="${E2E_CHECKER_USER:-}"; E2E_CHECKER_PASSWORD="${E2E_CHECKER_PASSWORD:-$E2E_PASSWORD}"
SEED="${E2E_SEED_CA:-0}"; CLEANUP="${E2E_CLEANUP:-0}"
MON="$BFF_URL/api/finance/inquiry/cash-advance-monitor"
TAG="E2E-CAM"

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }
if [[ ( "$SEED" == 1 || "$CLEANUP" == 1 ) && ! "$BFF_URL" =~ ^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$ ]]; then
  echo "ERROR: E2E_SEED_CA/E2E_CLEANUP hanya boleh ke BFF localhost (dev). BFF_URL=$BFF_URL" >&2; exit 2
fi
if [[ "$SEED" == 1 && -z "$E2E_CHECKER_USER" ]]; then
  echo "ERROR: E2E_SEED_CA=1 butuh E2E_CHECKER_USER (supervisor approver)" >&2; exit 2
fi

TMP="$(mktemp -d)"; CK_S="$TMP/s"; CK_A="$TMP/a"; CK_N="$TMP/n"; CK_C="$TMP/c"
trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0; SKIP=0
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
pass() { PASS=$((PASS+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() { FAIL=$((FAIL+1)); echo -e "  ${RED}✗${NC} $1"; }
skip() { SKIP=$((SKIP+1)); echo -e "  ${YELLOW}-${NC} SKIP: $1"; }

req() { # req <cookie|-> <METHOD> <url> [json-body] → $CODE, $BODY
  local ck="$1" m="$2" u="$3" d="${4:-}" out
  local args=(-s -X "$m" -w '\n%{http_code}')
  [[ "$ck" != "-" ]] && args+=(-b "$ck")
  if [[ -n "$d" ]]; then out=$(printf '%s' "$d" | curl "${args[@]}" -H 'Content-Type: application/json' -d @- "$u")
  else out=$(curl "${args[@]}" "$u"); fi
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
expect() { [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; }
login() { # login <cookie> <user> <pass> → http code
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_URL/api/auth/login" -H 'Content-Type: application/json' -d @-
}
need_login() { [[ "$(login "$1" "$2" "$3")" == "200" ]] || { echo "ERROR: login $2 gagal" >&2; exit 1; }; }

echo ">>> Login single ($E2E_USER) & all ($E2E_ALL_USER) ke $BFF_URL"
need_login "$CK_S" "$E2E_USER" "$E2E_PASSWORD"
need_login "$CK_A" "$E2E_ALL_USER" "$E2E_ALL_PASSWORD"
req "$CK_S" GET "$BFF_URL/api/auth/me"; PRIMARY=$(echo "$BODY" | jq -r '.data.user.primary_branch // .data.primary_branch // "001"')
req "$CK_A" GET "$BFF_URL/api/auth/me"; ALL_ACCESS=$(echo "$BODY" | jq -r '.data.user.branch_access // .data.branch_access // ""')
echo "    single primary_branch=$PRIMARY; all-user branch_access=$ALL_ACCESS"

# ── 1. Auth & RBAC ────────────────────────────────────────────────────────────
echo; echo "== 1. Auth & RBAC"
req - GET "$MON"; expect 401 "tanpa sesi → 401"
if [[ -n "$E2E_NOMENU_USER" ]]; then
  need_login "$CK_N" "$E2E_NOMENU_USER" "$E2E_NOMENU_PASSWORD"
  req "$CK_N" GET "$MON"; expect 403 "user tanpa menu → 403"
  [[ "$(echo "$BODY" | jq -r '.error.code // empty')" == "MENU_DENIED" ]] && pass "kode MENU_DENIED" || fail "kode bukan MENU_DENIED"
  req "$CK_N" GET "$MON/branches"; expect 403 "branches tanpa menu → 403"
else skip "E2E_NOMENU_USER kosong (uji MENU_DENIED)"; fi

# ── 2. Kontrak response (single) ──────────────────────────────────────────────
echo; echo "== 2. Kontrak response"
check_contract() { # <label>; memakai $BODY
  echo "$BODY" | jq -e '.data|has("summary") and has("buckets") and has("items") and has("truncated") and has("as_of")' >/dev/null \
    && pass "$1: kunci summary/buckets/items/truncated/as_of" || fail "$1: kunci response tidak lengkap"
  [[ "$(echo "$BODY" | jq '.data.buckets|length')" == 3 ]] && pass "$1: 3 bucket" || fail "$1: bucket != 3"
  [[ "$(echo "$BODY" | jq -r '[.data.buckets[].key]|join(",")')" == "d0_30,d31_60,d60_plus" ]] && pass "$1: urutan bucket" || fail "$1: urutan bucket"
  [[ "$(echo "$BODY" | jq '.data.items|length')" == "$(echo "$BODY" | jq '.data.summary.outstanding_count')" ]] \
    && pass "$1: jumlah item = outstanding_count" || fail "$1: item != outstanding_count"
  [[ "$(echo "$BODY" | jq '[.data.items[]|has("inputer")]|any')" == "false" ]] && pass "$1: tanpa field inputer" || fail "$1: field inputer bocor"
  [[ "$(echo "$BODY" | jq '[.data.items[]|select(.age_days<0)]|length')" == 0 ]] && pass "$1: age_days >= 0" || fail "$1: age_days negatif"
  [[ "$(echo "$BODY" | jq '[.data.buckets[].count]|add')" == "$(echo "$BODY" | jq '.data.summary.outstanding_count')" ]] \
    && pass "$1: Σ bucket.count = outstanding_count" || fail "$1: Σ bucket != total"
}
req "$CK_S" GET "$MON"; expect 200 "single GET monitor"; check_contract "single"
[[ "$(echo "$BODY" | jq -r '.data.branch')" == "$PRIMARY" ]] && pass "single: branch dikunci $PRIMARY" || fail "single: branch response bukan $PRIMARY"
[[ "$(echo "$BODY" | jq -r --arg b "$PRIMARY" '[.data.items[]|select(.branch_code!=$b)]|length')" == 0 ]] \
  && pass "single: semua item cabang $PRIMARY" || fail "single: item cabang lain bocor"

# ── 3. Scope cabang ───────────────────────────────────────────────────────────
echo; echo "== 3. Scope cabang"
OTHER="ZZZ"
req "$CK_S" GET "$MON?branch=$OTHER"; expect 403 "single branch=$OTHER → 403"
[[ "$(echo "$BODY" | jq -r '.error.code // empty')" == "BRANCH_DENIED" ]] && pass "kode BRANCH_DENIED" || fail "kode bukan BRANCH_DENIED"
req "$CK_S" GET "$MON?branch=ALL"; expect 403 "single branch=ALL (konsolidasi) → 403"
req "$CK_S" GET "$MON?branch=$PRIMARY"; expect 200 "single branch=primary"
req "$CK_S" GET "$MON/branches"; expect 200 "single /branches"
[[ "$(echo "$BODY" | jq '.data|length')" == 1 ]] && pass "single: /branches hanya 1 cabang" || fail "single: /branches != 1"
if [[ "$ALL_ACCESS" == "all" ]]; then
  req "$CK_A" GET "$MON?branch=ALL"; expect 200 "all branch=ALL"; check_contract "all/ALL"
  req "$CK_A" GET "$MON"; expect 200 "all tanpa branch (konsolidasi)"
  [[ "$(echo "$BODY" | jq -r '.data.branch')" == "null" ]] && pass "all: branch=null (konsolidasi)" || fail "all: branch bukan null"
  req "$CK_A" GET "$MON?branch=$PRIMARY"; expect 200 "all branch=$PRIMARY"
  [[ "$(echo "$BODY" | jq -r --arg b "$PRIMARY" '[.data.items[]|select(.branch_code!=$b)]|length')" == 0 ]] \
    && pass "all: filter cabang → semua item cabang $PRIMARY" || fail "all: filter cabang bocor"
  req "$CK_A" GET "$MON/branches"; expect 200 "all /branches"
  [[ "$(echo "$BODY" | jq '.data|length')" -ge 1 ]] && pass "all: /branches ≥ 1" || fail "all: /branches kosong"
else skip "E2E_ALL_USER bukan branch_access=all (uji konsolidasi)"; fi

# ── 4. Data uji lewat jalur resmi (dev saja) ─────────────────────────────────
monitor_count() { req "$CK_S" GET "$MON"; echo "$BODY" | jq -r --arg t "$1" '[.data.items[]|select(.description|tostring|contains($t))]|length'; }
make_cash_advance() { # <hari mundur> <label> → cetak transaction_no (kosong bila gagal)
  local d; d=$(date -d "-$1 days" +%F)
  req "$CK_S" GET "$BFF_URL/api/finance/transaction/cash-advance/lookup/employee?search=a"
  EMP_ID=$(echo "$BODY" | jq -r '.data.rows[0].employee_id // empty'); EMP_NAME=$(echo "$BODY" | jq -r '.data.rows[0].employee_name // empty')
  req "$CK_S" GET "$BFF_URL/api/finance/transaction/cash-advance/lookup/cash-account"
  KAS=$(echo "$BODY" | jq -r '.data.rows[0].cash_account_no // empty')
  [[ -n "$EMP_ID" && -n "$KAS" ]] || { fail "lookup karyawan/kas kosong"; return 1; }
  local body; body=$(jq -n --arg d "$d" --argjson e "$EMP_ID" --arg n "$EMP_NAME" --arg k "$KAS" --arg t "$TAG $2" \
    '{actual_date:$d,employee_id:$e,employee_name:$n,cash_account_no:$k,amount:100000,reference_no:"E2E",description:$t}')
  req "$CK_S" POST "$BFF_URL/api/finance/transaction/cash-advance" "$body"
  [[ "$CODE" =~ ^(200|201|202)$ ]] || { fail "buat UM $2 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; return 1; }
  SUB_ID=$(echo "$BODY" | jq -r '(.data.submission_id // .data.data.submission_id) // empty'); SUB_ST=$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')
  if [[ "$SUB_ST" == "PENDING" && -n "$SUB_ID" ]]; then
    req "$CK_C" POST "$BFF_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" '{}'
    [[ "$CODE" =~ ^(200|202)$ ]] || { fail "approve $2 — HTTP $CODE"; return 1; }
  fi
  local i=0; while (( i < 60 )); do
    [[ "$(monitor_count "$TAG $2")" == 1 ]] && { pass "UM $2 ($1 hari) masuk monitor"; return 0; }
    sleep 1; i=$((i+1))
  done
  fail "UM $2 tidak muncul di monitor dalam 60 dtk (submission=$SUB_ID status=$SUB_ST)"; return 1
}
settle() { # <tag label> → buat LPJ penuh untuk UM bertanda
  req "$CK_S" GET "$MON"
  local row; row=$(echo "$BODY" | jq -c --arg t "$TAG $1" '[.data.items[]|select(.description|tostring|contains($t))][0] // empty')
  [[ -n "$row" ]] || { fail "settle: UM $1 tidak ditemukan"; return 1; }
  local emp_id emp_name tno amt
  emp_id=$(echo "$row" | jq -r '.employee_id'); emp_name=$(echo "$row" | jq -r '.employee_name'); tno=$(echo "$row" | jq -r '.transaction_no'); amt=$(echo "$row" | jq -r '.amount')
  req "$CK_S" GET "$BFF_URL/api/finance/transaction/cash-advance-settlement/lookup/open-cash-advance?employee_id=$emp_id"
  local item; item=$(echo "$BODY" | jq -c --arg n "$tno" '[.data.rows[]|select(.transaction_no==$n)][0] // empty')
  [[ -n "$item" ]] || { fail "settle: $tno tidak ada di lookup open-cash-advance (paritas)"; return 1; }
  pass "paritas: $tno ada di lookup/open-cash-advance"
  req "$CK_S" GET "$BFF_URL/api/finance/transaction/cash-advance/lookup/cash-account"
  KAS=$(echo "$BODY" | jq -r '.data.rows[0].cash_account_no')
  local body; body=$(jq -n --arg d "$(date +%F)" --arg n "$tno" --argjson iid "$(echo "$item" | jq '.transactionitemid')" --argjson a "$amt" \
    --arg e "$emp_id" --arg en "$emp_name" --arg k "$KAS" --arg t "$TAG LPJ" \
    '{actual_date:$d,ref_transaction_no:$n,ref_transaction_item_id:$iid,ref_amount:$a,employee_id:($e|tonumber),employee_name:$en,cash_account_no:$k,amount:$a,reference_no:"E2E",description:$t}')
  req "$CK_S" POST "$BFF_URL/api/finance/transaction/cash-advance-settlement" "$body"
  [[ "$CODE" =~ ^(200|201|202)$ ]] || { fail "buat LPJ $tno — HTTP $CODE: $(echo "$BODY" | head -c 200)"; return 1; }
  SUB_ID=$(echo "$BODY" | jq -r '(.data.submission_id // .data.data.submission_id) // empty'); SUB_ST=$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')
  if [[ "$SUB_ST" == "PENDING" && -n "$SUB_ID" && -n "$E2E_CHECKER_USER" ]]; then
    req "$CK_C" POST "$BFF_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" '{}'
  fi
  local i=0; while (( i < 60 )); do
    [[ "$(monitor_count "$TAG $1")" == 0 ]] && { pass "UM $1 hilang dari monitor setelah LPJ"; return 0; }
    sleep 1; i=$((i+1))
  done
  fail "UM $1 masih ada di monitor setelah LPJ (status LPJ=$SUB_ST)"; return 1
}

if [[ "$SEED" == 1 ]]; then
  echo; echo "== 4. Data uji (E2E_SEED_CA=1) — DEV ONLY"
  need_login "$CK_C" "$E2E_CHECKER_USER" "$E2E_CHECKER_PASSWORD"
  make_cash_advance 10 A; make_cash_advance 45 B; make_cash_advance 90 C
  req "$CK_S" GET "$MON"
  b_of() { echo "$BODY" | jq -r --arg t "$TAG $1" '[.data.items[]|select(.description|tostring|contains($t))][0].bucket // "none"'; }
  [[ "$(b_of A)" == d0_30 && "$(b_of B)" == d31_60 && "$(b_of C)" == d60_plus ]] \
    && pass "bucket A=d0_30, B=d31_60, C=d60_plus" || fail "bucket salah: A=$(b_of A) B=$(b_of B) C=$(b_of C)"
  [[ "$(echo "$BODY" | jq '.data.summary.follow_up.count')" -ge 2 ]] && pass "follow_up.count ≥ 2" || fail "follow_up.count < 2"
  settle B
else
  echo; skip "E2E_SEED_CA=0 — uji data (bucket/LPJ flip/paritas) dilewati"
fi

if [[ "$CLEANUP" == 1 ]]; then
  echo; echo "== 5. Cleanup (E2E_CLEANUP=1): LPJ-kan UM bertanda $TAG"
  [[ -n "$E2E_CHECKER_USER" ]] && need_login "$CK_C" "$E2E_CHECKER_USER" "$E2E_CHECKER_PASSWORD"
  req "$CK_S" GET "$MON"
  for lbl in $(echo "$BODY" | jq -r --arg t "$TAG " '[.data.items[]|select(.description|tostring|startswith($t))|.description|sub($t;"")]|unique[]'); do
    settle "$lbl"
  done
fi

echo; echo "== Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" == 0 ]]
