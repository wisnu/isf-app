#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E S1 — scoping branch route by-id: distribution, fundraising, generalaffair (portal zakat).
#
# User single-branch (default RAIS, branch 001) membuka detail ID milik CABANG LAIN → harus 404.
# ID milik cabangnya sendiri → tidak boleh 404 (kontrol positif).
# Hanya GET (read-only): tidak ada data yang diubah. Penegakan PUT/DELETE/PATCH memakai guard yang
# sama dan dicakup unit test (apps_zakat/{api-python,bff-api}/tests/test_branch_scoping_distribution.py).
#
# Pemakaian:
#   ./testing/api-e2e/e2e-branch-scoping-distribution.sh
# Env opsional:
#   BFF_URL (default http://localhost:7000), E2E_USER (RAIS), E2E_PASSWORD (test1234),
#   API_CONTAINER (isf-zakat-api-python), DOCKER ("docker"; mis. "sudo -n docker" / "podman")
#
# ID dicari dari DB bisnis lewat container api-python (env DATABASE_URL di container; tidak dicetak).
# Entitas tanpa data cabang lain di DB → SKIP (bukan FAIL).
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-RAIS}"
E2E_PASSWORD="${E2E_PASSWORD:-test1234}"
API_CONTAINER="${API_CONTAINER:-isf-zakat-api-python}"
DOCKER="${DOCKER:-docker}"
COOKIE="$(mktemp)"
trap 'rm -f "$COOKIE"' EXIT

PASS=0; FAIL=0; SKIP=0
declare -a RESULTS=()
record() {  # name status [detail]
    case "$2" in
        PASS) PASS=$((PASS + 1)); RESULTS+=("✓ $1") ;;
        SKIP) SKIP=$((SKIP + 1)); RESULTS+=("- $1 — SKIP: ${3:-}") ;;
        *)    FAIL=$((FAIL + 1)); RESULTS+=("✗ $1 — FAIL: ${3:-}") ;;
    esac
}

# ── Login ─────────────────────────────────────────────────────────────────────
echo ">>> Login $E2E_USER ke $BFF_URL"
R=$(curl -s -c "$COOKIE" -w "\n%{http_code}" -X POST "$BFF_URL/api/auth/login" \
    -H 'Content-Type: application/json' \
    -d "{\"username\":\"$E2E_USER\",\"password\":\"$E2E_PASSWORD\"}")
CODE=$(echo "$R" | tail -1)
if [[ "$CODE" != "200" ]]; then
    echo "ERROR: login gagal (HTTP $CODE)" >&2
    exit 1
fi
ME=$(curl -s -b "$COOKIE" "$BFF_URL/api/auth/me")
PRIMARY=$(echo "$ME" | python3 -c 'import json,sys; d=json.load(sys.stdin).get("data",{}); print(d.get("primary_branch") or "")' 2>/dev/null)
ACCESS=$(echo "$ME" | python3 -c 'import json,sys; d=json.load(sys.stdin).get("data",{}); print(d.get("branch_access") or "")' 2>/dev/null)
PRIMARY="${PRIMARY:-001}"
echo "    primary_branch=$PRIMARY branch_access=${ACCESS:-?}"
if [[ "$ACCESS" == "all" ]]; then
    echo "ERROR: $E2E_USER adalah user all-access; pakai user single-branch" >&2
    exit 1
fi

# ── Discovery ID: per entitas, satu ID cabang lain + satu ID cabang sendiri ───
echo ">>> Mencari ID uji dari DB (container $API_CONTAINER)"
IDS=$($DOCKER exec -i -e PRIMARY="$PRIMARY" "$API_CONTAINER" python - <<'PY'
import asyncio, os, asyncpg

Q = {
    "mustahiq_corporate": "SELECT m.mustahiqid FROM program.mustahiq m JOIN program.customer c ON c.customerid=m.customerid WHERE m.mustahiqtype='MC' AND c.branchcode {op} $1 LIMIT 1",
    "mustahiq_personal":  "SELECT m.mustahiqid FROM program.mustahiq m JOIN program.customer c ON c.customerid=m.customerid WHERE m.mustahiqtype='MP' AND c.branchcode {op} $1 LIMIT 1",
    "proposal":           "SELECT proposalid FROM program.proposal WHERE branchcode {op} $1 LIMIT 1",
    "regular_program":    "SELECT mustahiqproductid FROM program.mustahiqproduct WHERE mustahiqproducttype='R' AND branchcode {op} $1 LIMIT 1",
    "non_regular_program":"SELECT mustahiqproductid FROM program.mustahiqproduct WHERE mustahiqproducttype='N' AND branchcode {op} $1 LIMIT 1",
    "partner":            "SELECT partnerid FROM program.partner WHERE branchcode {op} $1 LIMIT 1",
    "memo_regular":       "SELECT realmemoid FROM program.realizationmemo WHERE realizationmemotype='R' AND branchcode {op} $1 LIMIT 1",
    "realization_regular":"SELECT realizationid FROM program.realization WHERE realizationtype='R' AND branchcode {op} $1 LIMIT 1",
    "realization_return": "SELECT returnid FROM program.realizationreturn WHERE branchcode {op} $1 LIMIT 1",
    "donor_individual":   "SELECT donorid FROM fund.donor WHERE donortype='I' AND branchcode {op} $1 LIMIT 1",
    "donor_corporate":    "SELECT donorid FROM fund.donor WHERE donortype='C' AND branchcode {op} $1 LIMIT 1",
    "bsz":                "SELECT b.bszid FROM fund.bsz b JOIN fund.donor d ON d.donorid=b.donorid WHERE d.branchcode {op} $1 LIMIT 1",
    "doc_incoming":       "SELECT d.dokumenid FROM personalia.dokumen d JOIN personalia.dokumenmasuk m ON m.dokumenid=d.dokumenid WHERE d.branchcode {op} $1 LIMIT 1",
    "doc_outgoing":       "SELECT d.dokumenid FROM personalia.dokumen d JOIN personalia.dokumenkeluar k ON k.dokumenid=d.dokumenid WHERE d.branchcode {op} $1 LIMIT 1",
}

async def main():
    dsn = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    p = os.environ["PRIMARY"]
    for k, q in Q.items():
        out = []
        for op in ("<>", "="):
            try:
                v = await conn.fetchval(q.format(op=op), p)
            except Exception:
                v = None
            out.append("" if v is None else str(v))
        print(f"{k} {out[0] or '-'} {out[1] or '-'}")
    await conn.close()

asyncio.run(main())
PY
)
if [[ -z "$IDS" ]]; then
    echo "ERROR: discovery ID gagal (container $API_CONTAINER?)" >&2
    exit 1
fi

declare -A URL=(
    [mustahiq_corporate]="/api/distribution/mustahiq/corporate/%s"
    [mustahiq_personal]="/api/distribution/mustahiq/personal/%s"
    [proposal]="/api/distribution/proposal/%s"
    [regular_program]="/api/distribution/regular-program/%s"
    [non_regular_program]="/api/distribution/non-regular-program/%s"
    [partner]="/api/distribution/partner/%s"
    [memo_regular]="/api/distribution/realization-memo/regular/%s"
    [realization_regular]="/api/distribution/realization/regular/%s"
    [realization_return]="/api/distribution/realization-return/%s"
    [donor_individual]="/api/fundraising/donors/individual/%s"
    [donor_corporate]="/api/fundraising/donors/corporate/%s"
    [bsz]="/api/fundraising/bsz/%s"
    [doc_incoming]="/api/generalaffair/document/incoming/%s"
    [doc_outgoing]="/api/generalaffair/document/outgoing/%s"
)

http_code() { curl -s -o /dev/null -w "%{http_code}" -b "$COOKIE" "$BFF_URL$1"; }

# ── Checks ────────────────────────────────────────────────────────────────────
while read -r key other own; do
    [[ -z "$key" || -z "${URL[$key]:-}" ]] && continue
    if [[ "$other" == "-" ]]; then
        record "$key: ID cabang lain → 404" SKIP "tidak ada data cabang selain $PRIMARY"
    else
        path=$(printf "${URL[$key]}" "$other")
        c=$(http_code "$path")
        if [[ "$c" == "404" ]]; then
            record "$key: ID cabang lain ($other) → 404" PASS
        elif [[ "$c" == "403" ]]; then
            record "$key: ID cabang lain ($other) → 404" SKIP "403 (role $E2E_USER tidak punya menu ini)"
        else
            record "$key: ID cabang lain ($other) → 404" FAIL "HTTP $c pada $path"
        fi
    fi
    if [[ "$own" != "-" ]]; then
        path=$(printf "${URL[$key]}" "$own")
        c=$(http_code "$path")
        if [[ "$c" == "200" ]]; then
            record "$key: ID cabang sendiri ($own) → 200" PASS
        elif [[ "$c" == "403" ]]; then
            record "$key: ID cabang sendiri ($own) → 200" SKIP "403 (role $E2E_USER tidak punya menu ini)"
        else
            record "$key: ID cabang sendiri ($own) → 200" FAIL "HTTP $c pada $path"
        fi
    fi
done <<< "$IDS"

# ID tidak ada sama sekali → 404 (perilaku tidak berubah)
c=$(http_code "/api/distribution/proposal/999999999")
case "$c" in
    404) record "proposal: ID tidak ada → 404" PASS ;;
    403) record "proposal: ID tidak ada → 404" SKIP "403 (role $E2E_USER tidak punya menu ini)" ;;
    *)   record "proposal: ID tidak ada → 404" FAIL "HTTP $c" ;;
esac

echo
printf '%s\n' "${RESULTS[@]}"
echo
echo "PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" -eq 0 ]]
