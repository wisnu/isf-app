#!/usr/bin/env bash
# E2E Smoke Test: Maker-Checker Pemilik Anggaran (budget_owner) — Portal WAKAF
#
# Portal : wakaf (BFF :7001)
# Spec   : docs/todos/2026-12-04-006-wakaf-budget-owner-maker-checker/specs.md
# Cakupan: create / edit (+reject +revisi) / delete lewat save-and-submit → PENDING →
#          approve checker (≠ maker) → PROCESSING → AUTHORIZED; jalur tulis langsung lama
#          sudah tidak ada; guard 409 (hold), 403 (maker≠checker, entity/action asing),
#          422 (notes/ids); riwayat my-submissions.
#
# ── Prasyarat ────────────────────────────────────────────────────────────────
#  1. Stack wakaf berjalan (api-python, bff-api) dan BFF terjangkau di $BFF_URL.
#  2. DB bisnis `mziss_wakaf`: migrasi otorisasi 001–006 + 008 sudah diterapkan, dan
#     seed `seed-otorisasi-entity-config-wakaf.sql` (entity_type 'budget_owner') sudah ada.
#  3. DB auth `isf_auth_wakaf`: seed `seed-menu-otorisasi-wakaf.sql` sudah diterapkan
#     (menu finance.monitoring.authorization & finance.monitoring.history).
#  4. User uji sudah LOGOUT + LOGIN ulang setelah seed menu (menus[] adalah snapshot
#     saat login; row role_menu baru baru berlaku setelah login ulang).
#  5. api-python & bff-api wakaf sudah di-restart dengan kode fitur ini.
#  6. Tool: bash, curl, jq.
#
# ── Kredensial (HANYA dari environment — tidak ada default, tidak ditulis di file) ─
#   MAKER_USER / MAKER_PASS     user dengan peran KEU atau ACC
#                               (menu budget_owner view + create/edit/delete,
#                                monitoring.history view)
#   CHECKER_USER / CHECKER_PASS user dengan peran SPVKEU / SPVACC / SPVADM / ADM
#                               (monitoring.authorization view+edit)
#   Maker dan checker HARUS user berbeda. Kosong → exit 2.
#   Catatan: bila peran maker tidak punya menu otorisasi, "maker approve sendiri" ditolak
#   MENU_DENIED (403); bila maker punya peran otorisator, yang menolak adalah guard
#   maker≠checker (403). Keduanya lulus di skrip ini; kode error dicetak untuk info.
#
# ── Opsional ─────────────────────────────────────────────────────────────────
#   BFF_URL       default http://localhost:7001
#   POLL_TIMEOUT  detik tunggu PROCESSING→AUTHORIZED, default 30
#
# ── Pakai ────────────────────────────────────────────────────────────────────
#   MAKER_USER=... MAKER_PASS=... CHECKER_USER=... CHECKER_PASS=... \
#     bash testing/api-e2e/e2e-wakaf-budget-owner-maker-checker.sh
#   (set password lewat prompt/secret manager; jangan `set -x`, jangan echo variabelnya)
#
# ── Idempotensi / cleanup ────────────────────────────────────────────────────
#   Tiap run memakai kode owner unik `E2E<6 digit>`; skrip menghapus owner uji lewat
#   alur maker-checker (skenario 8). Bila skrip gagal di tengah, akhir output mencetak
#   owner/submission yang tertinggal beserta cara membersihkannya via UI (bukan SQL).
#
# Exit: 0 semua lulus · 1 ada yang gagal · 2 konfigurasi/prasyarat env kurang.

set -euo pipefail

# shellcheck source=testing/api-e2e/_internal-token.sh
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)

# ── Config ───────────────────────────────────────────────────────────────────
BFF_URL="${BFF_URL:-http://localhost:7001}"
POLL_TIMEOUT="${POLL_TIMEOUT:-30}"
AUTHZ="/api/finance/monitoring/authorization"
OWNER_API="/api/finance/master/parameter/budget-owner"

missing=()
for v in MAKER_USER MAKER_PASS CHECKER_USER CHECKER_PASS; do
  [ -n "${!v:-}" ] || missing+=("$v")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "ERROR: env wajib belum di-set: ${missing[*]}" >&2
  echo "Maker = peran KEU/ACC; checker = SPVKEU/SPVACC/SPVADM/ADM (user berbeda)." >&2
  echo "Lihat header skrip untuk cara pakai." >&2
  exit 2
fi
for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "ERROR: '$tool' tidak ditemukan" >&2; exit 2; }
done
if [ "${MAKER_USER^^}" = "${CHECKER_USER^^}" ]; then
  echo "ERROR: MAKER_USER dan CHECKER_USER harus user berbeda" >&2
  exit 2
fi

# ── Utils ────────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
PASS=0; FAIL=0
pass()    { PASS=$((PASS + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { FAIL=$((FAIL + 1)); echo -e "  ${RED}✗${NC} $1"; }
info()    { echo -e "  ${YELLOW}·${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

WORK_DIR=$(mktemp -d)
JAR_MAKER="$WORK_DIR/maker.jar"
JAR_CHECKER="$WORK_DIR/checker.jar"
RESP_FILE="$WORK_DIR/resp.json"
CODE=""; BODY=""

# State untuk laporan cleanup bila skrip berhenti di tengah.
OWNER_CODE=""; OWNER_ID=""; OWNER_EXISTS=0; OPEN_SUBS=" "

track_sub()   { OPEN_SUBS="${OPEN_SUBS% } $1 "; }
untrack_sub() { OPEN_SUBS="${OPEN_SUBS// $1 / }"; }

on_exit() {
  local rc=$?
  rm -rf "$WORK_DIR"
  echo -e "\n${BOLD}=== Ringkasan ===${NC}"
  echo "  lulus: $PASS · gagal: $FAIL"
  if [ "$OWNER_EXISTS" = "1" ] || [ -n "${OPEN_SUBS// /}" ]; then
    echo -e "\n${YELLOW}${BOLD}Cleanup manual diperlukan${NC} (data uji tertinggal; jangan hapus via SQL):"
    if [ "$OWNER_EXISTS" = "1" ]; then
      echo "  - Owner uji masih ada: kode=${OWNER_CODE} owner_id=${OWNER_ID:-?}"
      echo "    Hapus lewat UI Pemilik Anggaran (maker: Hapus) lalu checker mengotorisasi di"
      echo "    halaman Otorisasi — atau ulangi skenario delete dengan user maker/checker yang sama."
    fi
    if [ -n "${OPEN_SUBS// /}" ]; then
      echo "  - Submission belum final (id:${OPEN_SUBS}) — checker: Tolak dari halaman Otorisasi,"
      echo "    atau maker: hapus draft/rejected dari Riwayat Submission."
    fi
  fi
  if [ "$FAIL" -gt 0 ] && [ "$rc" -eq 0 ]; then rc=1; fi
  if [ "$rc" -eq 0 ]; then
    echo -e "\n${GREEN}${BOLD}Semua test E2E maker-checker budget owner wakaf passed!${NC}"
  else
    echo -e "\n${RED}${BOLD}E2E maker-checker budget owner wakaf GAGAL (exit $rc)${NC}"
  fi
  exit "$rc"
}
trap on_exit EXIT

# req <maker|checker> <METHOD> <path> [json-body] → set CODE & BODY
req() {
  local who="$1" method="$2" path="$3" body="${4:-}" jar
  case "$who" in
    maker)   jar="$JAR_MAKER" ;;
    checker) jar="$JAR_CHECKER" ;;
    *) echo "req: who tidak dikenal: $who" >&2; return 2 ;;
  esac
  local args=(-s --max-time 30 -o "$RESP_FILE" -w '%{http_code}' -X "$method"
              -b "$jar" -c "$jar" -H 'Accept: application/json')
  if [ -n "$body" ]; then
    args+=(-H 'Content-Type: application/json' --data-binary "$body")
  fi
  CODE=$(curl "${args[@]}" "$BFF_URL$path") || CODE=000
  BODY=$(cat "$RESP_FILE" 2>/dev/null || true)
}

# jqr [jq-opts] <filter> → baca dari $BODY; kosong bila gagal parse
jqr() { printf '%s' "$BODY" | jq -r "$@" 2>/dev/null || true; }

errcode() { jqr '.error.code // empty'; }

# expect <label> <regex-kode-http>
expect_code() {
  if [[ "$CODE" =~ ^($2)$ ]]; then
    pass "$1 (HTTP $CODE)"
    return 0
  fi
  fail "$1 — diharapkan HTTP $2, dapat $CODE $(errcode)"
  return 1
}

# expect_eq <label> <actual> <expected>
expect_eq() {
  if [ "$2" = "$3" ]; then
    pass "$1 ($2)"
    return 0
  fi
  fail "$1 — diharapkan '$3', dapat '${2:-<kosong>}'"
  return 1
}

# Hentikan skrip (ringkasan tetap tercetak oleh trap) bila prasyarat skenario tidak terpenuhi.
abort_if_empty() { # <nilai> <pesan>
  if [ -z "$1" ]; then
    fail "$2"
    exit 1
  fi
}

login() { # <maker|checker> <user> <pass> <jar>
  local who="$1" user="$2" pw="$3" jar="$4" code
  code=$(U="$user" P="$pw" jq -n '{username: env.U, password: env.P}' \
    | curl -s --max-time 30 -o "$RESP_FILE" -w '%{http_code}' -X POST \
        -c "$jar" -H 'Content-Type: application/json' --data-binary @- \
        "$BFF_URL/api/auth/login") || code=000
  BODY=$(cat "$RESP_FILE" 2>/dev/null || true)
  CODE="$code"
  if [ "$code" = "200" ]; then
    pass "Login $who ($user)"
  else
    fail "Login $who gagal — HTTP $code $(errcode)"
    exit 1
  fi
}

# wait_status <submission_id> <status-target> → 0 bila tercapai dalam POLL_TIMEOUT
LAST_STATUS=""; LAST_DISPATCH_ERR=""
wait_status() {
  local id="$1" target="$2" i
  for ((i = 0; i < POLL_TIMEOUT; i++)); do
    req checker GET "$AUTHZ/submission/$id"
    LAST_STATUS=$(jqr '.data.status // empty')
    LAST_DISPATCH_ERR=$(jqr '.data.dispatch_error // empty')
    [ "$LAST_STATUS" = "$target" ] && return 0
    # PENDING/REJECTED setelah approve = dispatcher gagal; tidak ada gunanya menunggu.
    if [ "$LAST_STATUS" = "PENDING" ] || [ "$LAST_STATUS" = "REJECTED" ]; then
      return 1
    fi
    sleep 1
  done
  return 1
}

# approve_and_wait <label> <submission_id>: checker approve → AUTHORIZED
approve_and_wait() {
  local label="$1" id="$2"
  req checker POST "$AUTHZ/submission/$id/approve" '{}'
  if expect_code "$label: checker approve" 200; then
    local st
    st=$(jqr '.data.status // empty')
    if [[ "$st" =~ ^(PROCESSING|AUTHORIZED)$ ]]; then
      pass "$label: status setelah approve = $st"
    else
      fail "$label: status setelah approve '$st' (diharapkan PROCESSING/AUTHORIZED)"
    fi
  fi
  if wait_status "$id" AUTHORIZED; then
    pass "$label: submission AUTHORIZED"
    untrack_sub "$id"
    return 0
  fi
  fail "$label: tidak AUTHORIZED dalam ${POLL_TIMEOUT}s (status=${LAST_STATUS:-?}, dispatch_error=${LAST_DISPATCH_ERR:-<kosong>})"
  return 1
}

# submit_body <payload-json> [entity_type] → body save-and-submit
submit_body() {
  jq -cn --argjson p "$1" --arg et "${2:-budget_owner}" \
    '{entity_type: $et, module: "keuangan", payload: $p}'
}

# track_unexpected: bila request yang seharusnya ditolak malah membuat submission
track_unexpected() {
  local sid
  sid=$(jqr '.data.submission_id // .data.id // empty')
  [ -n "$sid" ] && track_sub "$sid"
  return 0
}

# ── 1. Login & list ──────────────────────────────────────────────────────────
section "1. Login & list budget owner"

login maker   "$MAKER_USER"   "$MAKER_PASS"   "$JAR_MAKER"
login checker "$CHECKER_USER" "$CHECKER_PASS" "$JAR_CHECKER"

req maker GET "$OWNER_API?page=1&limit=5"
expect_code "GET list budget-owner (maker)" 200 || exit 1
if [ "$(jqr '.data.rows | type')" = "array" ]; then
  pass "Respons memuat data.rows"
else
  fail "Respons list tidak memuat data.rows"
fi
if [ "$(jqr '(.data.rows | length) as $n | if $n == 0 then "empty" else (.data.rows[0] | has("owner_id") | tostring) end')" != "false" ]; then
  pass "Field owner_id ada pada baris list"
else
  fail "Baris list tidak memuat field owner_id (field masih Indonesia/legacy?)"
fi

# ── 2. Jalur tulis langsung lama sudah tidak ada ─────────────────────────────
section "2. Tulis langsung (lama) → 404/405"

OWNER_PAYLOAD='{"owner_code":"E2EXX","owner_name":"tidak boleh tersimpan","is_detail":"F","status":"A"}'
GHOST_ID=2147483000   # id tidak mungkin ada
for base in "$OWNER_API" "/api/finance/master/parameter/pemilik-anggaran"; do
  req maker POST "$base" "$OWNER_PAYLOAD"
  expect_code "POST $base" '404|405' || true
  req maker PUT "$base/$GHOST_ID" '{"owner_name":"x"}'
  expect_code "PUT $base/{id}" '404|405' || true
  req maker DELETE "$base/$GHOST_ID"
  expect_code "DELETE $base/{id}" '404|405' || true
done

# ── 3. Maker create → PENDING ────────────────────────────────────────────────
section "3. Maker create → PENDING"

# Kode unik E2E + 6 digit (9 char ≤ 10). Pastikan belum dipakai.
for _ in 1 2 3 4 5; do
  OWNER_CODE=$(printf 'E2E%06d' $(( (RANDOM * 32768 + RANDOM) % 1000000 )))
  req maker GET "$OWNER_API?page=1&limit=5&q=$OWNER_CODE"
  [ "$(jqr '.data.pagination.total // 0')" = "0" ] && break
  OWNER_CODE=""
done
abort_if_empty "$OWNER_CODE" "Tidak bisa menghasilkan kode owner unik"
OWNER_NAME="E2E Uji Maker-Checker $OWNER_CODE"
info "Kode owner uji: $OWNER_CODE"

# Induk: lookup Induk aktif pertama (jadi parent detail); bila tidak ada, buat Induk 'F' tanpa parent.
req maker GET "$OWNER_API/lookup"
expect_code "GET lookup induk" 200 || true
PARENT_ID=$(jqr '[.data.data[]? | select(.is_detail == "F")][0].owner_id // empty')
if [[ "$PARENT_ID" =~ ^[0-9]+$ ]]; then
  info "Induk ditemukan: owner_id=$PARENT_ID → buat owner Detail ('T')"
  CREATE_PAYLOAD=$(jq -cn --arg c "$OWNER_CODE" --arg n "$OWNER_NAME" --argjson p "$PARENT_ID" \
    '{action:"create", owner_code:$c, owner_name:$n, is_detail:"T", parent_owner_id:$p, status:"A"}')
else
  info "Tidak ada Induk aktif → buat owner Induk ('F') tanpa parent"
  CREATE_PAYLOAD=$(jq -cn --arg c "$OWNER_CODE" --arg n "$OWNER_NAME" \
    '{action:"create", owner_code:$c, owner_name:$n, is_detail:"F", status:"A"}')
fi

req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$CREATE_PAYLOAD")"
expect_code "save-and-submit create" '200|201' || exit 1
SUB_CREATE=$(jqr '.data.submission_id // .data.id // empty')
abort_if_empty "$SUB_CREATE" "Respons create tidak memuat submission_id"
track_sub "$SUB_CREATE"
expect_eq "Status create" "$(jqr '.data.status // empty')" "PENDING" || true
info "submission create id=$SUB_CREATE"

# ── 4. Create kedua dengan kode sama → 409 ───────────────────────────────────
section "4. Create duplikat (hold guard) → 409"

req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$CREATE_PAYLOAD")"
if ! expect_code "save-and-submit create kode sama" 409; then track_unexpected; fi

# ── 5. Maker approve submission sendiri → 403 ────────────────────────────────
section "5. Maker approve submission sendiri → 403"

req maker POST "$AUTHZ/submission/$SUB_CREATE/approve" '{}'
if expect_code "Maker approve submission sendiri" 403; then
  info "kode error: $(errcode) (MENU_DENIED = maker tanpa menu otorisasi; lainnya = guard maker≠checker)"
fi
req checker GET "$AUTHZ/submission/$SUB_CREATE"
expect_eq "Submission tetap PENDING setelah upaya self-approve" "$(jqr '.data.status // empty')" "PENDING" || true

# ── 6. Checker approve → AUTHORIZED, owner muncul ────────────────────────────
section "6. Checker approve create → AUTHORIZED"

approve_and_wait "Create" "$SUB_CREATE" || exit 1
req maker GET "$OWNER_API?page=1&limit=25&q=$OWNER_CODE"
expect_code "GET list q=$OWNER_CODE" 200 || true
OWNER_ID=$(jqr --arg c "$OWNER_CODE" '[.data.rows[]? | select(.owner_code == $c)][0].owner_id // empty')
if [ -n "$OWNER_ID" ]; then
  OWNER_EXISTS=1
  pass "Owner baru muncul di list (owner_id=$OWNER_ID)"
else
  fail "Owner $OWNER_CODE tidak muncul di list setelah AUTHORIZED"
  exit 1
fi

# ── 7. Edit → reject → revisi → approve ──────────────────────────────────────
section "7. Edit: PENDING → reject → revisi → AUTHORIZED"

EDIT_NAME="$OWNER_NAME (edit)"
REVISED_NAME="$OWNER_NAME (revisi)"
EDIT_PAYLOAD=$(jq -cn --argjson id "$OWNER_ID" --arg n "$EDIT_NAME" \
  '{action:"edit", owner_id:$id, owner_name:$n, status:"A"}')
req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$EDIT_PAYLOAD")"
expect_code "save-and-submit edit" '200|201' || exit 1
SUB_EDIT=$(jqr '.data.submission_id // .data.id // empty')
abort_if_empty "$SUB_EDIT" "Respons edit tidak memuat submission_id"
track_sub "$SUB_EDIT"
expect_eq "Status edit" "$(jqr '.data.status // empty')" "PENDING" || true

req checker POST "$AUTHZ/submission/$SUB_EDIT/reject" '{"notes":"E2E: mohon perbaiki nama"}'
expect_code "Checker reject edit (dengan notes)" 200 || exit 1
expect_eq "Status setelah reject" "$(jqr '.data.status // empty')" "REJECTED" || true

REVISED_PAYLOAD=$(jq -cn --argjson id "$OWNER_ID" --arg n "$REVISED_NAME" \
  '{action:"edit", owner_id:$id, owner_name:$n, status:"A"}')
req maker PUT "$AUTHZ/save-and-submit/$SUB_EDIT" "$(jq -cn --argjson p "$REVISED_PAYLOAD" '{payload:$p}')"
expect_code "Maker revisi (PUT save-and-submit/{id})" '200|201' || exit 1
expect_eq "Status setelah revisi" "$(jqr '.data.status // empty')" "PENDING" || true

approve_and_wait "Edit" "$SUB_EDIT" || exit 1
req maker GET "$OWNER_API/$OWNER_ID"
expect_code "GET detail owner" 200 || true
expect_eq "owner_name berubah sesuai revisi" "$(jqr '.data.owner_name // empty')" "$REVISED_NAME" || true

# ── 8. Delete → hold → approve ───────────────────────────────────────────────
section "8. Delete: PENDING → 409 duplikat → AUTHORIZED"

DELETE_PAYLOAD=$(jq -cn --argjson id "$OWNER_ID" '{action:"delete", owner_id:$id}')
req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$DELETE_PAYLOAD")"
expect_code "save-and-submit delete" '200|201' || exit 1
SUB_DELETE=$(jqr '.data.submission_id // .data.id // empty')
abort_if_empty "$SUB_DELETE" "Respons delete tidak memuat submission_id"
track_sub "$SUB_DELETE"
expect_eq "Status delete" "$(jqr '.data.status // empty')" "PENDING" || true

req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$DELETE_PAYLOAD")"
if ! expect_code "save-and-submit delete kedua (owner sama)" 409; then track_unexpected; fi

approve_and_wait "Delete" "$SUB_DELETE" || exit 1
req maker GET "$OWNER_API?page=1&limit=25&q=$OWNER_CODE"
expect_code "GET list setelah delete" 200 || true
if [ -z "$(jqr --arg c "$OWNER_CODE" '[.data.rows[]? | select(.owner_code == $c)][0].owner_id // empty')" ]; then
  pass "Owner $OWNER_CODE hilang dari list"
  OWNER_EXISTS=0
else
  fail "Owner $OWNER_CODE masih ada di list setelah delete AUTHORIZED"
fi

# ── 9. Negatif keamanan ──────────────────────────────────────────────────────
section "9. Negatif: entity/action asing, notes, ids"

BANK_PAYLOAD='{"action":"create","bank_name":"E2E bank tidak boleh"}'
req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$BANK_PAYLOAD" bank)"
if ! expect_code "entity_type asing (bank)" 403; then track_unexpected; fi

ALIEN_PAYLOAD=$(jq -cn --arg c "$OWNER_CODE" '{action:"purge", owner_code:$c}')
req maker POST "$AUTHZ/save-and-submit/" "$(submit_body "$ALIEN_PAYLOAD")"
if ! expect_code "action asing (purge)" 403; then track_unexpected; fi

# id tidak ada: bila validasi notes lolos secara keliru, paling buruk 404 (tidak mengubah data).
req checker POST "$AUTHZ/submission/$GHOST_ID/reject" '{}'
expect_code "Reject tanpa notes" 422 || true

req checker POST "$AUTHZ/bulk/approve" '{"ids":[]}'
expect_code "Bulk approve ids kosong" 422 || true

req checker POST "$AUTHZ/bulk/reject" '{"ids":[],"notes":"E2E"}'
expect_code "Bulk reject ids kosong" 422 || true

# ── 10. Riwayat submission maker ─────────────────────────────────────────────
section "10. Riwayat: my-submissions maker"

req maker GET "$AUTHZ/my-submissions/?entity_type=budget_owner&page=1&page_size=200"
if expect_code "GET my-submissions (maker)" 200; then
  for sid in "$SUB_CREATE" "$SUB_EDIT" "$SUB_DELETE"; do
    found=$(jqr --argjson id "$sid" '[.data.rows[]? | select(.id == $id)] | length')
    expect_eq "Riwayat memuat submission $sid" "$found" "1" || true
  done
fi
