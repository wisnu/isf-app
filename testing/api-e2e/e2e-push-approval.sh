#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"

: "${E2E_USERNAME:?Set E2E_USERNAME to an eligible dev user}"
: "${E2E_PASSWORD:?Set E2E_PASSWORD}"
export E2E_USERNAME E2E_PASSWORD
BASE_URL="${BFF_URL:-http://localhost:7000}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cookie="$tmp/cookie"
body="$tmp/body"
endpoint="https://fcm.googleapis.com/fcm/send/e2e-$(date +%s)-$$"

check() {
    local expected=$1 actual
    shift
    actual=$("$@" -sS -o "$body" -w '%{http_code}')
    [[ "$actual" == "$expected" ]] || { echo "Expected HTTP $expected, got $actual" >&2; exit 1; }
}

check 200 curl -c "$cookie" -H 'Content-Type: application/json' --data-binary @- "$BASE_URL/api/auth/login" < <(
    python3 -c 'import os,json; print(json.dumps({"username":os.environ["E2E_USERNAME"],"password":os.environ["E2E_PASSWORD"]}))'
)
check 200 curl -b "$cookie" "$BASE_URL/api/push/config"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["data"]; assert d["enabled"] and d["eligible"] and d["public_key"]' "$body"
subscription=$(python3 -c 'import json,sys; print(json.dumps({"endpoint":sys.argv[1],"keys":{"p256dh":"example","auth":"example"}}))' "$endpoint")
delete_body=$(python3 -c 'import json,sys; print(json.dumps({"endpoint":sys.argv[1]}))' "$endpoint")
check 403 command curl -b "$cookie" -H 'Content-Type: application/json' -d "$subscription" "$BASE_URL/api/push/subscription"
check 401 curl -H 'Content-Type: application/json' -d "$subscription" "$BASE_URL/api/push/subscription"
check 200 curl -b "$cookie" -H 'Content-Type: application/json' -d "$subscription" "$BASE_URL/api/push/subscription"
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["data"]["subscribed"] is True' "$body"
check 200 curl -b "$cookie" -X DELETE -H 'Content-Type: application/json' -d "$delete_body" "$BASE_URL/api/push/subscription"
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["data"]["subscribed"] is False' "$body"
echo "PASS: push config, subscription, unsubscribe, CSRF and authentication"
