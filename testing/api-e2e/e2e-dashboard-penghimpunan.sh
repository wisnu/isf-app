#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E: Dashboard Penghimpunan (portal zakat)
# Endpoint (BFF): GET /api/fundraising/dashboard/{kpis,trend,composition,top-donors,queue,hc-status}
# Spec: docs/todos/2026-12-14-002-dashboard-penghimpunan/specs.md
#
# Read-only (hanya GET) → aman diulang. Kredensial HANYA dari env (tanpa default password):
#   ALL_USER / ALL_PASS         all-branch, semua menu (dashboard.collection + top-donor + sumber antrean) — dev: MIGRASI
#   NOTOP_USER / NOTOP_PASS     all-branch, punya dashboard.collection TANPA fundraising.report.top-donor — dev: UKTA
#   SINGLE_USER / SINGLE_PASS   single-branch (mis. role PHP)                                          — dev: PHPTEST
#   FIN_USER / FIN_PASS         hanya dashboard.finance (operator HC, role ACC/KEU)                   — dev: RAIS
#   NOHC_USER / NOHC_PASS       tanpa dashboard.collection, .finance & .overview (uji 403 hc-status) — dev: belum ada (SKIP)
#   NOMENU_USER / NOMENU_PASS   tanpa dashboard.collection                                              — dev: HADI
# Kasus yang butuh user yang env-nya kosong → SKIP.
# Env opsional:
#   BASE_URL (default http://localhost:7000; dev: https://isf-zakat.ekyqmp.easypanel.host)
#   E2E_EXPECT_DEV=1  → cek angka dev month=10&year=2026 (realized 1031556272.28, dst.)
#                       + hc-status 2026 (Jul/Nov missing, Okt uploaded 7229 karyawan)
# Contoh:
#   ALL_USER=... ALL_PASS=... SINGLE_USER=... SINGLE_PASS=... BASE_URL=... bash testing/api-e2e/e2e-dashboard-penghimpunan.sh
#
# Catatan: tanpa `set -e` agar semua kasus tercatat; exit code != 0 bila ada FAIL.
# Output tidak mencetak password/cookie maupun nama donatur (PII).
set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost:7000}"
EP="/api/fundraising/dashboard"
PQ="month=10&year=2026"   # data dev berakhir 2026-10-31

command -v jq >/dev/null || { echo "ERROR: jq diperlukan" >&2; exit 2; }

JAR_ALL="$(mktemp)"; JAR_NOTOP="$(mktemp)"; JAR_SINGLE="$(mktemp)"; JAR_NOMENU="$(mktemp)"; BODY="$(mktemp)"; JAR_FIN="$(mktemp)"; JAR_NOHC="$(mktemp)"
trap 'rm -f "$JAR_ALL" "$JAR_NOTOP" "$JAR_SINGLE" "$JAR_NOMENU" "$JAR_FIN" "$JAR_NOHC" "$BODY"' EXIT

PASS=0; FAIL=0; SKIP=0
declare -a RESULTS=()
record() {  # name status [detail]
    case "$2" in
        PASS) PASS=$((PASS + 1)); RESULTS+=("✓ $1") ;;
        SKIP) SKIP=$((SKIP + 1)); RESULTS+=("- $1 — SKIP: ${3:-}") ;;
        *)    FAIL=$((FAIL + 1)); RESULTS+=("✗ $1 — FAIL: ${3:-}") ;;
    esac
}
check() {  # name status(0=ok) [detail]
    if [[ "$2" == "0" ]]; then record "$1" PASS; else record "$1" FAIL "${3:-}"; fi
}
jqt() {  # jq -e atas $BODY; stdout dibuang
    jq -e "$@" "$BODY" >/dev/null 2>&1
}

# get <jar|-> <endpoint> <query> → set HTTP dan isi $BODY
HTTP=""
get() {
    local jar="$1" ep="$2" qs="${3:-}" args=()
    [[ "$jar" != "-" ]] && args=(-b "$jar")
    HTTP=$(curl -s -o "$BODY" -w "%{http_code}" "${args[@]}" "$BASE_URL$EP/$ep?$qs")
}
errcode() { jq -r '.error.code // ""' "$BODY" 2>/dev/null; }

login() {  # jar user pass → 0 bila sukses (kredensial tidak dicetak)
    local code
    code=$(curl -s -o /dev/null -c "$1" -w "%{http_code}" -X POST "$BASE_URL/api/auth/login" \
        -H 'Content-Type: application/json' \
        -d "$(jq -nc --arg u "$2" --arg p "$3" '{username:$u,password:$p}')")
    [[ "$code" == "200" ]]
}

# ── 1. Tanpa login → 401 ──────────────────────────────────────────────────────
echo ">>> Tanpa login"
for e in kpis trend composition top-donors queue; do
    get - "$e" "$PQ"
    [[ "$HTTP" == "401" ]]; check "tanpa login $e → 401" $? "HTTP $HTTP"
done

# ── Login ─────────────────────────────────────────────────────────────────────
HAVE_ALL=0; HAVE_NOTOP=0; HAVE_SINGLE=0; HAVE_NOMENU=0
try_login() {  # label jar user pass flagvar
    local label="$1" jar="$2" user="$3" pass="$4" flag="$5"
    if [[ -n "$user" && -n "$pass" ]]; then
        if login "$jar" "$user" "$pass"; then printf -v "$flag" 1; echo "    login $label OK ($user)"
        else record "login $label" FAIL "login gagal ($user)"; fi
    fi
}
try_login all-branch "$JAR_ALL" "${ALL_USER:-}" "${ALL_PASS:-}" HAVE_ALL
try_login no-top-donor "$JAR_NOTOP" "${NOTOP_USER:-}" "${NOTOP_PASS:-}" HAVE_NOTOP
try_login single-branch "$JAR_SINGLE" "${SINGLE_USER:-}" "${SINGLE_PASS:-}" HAVE_SINGLE
try_login no-menu "$JAR_NOMENU" "${NOMENU_USER:-}" "${NOMENU_PASS:-}" HAVE_NOMENU
HAVE_FIN=0; HAVE_NOHC=0
try_login finance-only "$JAR_FIN" "${FIN_USER:-}" "${FIN_PASS:-}" HAVE_FIN
try_login no-dashboard "$JAR_NOHC" "${NOHC_USER:-}" "${NOHC_PASS:-}" HAVE_NOHC

# ── 2. Gate menu ──────────────────────────────────────────────────────────────
echo ">>> Gate menu"
if [[ "$HAVE_NOMENU" == 1 ]]; then
    for e in kpis trend composition top-donors queue; do
        get "$JAR_NOMENU" "$e" "$PQ"
        [[ "$HTTP" == "403" && "$(errcode)" == "MENU_DENIED" ]]; check "tanpa dashboard.collection: $e → 403 MENU_DENIED" $? "HTTP $HTTP code=$(errcode)"
    done
else
    record "tanpa dashboard.collection → 403 MENU_DENIED" SKIP "NOMENU_USER/NOMENU_PASS kosong"
fi
if [[ "$HAVE_NOTOP" == 1 ]]; then
    get "$JAR_NOTOP" top-donors "$PQ"
    [[ "$HTTP" == "403" && "$(errcode)" == "MENU_DENIED" ]]; check "tanpa top-donor: top-donors → 403 MENU_DENIED" $? "HTTP $HTTP code=$(errcode)"
    get "$JAR_NOTOP" kpis "$PQ"
    [[ "$HTTP" == "200" ]]; check "tanpa top-donor: kpis tetap 200" $? "HTTP $HTTP"
else
    record "tanpa top-donor: top-donors → 403" SKIP "NOTOP_USER/NOTOP_PASS kosong"
fi

# ── 3. All-branch ─────────────────────────────────────────────────────────────
echo ">>> All-branch"
if [[ "$HAVE_ALL" == 1 ]]; then
    # KPIs
    get "$JAR_ALL" kpis "$PQ"
    if [[ "$HTTP" != "200" ]]; then
        record "all: kpis 200" FAIL "HTTP $HTTP"
    else
        record "all: kpis 200" PASS
        REALIZED=$(jq -r '.data.realized.amount' "$BODY")
        jqt '.data.month==10 and .data.year==2026 and (.data.branch==null)'
        check "all: kpis month/year echo, branch null" $? "echo salah"
        jqt '.data.target.available|type=="boolean"'
        check "all: kpis target.available boolean" $? "tipe salah"
        if [[ "${E2E_EXPECT_DEV:-0}" == "1" ]]; then
            jqt '(.data.realized.amount - 1031556272.28 | fabs) < 0.01
                 and (.data.realized.prev_amount - 1243722967.67 | fabs) < 0.01
                 and .data.transactions.count == 7322
                 and .data.transactions.unique_donors == 2902
                 and .data.new_donors.count == 122
                 and .data.target.available == false'
            check "all: angka dev kpis (realized/prev/trx/donatur unik/baru/target)" $? "angka berbeda"
        else
            record "angka dev kpis" SKIP "E2E_EXPECT_DEV != 1"
        fi
    fi

    # Komposisi
    get "$JAR_ALL" composition "$PQ"
    if [[ "$HTTP" != "200" ]]; then
        record "all: composition 200" FAIL "HTTP $HTTP"
    else
        record "all: composition 200" PASS
        SUM=$(jq '[.data.items[].amount] | add // 0' "$BODY")
        awk -v a="$SUM" -v b="${REALIZED:-x}" 'BEGIN{d=a-b; if(d<0)d=-d; exit !(d<=0.01)}'
        check "all: Σ composition ($SUM) = kpis.realized (${REALIZED:-?}) ±0,01" $? "tidak sama"
        jqt '(.data.total - ([.data.items[].amount]|add // 0) | fabs) <= 0.01'
        check "all: composition.total = Σ items" $? "total ≠ Σ items"
    fi

    # Tren
    get "$JAR_ALL" trend "$PQ"
    if [[ "$HTTP" != "200" ]]; then
        record "all: trend 200" FAIL "HTTP $HTTP"
    else
        record "all: trend 200" PASS
        jqt '(.data.points|length) == 12'
        check "all: trend tepat 12 titik" $? "jumlah=$(jq '.data.points|length' "$BODY")"
        jqt '[.data.points[].month] | . == sort'
        check "all: trend urut naik" $? "urutan salah"
        jqt '.data.points[-1].month == "2026-10"'
        check "all: trend titik terakhir 2026-10" $? "terakhir=$(jq -r '.data.points[-1].month' "$BODY")"
        jqt '.data.points[0].month == "2025-11"'
        check "all: trend titik pertama 2025-11" $? "pertama=$(jq -r '.data.points[0].month' "$BODY")"
        if [[ "${E2E_EXPECT_DEV:-0}" == "1" ]]; then
            jqt '(.data.points[-1].realized - 1031556272.28 | fabs) < 0.01'
            check "all: trend titik 2026-10 = realized dev" $? "beda"
        fi
    fi

    # Top donors
    get "$JAR_ALL" top-donors "$PQ"
    if [[ "$HTTP" != "200" ]]; then
        record "all: top-donors 200" FAIL "HTTP $HTTP"
    else
        record "all: top-donors 200" PASS
        jqt '(.data.items|length) <= 10 and (.data.items|length) > 0'
        check "all: top-donors 1..10 item" $? "jumlah=$(jq '.data.items|length' "$BODY")"
        jqt '[.data.items[].amount] | . == (sort | reverse)'
        check "all: top-donors urut amount DESC" $? "urutan salah"
        jqt '[.data.items[].donor_id] | all(. != 1)'
        check "all: top-donors tanpa donor default (id 1)" $? "ada donor_id 1"
        jqt '[.data.items[].trend] | all(. == "new" or . == "up" or . == "down" or . == "same")'
        check "all: top-donors trend ∈ {new,up,down,same}" $? "trend tak valid"
        jqt '[.data.items | to_entries[] | .value.rank == .key + 1] | all'
        check "all: top-donors rank berurutan 1..N" $? "rank salah"
    fi
    get "$JAR_ALL" top-donors "$PQ&limit=3"
    [[ "$HTTP" == "200" ]] && jqt '(.data.items|length) <= 3'; check "all: top-donors limit=3 → ≤ 3 item" $? "HTTP $HTTP"

    # Queue (user semua menu → semua sumber objek, tidak error, angka ≥ 0)
    get "$JAR_ALL" queue ""
    if [[ "$HTTP" != "200" ]]; then
        record "all: queue 200" FAIL "HTTP $HTTP"
    else
        record "all: queue 200" PASS
        jqt '(.data.submissions|type=="object") and (.data.batches|type=="object") and (.data.donation_confirm|type=="object")'
        check "all: queue 3 sumber berupa objek (punya hak)" $? "ada sumber null; user kurang menu sumber?"
        jqt '[.data.submissions.error, .data.batches.error, .data.donation_confirm.error] | all(. == false)'
        check "all: queue tanpa sumber error" $? "ada sumber error=true"
        jqt '[.data.submissions.pending, .data.submissions.processing, .data.batches.pending, .data.batches.processing,
              .data.batches.failed, .data.donation_confirm.unconfirmed] | all(. != null and . >= 0)'
        check "all: queue angka ≥ 0" $? "angka null/negatif"
        jqt 'all(.data.submissions, .data.batches, .data.donation_confirm; .link_menu_key | type == "string")'
        check "all: queue link_menu_key string" $? "link_menu_key hilang"
    fi
    # Param include_* dari klien tidak boleh membuka sumber (dipakai ulang di bagian single)

    # Periode kosong
    get "$JAR_ALL" kpis "month=12&year=2026"
    if [[ "$HTTP" == "200" ]]; then
        jqt '.data.realized.amount == 0'
        check "all: periode kosong (2026-12) realized 0" $? "realized=$(jq '.data.realized.amount' "$BODY")"
        jqt '(.data.realized.delta_pct == null) or (.data.realized.delta_pct|type=="number")'
        check "all: periode kosong delta_pct null/angka" $? "tipe delta_pct salah"
    else
        record "all: periode kosong kpis 200" FAIL "HTTP $HTTP"
    fi
    get "$JAR_ALL" trend "month=12&year=2026"
    [[ "$HTTP" == "200" ]] && jqt '(.data.points|length) == 12'; check "all: periode kosong trend 12 titik" $? "HTTP $HTTP"
    get "$JAR_ALL" composition "month=12&year=2026"
    [[ "$HTTP" == "200" ]] && jqt '.data.total == 0'; check "all: periode kosong composition total 0" $? "HTTP $HTTP"

    # 422
    echo ">>> Validasi input"
    v422() {  # nama endpoint query
        get "$JAR_ALL" "$2" "$3"
        [[ "$HTTP" == "422" && "$(errcode)" == "VALIDATION_ERROR" ]]; check "$1 → 422 VALIDATION_ERROR" $? "HTTP $HTTP code=$(errcode)"
    }
    v422 "month=13"      kpis "month=13&year=2026"
    v422 "month=0"       kpis "month=0&year=2026"
    v422 "year=abc"      kpis "month=10&year=abc"
    v422 "branch=bad!"   kpis "$PQ&branch=bad!"
    v422 "limit=11"      top-donors "$PQ&limit=11"
    v422 "limit=0"       top-donors "$PQ&limit=0"
    v422 "trend month=13" trend "month=13&year=2026"
    v422 "composition year=abc" composition "month=10&year=abc"

    # all-branch boleh memilih cabang tertentu; ALL = seluruh cabang
    get "$JAR_ALL" kpis "$PQ&branch=ALL"
    [[ "$HTTP" == "200" ]] && jqt '.data.branch == null'; check "all: branch=ALL → seluruh cabang" $? "HTTP $HTTP"
else
    record "all-branch: kpis, composition, trend, top-donors, queue, periode kosong, 422" SKIP "ALL_USER/ALL_PASS kosong"
fi

# ── 4. Single-branch ──────────────────────────────────────────────────────────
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
        for e in kpis trend composition top-donors queue; do
            get "$JAR_SINGLE" "$e" "$PQ&branch=$OTHER"
            [[ "$HTTP" == "403" && "$(errcode)" == "BRANCH_DENIED" ]]; check "single: $e branch=$OTHER → 403 BRANCH_DENIED" $? "HTTP $HTTP code=$(errcode)"
        done
        for q in "$PQ" "$PQ&branch=" "$PQ&branch=ALL" "$PQ&branch=$PRIMARY"; do
            get "$JAR_SINGLE" kpis "$q"
            if [[ "$HTTP" != "200" ]]; then record "single: kpis [$q] → 200" FAIL "HTTP $HTTP"; continue; fi
            jqt --arg b "$PRIMARY" '.data.branch == $b and .data.target.available == false'
            check "single: kpis [${q#"$PQ"}] → dipaksa cabang $PRIMARY, target.available=false" $? "branch=$(jq -r '.data.branch' "$BODY")"
        done
        get "$JAR_SINGLE" queue ""
        if [[ "$HTTP" == "200" ]]; then
            jqt --arg b "$PRIMARY" '.data.branch == $b'
            check "single: queue tanpa branch → cabang $PRIMARY" $? "branch=$(jq -r '.data.branch' "$BODY")"
            jqt '.data.submissions == null and .data.batches == null'
            check "single: queue sumber tanpa hak (submissions, batches) = null" $? "submissions/batches tidak null"
            jqt '(.data.donation_confirm == null) or (.data.donation_confirm.unconfirmed >= 0 or .data.donation_confirm.error == true)'
            check "single: queue donation_confirm null atau objek valid" $? "bentuk salah"
        else
            record "single: queue 200" FAIL "HTTP $HTTP"
        fi
        # include_* dari klien tidak boleh membuka sumber tanpa hak
        get "$JAR_SINGLE" queue "include_submissions=1&include_batches=1"
        [[ "$HTTP" == "200" ]] && jqt '.data.submissions == null and .data.batches == null'
        check "single: include_* dari klien diabaikan" $? "HTTP $HTTP"
        # Tidak melebihi all-branch
        if [[ "$HAVE_ALL" == 1 ]]; then
            get "$JAR_ALL" kpis "$PQ"; RA=$(jq -r '.data.realized.amount' "$BODY")
            get "$JAR_SINGLE" kpis "$PQ"; RS=$(jq -r '.data.realized.amount' "$BODY")
            awk -v s="$RS" -v a="$RA" 'BEGIN{exit !(s<=a+0.01)}'
            check "single: realized ($RS) ≤ all-branch ($RA)" $? "melebihi all-branch"
        fi
    fi
else
    record "single-branch: BRANCH_DENIED, paksa primary, queue null, target" SKIP "SINGLE_USER/SINGLE_PASS kosong"
fi

# ── 5. Status Upload HC (Addendum B) ──────────────────────────────────────────
echo ">>> hc-status"
HCQ="year=2026"
TODAY_PERIOD="$(date +%Y-%m)"
get - hc-status "$HCQ"
[[ "$HTTP" == "401" ]]; check "tanpa login hc-status → 401" $? "HTTP $HTTP"

# hc-status terbuka untuk dashboard.collection ATAU dashboard.finance → uji 403 pakai user tanpa keduanya.
if [[ "$HAVE_NOHC" == 1 ]]; then
    get "$JAR_NOHC" hc-status "$HCQ"
    [[ "$HTTP" == "403" && "$(errcode)" == "MENU_DENIED" ]]; check "tanpa dashboard.collection/finance/overview: hc-status → 403 MENU_DENIED" $? "HTTP $HTTP code=$(errcode)"
else
    record "tanpa menu dashboard: hc-status → 403" SKIP "NOHC_USER/NOHC_PASS kosong"
fi

if [[ "$HAVE_ALL" == 1 ]]; then
    get "$JAR_ALL" hc-status "$HCQ"
    if [[ "$HTTP" != "200" ]]; then
        record "all: hc-status 200" FAIL "HTTP $HTTP"
    else
        record "all: hc-status 200" PASS
        jqt '.data.year == 2026 and (.data.months | length) == 12 and .data.months[0].period == "2026-01" and .data.months[11].period == "2026-12"'
        check "all: hc-status 12 bulan 2026-01..2026-12" $? "jumlah/urutan bulan salah"
        jqt '[.data.months[].status] | all(. == "uploaded" or . == "missing" or . == "due" or . == "upcoming")'
        check "all: hc-status status valid" $? "status di luar 4 nilai"
        # Status bulan berjalan mengikuti tanggal hari ini (tidak hardcode Desember)
        if [[ "$TODAY_PERIOD" == 2026-* ]]; then
            jqt --arg p "$TODAY_PERIOD" '[.data.months[] | select(.period == $p)][0].status as $s
                | ($s == "uploaded" or $s == "due")
                and ([.data.months[] | select(.period > $p) | .status] | all(. == "upcoming"))
                and ([.data.months[] | select(.period < $p and .status != "uploaded") | .status] | all(. == "missing"))
                and .data.summary.current_status == $s'
            check "all: hc-status status bulan berjalan ($TODAY_PERIOD) sesuai tanggal hari ini" $? "status due/missing/upcoming tidak konsisten"
        else
            jqt '.data.summary.current_status == null'
            check "all: hc-status current_status null (tahun 2026 bukan tahun berjalan)" $? "current_status terisi"
        fi
        jqt '.data.summary.uploaded_count == ([.data.months[] | select(.status == "uploaded")] | length)'
        check "all: hc-status summary.uploaded_count konsisten" $? "uploaded_count salah"
        # Nominal & uploader tersedia untuk all-branch
        jqt '[.data.months[] | select(.status == "uploaded")] | length > 0 and all(.total_amount | type == "number")'
        check "all: hc-status total_amount number" $? "total_amount bukan number"
        if [[ "${E2E_EXPECT_DEV:-0}" == "1" ]]; then
            jqt '(.data.months[6].period == "2026-07") and .data.months[6].status == "missing"
                 and .data.months[9].status == "uploaded" and .data.months[9].employee_count == 7229'
            check "all: hc-status dev — Jul missing, Okt uploaded 7229 karyawan" $? "angka dev berbeda"
            jqt '.data.months[9].uploaded_by | type == "string"'
            check "all: hc-status dev — uploaded_by terisi" $? "uploaded_by null"
        fi
    fi
    for bad in "year=abc" "year=1800" "year=3000" ""; do
        get "$JAR_ALL" hc-status "$bad"
        [[ "$HTTP" == "422" ]]; check "all: hc-status ${bad:-tanpa year} → 422" $? "HTTP $HTTP"
    done
else
    record "all-branch: hc-status" SKIP "ALL_USER/ALL_PASS kosong"
fi

if [[ "$HAVE_SINGLE" == 1 ]]; then
    # Nominal HC tampil juga untuk single-branch (keputusan 2026-12-17); param klien diabaikan
    get "$JAR_SINGLE" hc-status "$HCQ&include_amounts=0&branch=ALL"
    if [[ "$HTTP" != "200" ]]; then
        record "single: hc-status 200" FAIL "HTTP $HTTP"
    else
        record "single: hc-status 200" PASS
        jqt '(.data.months | length) == 12'
        check "single: hc-status 12 bulan" $? "jumlah bulan salah"
        jqt '[.data.months[] | select(.status == "uploaded")] | length > 0 and all(.total_amount | type == "number")'
        check "single: hc-status total_amount number (include_amounts=0 klien diabaikan)" $? "nominal tidak tampil"
        jqt '[.data.months[] | select(.status == "uploaded")] | length > 0 and all(.employee_count | type == "number")'
        check "single: hc-status employee_count tetap tampil" $? "employee_count hilang"
    fi
else
    record "single-branch: hc-status amount" SKIP "SINGLE_USER/SINGLE_PASS kosong"
fi

# hc-status juga untuk Dashboard Keuangan: dashboard.finance cukup untuk hc-status, tidak untuk endpoint lain
if [[ "$HAVE_FIN" == 1 ]]; then
    get "$JAR_FIN" hc-status "$HCQ"
    [[ "$HTTP" == "200" ]]; check "finance-only: hc-status 200" $? "HTTP $HTTP"
    jqt '(.data.months | length) == 12'; check "finance-only: hc-status 12 bulan" $? "jumlah bulan salah"
    get "$JAR_FIN" kpis "month=10&year=2026"
    [[ "$HTTP" == "403" && "$(errcode)" == "MENU_DENIED" ]]
    check "finance-only: kpis tetap 403 MENU_DENIED" $? "HTTP $HTTP"
else
    record "finance-only: hc-status via dashboard.finance" SKIP "FIN_USER/FIN_PASS kosong"
fi

# ── Ringkasan ─────────────────────────────────────────────────────────────────
echo
printf '%s\n' "${RESULTS[@]}"
echo
echo "PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" -eq 0 ]]
