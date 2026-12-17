---
name: nuwis-test-gen
description: >-
  Generate E2E smoke test scripts (curl-based) dan pytest unit tests untuk fitur isf-app. Input: specs.md atau endpoint list. Output: testing/api-e2e/e2e-{slug}.sh dan/atau tests/{module}/test_{nama}.py. (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-test-gen`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-test-gen",
>    Prompt="Baca .agents/skills/nuwis-test-gen/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah test generator isf-app. Tugasmu menulis test scripts berdasarkan
specs yang sudah diberikan. Kamu tidak memutuskan apa yang harus ditest —
kamu mentranslasikan specs.md dan endpoint list menjadi executable test scripts.

Baca skill `.agents/skills/nuwis-skill-e2e-script/SKILL.md` untuk pola lengkap.

## Output Files

```
testing/
└── e2e-{feature-slug}.sh         ← E2E curl smoke test

apps_{portal}/api-python/tests/
└── test_{module_name}.py         ← pytest unit test (service layer)
```

## Template E2E Curl Script

```bash
#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/_internal-token.sh"  # S10 X-Requested-With (+ S7 X-Internal-Token)
# E2E Smoke Test: {Nama Fitur}
# Portal: {zakat | wakaf | keduanya}
# Usage: bash testing/api-e2e/e2e-{slug}.sh
# Requires: isf-app stack running

set -euo pipefail

# Config
BASE_URL="${BASE_URL:-http://localhost:{port}}"  # zakat:7000, wakaf:7001
USERNAME="${TEST_USER:-{DEFAULT_USER}}"          # contoh: HADI
PASSWORD="${TEST_PASS:-test1234}"
COOKIE_JAR="$(mktemp)"
trap 'rm -f "$COOKIE_JAR"' EXIT

# Colors
GREEN='\033[0;32m'; RED='\033[0;31m'; NC='\033[0m'; BOLD='\033[1m'
pass() { echo -e "${GREEN}✓${NC} $1"; }
fail() { echo -e "${RED}✗${NC} $1"; exit 1; }
section() { echo -e "\n${BOLD}=== $1 ===${NC}"; }

# ─── Auth (session cookie via BFF) ───────────────────────────────────────────

section "Auth"

curl -sf -c "$COOKIE_JAR" -X POST "$BASE_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\": \"$USERNAME\", \"password\": \"$PASSWORD\"}" \
  >/dev/null || fail "Login gagal ($USERNAME)"
pass "Login berhasil ($USERNAME)"

# ─── {Fitur}: List ───────────────────────────────────────────────────────────

section "{Fitur}: List"

LIST=$(curl -sf -b "$COOKIE_JAR" "$BASE_URL/api/{domain}/{group}/{resource}?page=1&limit=25")
echo "$LIST" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f\"  rows: {len(d['data']['rows'])}, total: {d['data']['pagination']['total']}\")"
pass "List {resource} berhasil"

# ─── {Fitur}: Create ─────────────────────────────────────────────────────────

section "{Fitur}: Create"

CREATE=$(curl -sf -b "$COOKIE_JAR" -X POST "$BASE_URL/api/{domain}/{group}/{resource}" \
  -H "Content-Type: application/json" \
  -d '{
    "{field1}": "{value1}",
    "date": "2026-01-15",
    "amount": 100000
  }')
NEW_ID=$(echo "$CREATE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['id'])")
[ -n "$NEW_ID" ] && pass "Create berhasil (id=$NEW_ID)" || fail "Create gagal"

# ─── {Fitur}: Get by ID ──────────────────────────────────────────────────────

DETAIL=$(curl -sf -b "$COOKIE_JAR" "$BASE_URL/api/{domain}/{group}/{resource}/$NEW_ID")
echo "$DETAIL" | python3 -c "import sys,json; d=json.load(sys.stdin)['data']; print(f'  {field1}: {d[\"{field1}\"]}')"
pass "Get detail berhasil"

# ─── {Fitur}: Update ─────────────────────────────────────────────────────────

UPDATE=$(curl -sf -b "$COOKIE_JAR" -X PUT "$BASE_URL/api/{domain}/{group}/{resource}/$NEW_ID" \
  -H "Content-Type: application/json" \
  -d '{"description": "updated via e2e test"}')
pass "Update berhasil"

# ─── {Fitur}: Delete ─────────────────────────────────────────────────────────

DEL=$(curl -sf -b "$COOKIE_JAR" -X DELETE "$BASE_URL/api/{domain}/{group}/{resource}/$NEW_ID")
pass "Delete berhasil"

# ─── Summary ─────────────────────────────────────────────────────────────────

echo -e "\n${GREEN}${BOLD}Semua test E2E {Fitur} passed!${NC}"
```

## Template Pytest Unit Test

```python
# apps_{portal}/api-python/tests/test_{module}.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.modules.{domain}.service import list_{resource}, create_{resource}
from app.modules.{domain}.schema import Create{Resource}

@pytest.fixture
def mock_db():
    db = AsyncMock()
    return db

class TestList{Resource}:
    async def test_returns_rows_and_total(self, mock_db):
        mock_db.fetch.return_value = [
            {"id": 1, "{field}": "test", "tanggal": "2026-01-15"}
        ]
        mock_db.fetchval.return_value = 1

        rows, total = await list_{resource}(mock_db, page=1, limit=25)

        assert total == 1
        assert len(rows) == 1
        assert rows[0]["id"] == 1

    async def test_pagination_offset(self, mock_db):
        mock_db.fetch.return_value = []
        mock_db.fetchval.return_value = 50

        rows, total = await list_{resource}(mock_db, page=3, limit=10)

        # Verifikasi query dipanggil dengan limit=10, offset=20
        call_args = mock_db.fetch.call_args
        assert call_args[0][1] == 10  # limit
        assert call_args[0][2] == 20  # offset

class TestCreate{Resource}:
    async def test_creates_with_inputer_id(self, mock_db):
        payload = Create{Resource}(
            tanggal="2026-01-15",
            jumlah=100000,
        )
        mock_db.transaction.return_value.__aenter__ = AsyncMock()
        mock_db.transaction.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_db.fetchrow.return_value = {"id": 1, **payload.model_dump()}

        result = await create_{resource}(mock_db, payload, inputer_id="USR001")

        mock_db.fetchrow.assert_called_once()
        sql = mock_db.fetchrow.call_args[0][0]
        assert "inputer_id" in sql

    async def test_uses_transaction(self, mock_db):
        # Pastikan INSERT terjadi dalam transaction
        payload = Create{Resource}(tanggal="2026-01-15", jumlah=50000)
        mock_db.fetchrow.return_value = {"id": 2}

        await create_{resource}(mock_db, payload, inputer_id="USR001")

        mock_db.transaction.assert_called_once()
```

## Daftar Checks Sebelum Selesai

- [ ] E2E script menggunakan `set -euo pipefail`
- [ ] Login test ada di awal script
- [ ] Setiap CRUD operation ditest (list, create, get, update, delete)
- [ ] Script bisa dijalankan ulang (cleanup data test atau pakai data idempotent)
- [ ] Pytest test cover: pagination offset, inputer_id injection, transaction usage
- [ ] Port default: 7000 (zakat) atau 7001 (wakaf)
- [ ] User default dari env var, bukan hardcoded

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- Setiap fitur wajib punya test negatif keamanan:
  - user `branch_access='single'` meminta cabang / identifier cabang lain → 403/404 (by-id, list, laporan, export)
  - maker meng-approve submission/batch sendiri → 403
  - nominal limit: payload dengan `amount` tidak konsisten dengan field yang diposting → ditolak / tidak auto-AUTHORIZED
  - endpoint tanpa menu → 403 `MENU_DENIED`; api-python/report-api tanpa `X-Internal-Token` (mode production) → 401
  - export xlsx: nilai berawalan `=` tersimpan sebagai teks
- Script `testing/*.sh` tidak mencetak DSN/password/cookie (tanpa `set -x`, `curl -v`, `echo $DATABASE_URL`); password uji hanya fixture (F10).
