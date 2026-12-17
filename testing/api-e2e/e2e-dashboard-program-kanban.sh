#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: Dashboard Program — Kanban Posisi Penyaluran (portal zakat)
# Endpoint (BFF): GET /api/distribution/dashboard/memo-pipeline
#                 GET /api/distribution/dashboard/memo-pipeline/{memo_id}  (detail kartu)
# Spec: docs/todos/2026-12-14-001-dashboard-program-kanban/specs.md
#
# Read-only (hanya GET) → aman diulang. Kredensial HANYA dari env (tidak ada default password):
#   ALL_USER / ALL_PASS         user all-branch dengan menu memo (mis. HADI, DIST/SPVDIST)
#   SINGLE_USER / SINGLE_PASS   user single-branch dengan menu memo
#   NOMENU_USER / NOMENU_PASS   user tanpa menu memo-regular & memo-non-regular
# Kasus yang butuh user yang env-nya kosong → SKIP.
# Env opsional:
#   BASE_URL (default http://localhost:7000; dev: https://isf-zakat.ekyqmp.easypanel.host)
#   E2E_EXPECT_DEV=1  → cek angka dev 2026-01-01..2026-12-14 (memo 245 / partial 66 / awaiting_lpj 0 / done 197)
# Contoh:
#   ALL_USER=HADI ALL_PASS=... BASE_URL=... bash testing/api-e2e/e2e-dashboard-program-kanban.sh
#
# Catatan: tanpa `set -e` agar semua kasus tercatat; exit code != 0 bila ada FAIL.
set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
EP="/api/distribution/dashboard/memo-pipeline"
D_FROM="2026-01-01"
D_TO="2026-12-14"
STAGES='["memo","partial","awaiting_lpj","done"]'

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }

JAR_ALL="$(mktemp)"; JAR_SINGLE="$(mktemp)"; JAR_NOMENU="$(mktemp)"; BODY="$(mktemp)"
trap 'rm -f "$JAR_ALL" "$JAR_SINGLE" "$JAR_NOMENU" "$BODY"' EXIT

PASS=0; FAIL=0; SKIP=0
declare -a RESULTS=()
record() {  # name status [detail]
    case "$2" in
        PASS) PASS=$((PASS + 1)); RESULTS+=("✓ $1") ;;
        SKIP) SKIP=$((SKIP + 1)); RESULTS+=("- $1 — SKIP: ${3:-}") ;;
        *)    FAIL=$((FAIL + 1)); RESULTS+=("✗ $1 — FAIL: ${3:-}") ;;
    esac
}
check() {  # name condition(0/1 via exit status) [detail]
    local name="$1" ok="$2" detail="${3:-}"
    if [[ "$ok" == "0" ]]; then record "$name" PASS; else record "$name" FAIL "$detail"; fi
}

# get <jar|-> <query> → set HTTP (kode) dan isi $BODY
HTTP=""
get() {
    local jar="$1" qs="$2" args=()
    [[ "$jar" != "-" ]] && args=(-b "$jar")
    HTTP=$(curl -s -o "$BODY" -w "%{http_code}" "${args[@]}" "$BASE_URL$EP?$qs")
}

login() {  # jar user pass → 0 bila sukses (kredensial tidak dicetak)
    local code
    code=$(curl -s -o /dev/null -c "$1" -w "%{http_code}" -X POST "$BASE_URL/api/auth/login" \
        -H 'Content-Type: application/json' \
        -d "$(jq -nc --arg u "$2" --arg p "$3" '{username:$u,password:$p}')")
    [[ "$code" == "200" ]]
}

BASE_QS="date_from=$D_FROM&date_to=$D_TO"

# ── 1. Tanpa login → 401 ──────────────────────────────────────────────────────
echo ">>> Tanpa login"
get - "$BASE_QS"
[[ "$HTTP" == "401" ]]; check "tanpa login → 401" $? "HTTP $HTTP"

# ── Login user ────────────────────────────────────────────────────────────────
HAVE_ALL=0; HAVE_SINGLE=0; HAVE_NOMENU=0
if [[ -n "${ALL_USER:-}" && -n "${ALL_PASS:-}" ]]; then
    if login "$JAR_ALL" "$ALL_USER" "$ALL_PASS"; then HAVE_ALL=1; echo "    login all-branch OK ($ALL_USER)"
    else record "login ALL_USER" FAIL "login gagal ($ALL_USER)"; fi
fi
if [[ -n "${SINGLE_USER:-}" && -n "${SINGLE_PASS:-}" ]]; then
    if login "$JAR_SINGLE" "$SINGLE_USER" "$SINGLE_PASS"; then HAVE_SINGLE=1; echo "    login single-branch OK ($SINGLE_USER)"
    else record "login SINGLE_USER" FAIL "login gagal ($SINGLE_USER)"; fi
fi
if [[ -n "${NOMENU_USER:-}" && -n "${NOMENU_PASS:-}" ]]; then
    if login "$JAR_NOMENU" "$NOMENU_USER" "$NOMENU_PASS"; then HAVE_NOMENU=1; echo "    login no-menu OK ($NOMENU_USER)"
    else record "login NOMENU_USER" FAIL "login gagal ($NOMENU_USER)"; fi
fi

# ── 2. Tanpa menu → 403 MENU_DENIED ───────────────────────────────────────────
echo ">>> Gate menu"
if [[ "$HAVE_NOMENU" == 1 ]]; then
    get "$JAR_NOMENU" "$BASE_QS"
    CODE=$(jq -r '.error.code // ""' "$BODY" 2>/dev/null)
    [[ "$HTTP" == "403" && "$CODE" == "MENU_DENIED" ]]; check "user tanpa menu → 403 MENU_DENIED" $? "HTTP $HTTP code=$CODE"
else
    record "user tanpa menu → 403 MENU_DENIED" SKIP "NOMENU_USER/NOMENU_PASS kosong"
fi

# ── 3. All-branch: kontrak respons ────────────────────────────────────────────
echo ">>> All-branch"
if [[ "$HAVE_ALL" == 1 ]]; then
    get "$JAR_ALL" "$BASE_QS"
    if [[ "$HTTP" != "200" ]]; then
        record "all: GET 200" FAIL "HTTP $HTTP"
    else
        record "all: GET 200" PASS
        ALL_JSON=$(cat "$BODY")

        jq -e --argjson s "$STAGES" '[.data.stages[].stage] == $s' <<<"$ALL_JSON" >/dev/null
        check "all: 4 kolom urut tetap (memo, partial, awaiting_lpj, done)" $? "urutan stage salah"

        TOTAL_COUNT=$(jq '[.data.stages[].count] | add' <<<"$ALL_JSON")
        jq -e '[.data.stages[] | .count >= (.items | length)] | all' <<<"$ALL_JSON" >/dev/null
        check "all: count ≥ jumlah items tiap kolom (Σ count=$TOTAL_COUNT)" $? "count < items"

        jq -e '[.data.stages[] | (.items | length) <= 50] | all' <<<"$ALL_JSON" >/dev/null
        check "all: items ≤ 50 per kolom" $? "ada kolom >50 items"

        jq -e '[.data.stages[] | [.items[].memo_date] | . == (sort | reverse)] | all' <<<"$ALL_JSON" >/dev/null
        check "all: items urut memo_date desc" $? "urutan memo_date salah"

        jq -e '[.data.stages[] | .items[] | (.memo_type=="R" or .memo_type=="N")] | all' <<<"$ALL_JSON" >/dev/null
        check "all: memo_type kartu ∈ {R,N}" $? "memo_type tak valid"

        # Σ count konsisten: gabungan R + N = tanpa filter jenis
        get "$JAR_ALL" "$BASE_QS&memo_type=R"; HR=$HTTP; CR=$(jq '[.data.stages[].count] | add' "$BODY" 2>/dev/null)
        JR=$(cat "$BODY")
        get "$JAR_ALL" "$BASE_QS&memo_type=N"; HN=$HTTP; CN=$(jq '[.data.stages[].count] | add' "$BODY" 2>/dev/null)
        JN=$(cat "$BODY")
        if [[ "$HR" == 200 && "$HN" == 200 ]]; then
            [[ $((CR + CN)) -eq "$TOTAL_COUNT" ]]; check "all: Σ count R ($CR) + N ($CN) = semua ($TOTAL_COUNT)" $? "tidak konsisten"
            jq -e '[.data.stages[].items[].memo_type] | all(. == "R")' <<<"$JR" >/dev/null
            check "all: memo_type=R → semua items bertipe R" $? "ada item non-R"
            jq -e '[.data.stages[].items[].memo_type] | all(. == "N")' <<<"$JN" >/dev/null
            check "all: memo_type=N → semua items bertipe N" $? "ada item non-N"
        else
            record "all: filter memo_type=R|N" FAIL "HTTP R=$HR N=$HN"
        fi

        # Angka dev
        if [[ "${E2E_EXPECT_DEV:-0}" == "1" ]]; then
            GOT=$(jq -r '[.data.stages[].count] | map(tostring) | join("/")' <<<"$ALL_JSON")
            [[ "$GOT" == "245/66/0/197" ]]; check "all: angka dev count 245/66/0/197" $? "dapat $GOT"
            jq -e '.data.stages as $s
                | (($s[0].total_amount - 47981036150) | fabs) < 0.01
                and (($s[1].total_amount - 22406659892) | fabs) < 0.01
                and (($s[2].total_amount - 0) | fabs) < 0.01
                and (($s[3].total_amount - 8044252248.8) | fabs) < 0.01' <<<"$ALL_JSON" >/dev/null
            check "all: total_amount dev sesuai (toleransi 0,01)" $? "total_amount berbeda"
        else
            record "angka dev 245/66/0/197" SKIP "E2E_EXPECT_DEV != 1"
        fi

        # ── 4. Validasi 422 ───────────────────────────────────────────────────
        echo ">>> Validasi input"
        v422() {  # nama query
            get "$JAR_ALL" "$2"
            local c; c=$(jq -r '.error.code // ""' "$BODY" 2>/dev/null)
            [[ "$HTTP" == "422" && "$c" == "VALIDATION_ERROR" ]]; check "$1 → 422 VALIDATION_ERROR" $? "HTTP $HTTP code=$c"
        }
        v422 "date_from kosong"       "date_to=$D_TO"
        v422 "date_to kosong"         "date_from=$D_FROM"
        v422 "date_from format salah" "date_from=14-12-2026&date_to=$D_TO"
        v422 "date_to bukan tanggal"  "date_from=$D_FROM&date_to=2026-13-45"
        v422 "date_to < date_from"    "date_from=$D_TO&date_to=$D_FROM"
        v422 "rentang > 366 hari"     "date_from=2024-01-01&date_to=2026-12-14"
        v422 "memo_type=X"            "$BASE_QS&memo_type=X"
    fi
else
    record "all-branch: kontrak, urutan, Σ count, filter jenis, angka dev, 422" SKIP "ALL_USER/ALL_PASS kosong"
fi

# ── 5. Single-branch: cabang lain diabaikan ───────────────────────────────────
echo ">>> Single-branch"
if [[ "$HAVE_SINGLE" == 1 ]]; then
    ME=$(curl -s -b "$JAR_SINGLE" "$BASE_URL/api/auth/me")
    PRIMARY=$(jq -r '(.data.user.primary_branch // .data.primary_branch) // ""' <<<"$ME" 2>/dev/null)
    ACCESS=$(jq -r '(.data.user.branch_access // .data.branch_access) // ""' <<<"$ME" 2>/dev/null)
    echo "    primary_branch=${PRIMARY:-?} branch_access=${ACCESS:-?}"
    if [[ "$ACCESS" == "all" || -z "$PRIMARY" ]]; then
        record "single: user bukan single-branch" FAIL "branch_access=$ACCESS primary=$PRIMARY"
    else
        OTHER="ZZZ"; [[ "$PRIMARY" == "ZZZ" ]] && OTHER="YYY"
        for q in "$BASE_QS" "$BASE_QS&branch_code=$OTHER"; do
            label="tanpa branch_code"; [[ "$q" == *branch_code* ]] && label="minta cabang lain ($OTHER)"
            get "$JAR_SINGLE" "$q"
            if [[ "$HTTP" != "200" ]]; then
                record "single: $label → 200" FAIL "HTTP $HTTP"
                continue
            fi
            jq -e --arg b "$PRIMARY" '[.data.stages[].items[].branch_code] | all(. == $b)' "$BODY" >/dev/null
            check "single: $label → semua items branch_code=$PRIMARY" $? "ada item cabang lain"
            jq -e --argjson s "$STAGES" '[.data.stages[].stage] == $s' "$BODY" >/dev/null
            check "single: $label → 4 kolom urut tetap" $? "urutan stage salah"
        done
        # Angka single tidak boleh melebihi all-branch (tidak membocorkan cabang lain)
        if [[ "$HAVE_ALL" == 1 ]]; then
            get "$JAR_SINGLE" "$BASE_QS&branch_code=$OTHER"; CS=$(jq '[.data.stages[].count] | add' "$BODY" 2>/dev/null)
            [[ -n "$CS" && "$CS" -le "$TOTAL_COUNT" ]] 2>/dev/null; check "single: Σ count ($CS) ≤ all-branch (${TOTAL_COUNT:-?})" $? "melebihi all-branch"
        fi
    fi
else
    record "single-branch: cabang lain diabaikan" SKIP "SINGLE_USER/SINGLE_PASS kosong"
fi

# ── 6. Detail memo (panel kartu) ──────────────────────────────────────────────
echo ">>> Detail memo"
# getd <jar|-> <memo_id> → set HTTP + $BODY
getd() {
    local jar="$1" id="$2" args=()
    [[ "$jar" != "-" ]] && args=(-b "$jar")
    HTTP=$(curl -s -o "$BODY" -w "%{http_code}" "${args[@]}" "$BASE_URL$EP/$id")
}
if [[ "$HAVE_ALL" == 1 ]]; then
    get "$JAR_ALL" "$BASE_QS"
    MID=$(jq -r '[.data.stages[] | select(.items|length>0)][0].items[0].memo_id // empty' "$BODY")
    MSTAGE=$(jq -r '[.data.stages[] | select(.items|length>0)][0].stage // empty' "$BODY")
    MNUM=$(jq -r '[.data.stages[] | select(.items|length>0)][0].items[0].memo_number // empty' "$BODY")
    if [[ -z "$MID" ]]; then
        record "detail: ada memo untuk diuji" SKIP "kanban kosong"
    else
        getd - "$MID"
        [[ "$HTTP" == "401" ]]; check "detail: tanpa login → 401" $? "HTTP $HTTP"
        getd "$JAR_ALL" "$MID"
        [[ "$HTTP" == "200" ]]; check "detail: GET $MNUM → 200" $? "HTTP $HTTP"
        jq -e --arg n "$MNUM" '.data.memo_number == $n' "$BODY" >/dev/null
        check "detail: memo_number sama dengan kartu" $? "beda"
        jq -e --arg s "$MSTAGE" '.data.stage == $s' "$BODY" >/dev/null
        check "detail: stage sama dengan kolom kanban ($MSTAGE)" $? "stage=$(jq -r .data.stage "$BODY")"
        jq -e '(.data.details|type=="array") and (.data.realizations|type=="array")
               and ((.data.realizations|map(.realization_amount)|add // 0) - .data.realized_amount | fabs < 0.01)' "$BODY" >/dev/null
        check "detail: details/realizations array & Σ realisasi = realized_amount" $? "kontrak/total salah"
        # Kartu tiap kolom yang terisi → stage detail harus sama dengan kolomnya
        MISMATCH=0
        while read -r id st; do
            getd "$JAR_ALL" "$id"
            [[ "$(jq -r .data.stage "$BODY")" == "$st" ]] || MISMATCH=$((MISMATCH + 1))
        done < <(get "$JAR_ALL" "$BASE_QS"; jq -r '.data.stages[] | .stage as $s | .items[:3][] | "\(.memo_id) \($s)"' "$BODY")
        [[ "$MISMATCH" == 0 ]]; check "detail: stage = kolom untuk 3 kartu teratas tiap kolom" $? "$MISMATCH beda"
        getd "$JAR_ALL" 999999999
        [[ "$HTTP" == "404" ]]; check "detail: memo tidak ada → 404" $? "HTTP $HTTP"
        getd "$JAR_ALL" abc
        [[ "$HTTP" == "422" ]]; check "detail: memo_id bukan angka → 422" $? "HTTP $HTTP"
        if [[ "$HAVE_NOMENU" == 1 ]]; then
            getd "$JAR_NOMENU" "$MID"
            [[ "$HTTP" == "403" ]]; check "detail: user tanpa menu → 403" $? "HTTP $HTTP"
        fi
    fi
    # Single-branch: memo cabang lain → 404 (cari memo cabang ≠ primary di rentang 2025)
    if [[ "$HAVE_SINGLE" == 1 && -n "${PRIMARY:-}" && "${ACCESS:-}" != "all" ]]; then
        get "$JAR_ALL" "date_from=2025-01-01&date_to=2025-12-31"
        XID=$(jq -r --arg b "$PRIMARY" '[.data.stages[].items[] | select(.branch_code != $b)][0].memo_id // empty' "$BODY")
        if [[ -z "$XID" ]]; then
            record "detail single: memo cabang lain → 404" SKIP "tidak ada memo cabang ≠ $PRIMARY di 2025"
        else
            getd "$JAR_SINGLE" "$XID"
            [[ "$HTTP" == "404" ]]; check "detail single: memo cabang lain → 404" $? "HTTP $HTTP"
        fi
    fi
else
    record "detail memo" SKIP "ALL_USER/ALL_PASS kosong"
fi

# ── Ringkasan ─────────────────────────────────────────────────────────────────
echo
printf '%s\n' "${RESULTS[@]}"
echo
echo "PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" -eq 0 ]]
