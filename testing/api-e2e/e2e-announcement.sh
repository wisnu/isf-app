#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — Pengumuman setelah login lewat BFF :7000 (portal zakat). Hanya DEV.
# Spesifikasi: docs/todos/2026-12-24-001-announcement/specs.md
#
# Prasyarat: migrasi add-announcement.sql + seed-menu-announcement.sql sudah diterapkan ke
# isf_auth_zakat_dev, api-python/bff-api di-restart, user ADM logout+login (snapshot menus[]).
#
# Env (password hanya dari env; tidak ditulis ke skrip):
#   BFF_URL                          default http://localhost:7000 (ABORT bila bukan localhost)
#   E2E_ADM_USER / E2E_ADM_PASSWORD  user dgn menu appadmin.announcement (role ADM)  — wajib
#   E2E_USER / E2E_PASSWORD          user TERBATAS tanpa menu itu (punya >=1 role)    — wajib
# Data uji berjudul berawalan "E2E-" dan dihapus di akhir (juga bila skrip gagal di tengah).
# Perlu: curl, jq.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_ADM_USER="${E2E_ADM_USER:-}"; E2E_ADM_PASSWORD="${E2E_ADM_PASSWORD:-}"
E2E_USER="${E2E_USER:-}"; E2E_PASSWORD="${E2E_PASSWORD:-}"
ADMIN="$BFF_URL/api/appadmin/announcements"
USERAPI="$BFF_URL/api/announcements"
TAG="E2E-"

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }
for v in E2E_ADM_USER E2E_ADM_PASSWORD E2E_USER E2E_PASSWORD; do
  [[ -n "${!v}" ]] || { echo "ERROR: env $v wajib diisi" >&2; exit 2; }
done
if [[ ! "$BFF_URL" =~ ^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$ ]]; then
  echo "ERROR: skrip ini membuat/menghapus data; hanya boleh ke BFF localhost (dev). BFF_URL=$BFF_URL" >&2; exit 2
fi

TMP="$(mktemp -d)"; CK_A="$TMP/a"; CK_U="$TMP/u"
PASS=0; FAIL=0
GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'
pass() { PASS=$((PASS+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() { FAIL=$((FAIL+1)); echo -e "  ${RED}✗${NC} $1"; }

req() { # req <cookie|-> <METHOD> <url> [json-body] → $CODE, $BODY
  local ck="$1" m="$2" u="$3" d="${4:-}" out
  local args=(-s -X "$m" -w '\n%{http_code}')
  [[ "$ck" != "-" ]] && args+=(-b "$ck")
  if [[ -n "$d" ]]; then out=$(printf '%s' "$d" | curl "${args[@]}" -H 'Content-Type: application/json' -d @- "$u")
  else out=$(curl "${args[@]}" "$u"); fi
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
expect() { [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; }
login() { U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
  | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_URL/api/auth/login" -H 'Content-Type: application/json' -d @-; }
need_login() { [[ "$(login "$1" "$2" "$3")" == "200" ]] || { echo "ERROR: login $2 gagal" >&2; rm -rf "$TMP"; exit 1; }; }

cleanup() { # hapus semua pengumuman uji (judul berawalan E2E-)
  [[ -f "$CK_A" ]] || return 0
  local ids
  ids=$(curl -s -b "$CK_A" "$ADMIN?limit=100&keyword=$TAG" | jq -r --arg t "$TAG" '.data.rows[]? | select(.title|startswith($t)) | .id')
  for id in $ids; do curl -s -o /dev/null -b "$CK_A" -X DELETE "$ADMIN/$id"; done
  rm -rf "$TMP"
}
trap cleanup EXIT

today() { date +%F; }
shift_day() { date -d "$(today) $1 day" +%F; }
mk() { # mk <title> <level> <target> <roles-json> [extra-json] → JSON body
  local extra="${5:-}"; [[ -n "$extra" ]] || extra='{}'
  jq -n --arg t "$1" --arg l "$2" --arg tt "$3" --argjson r "$4" --argjson x "$extra" \
    '{title:$t,body:"Isi pengumuman uji\nbaris kedua",level:$l,target_type:$tt,role_ids:$r} + $x'
}
active_ids() { jq -r '[.data[]?.id] | map(tostring) | join(",")' <<<"$BODY"; }
has_id() { [[ ",$(active_ids)," == *",$1,"* ]]; }

echo "== Login =="
need_login "$CK_A" "$E2E_ADM_USER" "$E2E_ADM_PASSWORD"
need_login "$CK_U" "$E2E_USER" "$E2E_PASSWORD"
ADM_ID="$E2E_ADM_USER"

# Role user terbatas (untuk target role cocok) + role lain (target role tak cocok).
req "$CK_U" GET "$BFF_URL/api/auth/me"
MY_ROLES=$(jq -c '[(.data.user.roles // [])[] | if type=="object" then (.role_id // .id) else . end | ascii_upcase]' <<<"$BODY")
MY_ROLE=$(jq -r '.[0] // empty' <<<"$MY_ROLES")
[[ -n "$MY_ROLE" ]] || { echo "ERROR: user terbatas tidak punya role" >&2; exit 1; }
req "$CK_A" GET "$ADMIN/lookup/roles"
OTHER_ROLE=$(jq -r --argjson mine "$MY_ROLES" '[.data[]?.role_id | select(. as $r | $mine | index($r) | not)][0] // empty' <<<"$BODY")
[[ -n "$OTHER_ROLE" ]] || { echo "ERROR: tidak ada role lain di lookup" >&2; exit 1; }
echo "    role terbatas=$MY_ROLE  role lain=$OTHER_ROLE"

echo "== 1. Admin list shape =="
req "$CK_A" GET "$ADMIN?page=1&limit=25"
expect 200 "ADM list 200"
jq -e '.data.rows and .data.pagination.total != null' <<<"$BODY" >/dev/null && pass "shape data.rows + data.pagination" || fail "shape list"

echo "== 2. RBAC =="
for spec in "GET $ADMIN" "GET $ADMIN/lookup/roles" "POST $ADMIN" "DELETE $ADMIN/1"; do
  set -- $spec; req "$CK_U" "$1" "$2" "$([[ $1 == POST ]] && echo '{}')"
  expect 403 "terbatas $1 ${2#$BFF_URL} → 403"
  jq -e '.error.code=="MENU_DENIED"' <<<"$BODY" >/dev/null && pass "  kode MENU_DENIED" || fail "  kode MENU_DENIED"
done
req - GET "$ADMIN"; expect 401 "tanpa login admin → 401"
req - GET "$USERAPI/active"; expect 401 "tanpa login user → 401"

echo "== 3. Create all =="
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}semua-info" info all '[]')"
expect 200 "create target=all"
ID_ALL=$(jq -r '.data.id' <<<"$BODY")

echo "== 4. Validasi =="
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}role-ok" warning roles "[\"$MY_ROLE\"]")"
expect 200 "create target=roles (role valid)"; ID_ROLE=$(jq -r '.data.id' <<<"$BODY")
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}role-lain" info roles "[\"$OTHER_ROLE\"]")"
expect 200 "create target=roles (role lain)"; ID_OTHER=$(jq -r '.data.id' <<<"$BODY")
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}crit" critical all '[]')"
expect 200 "create critical"; ID_CRIT=$(jq -r '.data.id' <<<"$BODY")
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}bad-role" info roles '["ROLE_TIDAK_ADA_XYZ"]')"; expect 422 "role tak dikenal → 422"
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}all+roles" info all "[\"$MY_ROLE\"]")"; expect 422 "all + role_ids terisi → 422"
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}roles-kosong" info roles '[]')"; expect 422 "roles tanpa role_ids → 422"
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}periode" info all '[]' "{\"start_date\":\"$(shift_day 5)\",\"end_date\":\"$(shift_day 2)\"}")"
expect 422 "end_date < start_date → 422"
req "$CK_A" POST "$ADMIN" "$(jq -n --arg b "$(head -c 2001 /dev/zero | tr '\0' x)" --arg t "${TAG}panjang" '{title:$t,body:$b}')"
expect 422 "body 2001 karakter → 422"
req "$CK_A" POST "$ADMIN" "$(mk "${TAG}level" urgent all '[]')"; expect 422 "level tak dikenal → 422"

echo "== 5. Active: target + urutan =="
req "$CK_U" GET "$USERAPI/active"; expect 200 "terbatas GET /active"
has_id "$ID_ALL" && pass "memuat pengumuman all" || fail "tidak memuat all"
has_id "$ID_ROLE" && pass "memuat pengumuman role cocok" || fail "tidak memuat role cocok"
has_id "$ID_OTHER" && fail "BOCOR: memuat pengumuman role lain" || pass "tidak memuat role lain"
FIRST_E2E=$(jq -r --arg t "$TAG" '[.data[] | select(.title|startswith($t))][0].id' <<<"$BODY")
[[ "$FIRST_E2E" == "$ID_CRIT" ]] && pass "critical paling awal" || fail "urutan: pertama=$FIRST_E2E, critical=$ID_CRIT"
IDX_W=$(jq -r --argjson id "$ID_ROLE" '[.data[].id] | index($id)' <<<"$BODY")
IDX_I=$(jq -r --argjson id "$ID_ALL" '[.data[].id] | index($id)' <<<"$BODY")
[[ "$IDX_W" != null && "$IDX_I" != null && "$IDX_W" -lt "$IDX_I" ]] && pass "warning sebelum info" || fail "urutan warning/info"

echo "== 6. Mark read (idempoten) =="
req "$CK_U" POST "$USERAPI/$ID_ALL/read"; expect 200 "POST read"
req "$CK_U" GET "$USERAPI/active"
has_id "$ID_ALL" && fail "masih muncul setelah dibaca" || pass "hilang dari /active"
req "$CK_U" POST "$USERAPI/$ID_ALL/read"; expect 200 "POST read ulang idempoten"

echo "== 7. Tidak terlihat → 404 =="
req "$CK_U" POST "$USERAPI/$ID_OTHER/read"; expect 404 "role lain → 404"
req "$CK_U" POST "$USERAPI/999999999/read"; expect 404 "id acak → 404"
req "$CK_U" POST "$USERAPI/abc/read"; expect "404|422" "id non-numerik ditolak"

echo "== 8. Anti-IDOR: identitas dari session saja =="
req "$CK_U" POST "$USERAPI/$ID_CRIT/read?user_id=$ADM_ID&tenant_id=X&roles=ADM" \
  "$(jq -n --arg u "$ADM_ID" '{user_id:$u,tenant_id:"X",roles:["ADM"]}')"
expect 200 "POST read dgn user_id/roles palsu di body+query (diabaikan)"
req "$CK_A" GET "$USERAPI/active?user_id=$E2E_USER"
has_id "$ID_CRIT" && pass "ADM tetap melihat critical belum dibaca (tidak ditandai user lain)" || fail "IDOR: baca user lain tercatat untuk ADM"
req "$CK_U" GET "$USERAPI/active?user_id=$ADM_ID&roles=$OTHER_ROLE"
has_id "$ID_OTHER" && fail "IDOR: roles dari query dipakai" || pass "roles dari query diabaikan"

echo "== 9. Status / edit / hapus =="
req "$CK_A" PATCH "$ADMIN/$ID_ROLE/status" '{"is_active":false}'; expect 200 "PATCH nonaktif"
req "$CK_U" GET "$USERAPI/active"
has_id "$ID_ROLE" && fail "nonaktif masih muncul" || pass "nonaktif hilang dari /active"
req "$CK_A" GET "$ADMIN/$ID_ROLE"; expect 200 "GET detail"
req "$CK_A" PUT "$ADMIN/$ID_ROLE" "$(mk "${TAG}role-ok-edit" warning roles "[\"$MY_ROLE\"]" '{"is_active":true}')"; expect 200 "PUT edit"
jq -e '.data.title=="E2E-role-ok-edit"' <<<"$BODY" >/dev/null && pass "judul terubah" || fail "judul tidak terubah"
req "$CK_A" PATCH "$ADMIN/$ID_ROLE/status" '{"is_active":"bukan-bool"}'; expect 422 "PATCH status invalid → 422"
req "$CK_A" GET "$ADMIN?state=scheduled&keyword=$TAG"; expect 200 "filter state valid"
req "$CK_A" GET "$ADMIN?state=ngawur"; expect 422 "filter state invalid → 422"
req "$CK_A" DELETE "$ADMIN/$ID_OTHER"; expect 200 "DELETE"
req "$CK_A" GET "$ADMIN/$ID_OTHER"; expect 404 "GET setelah hapus → 404"
req "$CK_A" DELETE "$ADMIN/$ID_OTHER"; expect 404 "DELETE ulang → 404"

echo "== 10. XSS payload disimpan apa adanya =="
XSS='<script>alert(1)</script>'
req "$CK_A" POST "$ADMIN" "$(jq -n --arg t "${TAG}xss" --arg b "$XSS" '{title:$t,body:$b}')"; expect 200 "create payload XSS"
ID_XSS=$(jq -r '.data.id' <<<"$BODY")
req "$CK_A" GET "$ADMIN/$ID_XSS"
[[ "$(jq -r '.data.body' <<<"$BODY")" == "$XSS" ]] && pass "body dikembalikan sebagai string apa adanya" || fail "body berubah"
echo "    (render sebagai teks diverifikasi manual/UI-E2E: modal tidak boleh mengeksekusi script)"

echo "== 11. Cleanup =="
cleanup; CK_A=/nonexistent
echo
echo "Hasil: $PASS PASS, $FAIL FAIL"
[[ "$FAIL" -eq 0 ]]
