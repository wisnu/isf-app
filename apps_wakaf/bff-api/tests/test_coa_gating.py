"""Gating menu `finance.coa` pada endpoint COA (`/api/finance/master/coa/*`).

Menu+aksi dibaca live dari `isf_auth.role_menu_permission` untuk role di session
(bukan dari daftar menu profil identity).
"""

from __future__ import annotations

import httpx

from app.modules.finance import master as master_mod

ACCOUNTS = "/api/finance/master/coa/accounts"


def _login_as(client, mock_identity, username: str, password: str, role_id: str) -> None:
    mock_identity.set_profile(username, roles=[{"id_peran": role_id, "nama_peran": role_id}])
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def test_coa_accounts_requires_auth(client):
    assert client.get(ACCOUNTS).status_code == 401


def test_coa_accounts_denied_when_role_lacks_menu(client, mock_identity, grant_menus):
    grant_menus("KEU", "dashboard.overview")  # tanpa finance.coa
    _login_as(client, mock_identity, "finance.a", "finance123", "KEU")
    response = client.get(ACCOUNTS)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"


def test_coa_accounts_xlsx_denied_when_role_lacks_menu(client, mock_identity, grant_menus):
    grant_menus("KEU", "dashboard.overview")
    _login_as(client, mock_identity, "finance.a", "finance123", "KEU")
    response = client.get(f"{ACCOUNTS}.xlsx")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"


def test_coa_accounts_allowed_when_role_has_menu(client, mock_identity, grant_menus, monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return httpx.Response(200, json={"data": [], "meta": {"request_id": "x"}})

    monkeypatch.setattr(master_mod, "get_api_python", fake_get)
    grant_menus("ADM", "finance.coa")
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    response = client.get(ACCOUNTS, params={"search": "kas"})
    assert response.status_code == 200
    assert calls == [("/api/finance/master/coa/accounts", {"search": "kas", "page": 1, "page_size": 50})]
