#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: guard otorisasi BERSAMAAN (maker-checker) terhadap PostgreSQL sungguhan.
#
# Unit test (tests/finance/test_authorization_hardening.py) memakai FakeDB; script ini
# membuktikan guard yang sama di DB dev:
#   - start_approve: SELECT ... FOR UPDATE + UPDATE bersyarat (WHERE status='PENDING')
#   - execute_dispatch: klaim atomik claim_dispatch (dispatcher maks. 1x)
#
# Skenario (entity `donor_individual` — ringan, hasilnya mudah dihitung):
#   A. N approve paralel untuk submission yang sama (double-click / multi-tab)
#      → tepat 1× HTTP 200, sisanya 409; AUTHORIZED; donatur tercipta TEPAT 1.
#   B. approve vs reject paralel → tepat satu yang menang; status akhir konsisten
#      (AUTHORIZED + 1 donatur, atau REJECTED + 0 donatur).
#   C. bulk approve [id,id] + approve tunggal paralel → hanya satu yang lolos.
#   Opsional (export DATABASE_URL): approval_log APPROVED = 1, fund.donor = 1 per submission.
#
# Prasyarat: stack zakat jalan; akun dev PHPTEST (maker, role PHP) dan SPVPHPTEST
# (approver, role SPVPHP), cabang 001. Opsional CHECKER2_USER (approver kedua) — bila
# di-set, request paralel dibagi bergantian antara dua approver.
# Script ini MENULIS data dev (donatur uji "E2E RACE ...") — jalankan hanya di DB dev.
#
# Pakai:  ./testing/api-e2e/e2e-authorization-race.sh
#         ROUNDS=5 PARALLEL=8 ./testing/api-e2e/e2e-authorization-race.sh
#         set -a; source infra/.env; set +a; DATABASE_URL="${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" \
#           ./testing/api-e2e/e2e-authorization-race.sh
set -uo pipefail

BFF_API="${BFF_API:-http://localhost:7000}"
PASSWORD="${PASSWORD:-test1234}"
MAKER_USER="${MAKER_USER:-PHPTEST}"
CHECKER_USER="${CHECKER_USER:-SPVPHPTEST}"
CHECKER2_USER="${CHECKER2_USER:-}"
ROUNDS="${ROUNDS:-3}"
PARALLEL="${PARALLEL:-5}"
STAMP="$(date +%s)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
J_MAKER="$TMP/maker"; J_CHECK="$TMP/check"; J_CHECK2="$TMP/check2"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
die()  { echo -e "${RED}[ERR]${NC} $1"; exit 2; }

JSON=(-H 'Content-Type: application/json')
AUTH="/api/finance/monitoring/authorization"

login() {  # login <jar> <user>
    curl -sf -c "$1" -X POST "$BFF_API/api/auth/login" "${JSON[@]}" \
        -d "{\"username\":\"$2\",\"password\":\"$PASSWORD\"}" >/dev/null 2>&1
}
req() {  # req <jar> <METHOD> <path> [json-body] → "<body>\n<http_code>"
    local jar="$1" method="$2" path="$3" body="${4:-}"
    if [[ -n "$body" ]]; then
        curl -s -b "$jar" -X "$method" "$BFF_API$path" "${JSON[@]}" -d "$body" -w '\n%{http_code}'
    else
        curl -s -b "$jar" -X "$method" "$BFF_API$path" -w '\n%{http_code}'
    fi
}
code_of() { tail -n1 <<<"$1"; }
body_of() { sed '$d' <<<"$1"; }
jget() {
    python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
try:
    print(eval(sys.argv[1]))
except Exception:
    print("")' "$2" <<<"$1" 2>/dev/null
}
urlq() { python3 -c 'import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))' "$1"; }

DSN=""
if [[ -n "${DATABASE_URL:-}" ]] && command -v psql >/dev/null 2>&1; then
    DSN="${DATABASE_URL/postgresql+asyncpg/postgresql}"
fi
sql() {  # read-only
    PGOPTIONS='-c default_transaction_read_only=on' psql "$DSN" -X -A -t -c "$1" 2>/dev/null | head -1
}

# Ajukan donatur baru → echo "<submission_id> <donor_name>"
new_submission() {
    local name="E2E RACE $STAMP $1"
    local r; r="$(req "$J_MAKER" POST /api/fundraising/donors/individual \
        "{\"donor_name\":\"$name\",\"status\":\"A\",\"is_internal_employee\":\"F\",\"phone_number\":\"0210000\"}")"
    [[ "$(code_of "$r")" == "202" ]] || { echo ""; return; }
    echo "$(jget "$(body_of "$r")" "d['data']['submission_id']")"
}

wait_final() {  # wait_final <sub_id> → status akhir (AUTHORIZED/REJECTED/PENDING/...)
    local st="" d
    for _ in $(seq 1 30); do
        d="$(req "$J_CHECK" GET "$AUTH/submission/$1")"
        st="$(jget "$(body_of "$d")" "d['data']['status']")"
        [[ "$st" == "PROCESSING" || -z "$st" ]] || break
        sleep 1
    done
    echo "$st"
}

donor_count() {  # donor_count <donor_name> → jumlah donatur dengan nama persis
    local r; r="$(req "$J_MAKER" GET "/api/fundraising/donors/individual?search=$(urlq "$1")&page_size=50")"
    jget "$(body_of "$r")" "sum(1 for x in d['data']['rows'] if x.get('donor_name')==$(python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"))"
}

# Jalankan perintah-perintah req secara paralel; setiap hasil ke $TMP/out.<i>.
# Barrier sederhana: semua subshell menunggu file "go" lalu menembak bersamaan.
fire() {  # fire <spec>... ; spec = "jar|METHOD|path|body"
    rm -f "$TMP"/out.* "$TMP/go"
    local i=0 spec
    for spec in "$@"; do
        (
            IFS='|' read -r jar method path body <<<"$spec"
            while [[ ! -e "$TMP/go" ]]; do :; done
            req "$jar" "$method" "$path" "$body" >"$TMP/out.$i"
        ) &
        i=$((i + 1))
    done
    sleep 0.3; touch "$TMP/go"; wait
}
count_codes() {  # count_codes <code> → jumlah output dengan HTTP code tsb
    local n=0 f
    for f in "$TMP"/out.*; do [[ "$(tail -n1 "$f")" == "$1" ]] && n=$((n + 1)); done
    echo "$n"
}
codes_summary() { local f; for f in "$TMP"/out.*; do tail -n1 "$f"; done | sort | uniq -c | tr '\n' ' '; }

check_db() {  # check_db <sub_id> <expected_approved> <expected_donor>
    [[ -n "$DSN" ]] || return 0
    local a dn
    a="$(sql "SELECT count(*) FROM otorisasi.approval_log WHERE submission_id=$1 AND status='APPROVED'")"
    [[ "$a" == "$2" ]] && pass "  DB: approval_log APPROVED = $a" || fail "  DB: approval_log APPROVED = $a (harapan $2)"
    dn="$(sql "SELECT count(*) FROM fund.donor d JOIN otorisasi.submission s ON s.result_entity_id = d.donorid WHERE s.id=$1")"
    [[ "$dn" == "$3" ]] && pass "  DB: fund.donor dari submission = $dn" || fail "  DB: fund.donor dari submission = $dn (harapan $3)"
}

# ── setup ────────────────────────────────────────────────────────────────────
curl -sf "$BFF_API/health" >/dev/null || die "BFF tidak bisa dihubungi di $BFF_API"
login "$J_MAKER" "$MAKER_USER" || die "login maker ($MAKER_USER) gagal — set MAKER_USER/PASSWORD"
login "$J_CHECK" "$CHECKER_USER" || die "login approver ($CHECKER_USER) gagal — set CHECKER_USER"
JARS=("$J_CHECK")
if [[ -n "$CHECKER2_USER" ]]; then
    login "$J_CHECK2" "$CHECKER2_USER" && JARS+=("$J_CHECK2") || skip "login approver kedua ($CHECKER2_USER) gagal — pakai satu approver"
fi
[[ -n "$DSN" ]] || skip "cek DB (export DATABASE_URL untuk verifikasi approval_log & fund.donor)"
echo "BFF=$BFF_API ROUNDS=$ROUNDS PARALLEL=$PARALLEL approver=${#JARS[@]}"

for round in $(seq 1 "$ROUNDS"); do
    echo "══ Putaran $round/$ROUNDS"

    # ── A. N approve paralel ────────────────────────────────────────────────
    NAME="E2E RACE $STAMP A$round"
    SID="$(new_submission "A$round")"
    if [[ -z "$SID" ]]; then fail "A: gagal membuat submission"; else
        specs=()
        for i in $(seq 0 $((PARALLEL - 1))); do
            specs+=("${JARS[$((i % ${#JARS[@]}))]}|POST|$AUTH/submission/$SID/approve|{}")
        done
        fire "${specs[@]}"
        n200="$(count_codes 200)"; n409="$(count_codes 409)"
        [[ "$n200" == "1" && "$n409" == "$((PARALLEL - 1))" ]] \
            && pass "A#$SID: $PARALLEL approve paralel → 1×200, $n409×409" \
            || fail "A#$SID: kode tidak sesuai: $(codes_summary)"
        st="$(wait_final "$SID")"
        [[ "$st" == "AUTHORIZED" ]] && pass "  status akhir AUTHORIZED" || fail "  status akhir '$st'"
        dc="$(donor_count "$NAME")"
        [[ "$dc" == "1" ]] && pass "  donatur tercipta tepat 1" || fail "  donatur tercipta $dc (harapan 1 — posting ganda?)"
        check_db "$SID" 1 1
    fi

    # ── B. approve vs reject paralel ────────────────────────────────────────
    NAME="E2E RACE $STAMP B$round"
    SID="$(new_submission "B$round")"
    if [[ -z "$SID" ]]; then fail "B: gagal membuat submission"; else
        fire "$J_CHECK|POST|$AUTH/submission/$SID/approve|{}" \
             "${JARS[-1]}|POST|$AUTH/submission/$SID/reject|{\"notes\":\"uji race\"}"
        n200="$(count_codes 200)"; n409="$(count_codes 409)"
        [[ "$n200" == "1" && "$n409" == "1" ]] \
            && pass "B#$SID: approve vs reject → 1×200, 1×409" \
            || fail "B#$SID: kode tidak sesuai: $(codes_summary)"
        st="$(wait_final "$SID")"; dc="$(donor_count "$NAME")"
        if [[ "$st" == "AUTHORIZED" && "$dc" == "1" ]]; then
            pass "  approve menang: AUTHORIZED + 1 donatur"; check_db "$SID" 1 1
        elif [[ "$st" == "REJECTED" && "$dc" == "0" ]]; then
            pass "  reject menang: REJECTED + 0 donatur"; check_db "$SID" 0 0
        else
            fail "  status/donatur tidak konsisten: status='$st' donatur=$dc"
        fi
    fi

    # ── C. bulk [id,id] + approve tunggal paralel ───────────────────────────
    NAME="E2E RACE $STAMP C$round"
    SID="$(new_submission "C$round")"
    if [[ -z "$SID" ]]; then fail "C: gagal membuat submission"; else
        fire "$J_CHECK|POST|$AUTH/bulk/approve|{\"ids\":[$SID,$SID]}" \
             "${JARS[-1]}|POST|$AUTH/submission/$SID/approve|{}"
        # bulk selalu 200 dengan status per item; hitung pemenang dari isi respons.
        wins=0
        for f in "$TMP"/out.*; do
            b="$(sed '$d' "$f")"; c="$(tail -n1 "$f")"
            if [[ "$c" == "200" ]]; then
                w="$(jget "$b" "sum(1 for x in d['data'] if x.get('status')=='PROCESSING' and 'error' not in x) if isinstance(d['data'],list) else (1 if d['data'].get('status') in ('PROCESSING','AUTHORIZED') else 0)")"
                wins=$((wins + ${w:-0}))
            fi
        done
        [[ "$wins" == "1" ]] && pass "C#$SID: bulk[id,id] + approve → tepat 1 pemenang" \
            || fail "C#$SID: pemenang = $wins (harapan 1): $(codes_summary)"
        st="$(wait_final "$SID")"; dc="$(donor_count "$NAME")"
        [[ "$st" == "AUTHORIZED" && "$dc" == "1" ]] && pass "  AUTHORIZED + 1 donatur" \
            || fail "  status='$st' donatur=$dc (harapan AUTHORIZED + 1)"
        check_db "$SID" 1 1
    fi
done

echo
echo "Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ $FAIL -eq 0 ]]
