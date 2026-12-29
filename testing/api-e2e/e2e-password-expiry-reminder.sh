#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — Pengingat rotasi password di GET /api/announcements/active (BFF :7000, portal zakat). Hanya DEV, read-only.
# Spesifikasi: docs/todos/2026-12-24-001-announcement/specs.md (bagian "Pengingat rotasi password")
#
# Prasyarat: migrasi add-password-changed-at.sql diterapkan ke isf_auth_zakat_dev; api-python & bff-api di-restart.
#
# Env (password hanya dari env):
#   BFF_URL            default http://localhost:7000 (ABORT bila bukan localhost)
#   E2E_USER / E2E_PASSWORD   user uji — wajib
#   E2E_EXPECT_PWD     opsional: none | warning | critical — bila diisi, cek keberadaan & level item
#                      password_expiry. Kondisikan dulu di DB dev, mis.:
#                        UPDATE isf_auth.user_credentials SET password_changed_at = NOW() - INTERVAL '85 days' WHERE user_id='<USER>'  -- warning
#                        ... INTERVAL '95 days' -- critical ; NOW() -- none
#                      (ubah manual oleh operator; skrip tidak menyentuh DB)
# Perlu: curl, jq.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-}"; E2E_PASSWORD="${E2E_PASSWORD:-}"
EXPECT="${E2E_EXPECT_PWD:-}"
USERAPI="$BFF_URL/api/announcements"

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }
for v in E2E_USER E2E_PASSWORD; do [[ -n "${!v}" ]] || { echo "ERROR: env $v wajib diisi" >&2; exit 2; }; done
[[ -z "$EXPECT" || "$EXPECT" =~ ^(none|warning|critical)$ ]] || { echo "ERROR: E2E_EXPECT_PWD harus none|warning|critical" >&2; exit 2; }
if [[ ! "$BFF_URL" =~ ^https?://(localhost|127\.0\.0\.1)(:[0-9]+)?$ ]]; then
  echo "ERROR: hanya boleh ke BFF localhost (dev). BFF_URL=$BFF_URL" >&2; exit 2
fi

TMP="$(mktemp -d)"; CK="$TMP/u"; trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0
pass() { PASS=$((PASS+1)); echo "  ✓ $1"; }
fail() { FAIL=$((FAIL+1)); echo "  ✗ $1"; }

echo "== Login =="
code=$(U="$E2E_USER" P="$E2E_PASSWORD" jq -n '{username:env.U,password:env.P}' \
  | curl -s -o /dev/null -w '%{http_code}' -c "$CK" -X POST "$BFF_URL/api/auth/login" -H 'Content-Type: application/json' -d @-)
[[ "$code" == "200" ]] || { echo "ERROR: login $E2E_USER gagal (HTTP $code)" >&2; exit 1; }

echo "== GET /active =="
out=$(curl -s -b "$CK" -w '\n%{http_code}' "$USERAPI/active"); CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
[[ "$CODE" == "200" ]] && pass "HTTP 200" || fail "HTTP $CODE: $(head -c 200 <<<"$BODY")"

jq -e '.data | type == "array"' <<<"$BODY" >/dev/null && pass "data berupa array" || fail "data bukan array"
jq -e '[.data[] | .kind] | all(. == "announcement" or . == "password_expiry")' <<<"$BODY" >/dev/null \
  && pass "semua item punya kind valid" || fail "ada item tanpa kind valid"
jq -e '[.data[] | select(.kind=="announcement") | .id] | all(type == "number")' <<<"$BODY" >/dev/null \
  && pass "item announcement: id number" || fail "item announcement dengan id bukan number"
jq -e '[.data[] | select(.kind=="password_expiry")] | length <= 1' <<<"$BODY" >/dev/null \
  && pass "maksimal satu item password_expiry" || fail "lebih dari satu item password_expiry"
jq -e '([.data[].kind] | index("password_expiry")) as $i | $i == null or $i == 0' <<<"$BODY" >/dev/null \
  && pass "item password_expiry (bila ada) di awal antrean" || fail "password_expiry tidak di awal"

PWD=$(jq -c '[.data[] | select(.kind=="password_expiry")][0] // empty' <<<"$BODY")
if [[ -n "$PWD" ]]; then
  jq -e '.id == null and (.days_left|type=="number") and (.expires_at|test("^[0-9]{4}-[0-9]{2}-[0-9]{2}$")) and (.title|length>0) and (.body|length>0)' <<<"$PWD" >/dev/null \
    && pass "shape password_expiry (id null, days_left, expires_at ISO)" || fail "shape password_expiry salah: $PWD"
  jq -e '(.days_left > 0 and .level=="warning") or (.days_left <= 0 and .level=="critical")' <<<"$PWD" >/dev/null \
    && pass "level konsisten dengan days_left" || fail "level tidak konsisten: $PWD"
fi

if [[ -n "$EXPECT" ]]; then
  echo "== Ekspektasi E2E_EXPECT_PWD=$EXPECT =="
  got=$([[ -z "$PWD" ]] && echo none || jq -r '.level' <<<"$PWD")
  [[ "$got" == "$EXPECT" ]] && pass "item password_expiry = $EXPECT" || fail "diharapkan $EXPECT, dapat $got"
fi

echo "== Anti-IDOR: user_id di query diabaikan =="
out=$(curl -s -b "$CK" -w '\n%{http_code}' "$USERAPI/active?user_id=ADMIN"); b2="${out%$'\n'*}"
[[ "$(jq -c '[.data[].kind]' <<<"$b2")" == "$(jq -c '[.data[].kind]' <<<"$BODY")" ]] \
  && pass "hasil sama walau user_id dikirim klien" || fail "hasil berubah karena user_id klien"

echo "== POST read pada item sistem tidak ada rutenya =="
out=$(curl -s -b "$CK" -o /dev/null -w '%{http_code}' -X POST "$USERAPI/null/read")
[[ "$out" =~ ^(404|422)$ ]] && pass "POST /null/read ditolak (HTTP $out)" || fail "POST /null/read HTTP $out"

echo; echo "Hasil: $PASS PASS, $FAIL FAIL"
[[ "$FAIL" -eq 0 ]]
