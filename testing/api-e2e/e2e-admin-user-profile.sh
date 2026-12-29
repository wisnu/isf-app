#!/usr/bin/env bash
# E2E PUT /api/appadmin/users/{id}/profile — koreksi data user + role dalam satu request atomik.
#
# Skenario (target user dikembalikan ke kondisi awal di akhir, juga bila gagal):
#   1. ubah nama + role → 200, keduanya tersimpan
#   2. role tidak dikenal + ubah nama → 400 VALIDATION_ERROR, nama TIDAK berubah (atomik)
#   3. pulihkan
#
# Env:
#   ADMIN_USER     user ber-menu appadmin.users.edit (default ADMTEST)
#   TARGET_USER    user yang dikoreksi, bukan ADMIN_USER (default NOACCTEST)
#   PASSWORD       password ADMIN_USER (wajib; dev only)
#   BFF_URL        default http://localhost:7000 (wakaf: http://localhost:7001)
set -euo pipefail

: "${PASSWORD:?Set PASSWORD (password dev ADMIN_USER)}"
ADMIN_USER="${ADMIN_USER:-ADMTEST}"
TARGET_USER="${TARGET_USER:-NOACCTEST}"
BASE_URL="${BFF_URL:-http://localhost:7000}"
export ADMIN_USER PASSWORD

tmp=$(mktemp -d)
cookie="$tmp/cookie"
body="$tmp/body"
H=(-H 'Content-Type: application/json' -H 'X-Requested-With: XMLHttpRequest')
pass=0

check() {
    local expected=$1 label=$2 actual
    shift 2
    actual=$("$@" -sS -o "$body" -w '%{http_code}')
    if [[ "$actual" != "$expected" ]]; then
        echo "FAIL $label: expected HTTP $expected, got $actual — $(head -c 300 "$body")" >&2
        exit 1
    fi
    echo "OK   $label (HTTP $actual)"
    pass=$((pass + 1))
}

field() { python3 -c "import json,sys; d=json.load(open('$body'))['data']; print($1)"; }

put_profile() {  # $1=expected $2=label $3=json
    check "$1" "$2" curl -b "$cookie" "${H[@]}" -X PUT --data-binary "$3" \
        "$BASE_URL/api/appadmin/users/$TARGET_USER/profile"
}

check 200 "login $ADMIN_USER" curl -c "$cookie" "${H[@]}" --data-binary @- "$BASE_URL/api/auth/login" < <(
    python3 -c 'import os,json; print(json.dumps({"username":os.environ["ADMIN_USER"],"password":os.environ["PASSWORD"]}))'
)

check 200 "detail awal $TARGET_USER" curl -b "$cookie" "${H[@]}" "$BASE_URL/api/appadmin/users/$TARGET_USER"
orig=$(python3 -c "
import json; d=json.load(open('$body'))['data']
print(json.dumps({'display_name': d['display_name'], 'primary_branch': d['primary_branch'],
                  'branch_access': d['branch_access'], 'roles': [r['role_id'] for r in d['roles']]}))")
name=$(field "d['display_name']")

restore() {
    curl -sS -o /dev/null -b "$cookie" "${H[@]}" -X PUT --data-binary "$orig" \
        "$BASE_URL/api/appadmin/users/$TARGET_USER/profile" || true
    rm -rf "$tmp"
}
trap restore EXIT

with() {  # ubah field payload asli: with display_name '"X"' roles '["A"]'
    python3 -c "
import json,sys; p=json.loads(sys.argv[1]); a=sys.argv[2:]
for k,v in zip(a[::2],a[1::2]): p[k]=json.loads(v)
print(json.dumps(p))" "$orig" "$@"
}

new_roles=$(python3 -c "import json; r=set(json.loads('$orig')['roles']); r.add('KEU'); print(json.dumps(sorted(r)))")
put_profile 200 "ubah nama + role" "$(with display_name "\"$name E2E\"" roles "$new_roles")"
[[ "$(field "d['display_name']")" == "$name E2E" ]] || { echo "FAIL nama tidak tersimpan" >&2; exit 1; }
[[ "$(field "','.join(sorted(r['role_id'] for r in d['roles']))")" == "$(python3 -c "import json;print(','.join(json.loads('$new_roles')))")" ]] \
    || { echo "FAIL role tidak tersimpan" >&2; exit 1; }
echo "OK   nama + role tersimpan bersama"; pass=$((pass + 1))

put_profile 400 "role tidak dikenal ditolak" "$(with display_name '"HARUS TIDAK TERSIMPAN"' roles '["ZZZ_TIDAK_ADA"]')"
check 200 "detail setelah gagal" curl -b "$cookie" "${H[@]}" "$BASE_URL/api/appadmin/users/$TARGET_USER"
[[ "$(field "d['display_name']")" == "$name E2E" ]] || { echo "FAIL simpan sebagian: nama berubah walau request ditolak" >&2; exit 1; }
echo "OK   tidak ada simpan sebagian"; pass=$((pass + 1))

put_profile 200 "pulihkan kondisi awal" "$orig"
echo "PASS ($pass langkah)"
