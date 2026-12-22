#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"
: "${E2E_USERNAME:?Set E2E_USERNAME}"
: "${E2E_PASSWORD:?Set E2E_PASSWORD}"
export E2E_USERNAME E2E_PASSWORD
BASE_URL="${BFF_URL:-http://localhost:7000}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
body="$tmp/body"
check() {
    local expected=$1 actual
    shift
    actual=$("$@" -sS -o "$body" -w '%{http_code}')
    [[ "$actual" == "$expected" ]] || { echo "Expected HTTP $expected, got $actual" >&2; exit 1; }
}
for jar in "$tmp/one" "$tmp/two"; do
    check 200 curl -c "$jar" -H 'Content-Type: application/json' --data-binary @- "$BASE_URL/api/auth/login" < <(
        python3 -c 'import os,json; print(json.dumps({"username":os.environ["E2E_USERNAME"],"password":os.environ["E2E_PASSWORD"]}))'
    )
done
check 200 curl -b "$tmp/one" "$BASE_URL/api/auth/sessions"
python3 -c 'import json,sys; rows=json.load(open(sys.argv[1]))["data"]; assert len(rows)>=2 and sum(r["current"] for r in rows)==1' "$body"
check 200 curl -b "$tmp/one" -X POST "$BASE_URL/api/auth/sessions/revoke-others"
check 401 curl -b "$tmp/two" "$BASE_URL/api/auth/me"
check 200 curl -b "$tmp/one" "$BASE_URL/api/auth/me"
check 200 curl -b "$tmp/one" "$BASE_URL/api/auth/sessions"
python3 -c 'import json,sys; rows=json.load(open(sys.argv[1]))["data"]; assert len(rows)==1 and rows[0]["current"]' "$body"
echo "PASS: independent device sessions and revoke-others"
