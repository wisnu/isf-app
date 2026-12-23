#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — Export di belakang layar #52 Fase 2 (/api/exports) lewat BFF :7000 (zakat).
# Membuat job export (file di volume bff-api), tidak mengubah data bisnis.
# Issue: https://github.com/wisnu/isf-app/issues/52
#
# Prasyarat: migrasi infra/db/migrations/isf_auth/add-export-job.sql sudah diterapkan ke auth DB
# dan bff-api sudah di-restart (volume /data/exports terpasang).
#
# Cakupan:
#   1. Tanpa sesi 401; GET /api/exports/config → retention_hours & max_active_per_user.
#   2. Validasi: param tak dikenal / format / laporan → 422 VALIDATION_ERROR; cabang lain (single) → 403.
#   3. Limit: max_active_per_user job xlsx setahun aktif → job berikutnya 429 TOO_MANY_JOBS;
#      DELETE membatalkan job (204) → GET 404.
#   4. Job CSV Buku Besar setahun → polling sampai DONE (batas E2E_TIMEOUT_SEC) → download:
#      attachment, jumlah baris = Σ row_count /general-ledger/summary; download sebelum DONE 409.
#   5. (opsional E2E_ALL_USER) job milik user lain → GET/download/DELETE 404.
#
# Env (password HANYA dari env):
#   BFF_URL            default http://localhost:7000
#   E2E_USER           user dgn menu finance.reports.general_ledger (default RAIS, single-branch)
#   E2E_PASSWORD       WAJIB
#   E2E_ALL_USER / E2E_ALL_PASSWORD  opsional: user lain → uji kepemilikan (SKIP bila kosong)
#   E2E_BEGIN / E2E_END  default 01-01 tahun berjalan s/d hari ini
#   E2E_TIMEOUT_SEC    default 300 (batas polling job CSV)
# Perlu: curl, jq, python3.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-RAIS}"
E2E_PASSWORD="${E2E_PASSWORD:-}"
E2E_ALL_USER="${E2E_ALL_USER:-}"; E2E_ALL_PASSWORD="${E2E_ALL_PASSWORD:-}"
E2E_END="${E2E_END:-$(date +%F)}"
E2E_BEGIN="${E2E_BEGIN:-${E2E_END:0:4}-01-01}"
TIMEOUT_SEC="${E2E_TIMEOUT_SEC:-300}"
EX="$BFF_URL/api/exports"
GL="$BFF_URL/api/finance/report/general-ledger"

for bin in jq python3; do command -v "$bin" >/dev/null || { echo "ERROR: $bin diperlukan" >&2; exit 2; }; done
[[ -n "$E2E_PASSWORD" ]] || { echo "ERROR: set E2E_PASSWORD (dan E2E_USER) di environment" >&2; exit 2; }

TMP="$(mktemp -d)"; CK="$TMP/s"; CK_B="$TMP/b"
CREATED=()
cleanup() {
  for id in "${CREATED[@]}"; do curl -s -o /dev/null -b "$CK" -X DELETE "$EX/$id"; done
  rm -rf "$TMP"
}
trap cleanup EXIT
PASS=0; FAIL=0; SKIP=0
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
pass() { PASS=$((PASS+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() { FAIL=$((FAIL+1)); echo -e "  ${RED}✗${NC} $1"; }
skip() { SKIP=$((SKIP+1)); echo -e "  ${YELLOW}-${NC} SKIP: $1"; }

req() { # req <cookie|-> <METHOD> <url> [json-body] → $CODE, $BODY
  local ck="$1" m="$2" u="$3" body="${4:-}" out
  local args=(-s -w '\n%{http_code}' -X "$m")
  [[ "$ck" != "-" ]] && args+=(-b "$ck")
  [[ -n "$body" ]] && args+=(-H 'Content-Type: application/json' -d "$body")
  out=$(curl "${args[@]}" "$u")
  CODE="${out##*$'\n'}"; BODY="${out%$'\n'*}"
}
jqv() { echo "$BODY" | jq -r "$1"; }
expect() { [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE)" || fail "$2 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; }
expect_code() { [[ "$(jqv '.error.code // empty')" == "$1" ]] && pass "kode $1" || fail "kode bukan $1: $(echo "$BODY" | head -c 200)"; }
login() {
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_URL/api/auth/login" \
        -H 'Content-Type: application/json' -d @-
}
need_login() { [[ "$(login "$1" "$2" "$3")" == "200" ]] || { echo "ERROR: login $2 gagal" >&2; exit 1; }; }
job_body() { # job_body <format> [extra-params-json]
  jq -cn --arg f "$1" --arg b "$E2E_BEGIN" --arg e "$E2E_END" --argjson x "${2:-{\}}" \
    '{report:"general_ledger",format:$f,params:({begin:$b,end:$e} + $x)}'
}

echo "== E2E export jobs (#52 Fase 2) — $BFF_URL, $E2E_USER, $E2E_BEGIN s/d $E2E_END"
need_login "$CK" "$E2E_USER" "$E2E_PASSWORD"

# ── 1. Auth + config ─────────────────────────────────────────────────────────
echo; echo "== 1. Auth + config"
req - GET "$EX"; expect 401 "tanpa sesi → 401"
req "$CK" GET "$EX/config"; expect 200 "GET /config"
RET_H=$(jqv '.data.retention_hours'); MAX_ACTIVE=$(jqv '.data.max_active_per_user')
[[ "$RET_H" =~ ^[0-9]+$ && "$RET_H" -ge 1 && "$RET_H" -le 168 ]] && pass "retention_hours=$RET_H" || fail "retention_hours tidak valid: $RET_H"
[[ "$MAX_ACTIVE" =~ ^[0-9]+$ && "$MAX_ACTIVE" -ge 1 ]] && pass "max_active_per_user=$MAX_ACTIVE" || fail "max_active_per_user tidak valid: $MAX_ACTIVE"

# ── 2. Validasi + RBAC ───────────────────────────────────────────────────────
echo; echo "== 2. Validasi + RBAC"
req "$CK" POST "$EX" "$(job_body csv '{"evil":"1"}')"; expect 422 "param tak dikenal → 422"; expect_code VALIDATION_ERROR
req "$CK" POST "$EX" "$(job_body pdf)"; expect 422 "format pdf → 422"
req "$CK" POST "$EX" '{"report":"nope","format":"csv","params":{}}'; expect 422 "laporan tak dikenal → 422"
req "$CK" GET "$BFF_URL/api/auth/me"
ACCESS=$(jqv '.data.branch_access // .data.user.branch_access // empty')
PRIMARY=$(jqv '.data.primary_branch // .data.user.primary_branch // empty')
if [[ "$ACCESS" != "all" && -n "$PRIMARY" ]]; then
  OTHER=$([[ "$PRIMARY" == "002" ]] && echo 003 || echo 002)
  req "$CK" POST "$EX" "$(job_body csv "{\"branch\":\"$OTHER\"}")"; expect 403 "single-branch ke cabang $OTHER → 403"; expect_code BRANCH_DENIED
else skip "uji BRANCH_DENIED butuh user single-branch"; fi

# ── 3. Limit + DELETE ────────────────────────────────────────────────────────
echo; echo "== 3. Limit $MAX_ACTIVE job aktif + DELETE"
LIMIT_IDS=()
for ((i = 1; i <= MAX_ACTIVE; i++)); do
  req "$CK" POST "$EX" "$(job_body xlsx '{"scope":"detail"}')"; expect 202 "buat job xlsx #$i"
  id=$(jqv '.data.id // empty'); [[ -n "$id" ]] && { LIMIT_IDS+=("$id"); CREATED+=("$id"); }
done
req "$CK" POST "$EX" "$(job_body xlsx)"; expect 429 "job ke-$((MAX_ACTIVE + 1)) → 429"; expect_code TOO_MANY_JOBS
if [[ ${#LIMIT_IDS[@]} -gt 0 ]]; then
  req "$CK" GET "$EX/${LIMIT_IDS[0]}/download"; expect "409" "download sebelum DONE → 409"
  for id in "${LIMIT_IDS[@]}"; do
    req "$CK" DELETE "$EX/$id"; expect 204 "DELETE job ${id:0:8}"
    req "$CK" GET "$EX/$id"; expect 404 "setelah DELETE → 404"
  done
  CREATED=()
fi

# ── 4. Job CSV setahun → DONE → download ─────────────────────────────────────
echo; echo "== 4. Job CSV Buku Besar"
req "$CK" GET "$GL/summary?begin=$E2E_BEGIN&end=$E2E_END"; expect 200 "ringkasan"
TOT_ROWS=$(jqv '[.data.accounts[].row_count] | add // 0')
req "$CK" POST "$EX" "$(job_body csv)"; expect 202 "buat job CSV"
JOB=$(jqv '.data.id // empty'); [[ -n "$JOB" ]] && CREATED+=("$JOB")
[[ "$(jqv '.data.status')" =~ ^(QUEUED|RUNNING)$ ]] && pass "status awal $(jqv '.data.status')" || fail "status awal $(jqv '.data.status')"
echo "    judul: $(jqv '.data.title')"
STATUS=""; START=$(date +%s)
while [[ -n "$JOB" ]] && (( $(date +%s) - START < TIMEOUT_SEC )); do
  req "$CK" GET "$EX/$JOB"; STATUS=$(jqv '.data.status // empty')
  [[ "$STATUS" =~ ^(DONE|FAILED|EXPIRED)$ ]] && break
  sleep 2
done
ELAPSED=$(( $(date +%s) - START ))
[[ "$STATUS" == "DONE" ]] && pass "job DONE (${ELAPSED}s, $(jqv '.data.file_size') byte)" \
  || fail "job tidak DONE dalam ${TIMEOUT_SEC}s: $STATUS $(jqv '.data.error // empty')"
if [[ "$STATUS" == "DONE" ]]; then
  [[ "$(jqv '.data.expires_at != null')" == "true" ]] && pass "expires_at terisi" || fail "expires_at kosong"
  H="$TMP/dl.h"
  CODE=$(curl -s -b "$CK" -D "$H" -o "$TMP/gl.csv" -w '%{http_code}' "$EX/$JOB/download")
  [[ "$CODE" == 200 ]] && pass "download 200" || fail "download HTTP $CODE"
  grep -qi '^content-disposition: attachment' "$H" && pass "Content-Disposition attachment" \
    || fail "Content-Disposition: $(grep -i '^content-disposition' "$H")"
  N=$(python3 - "$TMP/gl.csv" <<'PY'
import csv, sys
with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
    r = csv.reader(f, delimiter=";"); next(r, None)
    print(sum(1 for _ in r))
PY
)
  [[ "$N" == "$TOT_ROWS" ]] && pass "baris CSV = Σ row_count ($N)" || fail "baris CSV $N ≠ Σ row_count $TOT_ROWS"
  req "$CK" GET "$EX"
  [[ "$(echo "$BODY" | jq --arg j "$JOB" '[.data[] | select(.id == $j)] | length')" == "1" ]] \
    && pass "job ada di GET /api/exports" || fail "job tidak ada di daftar"
  [[ "$(echo "$BODY" | jq '[.data[] | has("file_path")] | any')" == "false" ]] && pass "file_path tidak bocor ke FE" || fail "file_path terkirim"
fi

# ── 5. Kepemilikan ───────────────────────────────────────────────────────────
echo; echo "== 5. Kepemilikan"
if [[ -n "$E2E_ALL_USER" && -n "$E2E_ALL_PASSWORD" && -n "$JOB" ]]; then
  need_login "$CK_B" "$E2E_ALL_USER" "$E2E_ALL_PASSWORD"
  req "$CK_B" GET "$EX/$JOB"; expect 404 "GET job user lain → 404"
  req "$CK_B" GET "$EX/$JOB/download"; expect 404 "download job user lain → 404"
  req "$CK_B" DELETE "$EX/$JOB"; expect 404 "DELETE job user lain → 404"
else skip "set E2E_ALL_USER/E2E_ALL_PASSWORD untuk uji kepemilikan"; fi

if [[ -n "$JOB" ]]; then
  req "$CK" DELETE "$EX/$JOB"; expect 204 "DELETE job CSV (bersih-bersih)"; CREATED=()
fi

echo; echo "== Hasil: $PASS lulus, $FAIL gagal, $SKIP dilewati"
[[ "$FAIL" == 0 ]]
