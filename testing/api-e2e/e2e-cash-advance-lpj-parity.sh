#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — LPJ / Pengembalian Uang Muka (CAR) parity legacy, lewat BFF :7000 (portal zakat).
# Spesifikasi: docs/todos/2026-12-23-002-cash-advance-lpj-parity/specs.md
# Plan      : docs/todos/2026-12-23-002-cash-advance-lpj-parity/plan.md (Layer 6)
#
# TEMPLATE — dibuat nuwis-doc-gen. Bagian [1]–[4] sudah berjalan setelah Layer 2–3 selesai.
# Bagian [5] (mutasi) = kerangka; nuwis-test-gen mengisi detail (TODO(test-gen)).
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
# Perlu: curl, jq.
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
todo() { SKIP=$((SKIP+1)); echo -e "  ${YELLOW}-${NC} TODO(test-gen): $1"; }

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
  todo "bandingkan cabang tiap kas (perlu field branch_code di lookup atau cek via DB read-only) — pastikan hanya 1 cabang"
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

# ── 5. Mutasi (dev saja; E2E_SEED_LPJ=1) ─────────────────────────────────────
echo; echo "== 5. Kasus posting (E2E_SEED_LPJ=1)"
if [[ "$SEED" != 1 ]]; then
  skip "E2E_SEED_LPJ!=1 — kasus A–D, budget return, penolakan keamanan dilewati"
else
  need_login "$CK_C" "$E2E_CHECKER_USER" "$E2E_CHECKER_PASSWORD"
  # TODO(test-gen): helper make_cash_advance (pola e2e-cash-advance-monitor.sh::make_cash_advance, deskripsi bertag "$TAG"),
  #   approve via $AUTHZ/submission/<id>/approve oleh $CK_C, poll sampai AUTHORIZED, ambil result_entity_id + transaction_no,
  #   helper submit_lpj <json> → SUB_ID, approve_wait <SUB_ID>, db_check (hanya read-only via endpoint detail/list; jurnal via GET detail Fase B).
  todo "A  penuh (items=[]): kredit UM = ref, debit kas = ref; list menampilkan LPJ; UM hilang dari lookup open"
  todo "B  sebagian + G (530310): kas = ref − ΣG; jurnal seimbang; item G tanpa accounttransactionitem; returnamount = kas"
  todo "C  Σ items == ref: tidak ada item kas; returnamount = 0; tidak ada budget return"
  todo "D  item D (produk, ashnaf S, fund_entity 1): GL = gl_for_distribution; saldo produk berkurang; fundaccountno tersimpan; fund_entity≠1 → ashnaf 'L'"
  todo "D' kas amil (is_amil_account=true) + item D → 422 (V15)"
  todo "E  Σ items > ref → 422 'melebihi outstanding'"
  todo "F  body ref_amount/amount/fund_entity dimanipulasi → diabaikan: transaksi memakai nilai DB (cek transaction.amount = ref DB)"
  todo "G  UM milik karyawan lain (employee_id ≠ pemilik) → 422 (V4)"
  todo "H  UM sudah LPJ → 422; dua submit paralel utk UM sama → salah satu 409 (hold guard)"
  todo "I  UM cabang lain: single-branch → 422/404; all-branch tetap ditolak bila cabang sesi ≠ cabang UM (keputusan #5)"
  todo "J  budget return: UM legacy berbudget → budgettransaction 'R' pada item kas + budget.realization turun sebesar kas (verifikasi via inquiry budget); tak ada utk item D/G"
  todo "K  paid_to tersimpan (default user login); receivedfrom = nama karyawan"
  todo "L  (Fase B) GET /{id}/receipt hanya utk authstatus T; cabang lain → 404; terbilang benar"
fi

echo
echo "== Ringkasan: PASS=$PASS FAIL=$FAIL SKIP/TODO=$SKIP"
(( FAIL == 0 ))
