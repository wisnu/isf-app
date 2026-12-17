#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With
# E2E: Parameter Penghimpunan — Kantor Wilayah & Bidang Pekerjaan Donatur (portal ZAKAT).
# Docs: docs/todos/2026-12-04-007-fund-parameter-master
#
# Prasyarat: seed-menu-fundraising-parameter.sql sudah diterapkan ke isf_auth_zakat,
# stack zakat jalan. Kredensial dari environment (JANGAN ditulis di script):
#   ADM_USER/ADM_PASS   → role ADM (tulis)         PHP_USER/PHP_PASS → role PHP/SPVPHP (view saja)
#   USED_WORK_AREA_ID / USED_FIELD_ID (opsional)   → id yang dipakai donor individu (uji 409 IN_USE)
# Contoh: ADM_USER=... ADM_PASS=... PHP_USER=... PHP_PASS=... bash testing/api-e2e/e2e-fund-parameter-master.sh
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
: "${ADM_USER:?ADM_USER wajib}" "${ADM_PASS:?ADM_PASS wajib}" "${PHP_USER:?PHP_USER wajib}" "${PHP_PASS:?PHP_PASS wajib}"
JAR_ADM="$(mktemp)"; JAR_PHP="$(mktemp)"
trap 'rm -f "$JAR_ADM" "$JAR_PHP"' EXIT
PASS=0; FAIL=0
STAMP="E2E-$(date +%s)"

check() {  # check <nama> <expected> <actual>
  if [[ "$2" == "$3" ]]; then PASS=$((PASS+1)); echo "✓ $1"; else FAIL=$((FAIL+1)); echo "✗ $1 (expected $2, got $3)"; fi
}
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
jget() { python3 -c "import sys,json; d=json.load(sys.stdin); print(d$1)" 2>/dev/null; }
login() {  # login <jar> <user> <pass>
  printf '{"username":"%s","password":"%s"}' "$2" "$3" | \
    curl -s -o /dev/null -w '%{http_code}' -c "$1" -H 'Content-Type: application/json' -d @- "$BFF_URL/api/auth/login"
}

check "login ADM" 200 "$(login "$JAR_ADM" "$ADM_USER" "$ADM_PASS")"
check "login PHP" 200 "$(login "$JAR_PHP" "$PHP_USER" "$PHP_PASS")"

for RES in work-areas field-of-work; do
  URL="$BFF_URL/api/fundraising/parameter/$RES"
  JSON=(-H 'Content-Type: application/json')
  echo "── $RES"
  check "$RES: tanpa sesi → 401" 401 "$(code "$URL")"
  check "$RES: PHP GET → 200" 200 "$(code -b "$JAR_PHP" "$URL")"
  check "$RES: PHP POST → 403" 403 "$(code -b "$JAR_PHP" "${JSON[@]}" -X POST -d "{\"name\":\"$STAMP\"}" "$URL")"
  check "$RES: PHP DELETE → 403" 403 "$(code -b "$JAR_PHP" -X DELETE "$URL/1")"
  check "$RES: ADM nama kosong → 422" 422 "$(code -b "$JAR_ADM" "${JSON[@]}" -X POST -d '{"name":"   "}' "$URL")"
  check "$RES: ADM nama terlalu panjang → 422" 422 "$(code -b "$JAR_ADM" "${JSON[@]}" -X POST -d "{\"name\":\"$(printf 'x%.0s' {1..101})\"}" "$URL")"

  CREATED="$(curl -s -b "$JAR_ADM" "${JSON[@]}" -X POST -d "{\"name\":\"$STAMP\"}" "$URL")"
  ID="$(echo "$CREATED" | jget "['data'].get('work_area_id') or d['data'].get('field_of_work_id')")"
  check "$RES: ADM POST → id terbentuk" "yes" "$([[ -n "$ID" && "$ID" != "None" ]] && echo yes || echo no)"
  check "$RES: duplikat nama → 409" 409 "$(code -b "$JAR_ADM" "${JSON[@]}" -X POST -d "{\"name\":\"$(echo "$STAMP" | tr 'A-Z' 'a-z')\"}" "$URL")"
  check "$RES: GET detail → 200" 200 "$(code -b "$JAR_ADM" "$URL/$ID")"
  check "$RES: search → 200" 200 "$(code -b "$JAR_ADM" "$URL?search=$STAMP&page=1&page_size=25")"
  check "$RES: PUT → 200" 200 "$(code -b "$JAR_ADM" "${JSON[@]}" -X PUT -d "{\"name\":\"$STAMP-U\"}" "$URL/$ID")"
  check "$RES: PUT id tak ada → 404" 404 "$(code -b "$JAR_ADM" "${JSON[@]}" -X PUT -d '{"name":"x"}' "$URL/99999999")"
  check "$RES: DELETE → 200" 200 "$(code -b "$JAR_ADM" -X DELETE "$URL/$ID")"
  check "$RES: GET setelah hapus → 404" 404 "$(code -b "$JAR_ADM" "$URL/$ID")"
done

# Hapus data yang dipakai donor → 409 IN_USE (opsional; butuh id dari donor yang ada)
if [[ -n "${USED_WORK_AREA_ID:-}" ]]; then
  check "work-areas: DELETE dipakai donor → 409" 409 "$(code -b "$JAR_ADM" -X DELETE "$BFF_URL/api/fundraising/parameter/work-areas/$USED_WORK_AREA_ID")"
fi
if [[ -n "${USED_FIELD_ID:-}" ]]; then
  check "field-of-work: DELETE dipakai donor → 409" 409 "$(code -b "$JAR_ADM" -X DELETE "$BFF_URL/api/fundraising/parameter/field-of-work/$USED_FIELD_ID")"
fi

# Bidang pekerjaan: npwz_code tervalidasi & PUT tanpa npwz_code tidak mengosongkan
FURL="$BFF_URL/api/fundraising/parameter/field-of-work"
check "field-of-work: npwz_code non-digit → 422" 422 "$(code -b "$JAR_ADM" -H 'Content-Type: application/json' -X POST -d "{\"name\":\"$STAMP-N\",\"npwz_code\":\"ab\"}" "$FURL")"
FID="$(curl -s -b "$JAR_ADM" -H 'Content-Type: application/json' -X POST -d "{\"name\":\"$STAMP-K\",\"npwz_code\":\"09\"}" "$FURL" | jget "['data']['field_of_work_id']")"
curl -s -o /dev/null -b "$JAR_ADM" -H 'Content-Type: application/json' -X PUT -d "{\"name\":\"$STAMP-K2\"}" "$FURL/$FID"
check "field-of-work: PUT tanpa npwz_code → npwz dipertahankan" "09" "$(curl -s -b "$JAR_ADM" "$FURL/$FID" | jget "['data']['npwz_code']")"
curl -s -o /dev/null -b "$JAR_ADM" -X DELETE "$FURL/$FID"   # bersihkan data uji

echo; echo "PASS=$PASS FAIL=$FAIL"; [[ $FAIL -eq 0 ]]
