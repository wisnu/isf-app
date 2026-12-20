#!/usr/bin/env bash
# shellcheck source=testing/api-e2e/_internal-token.sh
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
set -euo pipefail

# Run against the Zakat dev stack. No fixture or checker is needed.
# Usage: TEST_PASS=<password> bash testing/api-e2e/e2e-hc-zis-legacy-guard.sh
# Optional: LEGACY_BATCH_ID, MAKER_USER, BASE_URL, DEV_ENV_FILE.
BASE_URL="${BASE_URL:-http://localhost:7000}"
# Batch legacy ber-branchcode NULL (kolom baru dari migrasi 018) -> hanya terlihat oleh user akses
# semua cabang (tipe_akses_cabang='S'); user cabang tunggal (RAIS) mendapat 404 sebelum guard.
# ACCALLTEST = user test dev (role ACC+KEU, akses semua cabang), hanya ada di DB dev.
MAKER_USER="${MAKER_USER:-ACCALLTEST}"
LEGACY_BATCH_ID="${LEGACY_BATCH_ID:-}"
DEV_ENV_FILE="${DEV_ENV_FILE:-$(dirname "${BASH_SOURCE[0]}")/../../infra/.env}"
API="$BASE_URL/api/finance/upload/hc-zis/batches"

pass() { printf '  [PASS] %s\n' "$1"; }
fail() { printf '  [FAIL] %s\n' "$1" >&2; exit 1; }
section() { printf '\n=== %s ===\n' "$1"; }

[[ -n "${TEST_PASS:-}" ]] || fail "TEST_PASS wajib diisi"
[[ -z "$LEGACY_BATCH_ID" || "$LEGACY_BATCH_ID" =~ ^[1-9][0-9]*$ ]] || fail "LEGACY_BATCH_ID harus bilangan positif"
for tool in curl python3 psql; do
    command -v "$tool" >/dev/null || fail "$tool tidak tersedia"
done
[[ -r "$DEV_ENV_FILE" ]] || fail "infra/.env tidak terbaca; set DEV_ENV_FILE ke infra/.env dev"

# Read credentials in a subshell; suppress diagnostics that might contain DSN.
set +x
DSN=$(
    # shellcheck disable=SC1090
    source "$DEV_ENV_FILE" >/dev/null 2>&1 || exit 1
    printf '%s' "${DATABASE_URL_ZAKAT:-}"
) || fail "Gagal membaca DATABASE_URL_ZAKAT"
[[ -n "$DSN" ]] || fail "DATABASE_URL_ZAKAT kosong"
DSN="${DSN/host.containers.internal/localhost}"
DSN="${DSN/postgresql+asyncpg/postgresql}"

db_query() {
    PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=120000' \
        psql "$DSN" -X -qAt -w -v ON_ERROR_STOP=1 "$@" 2>/dev/null
}
[[ "$(db_query -c 'SELECT current_database()' )" == mziss_laz_dev ]] \
    || fail "Koneksi read-only gagal atau database bukan mziss_laz_dev"

TEMP_DIR=$(mktemp -d)
BATCH_ID=""
ACTIONS_STARTED=0
cleanup() {
    local status=$?
    rm -rf "$TEMP_DIR"
    if [[ "$status" != 0 && "$ACTIONS_STARTED" == 1 ]]; then
        printf 'Periksa batch %s dan submission terkait bila request sempat diterima. Tidak ada cleanup DB otomatis.\n' "$BATCH_ID" >&2
    fi
}
trap cleanup EXIT

section "Login maker"
export MAKER_USER TEST_PASS
python3 -c 'import json, os; print(json.dumps({"username": os.environ["MAKER_USER"], "password": os.environ["TEST_PASS"]}))' \
    | curl -fsS --max-time 30 -c "$TEMP_DIR/cookies" -X POST "$BASE_URL/api/auth/login" \
        -H 'Content-Type: application/json' --data-binary @- >/dev/null \
    || fail "Login maker $MAKER_USER gagal"
unset TEST_PASS
pass "Login $MAKER_USER"

section "Pilih batch legacy"
# The list is scoped by the maker's session. The UI uses null submission_status
# for the Legacy badge. Walk all pages, including when an override is supplied.
page=1
while :; do
    curl -fsS --max-time 30 -b "$TEMP_DIR/cookies" "$API?page=$page&limit=100" \
        >"$TEMP_DIR/list.json" || fail "Gagal membaca daftar batch page=$page"
    BATCH_ID=$(python3 - "$TEMP_DIR/list.json" "$LEGACY_BATCH_ID" <<'PY'
import json
import sys
with open(sys.argv[1]) as f:
    data = json.load(f)["data"]
for row in data["rows"]:
    if sys.argv[2] and str(row["batch_id"]) != sys.argv[2]:
        continue
    if row["submission_status"] is None:
        print(row["batch_id"])
        break
PY
    ) || fail "Respons daftar batch tidak sesuai kontrak"
    [[ -z "$BATCH_ID" ]] || break
    total_pages=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["pagination"]["total_pages"])' <"$TEMP_DIR/list.json")
    (( page < total_pages )) || fail "Batch legacy yang dapat diakses maker tidak ditemukan (override=${LEGACY_BATCH_ID:-auto})"
    page=$((page + 1))
done
[[ "$BATCH_ID" =~ ^[1-9][0-9]*$ ]] || fail "batch_id dari API tidak valid"
curl -fsS --max-time 30 -b "$TEMP_DIR/cookies" "$API/$BATCH_ID" >"$TEMP_DIR/detail.json" \
    || fail "Batch $BATCH_ID tidak dapat dibaca maker"
# Use a real date different from the existing one (also valid for null dates).
NEW_DATE=$(python3 - "$TEMP_DIR/detail.json" "$BATCH_ID" <<'PY'
import datetime
import json
import sys
with open(sys.argv[1]) as f:
    batch = json.load(f)["data"]
if str(batch["batch_id"]) != sys.argv[2] or batch["submission_status"] is not None:
    sys.exit("Detail batch bukan batch legacy yang dipilih")
old = batch["tanggal_transaksi"]
print("2026-12-17" if old == "2026-12-18" else "2026-12-18")
PY
) || fail "Detail batch tidak valid"
pass "Batch legacy $BATCH_ID dapat dibaca maker; tanggal uji $NEW_DATE"

# Snapshot one consistent SQL statement, including all submission statuses.
# Legacy HC has no reliable transaction FK. Include item-linked transactions,
# same numeric batchid (may overlap batchupload), and legacy BPZIS transactions
# in the batch branch as a conservative superset. Hash complete rows to catch
# changes without printing donor data. Date histograms are explicit.
snapshot() {
    db_query -v batch_id="$BATCH_ID" <<'SQL'
WITH batch AS (
    SELECT * FROM transaction.humancapitalbatch WHERE batchid = :batch_id
), items AS (
    SELECT * FROM transaction.humancapitalbatchitem WHERE batchid = :batch_id
), tx AS (
    SELECT t.* FROM transaction.transaction t
    WHERE t.batchid = :batch_id
       OR t.transactionid IN (SELECT transactionid FROM items)
       OR (t.transactionno LIKE '%-BPZIS-%'
           AND t.branchcode IN (SELECT branchcode FROM batch))
), journals AS (
    SELECT j.* FROM transaction.journal j
    WHERE j.journal_no IN (SELECT journalno FROM tx)
), submissions AS (
    SELECT s.* FROM otorisasi.submission s
    WHERE (s.entity_type = 'hc_zis_upload' AND (
        s.result_entity_id = :batch_id
        OR s.payload->>'batch_period_desc' IN (SELECT batchperioddesc FROM batch)
    )) OR (s.entity_type IN ('hc_zis_delete', 'hc_zis_update_date')
        AND s.payload->>'batch_id' = :'batch_id')
)
SELECT jsonb_build_object(
    'batch_count', (SELECT count(*) FROM batch),
    'batch_date', (SELECT transactiondate FROM batch),
    'batch_hash', (SELECT md5(string_agg(md5(to_jsonb(b)::text), '' ORDER BY batchid)) FROM batch b),
    'item_count', (SELECT count(*) FROM items),
    'item_hash', (SELECT md5(string_agg(md5(to_jsonb(i)::text), '' ORDER BY batchitemid)) FROM items i),
    'transaction_count', (SELECT count(*) FROM tx),
    'transaction_dates', (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.transactiondate, d.actualdate)
        FROM (SELECT transactiondate, actualdate, count(*) FROM tx GROUP BY 1,2) d),
    'transaction_hash', (SELECT md5(string_agg(md5(to_jsonb(t)::text), '' ORDER BY transactionid)) FROM tx t),
    'journal_count', (SELECT count(*) FROM journals),
    'journal_dates', (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.journal_date)
        FROM (SELECT journal_date, count(*) FROM journals GROUP BY 1) d),
    'journal_hash', (SELECT md5(string_agg(md5(to_jsonb(j)::text), '' ORDER BY journal_no)) FROM journals j),
    'submission_count', (SELECT count(*) FROM submissions),
    'submissions', (SELECT coalesce(jsonb_agg(jsonb_build_object(
        'id', id, 'status', status, 'entity_type', entity_type
    ) ORDER BY id), '[]'::jsonb) FROM submissions),
    'authorized_upload_count', (SELECT count(*) FROM submissions
        WHERE entity_type = 'hc_zis_upload' AND status = 'AUTHORIZED' AND result_entity_id = :batch_id)
);
SQL
}

section "Snapshot sebelum request"
snapshot >"$TEMP_DIR/before.json" || fail "Snapshot DB gagal (cek skema dan koneksi dev)"
python3 - "$TEMP_DIR/before.json" <<'PY' || fail "Batch tidak ada di dev atau bukan legacy"
import json
import sys
with open(sys.argv[1]) as f:
    data = json.load(f)
if data["batch_count"] != 1 or data["authorized_upload_count"] != 0:
    sys.exit(1)
print(json.dumps(data, indent=2))
PY

assert_unchanged() {
    snapshot >"$TEMP_DIR/after.json" || fail "Snapshot sesudah $1 gagal"
    if ! cmp -s "$TEMP_DIR/before.json" "$TEMP_DIR/after.json"; then
        diff -u "$TEMP_DIR/before.json" "$TEMP_DIR/after.json" || true
        fail "Snapshot berubah setelah $1 (termasuk submission baru); cek batch $BATCH_ID"
    fi
    pass "Snapshot identik setelah $1, tidak ada submission baru"
}

expect_legacy_rejection() {
    local method="$1" path="$2" expected_error="$3" code
    shift 3
    ACTIONS_STARTED=1
    code=$(curl -sS --max-time 40 -b "$TEMP_DIR/cookies" -X "$method" \
        -o "$TEMP_DIR/response.json" -w '%{http_code}' "$path" "$@") || {
        assert_unchanged "$method"
        fail "$method gagal pada transport; status request tidak dapat dipastikan"
    }
    local rejected=0
    if python3 - "$TEMP_DIR/response.json" "$code" "$expected_error" <<'PY'
import json
import sys
path, status, expected = sys.argv[1:]
try:
    with open(path) as f:
        body = json.load(f)
except ValueError:
    print(f"HTTP {status}: respons bukan JSON")
    sys.exit(1)
error = body.get("error") or {}
message = error.get("message", "")
print(f"HTTP {status} code={error.get('code')} message={message}")
if body.get("data"):
    print("Submission ID:", body["data"].get("submission_id"))
sys.exit(not (400 <= int(status) < 500 and error.get("code") == expected and
              "aplikasi lama (legacy)" in message.lower()))
PY
    then
        rejected=1
    fi
    assert_unchanged "$method"
    [[ "$rejected" == 1 ]] || fail "$method tidak ditolak oleh guard legacy yang diharapkan"
    pass "$method ditolak oleh guard legacy"
}

section "Ubah tanggal"
expect_legacy_rejection PUT "$API/$BATCH_ID/date" UPDATE_ERROR \
    -H 'Content-Type: application/json' -d "{\"tanggal_transaksi\":\"$NEW_DATE\"}"

section "Hapus batch"
expect_legacy_rejection DELETE "$API/$BATCH_ID" DELETE_ERROR

section "Ringkasan"
pass "Batch $BATCH_ID: kedua aksi ditolak, snapshot DB identik"
echo "Dispatcher: dicakup unit test test_legacy_batch_rejected_before_any_write (delete dan update_date); E2E tidak membuat submission bypass."
