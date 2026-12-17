#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: ZIS Account Manager Internal/Independen + External (grup FUND-ZISAM)
#   docs/todos/2026-12-04-008-fund-zis-account-manager/ (plan.md §6)
#
# Yang dicek (portal ZAKAT, via BFF :7000):
#   1. PHP: list internal & external (pagination, filter status)
#   2. PHP: lookup karyawan → POST internal 202 PENDING; POST karyawan sama ulang → 409/422
#      Body menyelipkan branch_code/user_id/action → diabaikan (dicek via detail branch)
#   3. Hold-guard edit: PUT pertama 202, PUT kedua → 409; hold dibuang (reject SPVPHP)
#   4. Maker (PHP) approve submission sendiri → 403
#   5. SPVACC: approve submission zisam → 403 dan tidak melihat zisam di pending
#   6. SPVPHP approve → PROCESSING → AUTHORIZED; GET detail (kode I…, status A, targets)
#   7. PATCH status N lalu A (PHP) → 200; SPVPHP (tanpa menu edit) → 403
#   8. POST external marketer_kind C dan P → 202; setelah approve: cp_* C terisi, P kosong
#   9. Tanpa menu → 403 MENU_DENIED; kind 'foo' → 404
#
# Prasyarat:
#   - stack zakat jalan; seed menu/role_menu account manager + entity_config zisam sudah di-apply
#     oleh user (infra/db/migrations/seed/) lalu logout/login bila role berubah.
#   - akun dev WAJIB dari environment (tidak ada default; nilai tidak pernah dicetak):
#       PHP_USER / PHP_PASS               role PHP (maker)
#       SPV_USER / SPV_PASS               role SPVPHP (approver)
#       SPVACC_USER / SPVACC_PASS         role SPVACC/SPVKEU (supervisor finance)
#       NOACCESS_USER / NOACCESS_PASS     user tanpa menu account manager
#   - Script MENULIS data dev (submission; bila disetujui → marketer baru berprefix nama "E2E ZISAM").
#     Jalankan hanya di DB dev. Tidak dijalankan otomatis oleh pipeline.
#   - Bagian yang bergantung data (karyawan tanpa marketer, objek internal existing) di-SKIP bila kosong.
#
# Pakai:  BASE_URL=http://localhost:7000 \
#         PHP_USER=... PHP_PASS=... SPV_USER=... SPV_PASS=... \
#         SPVACC_USER=... SPVACC_PASS=... NOACCESS_USER=... NOACCESS_PASS=... \
#         bash testing/api-e2e/e2e-fund-zis-account-manager.sh
set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
STAMP="$(date +%s)"
ACC="/api/fundraising/account-managers"
AUTH="/api/finance/monitoring/authorization"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
PASS=0; FAIL=0; SKIP=0
pass() { PASS=$((PASS + 1)); echo -e "${GREEN}[PASS]${NC} $1"; }
fail() { FAIL=$((FAIL + 1)); echo -e "${RED}[FAIL]${NC} $1"; }
skip() { SKIP=$((SKIP + 1)); echo -e "${YELLOW}[SKIP]${NC} $1"; }
die()  { echo -e "${RED}[ERR]${NC} $1"; exit 2; }

# ── Env wajib (nilai tidak dicetak) ──────────────────────────────────────────
MISSING=()
for v in PHP_USER PHP_PASS SPV_USER SPV_PASS SPVACC_USER SPVACC_PASS NOACCESS_USER NOACCESS_PASS; do
    [[ -n "${!v:-}" ]] || MISSING+=("$v")
done
if [[ ${#MISSING[@]} -gt 0 ]]; then
    echo -e "${RED}[ERR]${NC} env belum di-set: ${MISSING[*]}"
    echo "      Set lewat environment, mis. PHP_USER=... PHP_PASS=... bash testing/api-e2e/e2e-fund-zis-account-manager.sh"
    exit 2
fi

J_PHP="$(mktemp)"; J_SPV="$(mktemp)"; J_ACC="$(mktemp)"; J_NOACC="$(mktemp)"
trap 'rm -f "$J_PHP" "$J_SPV" "$J_ACC" "$J_NOACC"' EXIT

JSON=(-H 'Content-Type: application/json')

login() {  # login <jar> <user> <pass> → 0 bila sukses
    local body
    body="$(python3 -c 'import json,sys; print(json.dumps({"username": sys.argv[1], "password": sys.argv[2]}))' "$2" "$3")"
    curl -sf -c "$1" -X POST "$BASE_URL/api/auth/login" "${JSON[@]}" -d "$body" >/dev/null 2>&1
}
# req <jar> <METHOD> <path> [json-body] → mencetak "<body>\n<http_code>"
req() {
    local jar="$1" method="$2" path="$3" body="${4:-}"
    if [[ -n "$body" ]]; then
        curl -s -b "$jar" -X "$method" "$BASE_URL$path" "${JSON[@]}" -d "$body" -w '\n%{http_code}'
    else
        curl -s -b "$jar" -X "$method" "$BASE_URL$path" -w '\n%{http_code}'
    fi
}
code_of() { tail -n1 <<<"$1"; }
body_of() { sed '$d' <<<"$1"; }
jget() {  # jget '<json>' '<expr>' → nilai atas d (kosong bila gagal)
    python3 -c 'import json,sys
d=json.loads(sys.stdin.read())
try:
    print(eval(sys.argv[1]))
except Exception:
    print("")' "$2" <<<"$1" 2>/dev/null
}
# contains_id '<json>' <id> → "1" bila ada objek dengan id / submission_id == <id> (rekursif)
contains_id() {
    python3 -c 'import json,sys
want=sys.argv[1]
def walk(x):
    if isinstance(x, dict):
        if any(str(x.get(k, "")) == want for k in ("id", "submission_id")):
            return True
        return any(walk(v) for v in x.values())
    if isinstance(x, list):
        return any(walk(v) for v in x)
    return False
print("1" if walk(json.loads(sys.stdin.read())) else "0")' "$2" <<<"$1" 2>/dev/null
}
# build_edit_body '<detail-json>' → body PUT internal (employee_id, supervisor_id, join_date, targets)
build_edit_body() {
    python3 -c 'import json,sys
d=json.loads(sys.stdin.read())["data"]["data"]
print(json.dumps({
    "employee_id": d.get("employee_id"),
    "supervisor_id": d.get("supervisor_id"),
    "join_date": d.get("join_date"),
    "targets": [{"target_id": t.get("target_id"), "year": t["year"],
                 "target_amount": str(t["target_amount"])} for t in d.get("targets", [])],
}))' <<<"$1"
}
expect_code() {  # expect_code "<label>" <expected> "<response>"
    local c; c="$(code_of "$3")"
    if [[ "$c" == "$2" ]]; then pass "$1 → $c"; else fail "$1 → $c (harapan $2): $(body_of "$3" | head -c 200)"; fi
}
expect_code_in() {  # expect_code_in "<label>" "<a|b>" "<response>"
    local c; c="$(code_of "$3")"
    case "|$2|" in
        *"|$c|"*) pass "$1 → $c" ;;
        *) fail "$1 → $c (harapan $2): $(body_of "$3" | head -c 200)" ;;
    esac
}
expect_true() {  # expect_true "<label>" "<value>" → PASS bila value == True
    if [[ "$2" == "True" ]]; then pass "$1"; else fail "$1 (nilai: '$2')"; fi
}

# wait_authorized <jar> <sub_id> → mengisi WAIT_STATUS & WAIT_BODY (poll ≤20 detik)
wait_authorized() {
    local s="" D=""
    for _ in $(seq 1 20); do
        sleep 1
        D="$(req "$1" GET "$AUTH/submission/$2")"
        s="$(jget "$(body_of "$D")" "d['data']['status']")"
        [[ "$s" == "AUTHORIZED" || "$s" == "PENDING" ]] && break
    done
    WAIT_STATUS="$s"; WAIT_BODY="$(body_of "$D")"
}

curl -sf "$BASE_URL/health" >/dev/null || die "BFF tidak bisa dihubungi di $BASE_URL"

login "$J_PHP"   "$PHP_USER"      "$PHP_PASS"      || die "login PHP_USER gagal"
login "$J_SPV"   "$SPV_USER"      "$SPV_PASS"      || die "login SPV_USER gagal"
login "$J_ACC"   "$SPVACC_USER"   "$SPVACC_PASS"   || die "login SPVACC_USER gagal"
login "$J_NOACC" "$NOACCESS_USER" "$NOACCESS_PASS" || die "login NOACCESS_USER gagal"

AM_INT_ID=""; ORIG_STATUS=""; SUB_ID=""; RESULT_ID=""; EMP_ID=""

# ─── 1. PHP: list internal & external ───────────────────────────────────────
echo "── 1. PHP: list internal & external"
R="$(req "$J_PHP" GET "$ACC/internal?page=1&page_size=25")"
expect_code "list internal (PHP)" 200 "$R"
B="$(body_of "$R")"
expect_true "list internal: rows + pagination ada" "$(jget "$B" "'rows' in d['data'] and 'total' in d['data']['pagination']")"
AM_INT_ID="$(jget "$B" "d['data']['rows'][0]['account_manager_id'] if d['data']['rows'] else ''")"

R="$(req "$J_PHP" GET "$ACC/internal?status=A&page_size=25")"
expect_code "list internal filter status=A" 200 "$R"
expect_true "list internal status=A: semua baris berstatus A" \
    "$(jget "$(body_of "$R")" "all(r['status']=='A' for r in d['data']['rows'])")"

R="$(req "$J_PHP" GET "$ACC/external?page=1&page_size=25&search=E2E")"
expect_code "list external + search" 200 "$R"
expect_true "list external: rows + pagination ada" "$(jget "$(body_of "$R")" "'rows' in d['data'] and 'total' in d['data']['pagination']")"

# ─── 2. PHP: create internal → PENDING ──────────────────────────────────────
echo "── 2. PHP: create internal (PENDING) + duplikat"
R="$(req "$J_PHP" GET "$ACC/lookup/employees?limit=5")"
expect_code "lookup employees (PHP)" 200 "$R"
EMP_ID="$(jget "$(body_of "$R")" "d['data']['data'][0]['employee_id'] if d['data']['data'] else ''")"

if [[ -z "$EMP_ID" ]]; then
    skip "tidak ada karyawan tanpa marketer — create internal & langkah 3–6 dilewati"
else
    # branch_code asing di body → user single-branch ditolak 403 BRANCH_DENIED (session_json force_branch, S1)
    INJ_BODY="{\"employee_id\":\"$EMP_ID\",\"targets\":[{\"year\":2027,\"target_amount\":\"1000000\"}],\"branch_code\":\"999\"}"
    R="$(req "$J_PHP" POST "$ACC/internal" "$INJ_BODY")"
    expect_code "POST internal (PHP) + branch_code asing 999 → ditolak" 403 "$R"
    # user_id / action di body HARUS diabaikan; branch dari sesi (cek di langkah 6)
    CREATE_BODY="{\"employee_id\":\"$EMP_ID\",\"targets\":[{\"year\":2027,\"target_amount\":\"1000000\"}],\"user_id\":\"E2E-INJECT\",\"action\":\"delete\"}"
    R="$(req "$J_PHP" POST "$ACC/internal" "$CREATE_BODY")"
    expect_code "POST internal (PHP) + body injeksi user/action" 202 "$R"
    SUB_ID="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
    [[ "$(jget "$(body_of "$R")" "d['data']['status']")" == "PENDING" ]] \
        && pass "status submission PENDING (id=$SUB_ID)" || fail "status bukan PENDING"

    R="$(req "$J_PHP" POST "$ACC/internal" "$CREATE_BODY")"
    expect_code_in "POST internal karyawan sama ulang (hold-guard create)" "409|422" "$R"
fi

# ─── 3. Hold-guard edit (objek internal existing) ───────────────────────────
echo "── 3. PUT internal: hold-guard edit"
if [[ -n "$AM_INT_ID" ]]; then
    DET="$(req "$J_PHP" GET "$ACC/internal/$AM_INT_ID")"
    expect_code "detail internal existing (PHP)" 200 "$DET"
    ORIG_STATUS="$(jget "$(body_of "$DET")" "d['data']['data']['status']")"
    EDIT_BODY="$(build_edit_body "$(body_of "$DET")")"
    R="$(req "$J_PHP" PUT "$ACC/internal/$AM_INT_ID" "$EDIT_BODY")"
    C="$(code_of "$R")"
    if [[ "$C" == "202" ]]; then
        pass "PUT internal pengajuan pertama → 202"
        EDIT_SUB="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
        R="$(req "$J_PHP" PUT "$ACC/internal/$AM_INT_ID" "$EDIT_BODY")"
        expect_code "PUT internal pengajuan kedua (hold) → 409" 409 "$R"
        # cleanup: buang hold edit agar objek tidak tertahan (dan PATCH status bisa jalan)
        R="$(req "$J_SPV" POST "$AUTH/submission/$EDIT_SUB/reject" '{"notes":"e2e cleanup"}')"
        expect_code "reject hold edit (SPVPHP, cleanup)" 200 "$R"
    elif [[ "$C" == "409" ]]; then
        pass "PUT internal → 409: hold dari run sebelumnya masih ada (tidak dibuang)"
    else
        fail "PUT internal → $C (harapan 202/409): $(body_of "$R" | head -c 200)"
    fi
else
    skip "tidak ada objek internal existing — hold-guard edit & langkah 7 dilewati"
fi

# ─── 4. Maker approve sendiri → 403 ─────────────────────────────────────────
echo "── 4. Maker tidak bisa approve submission sendiri"
if [[ -n "$SUB_ID" ]]; then
    R="$(req "$J_PHP" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
    expect_code "approve oleh maker (PHP)" 403 "$R"
else
    skip "submission create tidak ada"
fi

# ─── 5. SPVACC tidak bisa approve & tidak melihat zisam ─────────────────────
echo "── 5. Supervisor finance: zisam di luar scope"
if [[ -n "$SUB_ID" ]]; then
    R="$(req "$J_ACC" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
    expect_code "approve zisam oleh SPVACC" 403 "$R"
    R="$(req "$J_ACC" GET "$AUTH/pending/?page_size=200")"
    expect_code "pending finance (SPVACC) tetap bisa dibuka" 200 "$R"
    if grep -q 'zisam_' <<<"$(body_of "$R")" || [[ "$(contains_id "$(body_of "$R")" "$SUB_ID")" == "1" ]]; then
        fail "zisam terlihat di pending supervisor finance"
    else
        pass "zisam tidak terlihat di pending supervisor finance"
    fi
else
    skip "submission create tidak ada"
fi

# ─── 6. SPVPHP approve → AUTHORIZED; detail ─────────────────────────────────
echo "── 6. SPVPHP approve → AUTHORIZED"
if [[ -n "$SUB_ID" ]]; then
    R="$(req "$J_SPV" GET "$AUTH/pending/?page_size=200")"
    [[ "$(contains_id "$(body_of "$R")" "$SUB_ID")" == "1" ]] \
        && pass "submission terlihat oleh SPVPHP" || fail "submission tidak terlihat oleh SPVPHP"

    R="$(req "$J_SPV" POST "$AUTH/submission/$SUB_ID/approve" '{}')"
    expect_code "approve oleh SPVPHP" 200 "$R"
    wait_authorized "$J_SPV" "$SUB_ID"
    [[ "$WAIT_STATUS" == "AUTHORIZED" ]] && pass "submission AUTHORIZED" \
        || fail "status akhir '$WAIT_STATUS' (harapan AUTHORIZED): $(jget "$WAIT_BODY" "d['data'].get('dispatch_error')")"
    RESULT_ID="$(jget "$WAIT_BODY" "d['data']['result_entity_id']")"
    [[ -n "$RESULT_ID" ]] && pass "result_entity_id = account_manager_id $RESULT_ID" || fail "result_entity_id kosong"

    if [[ -n "$RESULT_ID" ]]; then
        D="$(req "$J_PHP" GET "$ACC/internal/$RESULT_ID")"
        expect_code "GET detail hasil approve (PHP)" 200 "$D"
        DB="$(body_of "$D")"
        expect_true "kode berawalan I (internal)" "$(jget "$DB" "d['data']['data']['account_manager_code'][:1]=='I'")"
        expect_true "status A setelah AUTHORIZED" "$(jget "$DB" "d['data']['data']['status']=='A'")"
        expect_true "targets berisi tahun 2027" "$(jget "$DB" "any(t['year']==2027 for t in d['data']['data']['targets'])")"
        expect_true "body branch_code diabaikan (branch != 999)" "$(jget "$DB" "d['data']['data']['branch_code']!='999'")"
        expect_true "employee_id sesuai payload" "$(jget "$DB" "d['data']['data']['employee_id']=='$EMP_ID'")"
    fi
fi

# ─── 7. PATCH status ────────────────────────────────────────────────────────
echo "── 7. PATCH status"
if [[ -n "$AM_INT_ID" ]]; then
    R="$(req "$J_PHP" PATCH "$ACC/internal/$AM_INT_ID/status" '{"status":"N"}')"
    expect_code "nonaktifkan (PHP, langsung)" 200 "$R"
    R="$(req "$J_PHP" PATCH "$ACC/internal/$AM_INT_ID/status" '{"status":"A"}')"
    expect_code "aktifkan kembali (PHP, langsung)" 200 "$R"
    R="$(req "$J_SPV" PATCH "$ACC/internal/$AM_INT_ID/status" '{"status":"N"}')"
    expect_code "PATCH status oleh SPVPHP (tanpa aksi edit)" 403 "$R"
    if [[ "$ORIG_STATUS" == "N" ]]; then
        req "$J_PHP" PATCH "$ACC/internal/$AM_INT_ID/status" '{"status":"N"}' >/dev/null
        echo "      (status awal N, dikembalikan)"
    fi
else
    skip "tidak ada objek internal existing"
fi

# ─── 8. External C & P ──────────────────────────────────────────────────────
echo "── 8. External marketer_kind C & P"
EXT_BODY_C="{\"name\":\"E2E ZISAM EXT C $STAMP\",\"address\":\"Jl. E2E 1\",\"mobile_phone\":\"0811000001\",\"marketer_kind\":\"C\",\"cp_name\":\"CP E2E\",\"cp_phone\":\"0811000002\",\"targets\":[{\"year\":2027,\"target_amount\":\"500000\"}]}"
EXT_BODY_P="{\"name\":\"E2E ZISAM EXT P $STAMP\",\"address\":\"Jl. E2E 2\",\"mobile_phone\":\"0811000003\",\"marketer_kind\":\"P\",\"cp_name\":\"HARUS KOSONG\",\"cp_phone\":\"0811000004\",\"targets\":[{\"year\":2027,\"target_amount\":\"500000\"}]}"
R="$(req "$J_PHP" POST "$ACC/external" "$EXT_BODY_C")"
expect_code "POST external marketer_kind=C (PHP)" 202 "$R"
EXT_SUB_C="$(jget "$(body_of "$R")" "d['data']['submission_id']")"
R="$(req "$J_PHP" POST "$ACC/external" "$EXT_BODY_P")"
expect_code "POST external marketer_kind=P (PHP)" 202 "$R"
EXT_SUB_P="$(jget "$(body_of "$R")" "d['data']['submission_id']")"

if [[ -n "$EXT_SUB_C" && -n "$EXT_SUB_P" ]]; then
    for pair in "C:$EXT_SUB_C" "P:$EXT_SUB_P"; do
        K="${pair%%:*}"; S="${pair#*:}"
        R="$(req "$J_SPV" POST "$AUTH/submission/$S/approve" '{}')"
        expect_code "approve external $K (SPVPHP)" 200 "$R"
        wait_authorized "$J_SPV" "$S"
        if [[ "$WAIT_STATUS" != "AUTHORIZED" ]]; then
            fail "external $K tidak AUTHORIZED (status '$WAIT_STATUS')"; continue
        fi
        XID="$(jget "$WAIT_BODY" "d['data']['result_entity_id']")"
        D="$(req "$J_PHP" GET "$ACC/external/$XID")"
        DX="$(body_of "$D")"
        expect_true "external $K: kode berawalan E" "$(jget "$DX" "d['data']['data']['account_manager_code'][:1]=='E'")"
        if [[ "$K" == "C" ]]; then
            expect_true "external C: cp_name tersimpan" "$(jget "$DX" "d['data']['data'].get('cp_name')=='CP E2E'")"
        else
            expect_true "external P: cp_* dikosongkan" "$(jget "$DX" "not d['data']['data'].get('cp_name') and not d['data']['data'].get('cp_phone')")"
        fi
    done
fi

# ─── 9. Negatif akses ───────────────────────────────────────────────────────
echo "── 9. Negatif akses & kind tidak dikenal"
R="$(req "$J_NOACC" GET "$ACC/internal")"
expect_code "list internal tanpa menu" 403 "$R"
grep -q 'MENU_DENIED' <<<"$(body_of "$R")" && pass "kode error MENU_DENIED" || fail "kode error bukan MENU_DENIED"
R="$(req "$J_NOACC" POST "$ACC/external" '{}')"
expect_code "POST external tanpa menu" 403 "$R"
R="$(req "$J_PHP" GET "$ACC/foo")"
expect_code "kind 'foo' (list)" 404 "$R"
R="$(req "$J_PHP" POST "$ACC/foo" '{}')"
expect_code "kind 'foo' (create)" 404 "$R"

echo
echo "Ringkasan: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ $FAIL -eq 0 ]]
