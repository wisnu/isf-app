#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — LPJ / Pengembalian Uang Muka (CAR) parity legacy, lewat BFF :7000 (portal zakat).
# Spesifikasi: docs/todos/2026-12-23-002-cash-advance-lpj-parity/specs.md
# Plan      : docs/todos/2026-12-23-002-cash-advance-lpj-parity/plan.md (Layer 6)
#
# Mode default (aman, tanpa membuat transaksi): RBAC, kontrak lookup, scope cabang, validasi 422.
#   Catatan: POST invalid ditolak 422 SEBELUM submission dibuat → tidak ada data tertulis.
# Mode data uji (HANYA dev; membuat UM + LPJ nyata via save-and-submit + approve):
#   E2E_SEED_LPJ=1   jalankan kasus A–D, budget return, penolakan keamanan (bagian [5]).
#
# Env (password HANYA dari env; tidak ada kredensial di file ini):
#   BFF_URL                    default http://localhost:7000 (mode seed ABORT bila bukan localhost/127.0.0.1)
#   E2E_USER / E2E_PASSWORD    user single-branch dgn menu LPJ (ACC/KEU) — WAJIB di-set
#   E2E_ALL_USER / E2E_ALL_PASSWORD      user all-branch dgn menu LPJ (opsional → SKIP bila kosong)
#   E2E_NOMENU_USER / E2E_NOMENU_PASSWORD user tanpa menu LPJ (opsional → SKIP bila kosong)
#   E2E_CHECKER_USER / E2E_CHECKER_PASSWORD supervisor approver, BEDA dari maker (wajib untuk E2E_SEED_LPJ)
#   E2E_DB_DSN                 (opsional) DSN business DB dev utk cek jurnal/ati READ-ONLY. Bila kosong dibaca runtime
#                              dari infra/.env (DATABASE_URL_ZAKAT; tidak pernah dicetak). Tanpa DB → cek DB di-SKIP.
#   E2E_CLEANUP=1              tidak menghapus apa pun (transaksi terposting tak punya jalur hapus) — hanya melaporkan nomor.
# Perlu: curl, jq (psql opsional).
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-}"; E2E_PASSWORD="${E2E_PASSWORD:-}"
E2E_ALL_USER="${E2E_ALL_USER:-}"; E2E_ALL_PASSWORD="${E2E_ALL_PASSWORD:-$E2E_PASSWORD}"
E2E_NOMENU_USER="${E2E_NOMENU_USER:-}"; E2E_NOMENU_PASSWORD="${E2E_NOMENU_PASSWORD:-$E2E_PASSWORD}"
E2E_CHECKER_USER="${E2E_CHECKER_USER:-}"; E2E_CHECKER_PASSWORD="${E2E_CHECKER_PASSWORD:-$E2E_PASSWORD}"
SEED="${E2E_SEED_LPJ:-0}"
LPJ="$BFF_URL/api/finance/transaction/cash-advance-settlement"
CA_API="$BFF_URL/api/finance/transaction/cash-advance"
AUTHZ="$BFF_URL/api/finance/monitoring/authorization"
TAG="E2E-LPJ"

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }
[[ -n "$E2E_USER" && -n "$E2E_PASSWORD" ]] || { echo "ERROR: set E2E_USER dan E2E_PASSWORD (env)" >&2; exit 2; }
if [[ "$SEED" == 1 && ! "$BFF_URL" =~ ^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$ ]]; then
  echo "ERROR: E2E_SEED_LPJ hanya boleh ke BFF localhost (dev). BFF_URL=$BFF_URL" >&2; exit 2
fi
if [[ "$SEED" == 1 && -z "$E2E_CHECKER_USER" ]]; then
  echo "ERROR: E2E_SEED_LPJ=1 butuh E2E_CHECKER_USER (supervisor approver)" >&2; exit 2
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
errcode() { echo "$BODY" | jq -r '.error.code // empty'; }
login() { # login <cookie> <user> <pass> → http code
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_URL/api/auth/login" -H 'Content-Type: application/json' -d @-
}
need_login() { [[ "$(login "$1" "$2" "$3")" == "200" ]] || { echo "ERROR: login $2 gagal" >&2; exit 1; }; }

echo ">>> Login single ($E2E_USER) ke $BFF_URL"
need_login "$CK_S" "$E2E_USER" "$E2E_PASSWORD"
HAVE_ALL=0; [[ -n "$E2E_ALL_USER" ]] && { need_login "$CK_A" "$E2E_ALL_USER" "$E2E_ALL_PASSWORD"; HAVE_ALL=1; }
req "$CK_S" GET "$BFF_URL/api/auth/me"
PRIMARY=$(echo "$BODY" | jq -r '.data.user.primary_branch // .data.primary_branch // empty')
[[ -n "$PRIMARY" ]] || { echo "ERROR: primary_branch tidak terbaca dari /api/auth/me" >&2; exit 1; }
echo "    single primary_branch=$PRIMARY"

# ── DB read-only (opsional) — DSN tidak pernah dicetak ───────────────────────
DSN="${E2E_DB_DSN:-}"
if [[ -z "$DSN" ]]; then
  ENVF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infra/.env"
  if [[ -r "$ENVF" ]]; then
    DSN="$(grep -m1 '^DATABASE_URL_ZAKAT=' "$ENVF" | cut -d= -f2- | tr -d '"'"'"'')"
    DSN="${DSN/postgresql+asyncpg/postgresql}"; DSN="${DSN/host.containers.internal/localhost}"
  fi
fi
command -v psql >/dev/null 2>&1 || DSN=""
db() { [[ -n "$DSN" ]] || return 1; PGOPTIONS='-c default_transaction_read_only=on' psql "$DSN" -X -A -t -c "$1" 2>/dev/null | head -1; }

# ── 1. Auth & RBAC ────────────────────────────────────────────────────────────
echo; echo "== 1. Auth & RBAC"
for p in "lookup/cash-account" "lookup/fund-product-account?cash_account_no=X" "lookup/dist-product" "lookup/gl-account" "lookup/open-cash-advance?employee_id=X"; do
  req - GET "$LPJ/$p"; expect 401 "tanpa sesi GET $p → 401"
done
req - POST "$LPJ" '{}'; expect 401 "tanpa sesi POST → 401"
if [[ -n "$E2E_NOMENU_USER" ]]; then
  need_login "$CK_N" "$E2E_NOMENU_USER" "$E2E_NOMENU_PASSWORD"
  for p in "lookup/cash-account" "lookup/gl-account" "lookup/dist-product"; do
    req "$CK_N" GET "$LPJ/$p"; expect 403 "tanpa menu GET $p → 403"
    [[ "$(errcode)" == "MENU_DENIED" ]] && pass "kode MENU_DENIED ($p)" || fail "kode bukan MENU_DENIED ($p)"
  done
  req "$CK_N" POST "$LPJ" '{}'; expect 403 "tanpa menu POST → 403"
else skip "E2E_NOMENU_USER kosong (uji MENU_DENIED)"; fi

# ── 2. Kontrak lookup ────────────────────────────────────────────────────────
echo; echo "== 2. Kontrak lookup"
req "$CK_S" GET "$LPJ/lookup/cash-account"; expect 200 "lookup kas"
echo "$BODY" | jq -e '.data.rows|type=="array"' >/dev/null && pass "kas: rows array" || fail "kas: rows bukan array"
KAS_N=$(echo "$BODY" | jq '.data.rows|length')
if (( KAS_N > 0 )); then
  echo "$BODY" | jq -e '.data.rows[0]|has("cash_account_no") and has("cash_account_name") and has("fund_category") and has("is_amil_account") and has("fund_account_no")' >/dev/null \
    && pass "kas: kunci cash_account_no/name, fund_category, is_amil_account, fund_account_no" || fail "kas: kunci tidak lengkap"
  KAS_NO=$(echo "$BODY" | jq -r '.data.rows[0].cash_account_no')
else skip "tidak ada kas di cabang $PRIMARY"; KAS_NO=""; fi

if [[ -n "$KAS_NO" ]]; then
  req "$CK_S" GET "$LPJ/lookup/fund-product-account?cash_account_no=$KAS_NO"; expect 200 "lookup sumber dana"
  echo "$BODY" | jq -e '.data.rows|type=="array"' >/dev/null && pass "sumber dana: rows array" || fail "sumber dana: rows bukan array"
fi

req "$CK_S" GET "$LPJ/lookup/dist-product"; expect 200 "lookup produk penyaluran"
if [[ "$(echo "$BODY" | jq '.data.rows|length')" -gt 0 ]]; then
  echo "$BODY" | jq -e '.data.rows[0]|has("account_no") and has("account_name") and has("fund_category") and has("suggested_fund_entity")' >/dev/null \
    && pass "dist-product: kunci lengkap" || fail "dist-product: kunci tidak lengkap"
  [[ "$(echo "$BODY" | jq '[.data.rows[].suggested_fund_entity]|all(.>=1 and .<=5)')" == "true" ]] \
    && pass "dist-product: suggested_fund_entity 1..5" || fail "dist-product: suggested_fund_entity di luar 1..5"
else skip "tidak ada produk penyaluran di cabang $PRIMARY"; fi

req "$CK_S" GET "$LPJ/lookup/gl-account"; expect 200 "lookup GL"
[[ "$(echo "$BODY" | jq '.data.rows|length')" -gt 0 ]] && pass "GL: ada baris" || fail "GL: kosong"
[[ "$(echo "$BODY" | jq '[.data.rows[]|select(.account_code|startswith("6"))]|length')" == 0 ]] \
  && pass "GL: tidak ada akun berawalan '6' (keputusan user #2)" || fail "GL: akun '6xxx' bocor"
req "$CK_S" GET "$LPJ/lookup/gl-account?search=530"; expect 200 "lookup GL search=530"
[[ "$(echo "$BODY" | jq '[.data.rows[]|select(((.account_code+" "+.account_name)|ascii_downcase|contains("530"))|not)]|length')" == 0 ]] \
  && pass "GL: search=530 hanya mengembalikan baris yang cocok" || fail "GL: search tidak berlaku"
# input aneh tidak boleh 500 / SQL error
req "$CK_S" GET "$LPJ/lookup/gl-account?search=%27%3B%20DROP%20TABLE%20x%3B--"; expect 200 "GL search metachar aman (parameterized)"

req "$CK_S" GET "$LPJ/lookup/open-cash-advance"; expect 422 "open-cash-advance tanpa employee_id → 422"

# ── 3. Scope cabang ───────────────────────────────────────────────────────────
echo; echo "== 3. Scope cabang"
req "$CK_S" GET "$LPJ/lookup/cash-account?branch_code=ZZZ";
# single-access: branch_code query diabaikan/ditolak, tidak boleh membocorkan cabang lain
if [[ "$CODE" == "403" ]]; then pass "single branch_code=ZZZ → 403 (BRANCH_DENIED)"
else
  [[ "$(echo "$BODY" | jq '.data.rows|length')" == "$KAS_N" ]] && pass "single: branch_code=ZZZ diabaikan (hasil = cabang $PRIMARY)" || fail "single: lookup kas bocor lintas cabang"
fi
# POST dengan branch_code lain → 403 dari resolve_branch (sebelum apa pun dibuat)
B=$(jq -n '{branch_code:"ZZZ",actual_date:"2026-01-01",employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:1,cash_account_no:"X",items:[]}')
req "$CK_S" POST "$LPJ" "$B"; expect 403 "single POST branch_code=ZZZ → 403"
[[ "$(errcode)" == "BRANCH_DENIED" ]] && pass "kode BRANCH_DENIED" || fail "kode bukan BRANCH_DENIED"
if (( HAVE_ALL )); then
  # keputusan user #5: all-access TETAP dibatasi ke cabang sesi pada lookup (tidak lagi tanpa filter)
  req "$CK_A" GET "$LPJ/lookup/cash-account"; expect 200 "all: lookup kas"
  ALL_BR=$(echo "$BODY" | jq -r '[.data.rows[]?]|length')
  echo "    all-user: kas terlihat=$ALL_BR (harus hanya cabang sesi, bukan semua cabang)"
  if [[ -n "$DSN" && "$ALL_BR" -gt 0 ]]; then
    LST=$(echo "$BODY" | jq -r '[.data.rows[].cash_account_no|"\u0027"+(.|gsub("\u0027";""))+"\u0027"]|join(",")')
    NB=$(db "SELECT COUNT(DISTINCT branchcode) FROM transaction.financialaccount WHERE accountno IN ($LST)")
    [[ "$NB" == 1 ]] && pass "all-user: seluruh kas lookup berasal dari 1 cabang" || fail "all-user: kas lookup mencakup $NB cabang"
  else skip "cek 1-cabang untuk all-user butuh DB read-only"; fi
else skip "E2E_ALL_USER kosong (uji all-access tetap 1 cabang)"; fi

# ── 4. Validasi 422 (tanpa efek samping) ─────────────────────────────────────
echo; echo "== 4. Validasi payload (ditolak sebelum submission dibuat)"
TODAY=$(date +%F)
base() { jq -n --arg d "$TODAY" --arg k "${KAS_NO:-X}" "$1"; }
req "$CK_S" POST "$LPJ" '{}'; expect 422 "payload kosong → 422"
req "$CK_S" POST "$LPJ" "$(base '{actual_date:$d,employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:999999999,cash_account_no:$k,items:[]}')"
expect 422 "ref item tidak ada → 422"
req "$CK_S" POST "$LPJ" "$(base '{actual_date:$d,employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:999999999,cash_account_no:$k,items:[{item_type:"G",gl_code:"530310",amount:-1}]}')"
expect 422 "item amount ≤ 0 → 422"
req "$CK_S" POST "$LPJ" "$(base '{actual_date:$d,employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:999999999,cash_account_no:$k,items:[{item_type:"D",product_account_no:"X",fund_entity:1,ashnaf:"K",amount:1}]}')"
expect 422 "ashnaf 'K' (bukan enum legacy) → 422"
req "$CK_S" POST "$LPJ" "$(base '{actual_date:$d,employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:999999999,cash_account_no:$k,items:[{item_type:"G",gl_code:"610000",amount:1}]}')"
expect 422 "GL berawalan '6' → 422"
req "$CK_S" POST "$LPJ" "$(base '{actual_date:$d,employee_id:"0",ref_transaction_no:"X",ref_transaction_item_id:999999999,cash_account_no:$k,items:[{item_type:"Z",amount:1}]}')"
expect 422 "item_type tidak dikenal → 422"

# ── 4b. Detail / kwitansi read-only ──────────────────────────────────────────
echo; echo "== 4b. Detail & kwitansi (read-only)"
req "$CK_S" GET "$LPJ/abc"; expect 422 "detail id non-int → 422"
req "$CK_S" GET "$LPJ/abc/receipt"; expect 422 "receipt id non-int → 422"
req "$CK_S" GET "$LPJ/2147483647"; expect 404 "detail id tak ada → 404"
req "$CK_S" GET "$LPJ/2147483647/receipt"; expect 404 "receipt id tak ada → 404"
req - GET "$LPJ/1"; expect 401 "tanpa sesi detail → 401"
req - GET "$LPJ/1/receipt"; expect 401 "tanpa sesi receipt → 401"
if [[ -n "$DSN" ]]; then
  OTHER=$(db "SELECT transactionid FROM transaction.transaction WHERE transactioncode='CAR' AND branchcode<>'$PRIMARY' ORDER BY transactionid DESC LIMIT 1")
  if [[ -n "$OTHER" ]]; then
    req "$CK_S" GET "$LPJ/$OTHER"; expect 404 "single: detail LPJ cabang lain → 404"
    req "$CK_S" GET "$LPJ/$OTHER/receipt"; expect 404 "single: receipt LPJ cabang lain → 404"
  else skip "tidak ada LPJ cabang lain di DB"; fi
  NOTAUTH=$(db "SELECT transactionid FROM transaction.transaction WHERE transactioncode='CAR' AND branchcode='$PRIMARY' AND authstatus<>'T' LIMIT 1")
  if [[ -n "$NOTAUTH" ]]; then req "$CK_S" GET "$LPJ/$NOTAUTH/receipt"; expect 404 "receipt transaksi belum authorized → 404"
  else skip "tidak ada transaksi CAR non-authorized"; fi
else skip "cek lintas cabang/non-authorized butuh DB read-only"; fi

# ── 5. Mutasi (dev saja; E2E_SEED_LPJ=1) ─────────────────────────────────────
echo; echo "== 5. Kasus posting (E2E_SEED_LPJ=1)"
if [[ "$SEED" != 1 ]]; then
  skip "E2E_SEED_LPJ!=1 — kasus A–D, budget return, penolakan keamanan dilewati"
else
  need_login "$CK_C" "$E2E_CHECKER_USER" "$E2E_CHECKER_PASSWORD"
  REPORT_TX=()
  sid() { echo "$BODY" | jq -r '(.data.id // .data.data.id // .data.submission_id) // empty'; }
  # tunggu submission AUTHORIZED → set RESULT (transactionid)
  wait_auth() {
    local i=0 st=""
    while (( i < 90 )); do
      req "$CK_C" GET "$AUTHZ/submission/$1"
      st=$(echo "$BODY" | jq -r '(.data.status // .data.data.status) // empty')
      RESULT=$(echo "$BODY" | jq -r '(.data.result_entity_id // .data.data.result_entity_id) // empty')
      [[ "$st" == AUTHORIZED ]] && return 0
      sleep 1; i=$((i+1))
    done
    echo "    status akhir submission $1: $st" >&2; return 1
  }
  approve_wait() { req "$CK_C" POST "$AUTHZ/submission/$1/approve" '{}'; wait_auth "$1"; }
  req "$CK_S" GET "$CA_API/lookup/employee?search=a"
  EMP_ID=$(echo "$BODY" | jq -r '.data.rows[0].employee_id // empty'); EMP_NAME=$(echo "$BODY" | jq -r '.data.rows[0].employee_name // empty')
  EMP2_ID=$(echo "$BODY" | jq -r --arg e "$EMP_ID" '[.data.rows[]|select(.employee_id!=$e)][0].employee_id // empty')
  req "$CK_S" GET "$CA_API/lookup/cash-account"; CA_KAS=$(echo "$BODY" | jq -r '.data.rows[0].cash_account_no // empty')
  req "$CK_S" GET "$LPJ/lookup/cash-account"
  KAS_OK=$(echo "$BODY" | jq -r '[.data.rows[]|select(.is_amil_account==false)][0].cash_account_no // empty')
  KAS_FUND=$(echo "$BODY" | jq -r '[.data.rows[]|select(.is_amil_account==false)][0].fund_account_no // empty')
  KAS_AMIL=$(echo "$BODY" | jq -r '[.data.rows[]|select(.is_amil_account==true)][0].cash_account_no // empty')
  if [[ -z "$EMP_ID" || -z "$CA_KAS" || -z "$KAS_OK" ]]; then
    fail "prasyarat data uji (karyawan/kas non-amil) kosong di cabang $PRIMARY"
  else
  # buat UM baru lewat jalur resmi (save-and-submit + approve) → set UM_TX, UM_NO, UM_ITEM, UM_AMT
  make_um() { # <label> <amount>
    local b; b=$(jq -n --arg d "$TODAY" --arg e "$EMP_ID" --arg n "$EMP_NAME" --arg k "$CA_KAS" --arg t "$TAG $1" --argjson a "$2" \
      '{actual_date:$d,employee_id:$e,employee_name:$n,cash_account_no:$k,amount:$a,reference_no:"E2E",description:$t}')
    req "$CK_S" POST "$CA_API" "$b"
    [[ "$CODE" =~ ^(200|201|202)$ ]] || { fail "buat UM $1 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; return 1; }
    local s; s=$(sid); approve_wait "$s" || { fail "UM $1 tidak AUTHORIZED (submission $s)"; return 1; }
    req "$CK_S" GET "$LPJ/lookup/open-cash-advance?employee_id=$EMP_ID"
    local row; row=$(echo "$BODY" | jq -c --arg t "$TAG $1" '[.data.rows[]|select(.description|tostring|contains($t))][0] // empty')
    [[ -n "$row" ]] || { fail "UM $1 tidak muncul di lookup open-cash-advance"; return 1; }
    UM_TX=$(echo "$row" | jq -r '.transactionid'); UM_NO=$(echo "$row" | jq -r '.transaction_no')
    UM_ITEM=$(echo "$row" | jq -r '.transactionitemid'); UM_AMT=$(echo "$row" | jq -r '.amount'); UM_AMT=${UM_AMT%%.*}  # bilangan bulat utk aritmatika bash
    pass "UM $1 dibuat: $UM_NO (amount=$UM_AMT)"
  }
  lpj_body() { # <um_no> <item> <kas> <items-json> [extra-json] → body
    jq -n --arg d "$TODAY" --arg no "$1" --argjson it "$2" --arg e "$EMP_ID" --arg n "$EMP_NAME" --arg k "$3" \
       --arg t "$TAG LPJ" --argjson items "$4" --argjson x "${5:-{\}}" \
      '{actual_date:$d,employee_id:$e,employee_name:$n,ref_transaction_no:$no,ref_transaction_item_id:$it,cash_account_no:$k,reference_no:"E2E",description:$t,items:$items} + $x'
  }
  jd() { local f="${*: -1}"; echo "$BODY" | jq -r "${@:1:$#-1}" "$f"; }
  # angka dari API bisa berbentuk 100000.0 → normalkan ke bilangan bulat bila pecahan nol
  jn() { jd "$@" | sed -E 's/^(-?[0-9]+)\.0+$/\1/'; }
  # cek jurnal seimbang utk transaksi (butuh DB)
  check_journal() { # <transactionid> <label>
    [[ -n "$DSN" ]] || { skip "$2: cek jurnal butuh DB"; return; }
    local r; r=$(db "SELECT COALESCE(SUM(ji.amount_debit),0)=COALESCE(SUM(ji.amount_credit),0) AND COUNT(*)>0 FROM transaction.journalitem ji JOIN transaction.transaction t ON t.journalno=ji.fl_journal WHERE t.transactionid=$1")
    [[ "$r" == t ]] && pass "$2: jurnal ΣDr = ΣCr" || fail "$2: jurnal tidak seimbang / kosong ($r)"
  }
  post_lpj() { # <body> → SUB (kosong bila gagal); lanjut approve_wait sendiri
    req "$CK_S" POST "$LPJ" "$1"
  }

  # ── Kasus A: penuh, tanpa item (+ K: paid_to default, received_from) ──
  echo "-- A penuh"
  make_um A 100000 && {
    post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" '[]')"; expect 200 "A submit"
    [[ "$(jd '.data.status')" == PENDING ]] && pass "A: status PENDING (tidak auto-AUTHORIZED)" || fail "A: status $(jd '.data.status')"
    [[ "$(jn '.data.preview.cash_amount')" == "$UM_AMT" ]] && pass "A: preview cash = UM" || fail "A: preview cash $(jd '.data.preview.cash_amount')"
    SA=$(sid)
    req "$CK_S" POST "$AUTHZ/submission/$SA/approve" '{}'
    [[ "$CODE" == 403 ]] && pass "maker approve sendiri → 403" || fail "maker approve sendiri HTTP $CODE (harus 403)"
    if approve_wait "$SA"; then
      TXA="$RESULT"; REPORT_TX+=("A:$TXA")
      req "$CK_S" GET "$LPJ/$TXA"; expect 200 "A detail"
      [[ "$(jn '.data.cash_amount')" == "$UM_AMT" && "$(jn '.data.amount')" == "$UM_AMT" ]] && pass "A: amount = cash = UM" || fail "A: nilai detail salah"
      [[ "$(jd '.data.paid_to')" == "${E2E_USER^^}" ]] && pass "K: paid_to default = user login" || fail "K: paid_to=$(jd '.data.paid_to')"
      [[ -n "$(jd '.data.received_from // empty')" ]] && pass "K: received_from terisi" || fail "K: received_from kosong"
      [[ "$(jd '[.data.items[]|select(.item_type=="UM")]|length')" == 1 && "$(jd '[.data.items[]|select(.item_type=="CASH")]|length')" == 1 ]] \
        && pass "A: item UM(kredit) + kas" || fail "A: komposisi item salah"
      check_journal "$TXA" "A"
      req "$CK_S" GET "$LPJ/$TXA/receipt"; expect 200 "L: kwitansi authorized"
      [[ "$(jn '.data.total')" == "$UM_AMT" ]] && pass "L: total kwitansi = nilai UM" || fail "L: total=$(jd '.data.total')"
      [[ -n "$(jd '.data.amount_in_words // empty')" ]] && pass "L: terbilang terisi" || fail "L: terbilang kosong"
      [[ "$(jd '.data.printed_by')" == "${E2E_USER^^}" ]] && pass "L: printed_by dari sesi" || fail "L: printed_by=$(jd '.data.printed_by')"
      req "$CK_S" GET "$LPJ/$TXA/receipt?printed_by=HACKER"
      [[ "$(jd '.data.printed_by')" != HACKER ]] && pass "L: printed_by klien diabaikan" || fail "L: printed_by dipalsukan"
      # H: sudah LPJ
      post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" '[]')"; expect 422 "H: UM sudah LPJ → 422"
      req "$CK_S" GET "$LPJ/lookup/open-cash-advance?employee_id=$EMP_ID"
      [[ "$(jd --arg n "$UM_NO" '[.data.rows[]|select(.transaction_no==$n)]|length' 2>/dev/null || echo 0)" == 0 ]] && pass "A: UM hilang dari lookup open" || fail "A: UM masih di lookup open"
    else fail "A: LPJ tidak AUTHORIZED"; fi
  }

  # ── Kasus B (+F manipulasi, H' 409) : sebagian + G ──
  echo "-- B sebagian + G"
  make_um B 100000 && {
    ITB='[{"item_type":"G","gl_code":"530310","amount":20000,"description":"E2E biaya"}]'
    # F: field palsu di body diabaikan
    post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" "$ITB" '{"ref_amount":1,"amount":1,"total_amount":1,"fund_entity":9,"user_id":"HACKER","inputer":"HACKER"}')"
    expect 200 "B submit (+ body palsu)"
    [[ "$(jn '.data.preview.ref_amount')" == "$UM_AMT" && "$(jn '.data.preview.cash_amount')" == "$(( UM_AMT - 20000 ))" && "$(jn '.data.preview.total_items')" == 20000 ]] \
      && pass "F: preview memakai nilai DB (ref=$UM_AMT, cash=$((UM_AMT-20000)))" || fail "F: preview ikut nilai klien: $(jd '.data.preview')"
    SB=$(sid)
    post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" '[]')"; expect 409 "H: pengajuan ganda UM sama → 409"
    if approve_wait "$SB"; then
      TXB="$RESULT"; REPORT_TX+=("B:$TXB")
      req "$CK_S" GET "$LPJ/$TXB"
      [[ "$(jn '.data.amount')" == "$UM_AMT" && "$(jn '.data.cash_amount')" == "$(( UM_AMT - 20000 ))" ]] && pass "B: amount=ref, kas=selisih" || fail "B: nilai salah ($(jd '[.data.amount,.data.cash_amount]'))"
      [[ "$(jd '.data.inputer')" != HACKER ]] && pass "F: inputer dari sesi (bukan body)" || fail "F: inputer dipalsukan"
      [[ "$(jd '[.data.items[]|select(.item_type=="G" and .account_no=="530310")]|length')" == 1 ]] && pass "B: item G tercatat" || fail "B: item G tidak ada"
      check_journal "$TXB" "B"
      if [[ -n "$DSN" ]]; then
        N=$(db "SELECT COUNT(*) FROM transaction.accounttransactionitem ati JOIN transaction.transactionitem ti ON ti.transactionitemid=ati.transactionitemid WHERE ti.transactionid=$TXB AND ti.transactionitemtype='G'")
        [[ "$N" == 0 ]] && pass "B: item G tanpa accounttransactionitem" || fail "B: item G punya ati ($N)"
        R=$(db "SELECT returnamount FROM transaction.cashadvancereturninfo WHERE returntransactionid=$TXB")
        [[ "${R%.*}" == "$(( UM_AMT - 20000 ))" ]] && pass "B: returnamount = kas" || fail "B: returnamount=$R"
      else skip "B: cek ati/returnamount butuh DB"; fi
    else fail "B: LPJ tidak AUTHORIZED"; fi
  }

  # ── Kasus C: Σ items = UM ──
  echo "-- C habis dibelanjakan"
  make_um C 50000 && {
    post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" '[{"item_type":"G","gl_code":"530310","amount":50000}]')"; expect 200 "C submit"
    [[ "$(jn '.data.preview.cash_amount')" == 0 ]] && pass "C: preview cash = 0" || fail "C: preview cash $(jd '.data.preview.cash_amount')"
    if approve_wait "$(sid)"; then
      TXC="$RESULT"; REPORT_TX+=("C:$TXC")
      req "$CK_S" GET "$LPJ/$TXC"
      [[ "$(jd '[.data.items[]|select(.item_type=="CASH")]|length')" == 0 ]] && pass "C: tanpa item kas" || fail "C: ada item kas"
      [[ "$(jn '.data.cash_amount')" == 0 ]] && pass "C: returnamount = 0" || fail "C: cash_amount=$(jd '.data.cash_amount')"
      check_journal "$TXC" "C"
      if [[ -n "$DSN" ]]; then
        N=$(db "SELECT COUNT(*) FROM transaction.budgettransaction bt JOIN transaction.transactionitem ti ON ti.transactionitemid=bt.transactionitemid WHERE ti.transactionid=$TXC")
        [[ "$N" == 0 ]] && pass "C: tanpa budget return" || fail "C: budget return ada ($N)"
      fi
    else fail "C: LPJ tidak AUTHORIZED"; fi
  }

  # ── Kasus D + D' + E + G(employee lain) ──
  echo "-- D penyaluran / validasi"
  req "$CK_S" GET "$LPJ/lookup/dist-product"; PROD=$(jd '.data.rows[0].account_no // empty')
  FUND="$KAS_FUND"
  if [[ -z "$FUND" ]]; then req "$CK_S" GET "$LPJ/lookup/fund-product-account?cash_account_no=$KAS_OK"; FUND=$(jd '.data.rows[0].account_no // empty'); fi
  if [[ -z "$PROD" || -z "$FUND" ]]; then skip "D: tidak ada produk penyaluran / sumber dana di cabang $PRIMARY"
  else
    make_um D 100000 && {
      ITD=$(jq -n --arg p "$PROD" '[{item_type:"D",product_account_no:$p,fund_entity:1,ashnaf:"S",amount:20000},{item_type:"D",product_account_no:$p,fund_entity:2,amount:10000}]')
      XF=$(jq -n --arg f "$FUND" '{fund_account_no:$f}')
      # D': kas amil + D → 422
      if [[ -n "$KAS_AMIL" ]]; then
        post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_AMIL" "$ITD" "$XF")"; expect 422 "D': kas amil + item D → 422"
      else skip "D': tidak ada kas amil di cabang $PRIMARY"; fi
      # E: Σ items > ref
      post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" "$(jq -n --arg p "$PROD" --argjson a "$((UM_AMT+1))" '[{item_type:"D",product_account_no:$p,fund_entity:1,ashnaf:"S",amount:$a}]')" "$XF")"
      expect 422 "E: Σ items > UM → 422"
      # G: UM karyawan lain
      if [[ -n "$EMP2_ID" ]]; then
        B2=$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" '[]' | jq --arg e "$EMP2_ID" '.employee_id=$e')
        post_lpj "$B2"; expect 422 "G: UM karyawan lain → 422"
      else skip "G: hanya 1 karyawan di lookup"; fi
      # D
      post_lpj "$(lpj_body "$UM_NO" "$UM_ITEM" "$KAS_OK" "$ITD" "$XF")"; expect 200 "D submit"
      if approve_wait "$(sid)"; then
        TXD="$RESULT"; REPORT_TX+=("D:$TXD")
        req "$CK_S" GET "$LPJ/$TXD"
        [[ "$(jn '.data.cash_amount')" == "$(( UM_AMT - 30000 ))" ]] && pass "D: kas = ref − ΣD" || fail "D: kas=$(jd '.data.cash_amount')"
        [[ "$(jd '[.data.items[]|select(.item_type=="D")|.ashnaf]|sort|join(",")')" == "L,S" ]] && pass "D: ashnaf S (fund_entity 1) & L (fund_entity ≠ 1)" || fail "D: ashnaf=$(jd '[.data.items[]|select(.item_type=="D")|.ashnaf]')"
        check_journal "$TXD" "D"
        if [[ -n "$DSN" ]]; then
          N=$(db "SELECT COUNT(*) FROM transaction.accounttransactionitem ati JOIN transaction.transactionitem ti ON ti.transactionitemid=ati.transactionitemid WHERE ti.transactionid=$TXD AND ati.accounttitype='Z' AND ati.fundaccountno='$FUND'")
          [[ "$N" == 2 ]] && pass "D: ati 'Z' + fundaccountno tersimpan (2 baris)" || fail "D: ati Z/fundaccountno = $N"
        else skip "D: cek ati butuh DB"; fi
      else fail "D: LPJ tidak AUTHORIZED"; fi
    }
  fi

  # ── Budget return (hanya bila ada UM berbudget terbuka di cabang uji) ──
  echo "-- J budget return"
  if [[ -z "$DSN" ]]; then skip "J: butuh DB read-only untuk mencari UM berbudget"
  else
    ROW=$(db "SELECT t.transactionno||'|'||ti.transactionitemid||'|'||bt.budgetid||'|'||ar.employeeid FROM transaction.transaction t JOIN transaction.transactionitem ti ON ti.transactionid=t.transactionid JOIN transaction.accounttransactionitem ati ON ati.transactionitemid=ti.transactionitemid JOIN transaction.accountreceivable ar ON ar.accountno=ati.accountno AND ar.accountreceivabletype='C' JOIN transaction.budgettransaction bt ON bt.transactionitemid=ti.transactionitemid WHERE t.transactioncode='CA' AND t.authstatus='T' AND t.branchcode='$PRIMARY' AND ati.accounttitype='C' AND ati.cattype='D' AND ati.returntransactionitemid IS NULL AND bt.budgetid>0 ORDER BY t.transactionid DESC LIMIT 1" || true)
    if [[ -z "$ROW" ]]; then skip "J: tidak ada UM berbudget terbuka di cabang $PRIMARY (budget tidak dibuat oleh test)"
    else
      IFS='|' read -r BNO BITEM BID BEMP <<<"$ROW"
      req "$CK_S" GET "$LPJ/lookup/open-cash-advance?employee_id=$BEMP"
      BAMT=$(jd --arg n "$BNO" '[.data.rows[]|select(.transaction_no==$n)][0].amount // empty')
      if [[ -z "$BAMT" ]]; then skip "J: UM $BNO tidak ada di lookup (mungkin ada pengajuan lain)"
      else
        REAL0=$(db "SELECT realization FROM transaction.budget WHERE budgetid=$BID")
        BB=$(jq -n --arg d "$TODAY" --arg no "$BNO" --argjson it "$BITEM" --arg e "$BEMP" --arg k "$KAS_OK" --arg t "$TAG LPJ budget" \
             '{actual_date:$d,employee_id:$e,employee_name:"",ref_transaction_no:$no,ref_transaction_item_id:$it,cash_account_no:$k,reference_no:"E2E",description:$t,items:[]}')
        post_lpj "$BB"; expect 200 "J submit LPJ UM berbudget $BNO"
        if approve_wait "$(sid)"; then
          REPORT_TX+=("J:$RESULT")
          REAL1=$(db "SELECT realization FROM transaction.budget WHERE budgetid=$BID")
          EXP=$(awk -v a="$REAL0" -v b="$BAMT" 'BEGIN{printf "%.2f", a-b}')
          [[ "$(awk -v a="$REAL1" 'BEGIN{printf "%.2f", a}')" == "$EXP" ]] && pass "J: budget.realization turun sebesar kas ($BAMT)" || fail "J: realization $REAL0 → $REAL1 (harapan $EXP)"
          N=$(db "SELECT COUNT(*) FROM transaction.budgettransaction bt JOIN transaction.transactionitem ti ON ti.transactionitemid=bt.transactionitemid WHERE ti.transactionid=$RESULT AND bt.budgettranstype='R'")
          [[ "$N" == 1 ]] && pass "J: budgettransaction 'R' pada item kas" || fail "J: budgettransaction R = $N"
        else fail "J: LPJ berbudget tidak AUTHORIZED"; fi
      fi
    fi
  fi
  fi  # prasyarat

  echo
  echo "Transaksi uji yang terposting (tidak ada jalur hapus resmi): ${REPORT_TX[*]:-tidak ada}"
  [[ "${E2E_CLEANUP:-0}" == 1 ]] && echo "E2E_CLEANUP=1: tidak ada yang dihapus (transaksi terposting)."
fi

echo
echo "== Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
(( FAIL == 0 ))
