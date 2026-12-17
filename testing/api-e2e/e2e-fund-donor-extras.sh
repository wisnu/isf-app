#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With, S7 X-Internal-Token ke :8000
# E2E smoke test: Fund Donor Extras (grup 010 — FUND-MIGRATION)
#   B. Konfirmasi Donasi: detail · kwitansi · ganti donatur · hapus (blok non-F)
#   A. Generate NPWZ    C. Histori transaksi donatur    D. Non aktivasi donatur
# Portal: Zakat | api-python :8000 (langsung, tanpa BFF).  Tanpa penulisan kecuali variabel WRITE_* diisi.
#
# Variabel (semua opsional):
#   API=http://localhost:8000/api
#   DONOR_ID=<id donor individu ber-transaksi>           (histori + NPWZ)
#   TX_ID=<transaction_id donasi SD001/SD002>            (detail + kwitansi)
#   TX_ITEM_ID=<transactionitemid>  NEW_DONOR_ID=<id>    (ganti donatur; ekspektasi 409 bila tx terotorisasi)
#   WRITE_NPWZ=1   DONOR_ID_NPWZ=<id uji lengkap data>   (generate NPWZ — MENULIS ke DB)
#   WRITE_INACTIVATION=1 CUTOFF=<YYYY-MM-DD> EXPECTED=<n> (proses non aktivasi — MENULIS; JANGAN pakai cutoff default di DB dev: ±10.5k donor)
set -uo pipefail

API="${API:-http://localhost:8000/api}"
PASS=0; FAIL=0
GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'
ok()   { echo -e "${GREEN}[PASS]${NC} $1"; PASS=$((PASS+1)); }
fail() { echo -e "${RED}[FAIL]${NC} $1"; FAIL=$((FAIL+1)); }
skip() { echo "[SKIP] $1"; }

# status_of METHOD URL [JSON_BODY] → mencetak "<http_status> <body>"
call() {
  local method="$1" url="$2" body="${3:-}"
  if [ -n "$body" ]; then
    curl -s -o /tmp/e2e-fde.out -w '%{http_code}' -X "$method" -H 'Content-Type: application/json' -d "$body" "$url"
  else
    curl -s -o /tmp/e2e-fde.out -w '%{http_code}' -X "$method" "$url"
  fi
}
expect() { # label expected_status actual_status
  if [ "$3" = "$2" ]; then ok "$1 → $3"; else fail "$1 → expected $2, got $3: $(head -c 200 /tmp/e2e-fde.out)"; fi
}
today=$(date +%F); past=$(date -d '-3 months' +%F); future=$(date -d '+2 days' +%F)

echo "=== Fund Donor Extras — E2E ==="

echo "--- B. Konfirmasi Donasi ---"
if [ -n "${TX_ID:-}" ]; then
  s=$(call GET "$API/fundraising/donation-confirm/$TX_ID");           expect "detail" 200 "$s"
  python3 -c "import json;d=json.load(open('/tmp/e2e-fde.out'))['data'];assert d['items'] and 'donor' in d" 2>/dev/null && ok "detail: items + donor" || fail "detail shape"
  s=$(call GET "$API/fundraising/donation-confirm/$TX_ID/receipt");  expect "receipt JSON (bukan 501)" 200 "$s"
  python3 -c "import json;d=json.load(open('/tmp/e2e-fde.out'))['data'];assert d['amount_in_words'].endswith('rupiah') and d['lines']" 2>/dev/null && ok "receipt: terbilang + lines" || fail "receipt shape"
  s=$(call GET "$API/fundraising/donation-confirm/$TX_ID/receipt?scope_branch=ZZZ"); expect "receipt cabang lain → 404" 404 "$s"
  s=$(call GET "$API/fundraising/donation-confirm/$TX_ID?scope_branch=ZZZ");          expect "detail cabang lain → 404" 404 "$s"
else skip "TX_ID tidak diisi"; fi
if [ -n "${TX_ITEM_ID:-}" ] && [ -n "${NEW_DONOR_ID:-}" ]; then
  s=$(call PUT "$API/fundraising/donation-confirm/items/$TX_ITEM_ID/donor" "{\"new_donor_id\": $NEW_DONOR_ID}")
  [ "$s" = "400" ] && ok "ganti donor tanpa user_id → 400" || fail "ganti donor tanpa user_id → $s (harus 400)"
  # Transaksi terotorisasi/diposting (kasus umum di dev) → 409 dan TIDAK ada perubahan.
  s=$(call PUT "$API/fundraising/donation-confirm/items/$TX_ITEM_ID/donor" "{\"new_donor_id\": $NEW_DONOR_ID, \"user_id\": \"e2e\"}")
  case "$s" in 200) ok "ganti donor (tx belum otorisasi) → 200";; 409) ok "ganti donor (tx terotorisasi) → 409";; *) fail "ganti donor → $s";; esac
else skip "TX_ITEM_ID / NEW_DONOR_ID tidak diisi"; fi
s=$(call GET "$API/fundraising/donation-confirm/0"); [ "$s" = "404" ] && ok "detail id tak ada → 404" || fail "detail id tak ada → $s"

echo "--- C. Histori transaksi donatur ---"
s=$(call GET "$API/fundraising/donors/lookup/search?q=a");  expect "search < 2 huruf → 200 kosong" 200 "$s"
s=$(call GET "$API/fundraising/donors/lookup/search?q=ahmad"); expect "search donor" 200 "$s"
if [ -n "${DONOR_ID:-}" ]; then
  s=$(call GET "$API/fundraising/donors/$DONOR_ID/transactions?begin=2000-01-01&end=$today&page=1&page_size=25"); expect "histori donor" 200 "$s"
  python3 -c "import json;d=json.load(open('/tmp/e2e-fde.out'))['data'];assert 'summary' in d and 'pagination' in d" 2>/dev/null && ok "histori: summary + pagination" || fail "histori shape"
  s=$(call GET "$API/fundraising/donors/$DONOR_ID/transactions?begin=$today&end=2000-01-01"); expect "begin > end → 422" 422 "$s"
  s=$(call GET "$API/fundraising/donors/$DONOR_ID/transactions?begin=2000-01-01&end=$today&scope_branch=ZZZ"); expect "donor cabang lain → 404" 404 "$s"
  s=$(curl -s -o /tmp/e2e-fde.xlsx -w '%{http_code}' "$API/fundraising/donors/$DONOR_ID/transactions/export.xlsx?begin=2000-01-01&end=$today")
  [ "$s" = "200" ] && [ -s /tmp/e2e-fde.xlsx ] && ok "export xlsx tidak kosong" || fail "export xlsx → $s"
else skip "DONOR_ID tidak diisi"; fi

echo "--- A. Generate NPWZ ---"
s=$(call POST "$API/fundraising/donors/individual/999999999/generate-npwz" '{"force": false, "user_id": "e2e"}'); expect "donor tak ada → 404" 404 "$s"
if [ -n "${DONOR_ID:-}" ]; then
  s=$(call POST "$API/fundraising/donors/individual/$DONOR_ID/generate-npwz" '{"force": false}'); expect "tanpa user_id → 400" 400 "$s"
fi
if [ "${WRITE_NPWZ:-}" = "1" ] && [ -n "${DONOR_ID_NPWZ:-}" ]; then
  s=$(call POST "$API/fundraising/donors/individual/$DONOR_ID_NPWZ/generate-npwz" '{"force": false, "user_id": "e2e"}')
  case "$s" in 200) ok "generate NPWZ → 200";; 409|422) ok "generate NPWZ ditolak sah → $s";; *) fail "generate NPWZ → $s";; esac
  s=$(call POST "$API/fundraising/donors/individual/$DONOR_ID_NPWZ/generate-npwz" '{"force": false, "user_id": "e2e"}'); expect "generate ulang tanpa force → 409" 409 "$s"
else skip "WRITE_NPWZ tidak aktif (penulisan)"; fi

echo "--- D. Non aktivasi donatur ---"
s=$(call GET "$API/fundraising/donors/inactivation/candidates?cutoff_date=$future");          expect "cutoff masa depan → 422" 422 "$s"
s=$(call GET "$API/fundraising/donors/inactivation/candidates?cutoff_date=$past&page=1&page_size=5"); expect "preview kandidat" 200 "$s"
python3 -c "import json;d=json.load(open('/tmp/e2e-fde.out'))['data'];assert 'total_count' in d and len(d['rows'])<=5" 2>/dev/null && ok "preview: total_count + rows" || fail "preview shape"
s=$(call POST "$API/fundraising/donors/inactivation/process" "{\"cutoff_date\": \"$future\", \"expected_count\": 1, \"user_id\": \"e2e\"}"); expect "process cutoff masa depan → 422" 422 "$s"
# expected_count mustahil → 409 dan tidak menulis apa pun (rollback penuh).
s=$(call POST "$API/fundraising/donors/inactivation/process" "{\"cutoff_date\": \"$past\", \"expected_count\": -1, \"user_id\": \"e2e\"}"); expect "expected_count salah → 409 (tanpa tulis)" 409 "$s"
if [ "${WRITE_INACTIVATION:-}" = "1" ] && [ -n "${CUTOFF:-}" ] && [ -n "${EXPECTED:-}" ]; then
  s=$(call POST "$API/fundraising/donors/inactivation/process" "{\"cutoff_date\": \"$CUTOFF\", \"expected_count\": $EXPECTED, \"user_id\": \"e2e\"}"); expect "process non aktivasi" 200 "$s"
else skip "WRITE_INACTIVATION tidak aktif (penulisan massal)"; fi

echo ""; echo "=== Ringkasan: PASS=$PASS FAIL=$FAIL ==="
[ "$FAIL" -eq 0 ]
