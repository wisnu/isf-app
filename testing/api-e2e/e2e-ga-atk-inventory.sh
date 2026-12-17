#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
# E2E Smoke Test: Inventaris ATK + 5 Laporan (generalaffair, Portal Zakat)
#
# Usage:
#   OP_USER=GA1 OP_PASS=... QAC_USER=QAC1 QAC_PASS=... bash testing/api-e2e/e2e-ga-atk-inventory.sh
#
# Env var (tanpa default password — wajib di-set; tidak ada secret di file ini):
#   BASE_URL     default http://localhost:7000 (BFF zakat)
#   OP_USER/OP_PASS          operator GA/ADM (menu stationery.* tambah/edit), SINGLE-branch
#   QAC_USER/QAC_PASS        QAC: hanya laporan (view)
#   SINGLE_USER/SINGLE_PASS  user single-branch untuk uji BRANCH_DENIED (default = OP_*)
#   TX_DATE      tanggal transaksi ISO (default hari ini)
#
# Catatan: data uji (unit/item ATK dgn kode E2E-<ts>) tidak dihapus (tanpa DELETE fisik).
# Stock Opname bersifat immutable, sehingga transaksi uji memengaruhi tanggal opname
# terakhir cabang uji — jalankan di DB dev saja.

set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
OP_USER="${OP_USER:?OP_USER wajib di-set}"
OP_PASS="${OP_PASS:?OP_PASS wajib di-set}"
QAC_USER="${QAC_USER:?QAC_USER wajib di-set}"
QAC_PASS="${QAC_PASS:?QAC_PASS wajib di-set}"
SINGLE_USER="${SINGLE_USER:-$OP_USER}"
SINGLE_PASS="${SINGLE_PASS:-$OP_PASS}"
TX_DATE="${TX_DATE:-$(date +%F)}"
DATE_FROM="${DATE_FROM:-$(date -d "$TX_DATE -30 days" +%F)}"

OP_COOKIE="$(mktemp)"; QAC_COOKIE="$(mktemp)"; SINGLE_COOKIE="$(mktemp)"
EXPORT_FILE="$(mktemp --suffix=.xlsx)"
trap 'rm -f "$OP_COOKIE" "$QAC_COOKIE" "$SINGLE_COOKIE" "$EXPORT_FILE"' EXIT

GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

B="$BASE_URL/api/generalaffair/stationery"
R="$BASE_URL/api/generalaffair/report"
HTTP=""; BODY=""

# req <cookie> <METHOD> <url> [json]  → set $HTTP, $BODY
req() {
  local cookie="$1" method="$2" url="$3" data="${4:-}" out
  if [ -n "$data" ]; then
    out=$(curl -s -b "$cookie" -X "$method" "$url" -H "Content-Type: application/json" -d "$data" -w $'\n%{http_code}')
  else
    out=$(curl -s -b "$cookie" -X "$method" "$url" -w $'\n%{http_code}')
  fi
  HTTP="${out##*$'\n'}"
  BODY="${out%$'\n'*}"
}
expect() { # expect <status> <label>
  [ "$HTTP" = "$1" ] && pass "$2 ($HTTP)" || fail "$2 — expected $1, got $HTTP: ${BODY:0:300}"
}
jget() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)" <<<"$BODY"; }
login() { # login <cookie> <user> <pass>
  curl -sf -c "$1" -X POST "$BASE_URL/api/auth/login" -H "Content-Type: application/json" \
    -d "{\"username\": \"$2\", \"password\": \"$3\"}" >/dev/null || fail "Login gagal untuk $2"
  pass "Login OK ($2)"
}
stock_of() { # stock_of <inv_code> → stok cabang user operator
  req "$OP_COOKIE" GET "$B/items/lookup?search=$1"
  [ "$HTTP" = "200" ] || { echo "lookup stok gagal HTTP=$HTTP" >&2; return 1; }
  jget "next(r['stock_qty'] for r in (d['data']['rows'] if isinstance(d['data'], dict) else d['data']) if r['inv_code']=='$1')"
}
tx_body() { # tx_body <inv_id> <qty> [extra-json-fields]
  echo "{\"transaction_date\": \"$TX_DATE\", \"description\": \"e2e ATK\"${3:-}, \"items\": [{\"inv_id\": $1, \"qty\": $2, \"description\": \"e2e\"}]}"
}
num_eq() { python3 -c "import sys; sys.exit(0 if abs(float('$1')-float('$2'))<1e-9 else 1)"; }
check_stock() { # check_stock <code> <expected> <label>
  local got; got=$(stock_of "$1")
  num_eq "$got" "$2" && pass "$3 — stok=$got" || fail "$3 — stok=$got, diharapkan $2"
}

# 6 digit terakhir epoch: kode satuan/ATK maks 10 karakter (E2E+6 = 9, U+6 = 7).
SUF="$(date +%s | tail -c 7)"
CODE="E2E$SUF"

# ── 1. Login ─────────────────────────────────────────────────────────────────
section "Login"
login "$OP_COOKIE" "$OP_USER" "$OP_PASS"
login "$QAC_COOKIE" "$QAC_USER" "$QAC_PASS"
login "$SINGLE_COOKIE" "$SINGLE_USER" "$SINGLE_PASS"

# ── 2. Master: Satuan Unit & ATK ────────────────────────────────────────────
section "Master Satuan Unit ATK"
UNIT_CODE="U$SUF"
req "$OP_COOKIE" POST "$B/units" "{\"inv_unit_code\": \"$UNIT_CODE\", \"inv_unit_name\": \"Unit E2E $SUF\"}"
expect 201 "Create unit"
UNIT_ID=$(jget "d['data']['unit_id']")
# Duplikat = kode + nama sama (kode saja boleh berulang, pola legacy 11x PCS).
req "$OP_COOKIE" POST "$B/units" "{\"inv_unit_code\": \"$UNIT_CODE\", \"inv_unit_name\": \"Unit E2E $SUF\"}"
expect 409 "Satuan duplikat (kode+nama) ditolak"
req "$OP_COOKIE" PUT "$B/units/$UNIT_ID" "{\"inv_unit_code\": \"$UNIT_CODE\", \"inv_unit_name\": \"Unit E2E Edit $SUF\"}"
expect 200 "Update unit"
req "$OP_COOKIE" GET "$B/units?search=$UNIT_CODE&status=all"
expect 200 "List unit"
req "$OP_COOKIE" GET "$B/units/lookup"
expect 200 "Lookup unit aktif"

section "Master ATK"
req "$OP_COOKIE" POST "$B/items" "{\"inv_code\": \"$CODE\", \"inv_name\": \"ATK E2E $SUF\", \"inv_unit_id\": $UNIT_ID}"
expect 201 "Create ATK"
INV_ID=$(jget "d['data']['inv_id']")
# Duplikat = kode + nama sama (kode kategori boleh berulang, pola legacy BLPN/KRTS).
req "$OP_COOKIE" POST "$B/items" "{\"inv_code\": \"$CODE\", \"inv_name\": \"ATK E2E $SUF\", \"inv_unit_id\": $UNIT_ID}"
expect 409 "ATK duplikat (kode+nama) ditolak"
req "$OP_COOKIE" PUT "$B/items/$INV_ID" "{\"inv_code\": \"$CODE\", \"inv_name\": \"ATK E2E Edit $SUF\", \"inv_unit_id\": $UNIT_ID}"
expect 200 "Update ATK"
req "$OP_COOKIE" GET "$B/items?search=$CODE"
expect 200 "List ATK + stok"
req "$OP_COOKIE" GET "$B/items/$INV_ID"
expect 200 "Detail ATK"
check_stock "$CODE" 0 "Stok awal ATK baru"

# ── 3. Transaksi: Penerimaan (+), Pemakaian (-), Retur (-), Hilang/Rusak (-) ─
section "Transaksi mutasi stok"
req "$OP_COOKIE" POST "$B/receipts" "$(tx_body "$INV_ID" 10 ', "po_number": "PO-E2E", "receive_by": "Penerima E2E"')"
expect 201 "Penerimaan +10"
RCPT_ID=$(jget "d['data']['transaction_id']")
RCPT_NO=$(jget "d['data']['transaction_no']")
[ -n "$RCPT_NO" ] && pass "transaction_no auto-generate server — $RCPT_NO" || fail "transaction_no kosong"
check_stock "$CODE" 10 "Setelah penerimaan"

req "$OP_COOKIE" POST "$B/usages" "$(tx_body "$INV_ID" 3)"
expect 201 "Pemakaian -3"
USE_ID=$(jget "d['data']['transaction_id']")
check_stock "$CODE" 7 "Setelah pemakaian"

# Identitas/cabang dari session: body palsu diabaikan (kolom input_user bukan EVIL)
req "$OP_COOKIE" GET "$B/usages/$USE_ID"
expect 200 "Detail pemakaian"
IUSER=$(jget "d['data'].get('input_user','')")
[ "$IUSER" != "EVIL" ] && pass "input_user dari session ($IUSER)" || fail "input_user ter-spoof"

# Edit sebelum opname → boleh (reverse item lama, apply item baru)
req "$OP_COOKIE" PUT "$B/usages/$USE_ID" "$(tx_body "$INV_ID" 2)"
expect 200 "Edit pemakaian 3→2 (belum ada opname ≥ tanggal ini)"
check_stock "$CODE" 8 "Setelah edit pemakaian"

req "$OP_COOKIE" POST "$B/returns" "$(tx_body "$INV_ID" 2)"
expect 201 "Retur -2"
check_stock "$CODE" 6 "Setelah retur"

req "$OP_COOKIE" POST "$B/disposals" "$(tx_body "$INV_ID" 1)"
expect 201 "Hilang/Rusak -1"
check_stock "$CODE" 5 "Setelah hilang/rusak"

section "Validasi: stok negatif & input tidak valid"
req "$OP_COOKIE" POST "$B/usages" "$(tx_body "$INV_ID" 100)"
expect 422 "Stok negatif ditolak"
check_stock "$CODE" 5 "Stok tidak berubah setelah penolakan"
req "$OP_COOKIE" POST "$B/usages" "$(tx_body "$INV_ID" 0)"
expect 422 "qty=0 ditolak"
req "$OP_COOKIE" POST "$B/usages" "{\"transaction_date\": \"$TX_DATE\", \"items\": []}"
expect 422 "items kosong ditolak"
req "$OP_COOKIE" POST "$B/usages" "{\"transaction_date\": \"$TX_DATE\", \"items\": [{\"inv_id\": $INV_ID, \"qty\": 1}, {\"inv_id\": $INV_ID, \"qty\": 1}]}"
expect 422 "inv_id duplikat ditolak"
req "$OP_COOKIE" GET "$B/bogus"
expect 404 "tx_type tidak dikenal → 404"
req "$OP_COOKIE" GET "$B/receipts/$USE_ID"
expect 404 "ID lintas tipe (usage dibuka sbg receipt) → 404"

# ── 4. Stock Opname & immutability ──────────────────────────────────────────
section "Stock Opname"
req "$OP_COOKIE" POST "$B/stock-opnames" "$(tx_body "$INV_ID" 7)"
expect 201 "Opname set stok=7"
OPN_ID=$(jget "d['data']['transaction_id']")
check_stock "$CODE" 7 "Setelah opname"
req "$OP_COOKIE" GET "$B/stock-opnames/$OPN_ID"
expect 200 "Detail opname"
QB=$(jget "d['data']['items'][0]['qty_before']")
num_eq "$QB" 5 && pass "qty_before opname=5" || fail "qty_before=$QB, diharapkan 5"

req "$OP_COOKIE" PUT "$B/receipts/$RCPT_ID" "$(tx_body "$INV_ID" 20 ', "receive_by": "X"')"
expect 409 "Edit penerimaan ditolak setelah opname"
req "$OP_COOKIE" PUT "$B/stock-opnames/$OPN_ID" "$(tx_body "$INV_ID" 9)"
expect 409 "Opname immutable (PUT → 409)"
check_stock "$CODE" 7 "Stok tidak berubah setelah edit ditolak"
req "$OP_COOKIE" GET "$B/receipts?date_from=$DATE_FROM&date_to=$TX_DATE&search=$RCPT_NO"
expect 200 "List penerimaan"

# ── 5. Laporan (JSON + XLSX) ────────────────────────────────────────────────
section "5 Laporan ATK (operator)"
for name in receipt return usage disposal recap; do
  req "$OP_COOKIE" GET "$R/stationery-$name?date_from=$DATE_FROM&date_to=$TX_DATE&page=1&page_size=25"
  expect 200 "Laporan $name (JSON)"
  HTTP=$(curl -s -b "$OP_COOKIE" -o "$EXPORT_FILE" -w "%{http_code}" \
    "$R/stationery-$name/export.xlsx?date_from=$DATE_FROM&date_to=$TX_DATE")
  SIZE=$(wc -c < "$EXPORT_FILE")
  MAGIC=$(head -c 2 "$EXPORT_FILE")
  { [ "$HTTP" = "200" ] && [ "$SIZE" -gt 1000 ] && [ "$MAGIC" = "PK" ]; } \
    && pass "Laporan $name (XLSX ${SIZE}B)" || fail "Export $name gagal — HTTP=$HTTP size=$SIZE"
done
req "$OP_COOKIE" GET "$R/stationery-receipt?date_from=$DATE_FROM&date_to=$TX_DATE&inv_id=$INV_ID"
TOT=$(jget "d['data']['pagination']['total']")
[ "$TOT" -ge 1 ] && pass "Laporan penerimaan memuat transaksi uji (total=$TOT)" || fail "Laporan penerimaan tidak memuat transaksi uji"
req "$OP_COOKIE" GET "$R/stationery-recap?date_from=$DATE_FROM&date_to=$TX_DATE&search=$CODE"
expect 200 "Rekap ATK dgn filter kode"
jget "d['data'].get('meta_note','') is not None" >/dev/null && pass "Rekap menyertakan meta_note"
req "$OP_COOKIE" GET "$R/stationery-recap?date_from=$TX_DATE&date_to=$DATE_FROM"
expect 422 "Rentang tanggal terbalik ditolak"

# ── 6. QAC: laporan saja ────────────────────────────────────────────────────
section "QAC read-only laporan"
for name in receipt return usage disposal recap; do
  req "$QAC_COOKIE" GET "$R/stationery-$name?date_from=$DATE_FROM&date_to=$TX_DATE"
  expect 200 "QAC laporan $name"
done
req "$QAC_COOKIE" POST "$B/receipts" "$(tx_body "$INV_ID" 1)"
expect 403 "QAC tidak boleh membuat penerimaan"
req "$QAC_COOKIE" GET "$B/receipts"
expect 403 "QAC tidak boleh melihat daftar transaksi"
req "$QAC_COOKIE" POST "$B/units" "{\"inv_unit_code\": \"Q$SUF\", \"inv_unit_name\": \"x\"}"
expect 403 "QAC tidak boleh membuat unit"
req "$QAC_COOKIE" POST "$B/items" "{\"inv_code\": \"Q$SUF\", \"inv_name\": \"x\", \"inv_unit_id\": $UNIT_ID}"
expect 403 "QAC tidak boleh membuat ATK"

# ── 7. Single-branch: BRANCH_DENIED ─────────────────────────────────────────
section "Single-branch BRANCH_DENIED"
OTHER="ZZ9"
for url in \
  "$B/items?branch=$OTHER" "$B/items?branch=ALL" "$B/items/lookup?branch=$OTHER" \
  "$B/receipts?branch=$OTHER" \
  "$R/stationery-receipt?date_from=$DATE_FROM&date_to=$TX_DATE&branch=$OTHER" \
  "$R/stationery-recap?date_from=$DATE_FROM&date_to=$TX_DATE&branch=ALL" \
  "$R/stationery-usage/export.xlsx?date_from=$DATE_FROM&date_to=$TX_DATE&branch=$OTHER"; do
  req "$SINGLE_COOKIE" GET "$url"
  expect 403 "GET ${url#"$BASE_URL"}"
  CODE_ERR=$(jget "d['error']['code']")
  [ "$CODE_ERR" = "BRANCH_DENIED" ] || fail "kode error=$CODE_ERR, diharapkan BRANCH_DENIED"
done
req "$SINGLE_COOKIE" POST "$B/receipts" "$(tx_body "$INV_ID" 1 ", \"branch_code\": \"$OTHER\"")"
expect 403 "POST penerimaan ke cabang lain"

echo ""
echo -e "${GREEN}${BOLD}╔══════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓                    ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: Inventaris ATK + 5 Laporan (GA)      ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: zakat                               ║${NC}"
echo -e "${GREEN}${BOLD}╚══════════════════════════════════════════════╝${NC}"
