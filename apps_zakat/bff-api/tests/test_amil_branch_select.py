"""Pemilih cabang form amil (income/expense) — tanpa Postgres / api-python.

- `GET .../lookup/branches`: all-access → semua cabang; single → hanya primary_branch.
- `POST .../save-and-submit`: `branch_code` di body diteruskan lewat `resolve_branch`
  (all-access → cabang diminta / primary_branch; single → beda cabang = 403 tanpa downstream).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}

B = "/api/finance/transaction"
KINDS = ("amil-income", "amil-expense")

_BRANCHES = {
    "data": {"data": [
        {"branch_code": "001", "branch_name": "Pusat"},
        {"branch_code": "007", "branch_name": "Tujuh"},
        {"branch_code": "009", "branch_name": "Sembilan"},
    ]},
    "meta": {},
}


def _get_branches(session, kind):
    mock = AsyncMock(return_value=httpx.Response(200, json=_BRANCHES))
    with patch("app.modules.finance.transaction.get_api_python", new=mock), \
            patch("app.services.auth.menus_allow", return_value=True):
        r = _full_client([], session).get(f"{B}/{kind}/lookup/branches")
    return r, mock


@pytest.mark.parametrize("kind", KINDS)
def test_branches_all_access_gets_every_branch(kind):
    r, mock = _get_branches(_ALL, kind)
    assert r.status_code == 200, r.text
    assert [b["branch_code"] for b in r.json()["data"]["data"]] == ["001", "007", "009"]
    assert mock.await_args.args[0] == "/api/finance/master/bank/lookup/branches"


@pytest.mark.parametrize("kind", KINDS)
def test_branches_single_only_primary(kind):
    r, _ = _get_branches(_SINGLE, kind)
    assert r.status_code == 200, r.text
    assert [b["branch_code"] for b in r.json()["data"]["data"]] == ["001"]


@pytest.mark.parametrize("kind", KINDS)
def test_branches_requires_menu(kind):
    mock = AsyncMock(return_value=httpx.Response(200, json=_BRANCHES))
    with patch("app.modules.finance.transaction.get_api_python", new=mock):
        r = _full_client([{"menu_key": "finance.coa", "actions": ["view"]}], _ALL).get(
            f"{B}/{kind}/lookup/branches"
        )
    assert r.status_code == 403
    mock.assert_not_called()


def _post_create(session, kind, body):
    sent: list[dict] = []

    async def _post(self, url, *args, **kwargs):
        sent.append(kwargs.get("json") or {})
        return httpx.Response(200, json={"data": {"transaction_no": "X", "status": "PENDING"}, "meta": {}})

    with patch("httpx.AsyncClient.post", new=_post), \
            patch("app.services.auth.menus_allow", return_value=True):
        r = _full_client([], session).post(f"{B}/{kind}/save-and-submit", json=body)
    return r, sent


@pytest.mark.parametrize("kind", KINDS)
def test_create_all_access_uses_requested_branch(kind):
    r, sent = _post_create(_ALL, kind, {"branch_code": "009", "items": []})
    assert r.status_code == 200, r.text
    assert sent[0]["branch_code"] == "009"
    assert sent[0]["inputer_id"] == "U2"

    r, sent = _post_create(_ALL, kind, {"items": []})
    assert r.status_code == 200, r.text
    assert sent[0]["branch_code"] == "007"  # default primary_branch


@pytest.mark.parametrize("kind", KINDS)
def test_create_single_locked(kind):
    r, sent = _post_create(_SINGLE, kind, {"branch_code": "001", "items": []})
    assert r.status_code == 200, r.text
    assert sent[0]["branch_code"] == "001"

    r, sent = _post_create(_SINGLE, kind, {"branch_code": "009", "items": []})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert sent == []
