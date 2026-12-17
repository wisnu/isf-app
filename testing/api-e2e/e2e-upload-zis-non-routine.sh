#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Upload ZIS Non Rutin (fFundCollectionUploadBank, batch type 'B')
# Portal: zakat (BFF default :7000, auth berbasis cookie)
# Spec  : docs/todos/2026-12-18-001-upload-zis-non-routine/specs.md
#
# Kredensial dibaca dari environment — TIDAK ada secret di file ini:
#   ACC_USER / ACC_PASS        maker (wajib), role ACC/KEU
#   SPV_USER / SPV_PASS        checker (opsional; tanpa ini approve/hapus dilewati)
#   NOMENU_USER / NOMENU_PASS  user TANPA menu upload ZNR (opsional; tes 403 MENU_DENIED)
#   SINGLE_USER / SINGLE_PASS  user branch_access='single' (opsional; tes scope cabang by-id)
# Konfigurasi:
#   BFF_URL                    default http://localhost:7000 (atau argumen $1 = port)
#   ZNR_FIXTURE_DIR            default testing/ui-e2e/fixtures (berisi data ASLI — jangan di-commit)
#   ZNR_FIXTURE_MANDIRI        override path .xls/.xlsx Mandiri (default: <dir>/mandiri*.xls*)
#   ZNR_FIXTURE_BSI            override path .xlsx BSI           (default: <dir>/bsi*.xlsx)
#   ZNR_FIXTURE_BSM            override path .csv BSM            (default: <dir>/bsm*.csv)
#   ZNR_MANDIRI_ACCOUNT_NO / ZNR_BSI_ACCOUNT_NO   cashaccount.accountno uji (default: auto dari /banks)
# Flag destruktif (default OFF — memposting/menghapus transaksi di DB dev):
#   ZNR_E2E_SUBMIT=1           submit sebagian baris valid hasil parse fixture (maks 2 baris)
#   ZNR_E2E_DELETE=1           (butuh ZNR_E2E_SUBMIT=1 + SPV_*) approve lalu hapus HANYA batch buatan skrip ini
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

BFF_URL="${BFF_URL:-${1:+http://localhost:$1}}"
BFF_URL="${BFF_URL:-http://localhost:7000}"
BASE_URL="${BASE_URL:-$BFF_URL}"
API="${BASE_URL}/api/finance/upload/zis-non-routine"

: "${ACC_USER:?ACC_USER wajib di-set (maker, role ACC/KEU)}"
: "${ACC_PASS:?ACC_PASS wajib di-set}"
SPV_USER="${SPV_USER:-}";       SPV_PASS="${SPV_PASS:-}"
NOMENU_USER="${NOMENU_USER:-}"; NOMENU_PASS="${NOMENU_PASS:-}"
SINGLE_USER="${SINGLE_USER:-}"; SINGLE_PASS="${SINGLE_PASS:-}"
ZNR_FIXTURE_DIR="${ZNR_FIXTURE_DIR:-$REPO_ROOT/testing/ui-e2e/fixtures}"
ZNR_E2E_SUBMIT="${ZNR_E2E_SUBMIT:-0}"
ZNR_E2E_DELETE="${ZNR_E2E_DELETE:-0}"
MANDIRI_ACCOUNT_NO="${ZNR_MANDIRI_ACCOUNT_NO:-}"
BSI_ACCOUNT_NO="${ZNR_BSI_ACCOUNT_NO:-}"

TMP_DIR="$(mktemp -d)"
COOKIE_ACC="$TMP_DIR/acc.cookies"
COOKIE_SPV="$TMP_DIR/spv.cookies"
COOKIE_NOMENU="$TMP_DIR/nomenu.cookies"
COOKIE_SINGLE="$TMP_DIR/single.cookies"
trap 'rm -rf "$TMP_DIR"' EXIT

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
skip()    { echo -e "  ${YELLOW}↷ SKIP${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

HTTP_STATUS=""
HTTP_BODY=""

# http_call METHOD URL COOKIE_MODE [JSON_PAYLOAD]   (cookie_mode: save:<f> | use:<f> | none)
http_call() {
  local method="$1" url="$2" cookie_mode="$3" payload="${4:-}" raw
  local -a args=(-sS -X "$method" -w $'\n%{http_code}')
  case "$cookie_mode" in
    save:*) args+=(-c "${cookie_mode#save:}") ;;
    use:*)  args+=(-b "${cookie_mode#use:}") ;;
  esac
  if [ -n "$payload" ]; then
    args+=(-H "Content-Type: application/json" -d "$payload")
  fi
  raw="$(curl "${args[@]}" "$url")" || fail "Gagal menghubungi $method $url"
  HTTP_STATUS="${raw##*$'\n'}"
  HTTP_BODY="${raw%$'\n'*}"
}

# parse_file COOKIE FILE ACCOUNT_NO  (multipart; --form-string untuk nilai non-file)
parse_file() {
  local cookie="$1" file="$2" account_no="$3" raw
  raw="$(curl -sS -b "$cookie" -w $'\n%{http_code}' \
    --form-string "account_no=$account_no" -F "file=@$file" "$API/parse")" || fail "Gagal POST /parse"
  HTTP_STATUS="${raw##*$'\n'}"
  HTTP_BODY="${raw%$'\n'*}"
}

assert_status() {
  local expected="$1" label="$2"
  if [ "$HTTP_STATUS" != "$expected" ]; then
    fail "$label — expected HTTP $expected, got HTTP $HTTP_STATUS | body=${HTTP_BODY:0:400}"
  fi
}

jget() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)" 2>/dev/null; }

# find_fixture OVERRIDE GLOB...  → cetak path file pertama yang ada (kosong bila tidak ada)
find_fixture() {
  local override="$1"; shift
  if [ -n "$override" ]; then [ -f "$override" ] && echo "$override"; return 0; fi
  local g f
  for g in "$@"; do
    for f in "$ZNR_FIXTURE_DIR"/$g; do
      [ -f "$f" ] && { echo "$f"; return 0; }
    done
  done
  return 0
}

# bank_account CODE REQUIRE_PRODUCT → accountno pertama (bank_code, supported, [punya produk default])
bank_account() {
  echo "$BANKS_JSON" | CODE="$1" NEED="$2" python3 -c "
import sys, json, os
rows = json.load(sys.stdin)['data']['rows']
need = os.environ['NEED'] == '1'
print(next((r['account_no'] for r in rows if r.get('bank_code') == os.environ['CODE'] and r.get('supported')
            and (r.get('has_default_product') or not need)), ''))" 2>/dev/null || true
}

# login LABEL USER PASS COOKIE → HTTP_STATUS (tanpa mencetak body/cookie)
login() {
  http_call POST "$BASE_URL/api/auth/login" "save:$4" "{\"username\":\"$2\",\"password\":\"$3\"}"
  assert_status "200" "Login $1 ($2)"
  pass "Login $1 berhasil ($2)"
}

# ── 1. Health & Login maker ──────────────────────────────────────────────────
section "1. Setup & Login"
curl -sf "$BASE_URL/health" >/dev/null || fail "BFF tidak dapat diakses di $BASE_URL"
pass "BFF reachable ($BASE_URL)"
login maker "$ACC_USER" "$ACC_PASS" "$COOKIE_ACC"

# ── 2. Guard autentikasi & menu ──────────────────────────────────────────────
section "2. Guard autentikasi & menu"
http_call GET "$API/banks" "none"
case "$HTTP_STATUS" in 401|403) pass "GET /banks tanpa sesi ditolak (HTTP $HTTP_STATUS)" ;; *) fail "GET /banks tanpa sesi seharusnya 401/403, dapat $HTTP_STATUS" ;; esac

if [ -n "$NOMENU_USER" ]; then
  login nomenu "$NOMENU_USER" "$NOMENU_PASS" "$COOKIE_NOMENU"
  for ep in "GET|$API/banks|" "GET|$API/batches|" "GET|$API/batches/1|" "DELETE|$API/batches/1|" \
            "POST|$API/submit|{\"filename\":\"x.xls\",\"description\":\"X\",\"account_no\":\"X\",\"rows\":[]}"; do
    IFS='|' read -r m u p <<<"$ep"
    http_call "$m" "$u" "use:$COOKIE_NOMENU" "$p"
    assert_status "403" "$m ${u#$API} tanpa menu"
    echo "$HTTP_BODY" | grep -q "MENU_DENIED" || fail "$m ${u#$API}: kode MENU_DENIED tidak ditemukan"
  done
  pass "Endpoint tanpa menu → 403 MENU_DENIED (banks, batches, detail, delete, submit)"
else
  skip "403 tanpa menu (set NOMENU_USER/NOMENU_PASS)"
fi

# ── 3. GET /banks ────────────────────────────────────────────────────────────
section "3. GET /banks"
http_call GET "$API/banks" "use:$COOKIE_ACC"
assert_status "200" "GET /banks"
BANKS_JSON="$HTTP_BODY"
N_BANKS=$(echo "$BANKS_JSON" | jget "len(d['data']['rows'])" || echo 0)
[ "${N_BANKS:-0}" -ge 1 ] || fail "Daftar bank kosong (cek scope cabang user / data cashaccount)"
echo "$BANKS_JSON" | python3 -c "
import sys, json
rows = json.load(sys.stdin)['data']['rows']
for r in rows:
    for k in ('account_no', 'bank_code', 'supported', 'has_default_product', 'accepted_extensions'):
        assert k in r, f'field {k} tidak ada'
    assert isinstance(r['accepted_extensions'], list)
    if r['supported']:
        assert r['accepted_extensions'], f\"bank {r['bank_code']} supported tapi accepted_extensions kosong\"
    else:
        assert not r['accepted_extensions'], f\"bank {r['bank_code']} unsupported tapi punya ekstensi\"
    if r['bank_code'] == '001':
        assert {'xls', 'xlsx'} <= set(r['accepted_extensions']), 'Mandiri harus menerima xls & xlsx'
    if r['bank_code'] == '002':
        assert {'xls', 'xlsx', 'csv'} <= set(r['accepted_extensions']), 'BSI/BSM harus menerima xls, xlsx & csv'
" || fail "Struktur /banks tidak sesuai kontrak (supported/accepted_extensions)"
pass "GET /banks OK ($N_BANKS rekening; supported + accepted_extensions konsisten)"

[ -n "$MANDIRI_ACCOUNT_NO" ] || MANDIRI_ACCOUNT_NO=$(bank_account 001 1)
[ -n "$BSI_ACCOUNT_NO" ]     || BSI_ACCOUNT_NO=$(bank_account 002 1)
NOPRODUCT_ACCOUNT_NO=$(echo "$BANKS_JSON" | jget "next((r['account_no'] for r in d['data']['rows'] if not r.get('has_default_product')), '')" || true)
UNSUPPORTED_ACCOUNT_NO=$(echo "$BANKS_JSON" | jget "next((r['account_no'] for r in d['data']['rows'] if not r.get('supported')), '')" || true)
[ -n "$MANDIRI_ACCOUNT_NO" ] && pass "Rekening Mandiri uji: $MANDIRI_ACCOUNT_NO" || warn "Tidak ada rekening Mandiri (001) berproduk default — langkah terkait dilewati"
[ -n "$BSI_ACCOUNT_NO" ]     && pass "Rekening BSI/BSM uji: $BSI_ACCOUNT_NO"     || warn "Tidak ada rekening BSI/BSM (002) berproduk default — langkah terkait dilewati"

# ── 4. Defaults ──────────────────────────────────────────────────────────────
section "4. GET /banks/{account_no}/defaults"
if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  http_call GET "$API/banks/$MANDIRI_ACCOUNT_NO/defaults" "use:$COOKIE_ACC"
  assert_status "200" "Defaults Mandiri"
  PROD_NAME=$(echo "$HTTP_BODY" | jget "d['data'].get('default_product_name') or ''" || true)
  DONOR_NAME=$(echo "$HTTP_BODY" | jget "d['data'].get('default_donor_name') or ''" || true)
  [ -n "$PROD_NAME" ]  || fail "default_product_name kosong"
  [ -n "$DONOR_NAME" ] || fail "default_donor_name kosong"
  pass "Defaults Mandiri OK (produk=$PROD_NAME, donatur=$DONOR_NAME)"
else
  skip "defaults Mandiri (tidak ada rekening uji)"
fi

if [ -n "$NOPRODUCT_ACCOUNT_NO" ]; then
  http_call GET "$API/banks/$NOPRODUCT_ACCOUNT_NO/defaults" "use:$COOKIE_ACC"
  assert_status "422" "Defaults rekening tanpa productid"
  pass "Rekening tanpa productid → 422"
else
  skip "defaults tanpa productid (semua rekening di /banks punya produk default)"
fi

http_call GET "$API/banks/REK-TIDAK-ADA-$$/defaults" "use:$COOKIE_ACC"
assert_status "404" "Defaults rekening tidak ada"
pass "Rekening tak dikenal → 404"

# ── 5. Parse: guard ──────────────────────────────────────────────────────────
section "5. POST /parse — guard format & bank"
printf 'bukan,file,mutasi\n' > "$TMP_DIR/dummy.csv"
printf 'bukan file mutasi\n' > "$TMP_DIR/dummy.txt"
ANY_ACCOUNT_NO="${MANDIRI_ACCOUNT_NO:-${BSI_ACCOUNT_NO:-}}"

if [ -n "$ANY_ACCOUNT_NO" ]; then
  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.txt" "$ANY_ACCOUNT_NO"
  case "$HTTP_STATUS" in 400|415|422) pass "Ekstensi .txt ditolak (HTTP $HTTP_STATUS)" ;; *) fail "Ekstensi .txt seharusnya ditolak (400/415/422), dapat HTTP $HTTP_STATUS | ${HTTP_BODY:0:300}" ;; esac
  [ "$HTTP_STATUS" = "422" ] || warn "Ditolak dengan HTTP $HTTP_STATUS (spec: 422)"
fi
if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  # csv bukan layout Mandiri → ditolak per-bank (format per bank)
  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.csv" "$MANDIRI_ACCOUNT_NO"
  assert_status "422" "Mandiri tidak menerima .csv"
  pass ".csv pada rekening Mandiri ditolak 422"
  # isi bukan OLE2 padahal berekstensi .xls
  cp "$TMP_DIR/dummy.txt" "$TMP_DIR/palsu.xls"
  parse_file "$COOKIE_ACC" "$TMP_DIR/palsu.xls" "$MANDIRI_ACCOUNT_NO"
  # BFF memeriksa signature file (services/upload.py) → 415 sebelum sampai api-python
  assert_status "415" "Signature .xls palsu"
  pass "Isi file tak sesuai ekstensi (.xls palsu) → 415"
fi
if [ -n "$UNSUPPORTED_ACCOUNT_NO" ]; then
  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.csv" "$UNSUPPORTED_ACCOUNT_NO"
  assert_status "422" "Bank belum didukung"
  echo "$HTTP_BODY" | grep -qi "belum didukung" || fail "Pesan 'belum didukung' tidak ditemukan: ${HTTP_BODY:0:300}"
  pass "Bank belum didukung → 422 + pesan jelas"
else
  skip "bank belum didukung (semua rekening di /banks didukung)"
fi
parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.csv" "REK-TIDAK-ADA-$$"
assert_status "404" "Parse rekening tidak ada"
pass "Parse rekening tak dikenal → 404"

# ── 6. Parse fixture (data asli, tidak di-commit) ────────────────────────────
section "6. POST /parse — fixture ($ZNR_FIXTURE_DIR)"
FIX_MANDIRI="$(find_fixture "${ZNR_FIXTURE_MANDIRI:-}" 'mandiri*.xls' 'mandiri*.xlsx')"
FIX_BSI="$(find_fixture "${ZNR_FIXTURE_BSI:-}" 'bsi*.xlsx' 'bsi*.xls')"
FIX_BSM="$(find_fixture "${ZNR_FIXTURE_BSM:-}" 'bsm*.csv' 'bsi*.csv')"
PARSE_BODY=""

# check_fixture LABEL FILE ACCOUNT_NO [keep=1 → simpan hasil ke PARSE_BODY]
check_fixture() {
  local label="$1" file="$2" acc="$3" keep="${4:-0}"
  if [ -z "$file" ];  then skip "fixture $label (file tidak ada di $ZNR_FIXTURE_DIR / env override)"; return 0; fi
  if [ -z "$acc" ];   then skip "fixture $label (tidak ada rekening uji bank terkait)"; return 0; fi
  parse_file "$COOKIE_ACC" "$file" "$acc"
  assert_status "200" "Parse fixture $label"
  local t_rec t_inv
  t_rec=$(echo "$HTTP_BODY" | jget "d['data']['summary']['total_record']")
  t_inv=$(echo "$HTTP_BODY" | jget "d['data']['summary']['total_invalid']")
  [ "${t_rec:-0}" -ge 1 ] || fail "Fixture $label: total_record=0 (layout tidak terbaca)"
  echo "$HTTP_BODY" | python3 -c "
import sys, json
d = json.load(sys.stdin)['data']
assert d['rows'], 'rows kosong'
for r in d['rows']:
    assert r['transaction_date'][4] == '-', 'tanggal bukan ISO'
    assert r['amount'] > 0 or not r['is_valid'], 'baris valid dengan nominal <= 0'
" || fail "Fixture $label: bentuk baris tidak sesuai kontrak"
  pass "Parse $label OK (total_record=$t_rec, total_invalid=$t_inv)"
  if [ "$keep" = "1" ]; then PARSE_BODY="$HTTP_BODY"; fi
}
check_fixture "Mandiri .xls"  "$FIX_MANDIRI" "$MANDIRI_ACCOUNT_NO" 1
check_fixture "BSI .xlsx"     "$FIX_BSI"     "$BSI_ACCOUNT_NO"
check_fixture "BSM .csv"      "$FIX_BSM"     "$BSI_ACCOUNT_NO"

# ── 7. Submit (negatif selalu; positif di balik flag) ────────────────────────
section "7. POST /submit"
SUB_ID=""
SUB_STATUS=""
if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  http_call POST "$API/submit" "use:$COOKIE_ACC" \
    "{\"filename\":\"e2e.xls\",\"description\":\"E2E KOSONG\",\"account_no\":\"$MANDIRI_ACCOUNT_NO\",\"rows\":[]}"
  case "$HTTP_STATUS" in 400|422) pass "Submit tanpa baris ditolak (HTTP $HTTP_STATUS)" ;; *) fail "Submit rows kosong seharusnya 400/422, dapat $HTTP_STATUS" ;; esac

  # nominal 0 + is_valid=true palsu + total_amount palsu: server menghitung ulang, tidak mempercayai client
  http_call POST "$API/submit" "use:$COOKIE_ACC" \
    "{\"filename\":\"e2e.xls\",\"description\":\"E2E NOMINAL NOL\",\"account_no\":\"$MANDIRI_ACCOUNT_NO\",\"total_amount\":999999999,\"rows\":[{\"row_no\":2,\"transaction_date\":\"2026-12-01\",\"description\":\"TRANSFER DARI E2E\",\"amount\":0,\"donor_id\":1,\"donor_name_from_desc\":\"\",\"is_donor_registered\":\"F\",\"is_valid\":true,\"process_message\":\"Valid\"}]}"
  assert_status "422" "Submit nominal 0 (is_valid=true palsu)"
  pass "Revalidasi server: nominal 0 ditolak walau is_valid=true & total_amount palsu"

  http_call POST "$API/submit" "use:$COOKIE_ACC" \
    "{\"filename\":\"e2e.xls\",\"description\":\"E2E REK TAK ADA\",\"account_no\":\"REK-TIDAK-ADA-$$\",\"rows\":[{\"row_no\":2,\"transaction_date\":\"2026-12-01\",\"description\":\"X\",\"amount\":1000,\"is_valid\":true}]}"
  assert_status "404" "Submit rekening tidak ada"
  pass "Submit rekening tak dikenal → 404"
else
  skip "submit negatif (tidak ada rekening Mandiri uji)"
fi

if [ "$ZNR_E2E_SUBMIT" = "1" ]; then
  if [ -n "$PARSE_BODY" ] && [ -n "$MANDIRI_ACCOUNT_NO" ]; then
    # Hanya baris valid, maks 2 — membatasi data yang diposting ke DB dev
    GOOD=$(echo "$PARSE_BODY" | ACC="$MANDIRI_ACCOUNT_NO" python3 -c "
import sys, json, os
d = json.load(sys.stdin)['data']
rows = [r for r in d['rows'] if r.get('is_valid')][:2]
print(json.dumps({'filename': d['filename'], 'description': 'E2E UPLOAD ZIS NON RUTIN',
                  'account_no': os.environ['ACC'], 'rows': rows}) if rows else '')")
    if [ -n "$GOOD" ]; then
      http_call POST "$API/submit" "use:$COOKIE_ACC" "$GOOD"
      assert_status "200" "Submit valid"
      SUB_ID=$(echo "$HTTP_BODY" | jget "d['data']['submission_id']")
      SUB_STATUS=$(echo "$HTTP_BODY" | jget "d['data']['status']")
      pass "Submit berhasil → submission_id=$SUB_ID (status=$SUB_STATUS)"

      # Maker tidak boleh meng-approve submission miliknya sendiri
      if [ "$SUB_STATUS" = "PENDING" ]; then
        http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" "use:$COOKIE_ACC" "{}"
        assert_status "403" "Maker approve submission sendiri"
        pass "Maker approve sendiri → 403"
      else
        skip "self-approve (submission sudah $SUB_STATUS otomatis ≤ limit)"
      fi
    else
      skip "submit valid (tidak ada baris valid di fixture — mungkin sudah pernah di-upload / duplikat)"
    fi
  else
    skip "submit valid (butuh fixture Mandiri + rekening uji)"
  fi
else
  skip "submit positif (set ZNR_E2E_SUBMIT=1 — memposting transaksi ke DB dev)"
fi

# ── 8. List batches ──────────────────────────────────────────────────────────
section "8. GET /batches (type B)"
http_call GET "$API/batches?page=1&limit=100" "use:$COOKIE_ACC"
assert_status "200" "GET /batches"
LIST_BODY="$HTTP_BODY"
B_TOTAL=$(echo "$LIST_BODY" | jget "d['data']['pagination']['total']")
pass "GET /batches OK (total=$B_TOTAL)"
http_call GET "$API/batches?page=1&limit=1000" "use:$COOKIE_ACC"
case "$HTTP_STATUS" in 400|422) pass "limit > 100 ditolak (HTTP $HTTP_STATUS)" ;; *) fail "limit > 100 seharusnya 400/422, dapat $HTTP_STATUS" ;; esac

# ── 9. Detail batch lama (read-only) + guard periode tertutup ────────────────
section "9. GET /batches/{id} (read-only)"
FIRST_BATCH=$(echo "$LIST_BODY" | jget "next((r['batch_id'] for r in d['data']['rows'] if r.get('auth_status')=='A'), '')" || true)
if [ -n "$FIRST_BATCH" ]; then
  http_call GET "$API/batches/$FIRST_BATCH" "use:$COOKIE_ACC"
  assert_status "200" "GET /batches/$FIRST_BATCH"
  echo "$HTTP_BODY" | python3 -c "
import sys, json
d = json.load(sys.stdin)['data']
for k in ('batch_id', 'items', 'can_delete', 'delete_blocked_reason', 'total_record'):
    assert k in d, f'field {k} tidak ada'
assert d['can_delete'] or d['delete_blocked_reason'], 'can_delete=false wajib punya alasan'
" || fail "Struktur detail batch tidak sesuai kontrak"
  pass "Detail batch #$FIRST_BATCH OK ($(echo "$HTTP_BODY" | jget "len(d['data']['items'])") item)"

  # Cari batch yang diblokir karena periode ditutup (maks 15 detail diperiksa)
  CLOSED_ID=""
  for id in $(echo "$LIST_BODY" | jget "' '.join(str(r['batch_id']) for r in d['data']['rows'] if r.get('auth_status')=='A')" | tr ' ' '\n' | head -15); do
    http_call GET "$API/batches/$id" "use:$COOKIE_ACC"
    [ "$HTTP_STATUS" = "200" ] || continue
    if [ "$(echo "$HTTP_BODY" | jget "d['data']['can_delete'] is False and 'ditutup' in (d['data']['delete_blocked_reason'] or '')")" = "True" ]; then
      CLOSED_ID="$id"; break
    fi
  done
  if [ -n "$CLOSED_ID" ]; then
    pass "Batch #$CLOSED_ID periode tertutup → can_delete=false + alasan (tanpa DELETE)"
  else
    skip "guard periode tertutup (tidak ada batch 'B' terotorisasi di periode tertutup pada 15 batch pertama)"
  fi
else
  skip "detail (belum ada batch type B terotorisasi yang terlihat oleh user ini)"
fi
http_call GET "$API/batches/999999999" "use:$COOKIE_ACC"
assert_status "404" "Detail batch tidak ada"
pass "Batch tak ada → 404"

# ── 10. Scope cabang (user single) ───────────────────────────────────────────
section "10. Scope cabang (branch_access=single)"
if [ -n "$SINGLE_USER" ]; then
  login single "$SINGLE_USER" "$SINGLE_PASS" "$COOKIE_SINGLE"
  http_call GET "$API/batches?page=1&limit=100" "use:$COOKIE_SINGLE"
  assert_status "200" "List batches user single"
  echo "$LIST_BODY" > "$TMP_DIR/list_acc.json"
  echo "$HTTP_BODY" > "$TMP_DIR/list_single.json"
  OTHER_ID=$(python3 -c "
import json, sys
acc = json.load(open(sys.argv[1]))['data']['rows']
own = {r['batch_id'] for r in json.load(open(sys.argv[2]))['data']['rows']}
print(next((r['batch_id'] for r in acc if r['batch_id'] not in own), ''))" "$TMP_DIR/list_acc.json" "$TMP_DIR/list_single.json" || true)
  if [ -n "$OTHER_ID" ]; then
    http_call GET "$API/batches/$OTHER_ID" "use:$COOKIE_SINGLE"
    assert_status "404" "Detail batch cabang lain (user single)"
    http_call DELETE "$API/batches/$OTHER_ID" "use:$COOKIE_SINGLE"
    assert_status "404" "Hapus batch cabang lain (user single)"
    pass "Batch cabang lain (#$OTHER_ID) → 404 untuk detail & hapus"
  else
    skip "by-id lintas cabang (maker tidak melihat batch di luar cabang user single)"
  fi
else
  skip "scope cabang (set SINGLE_USER/SINGLE_PASS)"
fi

# ── 11. Delete guard ─────────────────────────────────────────────────────────
section "11. DELETE /batches/{id} — guard"
http_call DELETE "$API/batches/999999999" "use:$COOKIE_ACC"
assert_status "404" "Hapus batch tidak ada"
pass "Hapus batch tak ada → 404"

# ── 12. Approve → hapus (hanya batch buatan skrip ini) ───────────────────────
if [ "$ZNR_E2E_DELETE" = "1" ] && [ -n "$SUB_ID" ] && [ -n "$SPV_USER" ]; then
  section "12. Approve upload → hapus batch buatan skrip ($SPV_USER)"
  login checker "$SPV_USER" "$SPV_PASS" "$COOKIE_SPV"
  if [ "$SUB_STATUS" = "PENDING" ]; then
    http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID/approve" "use:$COOKIE_SPV" "{}"
    assert_status "200" "Approve submission $SUB_ID"
    pass "Approve submission $SUB_ID"
  fi
  BATCH_ID=""
  for _ in $(seq 1 30); do
    sleep 1
    http_call GET "$BASE_URL/api/finance/monitoring/authorization/submission/$SUB_ID" "use:$COOKIE_SPV"
    ST=$(echo "$HTTP_BODY" | jget "d['data']['status']" || echo "")
    if [ "$ST" = "AUTHORIZED" ]; then
      BATCH_ID=$(echo "$HTTP_BODY" | jget "d['data'].get('result_entity_id') or ''")
      break
    elif [ "$ST" = "PENDING" ]; then
      ERR=$(echo "$HTTP_BODY" | jget "d['data'].get('dispatch_error') or ''" || echo "")
      [ -n "$ERR" ] && fail "Dispatch gagal: $ERR"
    fi
  done
  [ -n "$BATCH_ID" ] || fail "Timeout menunggu submission $SUB_ID AUTHORIZED"
  pass "Submission AUTHORIZED → batch_id=$BATCH_ID"

  http_call GET "$API/batches/$BATCH_ID" "use:$COOKIE_SPV"
  assert_status "200" "Detail batch hasil dispatch"
  TXNO=$(echo "$HTTP_BODY" | jget "d['data']['items'][0].get('transaction_no') or ''")
  [ -n "$TXNO" ] || fail "transaction_no kosong pada item pertama"
  pass "Item memiliki transaction_no ($TXNO)"

  # Hapus: HANYA batch $BATCH_ID yang dibuat skrip ini
  http_call DELETE "$API/batches/$BATCH_ID" "use:$COOKIE_ACC"
  assert_status "200" "Submit hapus batch #$BATCH_ID"
  DEL_SUB_ID=$(echo "$HTTP_BODY" | jget "d['data']['submission_id']")
  pass "Pengajuan hapus dibuat (submission_id=$DEL_SUB_ID)"
  http_call DELETE "$API/batches/$BATCH_ID" "use:$COOKIE_ACC"
  assert_status "409" "Pengajuan hapus ganda"
  pass "Pengajuan hapus ganda → 409"

  http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$DEL_SUB_ID/approve" "use:$COOKIE_ACC" "{}"
  assert_status "403" "Maker approve pengajuan hapus sendiri"
  pass "Maker approve hapus sendiri → 403"
  http_call POST "$BASE_URL/api/finance/monitoring/authorization/submission/$DEL_SUB_ID/approve" "use:$COOKIE_SPV" "{}"
  assert_status "200" "Approve hapus batch #$BATCH_ID"
  pass "Rollback hapus diotorisasi (submission_id=$DEL_SUB_ID) — data uji dibersihkan, skrip dapat diulang"
else
  section "12. Approve → hapus"
  skip "approve/hapus (butuh ZNR_E2E_SUBMIT=1, ZNR_E2E_DELETE=1, SPV_USER/SPV_PASS, dan submit yang sukses)"
fi

echo ""
echo -e "${GREEN}${BOLD}E2E Upload ZIS Non Rutin selesai (lihat ↷ SKIP untuk skenario yang dilewati)${NC}"
