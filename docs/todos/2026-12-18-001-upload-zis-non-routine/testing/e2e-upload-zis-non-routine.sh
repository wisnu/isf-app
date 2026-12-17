#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: Upload ZIS Non Rutin (fFundCollectionUploadBank) — TEMPLATE
# Portal: zakat (BFF default :7000, auth berbasis cookie)
# Spec  : docs/todos/2026-12-18-001-upload-zis-non-routine/specs.md
#
# Kredensial & lokasi fixture dibaca dari environment — TIDAK ada secret di file ini:
#   ACC_USER / ACC_PASS      maker (wajib)   — role ACC/KEU
#   SPV_USER / SPV_PASS      checker (opsional) — SPVKEU; bila kosong, langkah approve/hapus dilewati
#   BFF_URL                  default http://localhost:7000
#   FIXTURE_MANDIRI_XLS      path file mutasi Mandiri .xls ASLI/sintetis   (TODO: sampel asli belum ada)
#   FIXTURE_BSI_XLS          path file mutasi BSI .xls                      (TODO)
#   FIXTURE_BSI_CSV          path file mutasi BSI .csv                      (TODO)
#   MANDIRI_ACCOUNT_NO       cashaccount.accountno rekening Mandiri uji (opsional; default: pilih otomatis dari /banks)
# Contoh:
#   ACC_USER=... ACC_PASS=... FIXTURE_MANDIRI_XLS=/path/mutasi.xls bash testing/api-e2e/e2e-upload-zis-non-routine.sh
set -euo pipefail

BFF_URL="${BFF_URL:-${1:+http://localhost:$1}}"
BFF_URL="${BFF_URL:-http://localhost:7000}"
BASE_URL="${BASE_URL:-$BFF_URL}"
API="${BASE_URL}/api/finance/upload/zis-non-routine"

: "${ACC_USER:?ACC_USER wajib di-set (maker, role ACC/KEU)}"
: "${ACC_PASS:?ACC_PASS wajib di-set}"
SPV_USER="${SPV_USER:-}"
SPV_PASS="${SPV_PASS:-}"
FIXTURE_MANDIRI_XLS="${FIXTURE_MANDIRI_XLS:-}"
FIXTURE_BSI_XLS="${FIXTURE_BSI_XLS:-}"
FIXTURE_BSI_CSV="${FIXTURE_BSI_CSV:-}"
MANDIRI_ACCOUNT_NO="${MANDIRI_ACCOUNT_NO:-}"

TMP_DIR="$(mktemp -d)"
COOKIE_ACC="$TMP_DIR/acc.cookies"
COOKIE_SPV="$TMP_DIR/spv.cookies"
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

# parse_file COOKIE FILE ACCOUNT_NO  → isi HTTP_STATUS/HTTP_BODY (multipart; --form-string untuk nilai non-file)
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

# ── 1. Health & Login maker ──────────────────────────────────────────────────
section "1. Setup & Login ($ACC_USER)"
curl -sf "$BASE_URL/health" >/dev/null || fail "BFF tidak dapat diakses di $BASE_URL"
pass "BFF reachable ($BASE_URL)"

http_call POST "$BASE_URL/api/auth/login" "save:$COOKIE_ACC" \
  "{\"username\":\"$ACC_USER\",\"password\":\"$ACC_PASS\"}"
assert_status "200" "Login $ACC_USER"
pass "Login berhasil: $ACC_USER"

# ── 2. Auth guard ────────────────────────────────────────────────────────────
section "2. Guard autentikasi"
http_call GET "$API/banks" "none"
case "$HTTP_STATUS" in 401|403) pass "GET /banks tanpa sesi ditolak (HTTP $HTTP_STATUS)" ;; *) fail "GET /banks tanpa sesi seharusnya 401/403, dapat $HTTP_STATUS" ;; esac

# ── 3. List banks ────────────────────────────────────────────────────────────
section "3. GET /banks"
http_call GET "$API/banks" "use:$COOKIE_ACC"
assert_status "200" "GET /banks"
BANKS_JSON="$HTTP_BODY"
N_BANKS=$(echo "$BANKS_JSON" | jget "len(d['data']['rows'])" || echo 0)
[ "${N_BANKS:-0}" -ge 1 ] || fail "Daftar bank kosong (cek scope cabang user / data cashaccount)"
pass "GET /banks OK ($N_BANKS rekening)"

# Pilih rekening Mandiri (001) yang didukung & punya produk default (atau MANDIRI_ACCOUNT_NO), serta 1 bank tak didukung (bila ada)
if [ -z "$MANDIRI_ACCOUNT_NO" ]; then
  MANDIRI_ACCOUNT_NO=$(echo "$BANKS_JSON" | jget "next((r['account_no'] for r in d['data']['rows'] if r.get('bank_code')=='001' and r.get('supported') and r.get('has_default_product')), '')" || true)
fi
UNSUPPORTED_ACCOUNT_NO=$(echo "$BANKS_JSON" | jget "next((r['account_no'] for r in d['data']['rows'] if not r.get('supported')), '')" || true)
[ -n "$MANDIRI_ACCOUNT_NO" ] && pass "Rekening Mandiri uji: $MANDIRI_ACCOUNT_NO" || warn "Tidak ada rekening Mandiri (001) berproduk default di /banks — langkah parse/submit dilewati"

# ── 4. Defaults ──────────────────────────────────────────────────────────────
section "4. GET /banks/{account_no}/defaults"
if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  http_call GET "$API/banks/$MANDIRI_ACCOUNT_NO/defaults" "use:$COOKIE_ACC"
  assert_status "200" "GET /banks/$MANDIRI_ACCOUNT_NO/defaults"
  PROD_NAME=$(echo "$HTTP_BODY" | jget "d['data'].get('default_product_name') or ''" || true)
  DONOR_NAME=$(echo "$HTTP_BODY" | jget "d['data'].get('default_donor_name') or ''" || true)
  [ -n "$PROD_NAME" ] || fail "default_product_name kosong"
  [ -n "$DONOR_NAME" ] || fail "default_donor_name kosong"
  pass "Defaults OK (produk=$PROD_NAME, donatur=$DONOR_NAME)"
else
  skip "defaults (tidak ada rekening Mandiri uji)"
fi

http_call GET "$API/banks/REK-TIDAK-ADA-$$/defaults" "use:$COOKIE_ACC"
assert_status "404" "Defaults rekening tidak ada"
pass "Rekening tak dikenal → 404"

# ── 5. Parse: guard format & bank tak didukung ───────────────────────────────
section "5. POST /parse — guard"
printf 'bukan,file,mutasi\n' > "$TMP_DIR/dummy.csv"
printf 'x' > "$TMP_DIR/dummy.exe"

if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.exe" "$MANDIRI_ACCOUNT_NO"
  case "$HTTP_STATUS" in 400|415|422) pass "Ekstensi .exe ditolak (HTTP $HTTP_STATUS)" ;; *) fail "Ekstensi .exe seharusnya ditolak, dapat HTTP $HTTP_STATUS" ;; esac

  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.csv" "$MANDIRI_ACCOUNT_NO"
  assert_status "422" "Mandiri hanya .xls (CSV ditolak)"
  pass ".csv pada bank Mandiri ditolak 422 (format per bank)"
fi

if [ -n "$UNSUPPORTED_ACCOUNT_NO" ]; then
  parse_file "$COOKIE_ACC" "$TMP_DIR/dummy.csv" "$UNSUPPORTED_ACCOUNT_NO"
  assert_status "422" "Bank belum didukung"
  echo "$HTTP_BODY" | grep -qi "belum didukung" || fail "Pesan 'belum didukung' tidak ditemukan: ${HTTP_BODY:0:300}"
  pass "Bank belum didukung → 422 + pesan jelas"
else
  skip "bank belum didukung (semua rekening di /banks didukung)"
fi

# ── 6. Parse fixture (TODO: file sampel asli) ────────────────────────────────
section "6. POST /parse — fixture"
PARSE_BODY=""
if [ -n "$FIXTURE_MANDIRI_XLS" ] && [ -f "$FIXTURE_MANDIRI_XLS" ] && [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  parse_file "$COOKIE_ACC" "$FIXTURE_MANDIRI_XLS" "$MANDIRI_ACCOUNT_NO"
  assert_status "200" "Parse fixture Mandiri"
  PARSE_BODY="$HTTP_BODY"
  T_REC=$(echo "$PARSE_BODY" | jget "d['data']['summary']['total_record']")
  T_INV=$(echo "$PARSE_BODY" | jget "d['data']['summary']['total_invalid']")
  pass "Parse Mandiri OK (total_record=$T_REC, total_invalid=$T_INV)"
else
  # TODO(nuwis-test-gen): sediakan fixture sintetis/asli (header+baris mulai sesuai specs §3 parser per bank)
  skip "fixture Mandiri (set FIXTURE_MANDIRI_XLS=/path/file.xls) — TODO sampel asli"
fi
[ -n "$FIXTURE_BSI_XLS" ] && [ -f "$FIXTURE_BSI_XLS" ] && skip "TODO: assert parse BSI .xls (butuh MANDIRI→BSI_ACCOUNT_NO)" || skip "fixture BSI .xls — TODO"
[ -n "$FIXTURE_BSI_CSV" ] && [ -f "$FIXTURE_BSI_CSV" ] && skip "TODO: assert parse BSI .csv (butuh BSI_ACCOUNT_NO)" || skip "fixture BSI .csv — TODO"

# ── 7. Submit ────────────────────────────────────────────────────────────────
section "7. POST /submit"
SUB_ID=""
if [ -n "$MANDIRI_ACCOUNT_NO" ]; then
  # 7a. rows kosong → ditolak
  http_call POST "$API/submit" "use:$COOKIE_ACC" \
    "{\"filename\":\"e2e.xls\",\"description\":\"E2E KOSONG\",\"account_no\":\"$MANDIRI_ACCOUNT_NO\",\"rows\":[]}"
  case "$HTTP_STATUS" in 400|422) pass "Submit tanpa baris ditolak (HTTP $HTTP_STATUS)" ;; *) fail "Submit rows kosong seharusnya 400/422, dapat $HTTP_STATUS" ;; esac

  # 7b. nominal ≤ 0 → ditolak (server tidak percaya is_valid dari client)
  http_call POST "$API/submit" "use:$COOKIE_ACC" \
    "{\"filename\":\"e2e.xls\",\"description\":\"E2E NOMINAL NOL\",\"account_no\":\"$MANDIRI_ACCOUNT_NO\",\"rows\":[{\"row_no\":2,\"transaction_date\":\"2026-12-01\",\"description\":\"TRANSFER DARI E2E\",\"amount\":0,\"donor_id\":1,\"donor_name_from_desc\":\"\",\"is_donor_registered\":\"F\",\"is_valid\":true,\"process_message\":\"Valid\"}]}"
  assert_status "422" "Submit nominal 0 (is_valid=true palsu)"
  pass "Revalidasi server: nominal 0 ditolak walau is_valid=true"

  # 7c. submit valid dari hasil parse fixture (bila ada & tanpa baris invalid)
  if [ -n "$PARSE_BODY" ] && [ "${T_INV:-1}" = "0" ] && [ "${T_REC:-0}" -ge 1 ]; then
    GOOD=$(echo "$PARSE_BODY" | ACC="$MANDIRI_ACCOUNT_NO" python3 -c "
import sys, json, os
d = json.load(sys.stdin)['data']
print(json.dumps({'filename': d['filename'], 'description': 'E2E UPLOAD ZIS NON RUTIN',
                  'account_no': os.environ['ACC'], 'rows': d['rows']}))")
    http_call POST "$API/submit" "use:$COOKIE_ACC" "$GOOD"
    assert_status "200" "Submit valid"
    SUB_ID=$(echo "$HTTP_BODY" | jget "d['data']['submission_id']")
    SUB_ST=$(echo "$HTTP_BODY" | jget "d['data']['status']")
    pass "Submit berhasil → submission_id=$SUB_ID (status=$SUB_ST)"
  else
    skip "submit valid (butuh fixture Mandiri tanpa baris invalid / belum pernah di-upload — duplikat per rekening)"
  fi
else
  skip "submit (tidak ada rekening Mandiri uji)"
fi

# ── 8. List batches ──────────────────────────────────────────────────────────
section "8. GET /batches (type B)"
http_call GET "$API/batches?page=1&limit=25" "use:$COOKIE_ACC"
assert_status "200" "GET /batches"
B_TOTAL=$(echo "$HTTP_BODY" | jget "d['data']['pagination']['total']")
FIRST_BATCH=$(echo "$HTTP_BODY" | jget "(d['data']['rows'] or [{}])[0].get('batch_id','')" || true)
pass "GET /batches OK (total=$B_TOTAL)"

# ── 9. Detail ────────────────────────────────────────────────────────────────
section "9. GET /batches/{id}"
if [ -n "$FIRST_BATCH" ]; then
  http_call GET "$API/batches/$FIRST_BATCH" "use:$COOKIE_ACC"
  assert_status "200" "GET /batches/$FIRST_BATCH"
  N_ITEMS=$(echo "$HTTP_BODY" | jget "len(d['data']['items'])")
  pass "Detail batch #$FIRST_BATCH OK ($N_ITEMS item)"
else
  skip "detail (belum ada batch type B yang terlihat oleh user ini)"
fi
http_call GET "$API/batches/999999999" "use:$COOKIE_ACC"
assert_status "404" "Detail batch tidak ada"
pass "Batch tak ada → 404"

# ── 10. Delete-submit guard ──────────────────────────────────────────────────
section "10. DELETE /batches/{id} — guard"
http_call DELETE "$API/batches/999999999" "use:$COOKIE_ACC"
assert_status "404" "Hapus batch tidak ada"
pass "Hapus batch tak ada → 404"

# TODO(nuwis-test-gen): batch di periode TERTUTUP → 409 DELETE_CONFLICT (butuh batch uji pada periode ditutup di dev)
# TODO(nuwis-test-gen): batch type M (Multi Bank) lewat endpoint ini → 404 (discriminator 'B')
# TODO(nuwis-test-gen): batch cabang lain oleh user 'single' → 404 (scope cabang)

# ── 11. Opsional: approve → hapus → approve hapus (butuh SPV_USER) ───────────
if [ -n "$SPV_USER" ] && [ -n "$SUB_ID" ]; then
  section "11. SPVKEU approve → detail → hapus ($SPV_USER)"
  http_call POST "$BASE_URL/api/auth/login" "save:$COOKIE_SPV" \
    "{\"username\":\"$SPV_USER\",\"password\":\"$SPV_PASS\"}"
  assert_status "200" "Login $SPV_USER"

  # Submission mungkin sudah AUTHORIZED otomatis (≤ limit SDULBA) → approve boleh gagal/skip
  http_call POST "$BASE_URL/api/finance/monitoring/authorization/$SUB_ID/approve" "use:$COOKIE_SPV" "{}"
  [ "$HTTP_STATUS" = "200" ] && pass "Approve submission $SUB_ID" || warn "Approve HTTP $HTTP_STATUS (mungkin sudah AUTHORIZED otomatis)"

  BATCH_ID=""
  for _ in $(seq 1 20); do
    sleep 1
    http_call GET "$BASE_URL/api/finance/monitoring/authorization/submissions/$SUB_ID" "use:$COOKIE_SPV"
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

  # Submit hapus (maker) → duplikat pengajuan harus 409
  http_call DELETE "$API/batches/$BATCH_ID" "use:$COOKIE_ACC"
  assert_status "200" "Submit hapus batch #$BATCH_ID"
  DEL_SUB_ID=$(echo "$HTTP_BODY" | jget "d['data']['submission_id']")
  pass "Pengajuan hapus dibuat (submission_id=$DEL_SUB_ID)"
  http_call DELETE "$API/batches/$BATCH_ID" "use:$COOKIE_ACC"
  assert_status "409" "Pengajuan hapus ganda"
  pass "Pengajuan hapus ganda → 409"

  http_call POST "$BASE_URL/api/finance/monitoring/authorization/$DEL_SUB_ID/approve" "use:$COOKIE_SPV" "{}"
  assert_status "200" "Approve hapus batch #$BATCH_ID"
  pass "Rollback hapus diotorisasi (submission_id=$DEL_SUB_ID)"
else
  skip "approve/hapus (set SPV_USER/SPV_PASS dan sediakan fixture valid)"
fi

echo ""
echo -e "${GREEN}${BOLD}╔════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  E2E selesai (lihat ↷ SKIP / TODO)     ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Upload ZIS Non Rutin           ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat                         ║${NC}"
echo -e "${GREEN}${BOLD}╚════════════════════════════════════════╝${NC}"
