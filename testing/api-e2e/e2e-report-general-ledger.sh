#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E — Buku Besar #52 (ringkasan → detail berpaging → export tanpa CAP) lewat BFF :7000 (zakat).
# Read-only. Issue: https://github.com/wisnu/isf-app/issues/52
#
# Cakupan:
#   1. RBAC: tanpa sesi 401; user single-branch ke cabang lain 403 BRANCH_DENIED.
#   2. Ringkasan 1 tahun: totals.row_count = Σ row_count akun, account_count = jumlah akun.
#   3. Detail akun terbesar: halaman 1 (saldo awal halaman = saldo awal akun),
#      kontinuitas halaman 1→2, halaman terakhir (saldo berjalan baris terakhir = saldo akhir),
#      waktu respons < E2E_DETAIL_MAX_SEC; validasi 422 INVALID_PARAM.
#   4. Export CSV detail lengkap: jumlah baris = Σ row_count, total debet/kredit = ringkasan.
#   5. Export xlsx ringkasan (+ detail lengkap bila E2E_XLSX_FULL=1, lambat ±1–2 mnt).
#
# Env (password HANYA dari env; tidak ada default di skrip):
#   BFF_URL               default http://localhost:7000
#   E2E_USER              user dgn menu finance.reports.general_ledger (default RAIS, single-branch)
#   E2E_PASSWORD          WAJIB
#   E2E_ALL_USER / E2E_ALL_PASSWORD  opsional: user all-branch → uji konsolidasi (SKIP bila kosong)
#   E2E_BEGIN / E2E_END   default 01-01 tahun berjalan s/d hari ini (ISO)
#   E2E_DETAIL_MAX_SEC    default 2
#   E2E_XLSX_FULL=1       ikut unduh xlsx detail lengkap
# Perlu: curl, jq, python3.
set -uo pipefail

BFF_URL="${BFF_URL:-http://localhost:7000}"
E2E_USER="${E2E_USER:-RAIS}"
E2E_PASSWORD="${E2E_PASSWORD:-}"
E2E_ALL_USER="${E2E_ALL_USER:-}"; E2E_ALL_PASSWORD="${E2E_ALL_PASSWORD:-}"
E2E_END="${E2E_END:-$(date +%F)}"
E2E_BEGIN="${E2E_BEGIN:-${E2E_END:0:4}-01-01}"
MAX_SEC="${E2E_DETAIL_MAX_SEC:-2}"
GL="$BFF_URL/api/finance/report/general-ledger"

for bin in jq python3; do command -v "$bin" >/dev/null || { echo "ERROR: $bin diperlukan" >&2; exit 2; }; done
[[ -n "$E2E_PASSWORD" ]] || { echo "ERROR: set E2E_PASSWORD (dan E2E_USER) di environment" >&2; exit 2; }

TMP="$(mktemp -d)"; CK="$TMP/s"; CK_A="$TMP/a"
trap 'rm -rf "$TMP"' EXIT
PASS=0; FAIL=0; SKIP=0
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
pass() { PASS=$((PASS+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() { FAIL=$((FAIL+1)); echo -e "  ${RED}✗${NC} $1"; }
skip() { SKIP=$((SKIP+1)); echo -e "  ${YELLOW}-${NC} SKIP: $1"; }

req() { # req <cookie|-> <url> → $CODE, $BODY, $SECS
  local ck="$1" u="$2" out
  local args=(-s -w '\n%{http_code} %{time_total}')
  [[ "$ck" != "-" ]] && args+=(-b "$ck")
  out=$(curl "${args[@]}" "$u")
  local tail="${out##*$'\n'}"
  CODE="${tail%% *}"; SECS="${tail##* }"; BODY="${out%$'\n'*}"
}
expect() { [[ "$CODE" =~ ^($1)$ ]] && pass "$2 (HTTP $CODE, ${SECS}s)" || fail "$2 — HTTP $CODE: $(echo "$BODY" | head -c 200)"; }
login() {
  U="$2" P="$3" jq -n '{username:env.U,password:env.P}' \
    | curl -s -o /dev/null -w '%{http_code}' -c "$1" -X POST "$BFF_URL/api/auth/login" \
        -H 'Content-Type: application/json' -d @-
}
need_login() { [[ "$(login "$1" "$2" "$3")" == "200" ]] || { echo "ERROR: login $2 gagal" >&2; exit 1; }; }
jqv() { echo "$BODY" | jq -r "$1"; }
near() { python3 -c 'import sys; a,b,t=map(float,sys.argv[1:]); sys.exit(0 if abs(a-b)<=t else 1)' "$1" "$2" "${3:-0.01}"; }
le() { python3 -c 'import sys; sys.exit(0 if float(sys.argv[1])<=float(sys.argv[2]) else 1)' "$1" "$2"; }

echo ">>> Login $E2E_USER ke $BFF_URL (periode $E2E_BEGIN s/d $E2E_END)"
need_login "$CK" "$E2E_USER" "$E2E_PASSWORD"
req "$CK" "$BFF_URL/api/auth/me"
BR=$(jqv '.data.user.primary_branch // .data.primary_branch // empty')
ACCESS=$(jqv '.data.user.branch_access // .data.branch_access // "single"')
[[ -n "$BR" ]] || { echo "ERROR: primary_branch user tidak diketahui" >&2; exit 1; }
echo "    primary_branch=$BR branch_access=$ACCESS"
P="begin=$E2E_BEGIN&end=$E2E_END&branch=$BR"

# ── 1. RBAC ──────────────────────────────────────────────────────────────────
echo; echo "== 1. RBAC"
req - "$GL/summary?$P"; expect 401 "summary tanpa sesi → 401"
if [[ "$ACCESS" != "all" ]]; then
  OTHER="begin=$E2E_BEGIN&end=$E2E_END&branch=ZZZ"
  for url in "$GL/summary?$OTHER" "$GL/detail?$OTHER&account=1" "$GL/export.xlsx?$OTHER" "$GL/export.csv?$OTHER"; do
    name="${url#"$GL"/}"; name="${name%%\?*}"
    req "$CK" "$url"; expect 403 "$name cabang lain → 403"
    [[ "$(jqv '.error.code // empty')" == "BRANCH_DENIED" ]] && pass "kode BRANCH_DENIED" || fail "kode bukan BRANCH_DENIED"
  done
else skip "user all-branch: uji BRANCH_DENIED butuh user single-branch"; fi

# ── 2. Ringkasan ─────────────────────────────────────────────────────────────
echo; echo "== 2. Ringkasan 1 tahun"
req "$CK" "$GL/summary?$P"; expect 200 "summary"
echo "$BODY" > "$TMP/summary.json"
N_ACC=$(jqv '.data.accounts | length')
SUM_ROWS=$(jqv '[.data.accounts[].row_count] | add // 0')
TOT_ROWS=$(jqv '.data.totals.row_count')
TOT_D=$(jqv '.data.totals.total_debit'); TOT_C=$(jqv '.data.totals.total_credit')
[[ "$N_ACC" -gt 0 ]] && pass "$N_ACC akun" || fail "ringkasan kosong"
[[ "$SUM_ROWS" == "$TOT_ROWS" ]] && pass "Σ row_count = totals.row_count = $TOT_ROWS" || fail "Σ row_count $SUM_ROWS ≠ $TOT_ROWS"
[[ "$(jqv '.data.totals.account_count')" == "$N_ACC" ]] && pass "account_count = $N_ACC" || fail "account_count ≠ jumlah akun"
near "$(jqv '[.data.accounts[].total_debit] | add // 0')" "$TOT_D" 0.05 && pass "Σ debet = totals" || fail "Σ debet ≠ totals"
[[ "$(jqv '.data.begin')" == "$E2E_BEGIN" && "$(jqv '.data.consolidated')" == "false" ]] \
  && pass "begin ISO & consolidated=false" || fail "begin/consolidated salah"
BAD=$(jqv '[.data.accounts[] | select(((.opening_balance + .net) - .closing_balance) | fabs > 0.01)] | length')
[[ "$BAD" == "0" ]] && pass "closing = opening + net semua akun" || fail "$BAD akun closing ≠ opening + net"
req "$CK" "$GL/summary?$P&include_idle=false"; expect 200 "summary include_idle=false"
[[ "$(jqv '[.data.accounts[] | select(.row_count == 0)] | length')" == "0" ]] \
  && pass "tanpa akun idle" || fail "akun idle masih muncul"

# ── 3. Detail akun terbesar ──────────────────────────────────────────────────
echo; echo "== 3. Detail berpaging"
ACC=$(jq -r '.data.accounts | max_by(.row_count) | .account_code' "$TMP/summary.json")
ACC_ROWS=$(jq -r --arg a "$ACC" '.data.accounts[] | select(.account_code==$a) | .row_count' "$TMP/summary.json")
OPEN=$(jq -r --arg a "$ACC" '.data.accounts[] | select(.account_code==$a) | .opening_balance' "$TMP/summary.json")
CLOSE=$(jq -r --arg a "$ACC" '.data.accounts[] | select(.account_code==$a) | .closing_balance' "$TMP/summary.json")
echo "    akun $ACC ($ACC_ROWS baris)"
PS=100
req "$CK" "$GL/detail?$P&account=$ACC&page=1&page_size=$PS"; expect 200 "detail halaman 1"
le "$SECS" "$MAX_SEC" && pass "halaman 1 ${SECS}s ≤ ${MAX_SEC}s" || fail "halaman 1 ${SECS}s > ${MAX_SEC}s"
[[ "$(jqv '.data.total')" == "$ACC_ROWS" ]] && pass "total = row_count ($ACC_ROWS)" || fail "total $(jqv '.data.total') ≠ $ACC_ROWS"
near "$(jqv '.data.page_opening_balance')" "$OPEN" && pass "saldo awal halaman 1 = saldo awal akun" || fail "saldo awal halaman 1 ≠ saldo awal"
near "$(jqv '.data.account.closing_balance')" "$CLOSE" && pass "objek akun = item ringkasan" || fail "objek akun ≠ ringkasan"
LAST1=$(jqv '.data.rows[-1].running_balance // empty')
ATYPE=$(jqv '.data.account.account_type')
FIRST_OK=$(echo "$BODY" | jq --arg t "$ATYPE" '.data.rows[0] as $r | (.data.page_opening_balance
  + (if ($t=="A" or $t=="X") then $r.debit-$r.credit else $r.credit-$r.debit end) - $r.running_balance) | fabs < 0.01')
[[ "$FIRST_OK" == "true" ]] && pass "saldo berjalan baris 1 = saldo awal halaman + net" || fail "saldo berjalan baris 1 salah"
if [[ "$ACC_ROWS" -gt "$PS" ]]; then
  req "$CK" "$GL/detail?$P&account=$ACC&page=2&page_size=$PS"; expect 200 "detail halaman 2"
  near "$(jqv '.data.page_opening_balance')" "$LAST1" && pass "kontinuitas: saldo awal hal. 2 = saldo akhir hal. 1" \
    || fail "saldo awal hal. 2 ≠ saldo akhir hal. 1"
fi
LASTP=$(( (ACC_ROWS + PS - 1) / PS )); [[ "$LASTP" -lt 1 ]] && LASTP=1
req "$CK" "$GL/detail?$P&account=$ACC&page=$LASTP&page_size=$PS"; expect 200 "detail halaman terakhir ($LASTP)"
le "$SECS" "$MAX_SEC" && pass "halaman terakhir ${SECS}s ≤ ${MAX_SEC}s" || fail "halaman terakhir ${SECS}s > ${MAX_SEC}s"
near "$(jqv '.data.rows[-1].running_balance // .data.page_opening_balance')" "$CLOSE" \
  && pass "saldo berjalan terakhir = saldo akhir" || fail "saldo berjalan terakhir ≠ saldo akhir ($CLOSE)"
MONTH="${E2E_BEGIN:0:7}"
req "$CK" "$GL/detail?$P&account=$ACC&month=$MONTH&page_size=25"; expect 200 "detail filter month=$MONTH"
for bad in "page_size=10" "page=0" "month=13-2026"; do
  req "$CK" "$GL/detail?$P&account=$ACC&$bad"; expect 422 "detail $bad → 422"
  [[ "$(jqv '.error.code // empty')" == "INVALID_PARAM" ]] && pass "INVALID_PARAM" || fail "kode bukan INVALID_PARAM"
done
req "$CK" "$GL/detail?$P"; expect 422 "detail tanpa account → 422"
req "$CK" "$GL/summary?begin=$E2E_END&end=$E2E_BEGIN&branch=$BR"
[[ "$E2E_BEGIN" == "$E2E_END" ]] && skip "begin = end" || expect 422 "summary begin > end → 422"

# ── 4. Export CSV detail lengkap ─────────────────────────────────────────────
echo; echo "== 4. Export CSV"
H="$TMP/csv.h"
CODE=$(curl -s -b "$CK" -D "$H" -o "$TMP/gl.csv" -w '%{http_code} %{time_total} %{size_download}' "$GL/export.csv?$P")
read -r CODE SECS SIZE <<<"$CODE"
[[ "$CODE" == 200 ]] && pass "export.csv (${SECS}s, $SIZE byte)" || fail "export.csv HTTP $CODE: $(head -c 200 "$TMP/gl.csv")"
grep -qi '^content-type: text/csv' "$H" && pass "content-type text/csv" || fail "content-type bukan text/csv"
grep -qiE "^content-disposition: attachment; filename=\"bukubesar-$BR-${E2E_BEGIN//-/}-${E2E_END//-/}\.csv\"" "$H" \
  && pass "nama file csv" || fail "nama file csv: $(grep -i '^content-disposition' "$H")"
read -r N D C BOM < <(python3 - "$TMP/gl.csv" <<'PY'
import csv, sys
raw = open(sys.argv[1], "rb").read(3)
n = d = c = 0
with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
    r = csv.reader(f, delimiter=";"); next(r, None)
    for row in r:
        n += 1; d += float(row[7]); c += float(row[8])
print(n, f"{d:.2f}", f"{c:.2f}", int(raw == b"\xef\xbb\xbf"))
PY
)
[[ "$BOM" == 1 ]] && pass "UTF-8 BOM" || fail "tanpa BOM"
[[ "$N" == "$TOT_ROWS" ]] && pass "baris CSV = Σ row_count ($N)" || fail "baris CSV $N ≠ Σ row_count $TOT_ROWS"
near "$D" "$TOT_D" 0.05 && pass "Σ debet CSV = ringkasan" || fail "Σ debet CSV $D ≠ $TOT_D"
near "$C" "$TOT_C" 0.05 && pass "Σ kredit CSV = ringkasan" || fail "Σ kredit CSV $C ≠ $TOT_C"

# ── 5. Export xlsx ───────────────────────────────────────────────────────────
echo; echo "== 5. Export xlsx"
xlsx() { # xlsx <query> <suffix-regex> <label>
  local h="$TMP/x.h" out
  out=$(curl -s -b "$CK" -D "$h" -o "$TMP/gl.xlsx" -w '%{http_code} %{time_total} %{size_download}' "$GL/export.xlsx?$1")
  read -r CODE SECS SIZE <<<"$out"
  [[ "$CODE" == 200 && "$(head -c 2 "$TMP/gl.xlsx")" == "PK" ]] && pass "$3 (${SECS}s, $SIZE byte)" || fail "$3 HTTP $CODE"
  grep -qiE "^content-disposition: attachment; filename=\"bukubesar-$BR-${E2E_BEGIN//-/}-${E2E_END//-/}$2\.xlsx\"" "$h" \
    && pass "nama file $3" || fail "nama file $3: $(grep -i '^content-disposition' "$h")"
}
xlsx "$P&scope=summary" "-ringkasan" "xlsx ringkasan"
xlsx "$P&scope=detail&account=$ACC" "-$ACC" "xlsx detail akun $ACC"
if [[ "${E2E_XLSX_FULL:-0}" == 1 ]]; then xlsx "$P" "" "xlsx detail lengkap"
else skip "xlsx detail lengkap (set E2E_XLSX_FULL=1)"; fi

# ── 6. Konsolidasi (user all-branch) ─────────────────────────────────────────
echo; echo "== 6. Konsolidasi"
if [[ -n "$E2E_ALL_USER" && -n "$E2E_ALL_PASSWORD" ]]; then
  need_login "$CK_A" "$E2E_ALL_USER" "$E2E_ALL_PASSWORD"
  req "$CK_A" "$GL/summary?begin=$E2E_BEGIN&end=$E2E_END"; expect 200 "summary konsolidasi"
  [[ "$(jqv '.data.consolidated')" == "true" ]] && pass "consolidated=true" || fail "consolidated bukan true"
else skip "E2E_ALL_USER/E2E_ALL_PASSWORD kosong"; fi

echo; echo "Hasil: PASS=$PASS FAIL=$FAIL SKIP=$SKIP"
[[ "$FAIL" == 0 ]]
