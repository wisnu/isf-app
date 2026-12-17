#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S7: X-Internal-Token ke :8000
# E2E smoke test: Notifikasi SMS/Email — Opsi A (template + SMS Log read-only, tanpa pengiriman)
# Portal: Zakat | api-python :8000 | bff-api :7000 (cek authz negatif tanpa session)
# Tanggal: 2026-12-04
#
# Skrip ini TIDAK menulis ke DB: PUT hanya dipakai untuk kasus ditolak (422/400) sebelum menyentuh DB,
# dan kasus "isi sama" (tidak membuat versi baru). Tidak ada SMS/email yang dikirim.

set -uo pipefail

API="${API_URL:-http://localhost:8000}/api/fundraising/notification"
BFF="${BFF_URL:-http://localhost:7000}/api/fundraising/notification"
PASS=0
FAIL=0
GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'
ok()   { echo -e "${GREEN}[PASS]${NC} $1"; PASS=$((PASS+1)); }
fail() { echo -e "${RED}[FAIL]${NC} $1"; FAIL=$((FAIL+1)); }

code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
jget() { python3 -c "import sys,json; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1" 2>/dev/null; }

echo "=== Notifikasi SMS/Email (Opsi A) — E2E Smoke ==="

echo "--- Template (GET) ---"
for kind in sms-donation sms-birthday email-donation email-birthday; do
  resp=$(curl -s "$API/templates/$kind")
  [ "$(echo "$resp" | jget "d['data']['kind']")" = "$kind" ] && ok "GET templates/$kind" || fail "GET templates/$kind → $resp"
done
[ "$(code "$API/templates/unknown")" = "404" ] && ok "kind tidak dikenal → 404" || fail "kind tidak dikenal harus 404"

resp=$(curl -s "$API/templates/sms-donation")
[ "$(echo "$resp" | jget "d['data']['max_body_length']")" = "160" ] && ok "SMS max 160" || fail "SMS max_body_length != 160"
resp=$(curl -s "$API/templates/email-donation")
[ "$(echo "$resp" | jget "d['data']['max_subject_length']")" = "30" ] && ok "Email subject max 30 (kolom legacy)" || fail "subject max != 30"

echo "--- Template (PUT) — validasi, tanpa tulis DB ---"
long161=$(python3 -c "print('x'*161)")
c=$(code -X PUT -H 'Content-Type: application/json' -d "{\"body\":\"$long161\",\"inputer_id\":\"E2E\"}" "$API/templates/sms-donation")
[ "$c" = "422" ] && ok "SMS > 160 karakter → 422" || fail "SMS 161 char harus 422, got $c"
c=$(code -X PUT -H 'Content-Type: application/json' -d '{"body":"isi","subject":"","inputer_id":"E2E"}' "$API/templates/email-donation")
[ "$c" = "422" ] && ok "Email tanpa subjek → 422" || fail "Email tanpa subjek harus 422, got $c"
long31=$(python3 -c "print('s'*31)")
c=$(code -X PUT -H 'Content-Type: application/json' -d "{\"body\":\"isi\",\"subject\":\"$long31\",\"inputer_id\":\"E2E\"}" "$API/templates/email-donation")
[ "$c" = "422" ] && ok "Subjek > 30 karakter → 422" || fail "Subjek 31 char harus 422, got $c"
c=$(code -X PUT -H 'Content-Type: application/json' -d '{"body":"isi"}' "$API/templates/sms-donation")
[ "$c" = "400" ] && ok "Tanpa inputer_id → 400 (identitas wajib)" || fail "Tanpa inputer_id harus 400, got $c"

echo "--- Pengirim email (tanpa password) ---"
resp=$(curl -s "$API/email/sender")
keys=$(echo "$resp" | jget "sorted(d['data'].keys())")
[ "$keys" = "['configured', 'email_address']" ] && ok "Hanya email_address + configured" || fail "Kunci respons sender tidak sesuai: $keys"
echo "$resp" | grep -qi 'password' && fail "Respons sender memuat 'password'" || ok "Respons sender tanpa password"

echo "--- SMS Log (read-only, tanggal wajib) ---"
c=$(code "$API/sms/logs")
[ "$c" = "422" ] && ok "Tanpa tanggal → 422" || fail "Tanpa tanggal harus 422, got $c"
c=$(code "$API/sms/logs?date_from=2026-02-01&date_to=2026-01-01")
[ "$c" = "422" ] && ok "Tanggal awal > akhir → 422" || fail "awal>akhir harus 422, got $c"
c=$(code "$API/sms/logs?date_from=2020-01-01&date_to=2026-01-01")
[ "$c" = "422" ] && ok "Rentang > 366 hari → 422" || fail "rentang panjang harus 422, got $c"
resp=$(curl -s "$API/sms/logs?date_from=2025-01-01&date_to=2025-01-31&limit=5")
[ "$(echo "$resp" | jget "len(d['data']['rows']) <= 5 and 'total' in d['data']['pagination']")" = "True" ] && ok "GET sms/logs paginated" || fail "sms/logs → $resp"
phone=$(echo "$resp" | jget "(d['data']['rows'] or [{'phone_number':'*'}])[0]['phone_number']")
echo "$phone" | grep -q '\*' && ok "Nomor telepon ter-mask" || fail "Nomor telepon tidak ter-mask: $phone"
resp=$(curl -s "$API/sms/logs/deleted?date_from=2019-01-01&date_to=2019-12-31&limit=5")
[ "$(echo "$resp" | jget "'rows' in d['data']")" = "True" ] && ok "GET sms/logs/deleted" || fail "sms/logs/deleted → $resp"

echo "--- Tidak ada endpoint kirim ---"
c=$(code -X POST -H 'Content-Type: application/json' -d '{}' "$API/sms/send")
{ [ "$c" = "404" ] || [ "$c" = "405" ]; } && ok "POST sms/send tidak ada ($c)" || fail "sms/send seharusnya tidak ada, got $c"

echo "--- BFF authz negatif (tanpa session) ---"
for path in templates/sms-donation email/sender "sms/logs?date_from=2026-01-01&date_to=2026-01-02" "sms/logs/deleted?date_from=2026-01-01&date_to=2026-01-02"; do
  c=$(code "$BFF/$path")
  [ "$c" = "401" ] && ok "BFF tanpa session → 401 ($path)" || fail "BFF $path harus 401, got $c"
done
c=$(code -X PUT -H 'Content-Type: application/json' -d '{"body":"x"}' "$BFF/templates/sms-donation")
[ "$c" = "401" ] && ok "BFF PUT tanpa session → 401" || fail "BFF PUT harus 401, got $c"

echo ""
echo "Hasil: $PASS lulus, $FAIL gagal"
[ "$FAIL" -eq 0 ]
