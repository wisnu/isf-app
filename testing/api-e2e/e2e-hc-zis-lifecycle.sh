#!/usr/bin/env bash
# E2E lifecycle upload, ubah tanggal, dan hapus HC-ZIS (portal Zakat).
# TEST_PASS: wajib diisi dengan password user maker dan checker.
# HC_FILE: wajib menunjuk file fixture XLS yang dapat dibaca.
# POLL_TIMEOUT: batas polling per approval (detik); default max(180, ceil(ITEM_COUNT/4)).
# KEEP_BATCH: 1 untuk mempertahankan batch setelah verifikasi upload (default 0).
# Smoke cepat: testing/ui-e2e/fixtures/zis-hc-qa.xls
# Uji beban (~2500 item, ±15 menit total):
#   testing/ui-e2e/fixtures/generated/zis-hc-2026-11-random.xls
set +x
# shellcheck source=testing/api-e2e/_internal-token.sh
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
set -euo pipefail

pass() { printf '  ✓ %s\n' "$*"; }
fail() { printf '  ✗ %s\n' "$*" >&2; exit 1; }
section() { printf '\n=== %s ===\n' "$*"; }

BASE_URL="${BASE_URL:-http://localhost:7000}"
MAKER_USER="${MAKER_USER:-RAIS}"
CHECKER_USER="${CHECKER_USER:-SPVACCTEST}"
TX_DATE="${TX_DATE:-$(date +%F)}"
NEW_DATE="${NEW_DATE:-$(date -d "$TX_DATE +1 day" +%F)}"
POLL_TIMEOUT="${POLL_TIMEOUT:-}"
KEEP_BATCH="${KEEP_BATCH:-0}"
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
UPLOAD="$BASE_URL/api/finance/upload/hc-zis"
AUTHZ="$BASE_URL/api/finance/monitoring/authorization/submission"

[[ -n ${TEST_PASS:-} ]] || fail 'TEST_PASS wajib diisi'
[[ -n ${HC_FILE:-} && -r $HC_FILE && -f $HC_FILE ]] || fail 'HC_FILE wajib menunjuk file fixture yang dapat dibaca'
[[ ${MAKER_USER^^} != "${CHECKER_USER^^}" ]] || fail 'Maker dan checker wajib berbeda'
[[ -z $POLL_TIMEOUT || $POLL_TIMEOUT =~ ^[1-9][0-9]*$ ]] || fail 'POLL_TIMEOUT harus bilangan positif'
for date_value in "$TX_DATE" "$NEW_DATE"; do
  [[ $date_value =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] && date -d "$date_value" +%F >/dev/null || fail 'Tanggal wajib valid (YYYY-MM-DD)'
done
[[ $TX_DATE != "$NEW_DATE" ]] || fail 'NEW_DATE harus berbeda dari TX_DATE'
for dependency in curl jq python3 psql; do
  command -v "$dependency" >/dev/null || fail "Dependency tidak tersedia: $dependency"
done

# Worktree boleh tidak memiliki .env; jalankan dari checkout dev atau gunakan ENV_FILE.
ENV_FILE="${ENV_FILE:-$ROOT/infra/.env}"
[[ -r $ENV_FILE ]] || fail 'infra/.env tidak terbaca; set ENV_FILE ke infra/.env checkout dev'
# shellcheck disable=SC1090
source "$ENV_FILE" >/dev/null 2>&1 || fail 'Gagal membaca konfigurasi DB dev'
[[ -n ${DATABASE_URL_ZAKAT:-} ]] || fail 'DATABASE_URL_ZAKAT tidak tersedia'
DB_DSN="${DATABASE_URL_ZAKAT/host.containers.internal/localhost}"
# Guard database name before connection, including URI query parameter overrides.
printf '%s' "$DB_DSN" | python3 -c 'import sys, urllib.parse as u; p=u.urlsplit(sys.stdin.read()); sys.exit(not (p.scheme in ("postgres", "postgresql") and p.path == "/mziss_laz_dev" and not p.query))' \
  || fail 'DATABASE_URL_ZAKAT harus menunjuk mziss_laz_dev (URI tanpa query parameter)'

WORK=$(mktemp -d)
MAKER_COOKIE_JAR="$WORK/maker.cookies"
CHECKER_COOKIE_JAR="$WORK/checker.cookies"
SUBMISSION_ID= BATCH_ID= PERIOD= STAGE=setup
cleanup() {
  local rc=$?
  rm -rf "$WORK"
  if (( rc != 0 )); then
    printf 'Gagal di tahap %s; periode=%s submission_id=%s batch_id=%s\n' "$STAGE" "${PERIOD:-belum diketahui}" "${SUBMISSION_ID:-belum diketahui}" "${BATCH_ID:-belum diketahui}" >&2
    printf 'Periksa status submission dan batch periode tersebut di Otorisasi sebelum retry. Jika batch sudah AUTHORIZED, gunakan hapus batch melalui maker/checker. Tidak ada cleanup mutasi otomatis.\n' >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Force read-only for every psql session. Only report sanitized errors.
db() {
  local db_error=
  # libpq tidak mengurai URI di PGDATABASE; DSN harus lewat -d (dbname = connection string).
  PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=30000' \
    psql -X -w -qAt -v ON_ERROR_STOP=1 -d "$DB_DSN" "$@" 2>"$WORK/db-error" || {
    IFS= read -r db_error < "$WORK/db-error" || true
    if [[ -n $db_error && $db_error != *://* && ${db_error,,} != *password* && $db_error != *@* ]]; then
      printf '  DB error: %s\n' "$db_error" >&2
    fi
    fail "Query DB gagal pada tahap $STAGE (cek koneksi dan skema dev)"
  }
}

# Responses may contain personal data. Print only HTTP status and operation on errors.
api() {
  local label=$1 cookie_jar=$2 method=$3 url=$4 http
  shift 4
  http=$(curl -sS --connect-timeout 10 --max-time 60 -o "$WORK/response" -w '%{http_code}' \
    -b "$cookie_jar" -X "$method" "$url" "$@") || fail "$label: request gagal"
  [[ $http == 2* ]] || fail "$label: HTTP $http"
  jq -e '.data != null' "$WORK/response" >/dev/null || fail "$label: respons tidak memiliki data"
  cat "$WORK/response"
}

login() {
  local user=$1 cookie_jar=$2 http
  http=$(TEST_PASS="$TEST_PASS" jq -n --arg username "$user" '{username:$username,password:env.TEST_PASS}' |
    curl -sS --connect-timeout 10 --max-time 60 -o "$WORK/response" -w '%{http_code}' \
      -c "$cookie_jar" -X POST "$BASE_URL/api/auth/login" -H 'Content-Type: application/json' --data-binary @-) || fail "Login $user: request gagal"
  [[ $http == 200 ]] || fail "Login $user: HTTP $http"
  jq -e '.data.user != null' "$WORK/response" >/dev/null || fail "Login $user: respons tidak memiliki user"
}

submit() {
  local label=$1 method=$2 url=$3 response
  shift 3
  response=$(api "$label" "$MAKER_COOKIE_JAR" "$method" "$url" "$@") || fail "$label gagal"
  SUBMISSION_ID=$(jq -er '.data.submission_id | select(type == "number" and . > 0)' <<< "$response") || fail "$label: submission_id tidak valid"
  [[ $(jq -r '.data.status' <<< "$response") == PENDING ]] || fail "$label: submission $SUBMISSION_ID tidak PENDING"
  pass "$label: submission_id=$SUBMISSION_ID (PENDING)"
}

approve() {
  local response status error deadline
  response=$(api "Approve $SUBMISSION_ID" "$CHECKER_COOKIE_JAR" POST "$AUTHZ/$SUBMISSION_ID/approve" \
    -H 'Content-Type: application/json' -d '{}') || fail "Approve $SUBMISSION_ID gagal"
  jq -e ' .data.status == "PROCESSING" or .data.status == "AUTHORIZED" ' <<< "$response" >/dev/null || fail "Approve $SUBMISSION_ID: status tidak valid"
  deadline=$((SECONDS + POLL_TIMEOUT))
  while (( SECONDS < deadline )); do
    response=$(api "Poll $SUBMISSION_ID" "$CHECKER_COOKIE_JAR" GET "$AUTHZ/$SUBMISSION_ID") || fail 'Poll gagal'
    status=$(jq -er '.data.status' <<< "$response") || fail 'Status submission tidak tersedia'
    error=$(jq -r '.data.dispatch_error // ""' <<< "$response")
    case "$status" in
      AUTHORIZED)
        AUTHORIZED_RESPONSE=$response
        pass "Submission $SUBMISSION_ID AUTHORIZED"
        return ;;
      PROCESSING)
        [[ $error != PERLU_CEK_MANUAL* ]] || fail "Submission $SUBMISSION_ID: $error" ;;
      PENDING) fail "Submission $SUBMISSION_ID kembali PENDING; dispatch_error=${error:-kosong}" ;;
      *) fail "Submission $SUBMISSION_ID berstatus $status" ;;
    esac
    sleep 2
  done
  fail "Timeout ${POLL_TIMEOUT}s untuk submission $SUBMISSION_ID (status=${status:-unknown}); dispatcher mungkin masih berjalan. Jika batch sudah AUTHORIZED, hapus melalui maker/checker."
}

# commit.py:243,267 — both credit collection and debit cash update financialaccount.balance.
# Snapshot all accounts before approval, then select exactly the accounts posted by this batch.
snapshot() {
  db <<'SQL'
SELECT COALESCE(jsonb_object_agg(accountno, COALESCE(balance,0)::text), '{}'::jsonb)
FROM transaction.financialaccount;
SQL
}

# HC batch identity: apps_zakat/api-python/app/modules/finance/upload/hc_zis/commit.py:464-479.
# Journal relationship: commit.py:286-295; apps_zakat/api-python/app/shared/accounting/journal_writer.py:55-65,76-114.
# write_journal inserts transaction.journal.journal_no; insert_journal_items inserts
# transaction.journalitem.fl_journal, amount_debit, amount_credit (NOT debit/credit).
verify_posting() {
  local expected_date=$1 result
  result=$(db -v batch="$BATCH_ID" -v tx_date="$expected_date" <<'SQL'
WITH tx AS (
 SELECT * FROM transaction.transaction WHERE batchid = :batch
 AND transactioncode = 'SD002' AND transactionno LIKE 'BPZIS-%'
), sums AS (
 SELECT t.transactionid, COUNT(j.journal_no) AS lines,
        COALESCE(SUM(i.amount_debit),0) AS debit, COALESCE(SUM(i.amount_credit),0) AS credit,
        COUNT(i.fl_journal) AS item_count,
        bool_and(t.transactiondate::date IS NOT DISTINCT FROM :'tx_date'::date
          AND t.actualdate::date IS NOT DISTINCT FROM :'tx_date'::date
          AND j.journal_date::date IS NOT DISTINCT FROM :'tx_date'::date
          AND j.journal_date_posting::date IS NOT DISTINCT FROM :'tx_date'::date
          AND j.transaction_date::date IS NOT DISTINCT FROM :'tx_date'::date) AS dates_ok
 FROM tx t LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
 LEFT JOIN transaction.journalitem i ON i.fl_journal = j.journal_no
 GROUP BY t.transactionid
)
SELECT jsonb_build_object(
 'items', (SELECT count(*) FROM transaction.humancapitalbatchitem WHERE batchid=:batch),
 'batch_date_ok', (SELECT transactiondate::date = :'tx_date'::date FROM transaction.humancapitalbatch WHERE batchid=:batch),
 'transactions', count(*), 'debit', COALESCE(sum(debit),0), 'credit', COALESCE(sum(credit),0),
 'bad_transactions', COALESCE(jsonb_agg(transactionid) FILTER (WHERE lines=0 OR item_count=0 OR debit<>credit OR debit<=0 OR dates_ok IS DISTINCT FROM true), '[]'::jsonb),
 'balanced', COALESCE(sum(debit)=sum(credit),false)) FROM sums;
SQL
) || fail 'Query verifikasi posting gagal'
  printf '  DB posting: %s\n' "$result"
  jq -e '.items > 0 and .batch_date_ok == true and .transactions > 0 and .balanced and (.bad_transactions | length == 0)' <<< "$result" >/dev/null \
    || fail 'Batch/item/transaksi/jurnal tidak lengkap, tanggal salah, atau jurnal tidak seimbang'
  [[ $(jq -r '.items' <<< "$result") == "$ITEM_COUNT" ]] || fail 'Jumlah item DB berbeda dari parse'
  pass "Jurnal setiap transaksi dan total seimbang; tanggal $expected_date"
}

# Keep original identities to catch orphans after DELETE (even when parent rows are gone).
identities() {
  db -v batch="$BATCH_ID" <<'SQL'
WITH tx AS (
 SELECT transactionid, journalno FROM transaction.transaction
 WHERE batchid=:batch AND transactioncode='SD002' AND transactionno LIKE 'BPZIS-%'
), ti AS (
 SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid IN (SELECT transactionid FROM tx)
)
SELECT jsonb_build_object(
 'tx', (SELECT jsonb_agg(transactionid ORDER BY transactionid) FROM tx),
 'journals', (SELECT jsonb_agg(journalno ORDER BY journalno) FROM tx),
 'items', (SELECT jsonb_agg(transactionitemid ORDER BY transactionitemid) FROM ti),
 'accounts', (SELECT jsonb_object_agg(accountno, delta::text) FROM (
   SELECT ati.accountno, sum(t.amount) AS delta FROM transaction.accounttransactionitem ati
   JOIN transaction.transactionitem t USING (transactionitemid)
   WHERE ati.transactionitemid IN (SELECT transactionitemid FROM ti) AND ati.isupdatebalance='T'
   GROUP BY ati.accountno) a));
SQL
}

check_balances() {
  local phase=$1
  snapshot > "$WORK/current" || fail 'Snapshot saldo gagal'
  python3 - "$WORK" "$phase" <<'PY' || fail "Saldo rekening tidak sesuai ($phase)"
import json, sys
from decimal import Decimal
from pathlib import Path
root, phase = Path(sys.argv[1]), sys.argv[2]
before = json.loads((root / 'before').read_text())
current = json.loads((root / 'current').read_text())
accounts = json.loads((root / 'identities').read_text())['accounts']
assert accounts, 'Tidak ada rekening terdampak'
for account, delta in sorted(accounts.items()):
    initial = Decimal(before[account])
    actual = Decimal(current[account])
    expected = initial if phase == 'delete' else initial + Decimal(delta)
    print(f'  Rekening {account}: sebelum={initial}, {phase}={actual}, expected={expected}')
    if actual != expected:
        sys.exit(f'Saldo berbeda: rekening {account}')
PY
  pass "Saldo rekening sesuai ($phase)"
}

section 'Login maker dan checker'
STAGE=login
login "$MAKER_USER" "$MAKER_COOKIE_JAR" || fail "Login maker $MAKER_USER gagal"
login "$CHECKER_USER" "$CHECKER_COOKIE_JAR" || fail "Login checker $CHECKER_USER gagal"
pass "Login $MAKER_USER dan $CHECKER_USER"
[[ $(db <<< 'SELECT current_database();') == mziss_laz_dev ]] || fail 'DB bukan mziss_laz_dev'

section 'Parse dan submit batch'
STAGE=parse
PARSE=$(api Parse "$MAKER_COOKIE_JAR" POST "$UPLOAD/parse?tanggal_transaksi=$TX_DATE" -F "file=@$HC_FILE") || fail 'Parse gagal'
PERIOD=$(jq -er '.data.batch_period_desc | select(length > 0)' <<< "$PARSE") || fail 'Periode parse kosong'
jq -e '.data.is_duplicate == false and (.data.items | length > 0)' <<< "$PARSE" >/dev/null || fail "Fixture periode $PERIOD duplikat atau kosong"
PARSE_COUNT=$(jq -r '.data.items | length' <<< "$PARSE")
# commit.py:381-389 — baris diposting hanya bila ada nominal > 0 (zakat/infaq/anak asuh/anak yatim/
# taqurma); baris tanpa nominal positif (termasuk koreksi negatif) dilewati.
ITEM_COUNT=$(jq -r '[.data.items[] | [(.zakat_amount, .infaq_amount, .anak_asuh_amount, .anak_yatim_amount, .taqurma_amount) // 0 | tonumber? // 0 | select(. > 0)] | add // 0 | select(. > 0)] | length' <<< "$PARSE")
(( ITEM_COUNT > 0 )) || fail 'Fixture tidak punya baris dengan nominal positif'
pass "Parse periode=$PERIOD baris=$PARSE_COUNT diharapkan_diposting=$ITEM_COUNT"
if [[ -z $POLL_TIMEOUT ]]; then
  POLL_TIMEOUT=$(( (ITEM_COUNT + 3) / 4 ))
  if (( POLL_TIMEOUT < 180 )); then
    POLL_TIMEOUT=180
  fi
fi
pass "POLL_TIMEOUT efektif=${POLL_TIMEOUT}s per approval"
STAGE=submit-upload
PAYLOAD=$(jq -c '.data | {batch_period_desc,tanggal_transaksi,namafile,totals,items}' <<< "$PARSE")
submit Upload POST "$UPLOAD/submit" -H 'Content-Type: application/json' --data-binary @- <<< "$PAYLOAD"
STAGE=approve-upload
snapshot > "$WORK/before" || fail 'Snapshot saldo sebelum approve gagal'
approve
BATCH_ID=$(jq -er '.data.result_entity_id | select(type == "number" and . > 0)' <<< "$AUTHORIZED_RESPONSE") || fail 'result_entity_id batch tidak valid'
pass "batch_id=$BATCH_ID"

section 'Verifikasi batch, posting jurnal, dan saldo'
STAGE=verify-upload
DETAIL=$(api Detail "$MAKER_COOKIE_JAR" GET "$UPLOAD/batches/$BATCH_ID") || fail 'Detail batch gagal'
jq -e --argjson id "$BATCH_ID" --argjson count "$ITEM_COUNT" --arg period "$PERIOD" --arg date "$TX_DATE" \
  '.data | .batch_id == $id and .batch_period_desc == $period and .tanggal_transaksi == $date and (.items | length) == $count' <<< "$DETAIL" >/dev/null || fail 'Detail API batch tidak cocok'
verify_posting "$TX_DATE"
identities > "$WORK/identities" || fail 'Gagal mencatat identitas posting'
check_balances approve
if [[ $KEEP_BATCH == 1 ]]; then
  pass "KEEP_BATCH=1: batch $BATCH_ID dipertahankan setelah verifikasi upload (submission $SUBMISSION_ID)"
  exit 0
fi

section 'Ubah tanggal batch'
STAGE=update-date
submit 'Ubah tanggal' PUT "$UPLOAD/batches/$BATCH_ID/date" -H 'Content-Type: application/json' \
  -d "$(jq -n --arg date "$NEW_DATE" '{tanggal_transaksi:$date}')"
approve
verify_posting "$NEW_DATE"
[[ $(identities) == "$(cat "$WORK/identities")" ]] || fail 'Identitas transaksi/jurnal/item atau mutasi rekening berubah setelah ubah tanggal'
check_balances update-date

section 'Hapus batch'
STAGE=delete
submit Hapus DELETE "$UPLOAD/batches/$BATCH_ID"
approve
# commit.py:553-568 — check all deleted tables, including child rows by saved IDs.
# Stream the saved JSON as an escaped SQL literal to avoid the per-argument size limit.
REMAINING=$({
  printf 'SET standard_conforming_strings = on;\n'
  jq -Rrs --arg quote "'" \
    '"WITH saved AS (SELECT " + $quote + gsub($quote; $quote + $quote) + $quote + "::jsonb AS data),"' \
    "$WORK/identities" || exit 1
  cat <<'SQL'
 tx AS (SELECT jsonb_array_elements_text(data->'tx')::bigint AS id FROM saved),
 ji AS (SELECT jsonb_array_elements_text(data->'journals') AS no FROM saved),
 ti AS (SELECT jsonb_array_elements_text(data->'items')::bigint AS id FROM saved)
SELECT jsonb_build_object(
 'batch', (SELECT count(*) FROM transaction.humancapitalbatch WHERE batchid=:batch),
 'batch_items', (SELECT count(*) FROM transaction.humancapitalbatchitem WHERE batchid=:batch),
 'passed_report', (SELECT count(*) FROM transaction.humancapitalpassedreport WHERE batchid=:batch),
 'transactions', (SELECT count(*) FROM (
   SELECT transactionid FROM transaction.transaction WHERE transactionid IN (SELECT id FROM tx)
   UNION
   SELECT transactionid FROM transaction.transaction WHERE batchid=:batch AND transactioncode='SD002' AND transactionno LIKE 'BPZIS-%'
 ) remaining_tx),
 'transaction_items', (SELECT count(*) FROM (
   SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid IN (SELECT id FROM tx)
   UNION
   SELECT transactionitemid FROM transaction.transactionitem WHERE transactionitemid IN (SELECT id FROM ti)
 ) remaining_ti),
 'account_items', (SELECT count(*) FROM transaction.accounttransactionitem WHERE transactionitemid IN (SELECT id FROM ti)),
 'journal', (SELECT count(*) FROM transaction.journal WHERE journal_no IN (SELECT no FROM ji)),
 'journal_items', (SELECT count(*) FROM transaction.journalitem WHERE fl_journal IN (SELECT no FROM ji)),
 'journal_blocks', (SELECT count(*) FROM transaction.journalblock WHERE journal_no IN (SELECT no FROM ji)));
SQL
} | db -v batch="$BATCH_ID") || fail 'Query verifikasi penghapusan gagal'
printf '  Sisa data: %s\n' "$REMAINING"
jq -e 'all(.[]; . == 0)' <<< "$REMAINING" >/dev/null || fail 'Data batch/transaksi/jurnal masih tersisa'
check_balances delete
pass "Lifecycle HC-ZIS PASSED (batch_id=$BATCH_ID, delete_submission_id=$SUBMISSION_ID)"
