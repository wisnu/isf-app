#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: scoping branch route by-id domain FINANCE (S1 — docs/todos/2026-12-04-001-security-hardening)
#
# User single-branch (default RAIS, branch 001) mencoba membuka/mengubah ID milik CABANG LAIN
# lewat BFF → harus 404 (sama dengan ID yang tidak ada; keberadaan data tidak bocor).
#
# Prasyarat:
#   - stack zakat jalan: bff-api :7000 (BFF_API) → api-python dengan perubahan Fase 2
#   - user dev RAIS / test1234 (branch_access=single, primary_branch 001) di isf_auth_zakat
#   - ID milik cabang lain. Dua cara (env menimpa hasil discovery):
#       a) set env: FOREIGN_TX_ID, FOREIGN_BUDGET_ID, FOREIGN_BUDGET_ITEM_ID, FOREIGN_SUBMISSION_ID,
#          FOREIGN_BATCH_ID (batchupload type upload penghimpunan), FOREIGN_ZMB_BATCH_ID (type 'M'),
#          FOREIGN_HC_BATCH_ID, FOREIGN_BANK_ACCOUNT, FOREIGN_PETTY_ACCOUNT
#       b) discovery otomatis via psql bila DATABASE_URL (DB bisnis, read-only) di-export.
#          DSN tidak pernah dicetak.
#   - Cek yang MENULIS bila scoping gagal (DELETE/PUT/approve) hanya dijalankan dengan
#     ALLOW_WRITE_CHECKS=1 — jalankan hanya di DB dev.
#
# Pakai:  ./testing/api-e2e/e2e-branch-scoping-finance.sh
#         DATABASE_URL=... ALLOW_WRITE_CHECKS=1 ./testing/api-e2e/e2e-branch-scoping-finance.sh
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7000}"
USERNAME="${USERNAME:-RAIS}"
PASSWORD="${PASSWORD:-test1234}"
SCOPE_BRANCH="${SCOPE_BRANCH:-001}"   # primary_branch user di atas
ALLOW_WRITE_CHECKS="${ALLOW_WRITE_CHECKS:-0}"
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0

pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
die()  { echo -e "${RED}[ERR]${NC} $1"; exit 2; }

# ── discovery (opsional) ────────────────────────────────────────────────────
q() {  # q "SQL" → satu nilai; kosong bila gagal / tidak ada
    [[ -n "${DATABASE_URL:-}" ]] && command -v psql >/dev/null 2>&1 || return 0
    local dsn="${DATABASE_URL/postgresql+asyncpg/postgresql}"
    PGOPTIONS='-c default_transaction_read_only=on' \
        psql "$dsn" -X -A -t -v ON_ERROR_STOP=1 -v b="$SCOPE_BRANCH" -c "$1" 2>/dev/null | head -1
}
NB="COALESCE(%s,'') <> '${SCOPE_BRANCH}'"
nb() { printf "$NB" "$1"; }

: "${FOREIGN_TX_ID:=$(q "SELECT transactionid FROM transaction.transaction WHERE $(nb branchcode) ORDER BY transactionid DESC LIMIT 1")}"
: "${FOREIGN_BUDGET_ID:=$(q "SELECT budgetid FROM transaction.budget WHERE budgettype='Y' AND isdetail='F' AND $(nb branchcode) LIMIT 1")}"
: "${FOREIGN_BUDGET_ITEM_ID:=$(q "SELECT itemid FROM transaction.budgetitem WHERE COALESCE(branchcode,'') <> '' AND $(nb branchcode) ORDER BY itemid DESC LIMIT 1")}"
: "${FOREIGN_SUBMISSION_ID:=$(q "SELECT id FROM otorisasi.submission WHERE $(nb branch_code) ORDER BY id DESC LIMIT 1")}"
: "${FOREIGN_BATCH_ID:=$(q "SELECT batchid FROM transaction.batchupload WHERE COALESCE(batchuploadtype,'') <> 'M' AND $(nb branchcode) ORDER BY batchid DESC LIMIT 1")}"
: "${FOREIGN_ZMB_BATCH_ID:=$(q "SELECT batchid FROM transaction.batchupload WHERE batchuploadtype = 'M' AND $(nb branchcode) ORDER BY batchid DESC LIMIT 1")}"
: "${FOREIGN_HC_BATCH_ID:=$(q "SELECT batchid FROM transaction.humancapitalbatch WHERE $(nb branchcode) ORDER BY batchid DESC LIMIT 1")}"
: "${FOREIGN_BANK_ACCOUNT:=$(q "SELECT f.accountno FROM transaction.financialaccount f JOIN transaction.cashaccount c ON c.accountno = f.accountno WHERE c.cashaccounttype = 'A' AND $(nb f.branchcode) LIMIT 1")}"
: "${FOREIGN_PETTY_ACCOUNT:=$(q "SELECT f.accountno FROM transaction.financialaccount f JOIN transaction.cashaccount c ON c.accountno = f.accountno WHERE c.cashaccounttype = 'P' AND $(nb f.branchcode) LIMIT 1")}"
# kontrol positif: data cabang sendiri harus TERBACA (membuktikan 404 di atas berasal dari scoping)
: "${OWN_TX_ID:=$(q "SELECT transactionid FROM transaction.transaction WHERE branchcode = '${SCOPE_BRANCH}' ORDER BY transactionid DESC LIMIT 1")}"
: "${OWN_BUDGET_ID:=$(q "SELECT budgetid FROM transaction.budget WHERE budgettype='Y' AND isdetail='F' AND branchcode = '${SCOPE_BRANCH}' ORDER BY budgetid DESC LIMIT 1")}"
TX_CODE=""
[[ -n "$FOREIGN_TX_ID" ]] && TX_CODE="$(q "SELECT transactioncode FROM transaction.transaction WHERE transactionid = ${FOREIGN_TX_ID}")"

# ── login ───────────────────────────────────────────────────────────────────
curl -sf "$BFF_API/health" >/dev/null || die "BFF tidak bisa dihubungi di $BFF_API"
curl -sf -c "$JAR" -X POST "$BFF_API/api/auth/login" -H 'Content-Type: application/json' \
    -d "{\"username\":\"$USERNAME\",\"password\":\"$PASSWORD\"}" >/dev/null \
    || die "login gagal untuk $USERNAME"
ME=$(curl -sf -b "$JAR" "$BFF_API/api/auth/me" || true)
echo "$ME" | grep -q '"branch_access": *"all"' \
    && die "$USERNAME adalah user all-access — skenario ini butuh user single-branch"
echo -e "${YELLOW}[..]${NC} login $USERNAME (scope branch $SCOPE_BRANCH)"

# expect_404 <label> <id-var-value> <METHOD> <path> [json-body]
expect_404() {
    local label="$1" id="$2" method="$3" path="$4" body="${5:-}"
    if [[ -z "$id" ]]; then skip "$label — tidak ada ID cabang lain (set env / DATABASE_URL)"; return; fi
    local args=(-s -o /tmp/e2e-scope-body.$$ -w '%{http_code}' -b "$JAR" -X "$method")
    [[ -n "$body" ]] && args+=(-H 'Content-Type: application/json' -d "$body")
    local code; code=$(curl "${args[@]}" "$BFF_API$path")
    if [[ "$code" == "404" ]]; then
        pass "$label → 404"
    elif [[ "$code" == "403" ]] && grep -q 'MENU' /tmp/e2e-scope-body.$$; then
        skip "$label — $USERNAME tidak punya menu (403 MENU_*), scoping tidak teruji"
    else
        fail "$label → $code (harap 404): $(head -c 200 /tmp/e2e-scope-body.$$)"
    fi
    rm -f /tmp/e2e-scope-body.$$
}
write_404() {  # sama dengan expect_404, tapi hanya bila ALLOW_WRITE_CHECKS=1
    if [[ "$ALLOW_WRITE_CHECKS" != "1" ]]; then skip "$1 — cek tulis (set ALLOW_WRITE_CHECKS=1, DB dev saja)"; return; fi
    expect_404 "$@"
}

F=/api/finance
# ── baca ────────────────────────────────────────────────────────────────────
expect_404 "inquiry detail tx#$FOREIGN_TX_ID" "$FOREIGN_TX_ID" GET "$F/inquiry/transaction-history/transactions/$FOREIGN_TX_ID"
case "$TX_CODE" in
    SD001) expect_404 "fund-collection detail" "$FOREIGN_TX_ID" GET "$F/transaction/fund-collection/$FOREIGN_TX_ID" ;;
    DD001) expect_404 "fund-distribution detail" "$FOREIGN_TX_ID" GET "$F/transaction/fund-distribution/$FOREIGN_TX_ID" ;;
    CI)    expect_404 "amil-income detail" "$FOREIGN_TX_ID" GET "$F/transaction/amil-income/$FOREIGN_TX_ID" ;;
    CO)    expect_404 "amil-expense detail" "$FOREIGN_TX_ID" GET "$F/transaction/amil-expense/$FOREIGN_TX_ID" ;;
    CA)    expect_404 "cash-advance detail" "$FOREIGN_TX_ID" GET "$F/transaction/cash-advance/$FOREIGN_TX_ID" ;;
    TI)    expect_404 "inter-account-transfer detail" "$FOREIGN_TX_ID" GET "$F/transaction/inter-account-transfer/$FOREIGN_TX_ID" ;;
    GT)    expect_404 "general detail" "$FOREIGN_TX_ID" GET "$F/transaction/general/$FOREIGN_TX_ID" ;;
    EAR|PEAR) expect_404 "receivable detail" "$FOREIGN_TX_ID" GET "$F/transaction/receivable/$FOREIGN_TX_ID" ;;
    *) skip "detail per jenis transaksi — transactioncode '${TX_CODE:-?}' tidak punya halaman detail khusus" ;;
esac
expect_404 "budget detail #$FOREIGN_BUDGET_ID" "$FOREIGN_BUDGET_ID" GET "$F/budget/$FOREIGN_BUDGET_ID"
expect_404 "budget transactions #$FOREIGN_BUDGET_ID" "$FOREIGN_BUDGET_ID" GET "$F/budget/$FOREIGN_BUDGET_ID/transactions"
expect_404 "submission detail #$FOREIGN_SUBMISSION_ID" "$FOREIGN_SUBMISSION_ID" GET "$F/monitoring/authorization/submission/$FOREIGN_SUBMISSION_ID"
expect_404 "upload penghimpunan batch #$FOREIGN_BATCH_ID" "$FOREIGN_BATCH_ID" GET "$F/upload/fund-collection/batches/$FOREIGN_BATCH_ID"
expect_404 "zis multi bank batch #$FOREIGN_ZMB_BATCH_ID" "$FOREIGN_ZMB_BATCH_ID" GET "$F/upload/zis-multi-bank/batches/$FOREIGN_ZMB_BATCH_ID"
expect_404 "hc zis batch #$FOREIGN_HC_BATCH_ID" "$FOREIGN_HC_BATCH_ID" GET "$F/upload/hc-zis/batches/$FOREIGN_HC_BATCH_ID"
expect_404 "rekening bank $FOREIGN_BANK_ACCOUNT" "$FOREIGN_BANK_ACCOUNT" GET "$F/master/bank/accounts/$FOREIGN_BANK_ACCOUNT"
expect_404 "rekening kas kecil $FOREIGN_PETTY_ACCOUNT" "$FOREIGN_PETTY_ACCOUNT" GET "$F/master/petty-cash/accounts/$FOREIGN_PETTY_ACCOUNT"

# ── tulis (menulis ke DB bila scoping gagal) ────────────────────────────────
write_404 "repost tx#$FOREIGN_TX_ID" "$FOREIGN_TX_ID" POST "$F/inquiry/transaction-history/transactions/$FOREIGN_TX_ID/repost"
write_404 "delete tx#$FOREIGN_TX_ID" "$FOREIGN_TX_ID" POST "$F/inquiry/transaction-history/transactions/$FOREIGN_TX_ID/delete"
write_404 "budget delete #$FOREIGN_BUDGET_ID" "$FOREIGN_BUDGET_ID" DELETE "$F/budget/$FOREIGN_BUDGET_ID"
write_404 "budget item update #$FOREIGN_BUDGET_ITEM_ID" "$FOREIGN_BUDGET_ITEM_ID" PUT "$F/budget/parameter/items/$FOREIGN_BUDGET_ITEM_ID" '{"item_code":"E2E","item_description":"E2E"}'
write_404 "budget item delete #$FOREIGN_BUDGET_ITEM_ID" "$FOREIGN_BUDGET_ITEM_ID" DELETE "$F/budget/parameter/items/$FOREIGN_BUDGET_ITEM_ID"
write_404 "submission approve #$FOREIGN_SUBMISSION_ID" "$FOREIGN_SUBMISSION_ID" POST "$F/monitoring/authorization/submission/$FOREIGN_SUBMISSION_ID/approve" '{}'
write_404 "submission reject #$FOREIGN_SUBMISSION_ID" "$FOREIGN_SUBMISSION_ID" POST "$F/monitoring/authorization/submission/$FOREIGN_SUBMISSION_ID/reject" '{"notes":"e2e"}'
write_404 "upload penghimpunan approve #$FOREIGN_BATCH_ID" "$FOREIGN_BATCH_ID" POST "$F/upload/fund-collection/batches/$FOREIGN_BATCH_ID/approve"
write_404 "zis multi bank delete #$FOREIGN_ZMB_BATCH_ID" "$FOREIGN_ZMB_BATCH_ID" DELETE "$F/upload/zis-multi-bank/batches/$FOREIGN_ZMB_BATCH_ID"
write_404 "hc zis delete #$FOREIGN_HC_BATCH_ID" "$FOREIGN_HC_BATCH_ID" DELETE "$F/upload/hc-zis/batches/$FOREIGN_HC_BATCH_ID"
write_404 "kas kecil delete $FOREIGN_PETTY_ACCOUNT" "$FOREIGN_PETTY_ACCOUNT" DELETE "$F/master/petty-cash/accounts/$FOREIGN_PETTY_ACCOUNT"

# ── kontrol positif: cabang sendiri → 200 ───────────────────────────────────
expect_200() {
    local label="$1" id="$2" path="$3"
    if [[ -z "$id" ]]; then skip "$label — tidak ada ID cabang sendiri"; return; fi
    local code; code=$(curl -s -o /dev/null -w '%{http_code}' -b "$JAR" "$BFF_API$path")
    if [[ "$code" == "200" ]]; then pass "$label → 200"
    elif [[ "$code" == "403" ]]; then skip "$label — 403 (menu tidak dimiliki $USERNAME)"
    else fail "$label → $code (harap 200)"; fi
}
expect_200 "kontrol: inquiry detail cabang sendiri tx#$OWN_TX_ID" "$OWN_TX_ID" "$F/inquiry/transaction-history/transactions/$OWN_TX_ID"
expect_200 "kontrol: budget transactions cabang sendiri #$OWN_BUDGET_ID" "$OWN_BUDGET_ID" "$F/budget/$OWN_BUDGET_ID/transactions"

# ── kontrol: ID yang tidak ada juga 404 (respons identik dengan cabang lain) ──
expect_404 "kontrol: budget tidak ada" "999999999" GET "$F/budget/999999999"

echo
echo "Hasil: ${PASS} PASS, ${FAIL} FAIL, ${SKIP} SKIP"
[[ "$FAIL" -eq 0 ]]
