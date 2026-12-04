"""Dashboard summary: BFF `/api/finance/dashboard/summary` → report-api (tenant dari session)."""

from __future__ import annotations

import httpx
import pytest

from app.modules.finance import dashboard as dashboard_mod

SUMMARY = "/api/finance/dashboard/summary"


def _login_as(client, mock_identity, username: str, password: str, role_id: str) -> None:
    mock_identity.set_profile(username, roles=[{"id_peran": role_id, "nama_peran": role_id}])
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


@pytest.fixture
def report_calls(monkeypatch):
    calls = []

    async def fake_get_report_api(path, params=None):
        calls.append((path, params))
        return httpx.Response(
            200,
            json={"data": {"tenant_id": (params or {}).get("tenant_id")}, "meta": {"request_id": "x"}},
        )

    monkeypatch.setattr(dashboard_mod, "get_report_api", fake_get_report_api)
    return calls


def test_dashboard_summary_requires_auth(client):
    assert client.get(SUMMARY).status_code == 401


def test_dashboard_summary_proxies_with_active_tenant(client, mock_identity, grant_menus, report_calls):
    grant_menus("ADM", "dashboard.overview")
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    response = client.get(SUMMARY, params={"tenant_id": "perusahaan_b"})  # param client diabaikan
    assert response.status_code == 200
    assert response.json()["data"]["tenant_id"] == "perusahaan_a"
    assert report_calls == [("/api/finance/dashboard/summary", {"tenant_id": "perusahaan_a"})]


def test_dashboard_summary_denied_without_overview_menu(client, mock_identity, grant_menus, report_calls):
    grant_menus("KEU", "finance.coa")
    _login_as(client, mock_identity, "finance.a", "finance123", "KEU")
    response = client.get(SUMMARY)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"
    assert report_calls == []


@pytest.mark.parametrize(
    "path, granted",
    [
        ("/api/finance/dashboard/finance/kpis", "dashboard.distribution"),
        ("/api/finance/dashboard/fund-distribution/kpis", "dashboard.overview"),
        ("/api/finance/dashboard/consolidated/kpis", "dashboard.overview"),
    ],
)
def test_dashboard_widgets_denied_without_their_menu(
    client, mock_identity, grant_menus, report_calls, path, granted
):
    grant_menus("KEU", granted)
    _login_as(client, mock_identity, "finance.a", "finance123", "KEU")
    response = client.get(path)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"
    assert report_calls == []
