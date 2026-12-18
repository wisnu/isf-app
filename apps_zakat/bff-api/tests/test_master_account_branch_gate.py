"""Review keamanan 2026-12-18: master rekening (bank/cash_branch/petty_cash).

- Jalur DRAFT mentah `POST /submission/` ditutup (snapshot "sebelum" & validasi cabang hanya lewat save-and-submit).
- `branch_code` top-level vs `payload.branch_code` berbeda → 400 BRANCH_MISMATCH (hanya satu yang divalidasi resolve_branch).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_SUBMITTED = httpx.Response(
    202, json={"data": {"submission_id": 7, "status": "PENDING", "bypassed_auth": False}, "meta": {}}
)
_SINGLE_001 = {"user_id": "RAIS", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
GEN = "/api/finance/monitoring/authorization"
MENUS = {"bank": "finance.bank", "cash_branch": "finance.cash", "petty_cash": "finance.petty_cash"}


def _menus(menu_key: str) -> list[dict]:
    return [{"menu_key": menu_key, "actions": ["view", "tambah", "edit", "hapus"]}]


@pytest.mark.parametrize("entity", sorted(MENUS))
def test_direct_draft_blocked(entity):
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post:
        c = _full_client(_menus(MENUS[entity]), _SINGLE_001)
        body = {"entity_type": entity, "module": "keuangan",
                "payload": {"action": "edit", "account_no": "BC.002.IDR", "branch_code": "001"}}
        r = c.post(f"{GEN}/submission/", json=body)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
        post.assert_not_called()


def test_branch_mismatch_top_level_vs_payload_rejected():
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post:
        c = _full_client(_menus("finance.bank"), _SINGLE_001)
        body = {"entity_type": "bank", "module": "keuangan", "branch_code": "001",
                "payload": {"action": "edit", "account_no": "BANK0007", "branch_code": "002"}}
        r = c.post(f"{GEN}/save-and-submit/", json=body)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "BRANCH_MISMATCH"
        post.assert_not_called()


def test_payload_branch_only_still_validated_and_forwarded():
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post:
        c = _full_client(_menus("finance.bank"), _SINGLE_001)
        body = {"entity_type": "bank", "module": "keuangan",
                "payload": {"action": "edit", "account_no": "BANK0001", "branch_code": "001"}}
        assert c.post(f"{GEN}/save-and-submit/", json=body).status_code == 202
        assert post.await_count == 1
