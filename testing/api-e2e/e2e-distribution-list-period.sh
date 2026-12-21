#!/usr/bin/env bash
# Read-only smoke test — portal Zakat, HADI (DIST/SPVDIST, all-branch).
# Usage: E2E_PASS_HADI=<env password> bash testing/api-e2e/e2e-distribution-list-period.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"

BFF_URL="${BFF_URL:-http://localhost:7000}"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0

pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
summary() { echo "Hasil: $PASS PASS, $FAIL FAIL, $SKIP SKIP"; }
die() { fail "$1"; summary; exit 2; }

[[ -n "${E2E_PASS_HADI:-}" ]] || die 'E2E_PASS_HADI wajib di-set'
command -v jq >/dev/null || die 'jq diperlukan'
command -v curl >/dev/null || die 'curl diperlukan'
DATE_FROM=$(date -d '-2 months' +%F)
DATE_TO=$(date +%F)
JAR=$(mktemp)
trap 'rm -f "$JAR"' EXIT

# JSON login via stdin agar password dengan karakter khusus tetap valid.
if jq -n '{username: "HADI", password: env.E2E_PASS_HADI}' | \
    curl -fsS -c "$JAR" -H 'Content-Type: application/json' \
        --data-binary @- "$BFF_URL/api/auth/login" >/dev/null; then
    pass 'Login HADI'
else
    die 'Login HADI gagal'
fi

# Simpan status dan body di memori; jangan cetak data bisnis dari respons.
request() {
    if ! RESPONSE=$(curl -sS -w '\n%{http_code}' "$@"); then
        STATUS=000
        BODY=''
        return
    fi
    STATUS=${RESPONSE##*$'\n'}
    BODY=${RESPONSE%$'\n'*}
}

check_list() {
    local label="$1" expected_page="$2" url="$3"
    request -b "$JAR" "$url"
    if [[ "$STATUS" == 200 ]] && jq -e --argjson page "$expected_page" '
        (.data.rows | type == "array") and
        (.data.pagination | (.page == $page) and
            ([.page, .page_size, .total, .total_pages] | all(type == "number")))
    ' <<< "$BODY" >/dev/null 2>&1; then
        pass "$label — HTTP 200, shape dan page=$expected_page"
        return 0
    fi
    fail "$label — HTTP $STATUS (harap 200, shape list dan page=$expected_page)"
    return 1
}

check_pagination() {
    local label="$1" url="$2"
    if check_list "$label" 1 "${url}page=1&page_size=25"; then
        if jq -e '.data.pagination.total_pages > 1' <<< "$BODY" >/dev/null; then
            check_list "$label page 2" 2 "${url}page=2&page_size=25" || true
        else
            skip "$label page 2 — total_pages <= 1"
        fi
    fi
}

for endpoint in regular-program non-regular-program realization-memo/regular \
    realization-memo/non-regular realization/regular realization/non-regular \
    monitoring-visits realization-return; do
    url="${BFF_URL%/}/api/distribution/$endpoint"
    echo "--- $endpoint ---"
    case "$endpoint" in
        monitoring-visits|realization-return)
            request -b "$JAR" "$url"
            if [[ "$STATUS" == 422 ]] && jq -e '.error.code == "VALIDATION_ERROR"' <<< "$BODY" >/dev/null 2>&1; then
                pass "$endpoint tanpa tanggal — HTTP 422 VALIDATION_ERROR"
            else
                fail "$endpoint tanpa tanggal — HTTP $STATUS (harap 422 VALIDATION_ERROR)"
            fi
            period="begin_date=$DATE_FROM&end_date=$DATE_TO"
            ;;
        *)
            check_pagination "$endpoint tanpa tanggal" "$url?"
            period="date_from=$DATE_FROM&date_to=$DATE_TO"
            ;;
    esac

    check_pagination "$endpoint periode $DATE_FROM s/d $DATE_TO" "$url?$period&"
    request "$url?$period&page=1&page_size=25"
    if [[ "$STATUS" == 401 ]]; then
        pass "$endpoint tanpa cookie — HTTP 401"
    else
        fail "$endpoint tanpa cookie — HTTP $STATUS (harap 401)"
    fi
done

echo
summary
[[ "$FAIL" -eq 0 ]]
