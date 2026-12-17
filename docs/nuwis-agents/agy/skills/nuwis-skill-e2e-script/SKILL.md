---
name: nuwis-skill-e2e-script
description: >-
  Pola E2E smoke test curl-based isf-app (testing/api-e2e/e2e-{slug}.sh, login, CRUD coverage). Gunakan sebelum menulis atau mengubah script E2E.
---

# Skill: nuwis-skill-e2e-script
## Pola E2E Smoke Test Script untuk isf-app

---

## Overview

E2E scripts di `testing/api-e2e/e2e-{slug}.sh` adalah curl-based smoke tests yang
memvalidasi API end-to-end melalui BFF (bukan langsung ke api-python).

---

## Struktur Script Standar

```bash
#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token dari env)
# E2E Smoke Test: {Nama Fitur}
# Portal: {zakat | wakaf}
# User default: {USERNAME} ({role yang diperlukan})
# Usage: bash testing/api-e2e/e2e-{slug}.sh
#        BASE_URL=http://localhost:7001 bash testing/api-e2e/e2e-{slug}.sh  ← wakaf

set -euo pipefail

# ── Config ───────────────────────────────────────────────────────────────────
BASE_URL="${BASE_URL:-http://localhost:7000}"  # 7000=zakat, 7001=wakaf
USERNAME="${TEST_USER:-HADI}"
PASSWORD="${TEST_PASS:-test1234}"
COOKIE_JAR="$(mktemp)"
trap 'rm -f "$COOKIE_JAR"' EXIT

# ── Utils ─────────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
pass()    { echo -e "  ${GREEN}✓${NC} $1"; }
fail()    { echo -e "  ${RED}✗${NC} $1"; exit 1; }
warn()    { echo -e "  ${YELLOW}⚠${NC} $1"; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }
json()    { python3 -c "import sys,json; print(json.dumps(json.load(sys.stdin), indent=2, ensure_ascii=False))" 2>/dev/null || echo "$1"; }

# ── Auth (session cookie via BFF) ─────────────────────────────────────────────
section "Login"

curl -sf -c "$COOKIE_JAR" -X POST "$BASE_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\": \"$USERNAME\", \"password\": \"$PASSWORD\"}" \
  >/dev/null || fail "Login gagal untuk $USERNAME di $BASE_URL"

pass "Login: $USERNAME"
```

---

## Pola CRUD Test

```bash
# ── List ──────────────────────────────────────────────────────────────────────
section "{Resource}: List"

LIST=$(curl -sf -b "$COOKIE_JAR" "$BASE_URL/api/{domain}/{resource}?page=1&limit=10")
TOTAL=$(echo "$LIST" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['pagination']['total'])")
ROW_COUNT=$(echo "$LIST" | python3 -c "import sys,json; print(len(json.load(sys.stdin)['data']['rows']))")
pass "List OK — total=$TOTAL, rows_returned=$ROW_COUNT"

# ── Create ────────────────────────────────────────────────────────────────────
section "{Resource}: Create"

CREATE=$(curl -sf -b "$COOKIE_JAR" -X POST "$BASE_URL/api/{domain}/{resource}" \
  -H "Content-Type: application/json" \
  -d '{
    "date": "2026-01-15",
    "{field1}": "{value1}",
    "amount": 100000,
    "description": "e2e test - hapus jika perlu"
  }')
NEW_ID=$(echo "$CREATE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['id'])")
[ -n "$NEW_ID" ] && [ "$NEW_ID" != "None" ] \
  && pass "Create OK — id=$NEW_ID" \
  || fail "Create gagal: $(echo $CREATE)"

# ── Get Detail ────────────────────────────────────────────────────────────────
section "{Resource}: Get Detail"

DETAIL=$(curl -sf -b "$COOKIE_JAR" "$BASE_URL/api/{domain}/{resource}/$NEW_ID")
DETAIL_ID=$(echo "$DETAIL" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['id'])")
[ "$DETAIL_ID" = "$NEW_ID" ] && pass "Get detail OK — id=$NEW_ID" || fail "Get detail gagal"

# ── Update ────────────────────────────────────────────────────────────────────
section "{Resource}: Update"

UPDATE=$(curl -sf -b "$COOKIE_JAR" -X PUT "$BASE_URL/api/{domain}/{resource}/$NEW_ID" \
  -H "Content-Type: application/json" \
  -d '{"description": "updated via e2e"}')
pass "Update OK"

# ── Delete ────────────────────────────────────────────────────────────────────
section "{Resource}: Delete"

DEL=$(curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE_URL/api/{domain}/{resource}/$NEW_ID")
pass "Delete OK"

# Verifikasi benar-benar terhapus:
NOT_FOUND=$(curl -s -b "$COOKIE_JAR" -o /dev/null -w "%{http_code}" \
  "$BASE_URL/api/{domain}/{resource}/$NEW_ID")
[ "$NOT_FOUND" = "404" ] && pass "Verified: data tidak ada setelah delete" \
  || warn "Delete mungkin soft-delete (HTTP $NOT_FOUND)"
```

---

## Pola Laporan Test

```bash
# ── Laporan Preview ───────────────────────────────────────────────────────────
section "Laporan: {Nama}"

REPORT=$(curl -sf -b "$COOKIE_JAR" \
  "$BASE_URL/api/finance/report/{name}?begin=2026-01-01&end=2026-01-31")
ROW_COUNT=$(echo "$REPORT" | python3 -c "import sys,json; print(len(json.load(sys.stdin)['data']['rows']))")
pass "Report preview OK — rows=$ROW_COUNT"

# ── Export XLSX ───────────────────────────────────────────────────────────────
section "Report: Export XLSX"

EXPORT_STATUS=$(curl -s -b "$COOKIE_JAR" -o /tmp/report-test.xlsx -w "%{http_code}" \
  "$BASE_URL/api/finance/report/{name}/export.xlsx?begin=2026-01-01&end=2026-01-31")
FILE_SIZE=$(wc -c < /tmp/report-test.xlsx 2>/dev/null || echo 0)

if [ "$EXPORT_STATUS" = "200" ] && [ "$FILE_SIZE" -gt 1000 ]; then
  pass "Export XLSX OK — size=${FILE_SIZE} bytes, saved to /tmp/report-test.xlsx"
else
  fail "Export XLSX gagal — HTTP=$EXPORT_STATUS, size=$FILE_SIZE"
fi
```

---

## Summary Block (wajib di akhir script)

```bash
# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║  Semua E2E tests PASSED ✓           ║${NC}"
echo -e "${GREEN}${BOLD}║  Fitur: {Nama Fitur}                ║${NC}"
echo -e "${GREEN}${BOLD}║  Portal: {portal}                   ║${NC}"
echo -e "${GREEN}${BOLD}╚════════════════════════════════════╝${NC}"
```

---

## Tips

### Negative Security & Otorisasi Checks

Referensi: `testing/api-e2e/e2e-fund-otorisasi.sh`. Tambahkan cek negatif untuk fitur berisiko:
- **Single-branch injection** (`branch_access='single'`): minta `branch=002` atau ID cabang lain → harus `403` / `404`
- **Self-approve / role salah**: maker approve submission sendiri atau approver domain lain (mis. `SPVACC` approve entity `donor_*`) → harus `403`
- **Hold conflict**: submit edit kedua untuk objek yang sudah punya submission `PENDING`/`PROCESSING` → harus `409`
- **Zero secrets (F10)**: JANGAN gunakan `set -x`, `curl -v`, atau `echo $DATABASE_URL` di skrip E2E

### Cleanup Data Test

```bash
# Opsi 1: Hapus di akhir script (jika resource mendukung delete)
trap 'curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE_URL/api/{domain}/{resource}/$NEW_ID" >/dev/null 2>&1 || true; rm -f "$COOKIE_JAR"' EXIT

# Opsi 2: Pakai data idempotent (buat jika tidak ada, update jika ada)
# Opsi 3: Biarkan — tambahkan description "e2e test - safe to delete"
```

### Cek Menu Permission

```bash
# Verifikasi user punya akses menu:
PROFILE=$(curl -sf -b "$COOKIE_JAR" "$BASE_URL/api/auth/me")
MENUS=$(echo "$PROFILE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['menus'])")
echo "Menus: $MENUS"
```

### Port Reference

| Portal | BFF Port | Default user |
|---|---|---|
| Zakat | 7000 | HADI (DIST/SPVDIST, all-branch) |
| Wakaf | 7001 | HADI atau user wakaf setara |
