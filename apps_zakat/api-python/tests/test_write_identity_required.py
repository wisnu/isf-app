"""S7 — jalur TULIS api-python tanpa identitas user → 400 VALIDATION_ERROR.

Dulu identitas kosong jatuh ke 'SYSTEM'. Semua cek terjadi sebelum akses DB."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.finance.transaction.receivable import posting
from app.modules.finance.transaction.receivable import service as receivable_service
from app.shared.actor import MissingIdentityError, require_actor


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def _assert_400(resp, field: str) -> None:
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert field in body["error"]["message"]


def test_require_actor():
    assert require_actor("  HADI ") == "HADI"
    for empty in (None, "", "   "):
        with pytest.raises(MissingIdentityError):
            require_actor(empty, "inputer_id")


_AMIL_ITEM = {"account_code": "430101", "account_name": "x", "amount": 1000}
_WRITE_CASES = [
    # (method, path, body, field)
    ("post", "/api/appadmin/roles", {"role_id": "R1", "role_name": "R"}, "created_by"),
    ("put", "/api/appadmin/roles/R1", {"role_name": "R"}, "updated_by"),
    ("patch", "/api/appadmin/roles/R1/status", {"status": "active"}, "updated_by"),
    ("post", "/api/appadmin/users", {
        "user_id": "U1", "display_name": "U", "password_hash": "h", "primary_branch": "001",
    }, "created_by"),
    ("put", "/api/appadmin/users/U1", {"display_name": "U", "primary_branch": "001"}, "updated_by"),
    ("patch", "/api/appadmin/users/U1/status", {"status": "active"}, "updated_by"),
    ("put", "/api/appadmin/users/U1/roles", {"roles": []}, "updated_by"),
    ("put", "/api/appadmin/users/U1/profile", {
        "display_name": "U", "primary_branch": "001", "roles": [],
    }, "updated_by"),
    ("put", "/api/appadmin/users/U1/branches", {"branches": []}, "updated_by"),
    ("put", "/api/appadmin/users/U1/limits", {"limits": []}, "updated_by"),
    ("post", "/api/appadmin/branches", {
        "branch_code": "999", "branch_name": "X", "branch_type": "C",
    }, "user_input"),
    ("post", "/api/finance/transaction/amil-income/save-and-submit", {
        "actual_date": "2026-12-01", "payment_type": "B", "items": [_AMIL_ITEM],
    }, "inputer_id"),
    ("post", "/api/finance/transaction/amil-expense/save-and-submit", {
        "actual_date": "2026-12-01", "payment_type": "B", "items": [_AMIL_ITEM],
    }, "inputer_id"),
    ("post", "/api/transaction/receivable", {
        "debtor_id": 1, "actual_date": "2026-12-01", "transaction_type": "P",
        "channel_type": "G", "gl_account_code": "110101", "amount": "1000",
    }, "inputer_id"),
]


@pytest.mark.parametrize("method,path,body,field", _WRITE_CASES)
@pytest.mark.parametrize("blank", [None, "", "   "])
def test_write_without_identity_is_400(client, method, path, body, field, blank):
    payload = dict(body)
    if blank is not None:
        payload[field] = blank
    with patch(
        "app.modules.finance.monitoring.authorization.service.save_and_submit",
        new=AsyncMock(side_effect=AssertionError("tidak boleh sampai otorisasi")),
    ):
        resp = getattr(client, method)(path, json=payload)
    _assert_400(resp, field)


def test_general_transaction_without_identity_is_400(client):
    items = [
        {"item_type": "G", "account_code": "110101", "account_name": "x", "mutation_type": "D", "amount": 1000},
        {"item_type": "G", "account_code": "410101", "account_name": "x", "mutation_type": "C", "amount": 1000},
    ]
    with patch(
        "app.modules.finance.monitoring.authorization.service.save_and_submit",
        new=AsyncMock(side_effect=AssertionError("tidak boleh sampai otorisasi")),
    ):
        resp = client.post(
            "/api/transaction/general",
            json={"actual_date": "2026-12-01", "description": "x", "items": items},
        )
    _assert_400(resp, "inputer_id")


@pytest.mark.asyncio
async def test_receivable_dispatcher_without_identity_raises():
    with pytest.raises(MissingIdentityError):
        await receivable_service.create_from_payload({"debtor_id": "1"}, "", "001")


@pytest.mark.asyncio
async def test_receivable_posting_without_identity_raises():
    with pytest.raises(MissingIdentityError):
        await posting.get_or_create_daily_batch(None, "2026-12-01", "", "001")
    payload = {
        "transaction_type": "P", "channel_type": "G", "gl_account_code": "110101",
        "amount": 1000, "debtor_id": 1, "actual_date": "2026-12-01",
    }
    with pytest.raises(MissingIdentityError):
        await posting.post_receivable(None, payload, "  ", "001")
