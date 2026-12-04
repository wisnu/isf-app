"""Gating & audit master parameter fundraising (Kantor Wilayah, Bidang Pekerjaan).

Tulis hanya role dengan aksi tambah/edit/hapus (ADM); PHP/SPVPHP/SPVADM view saja.
"""

from __future__ import annotations

import httpx
import pytest

from app.modules.fundraising import parameter as param_mod

WORK_AREAS = "/api/fundraising/parameter/work-areas"
FIELD_OF_WORK = "/api/fundraising/parameter/field-of-work"
WA_KEY = "fundraising.parameter.work-area"
FW_KEY = "fundraising.parameter.field-of-work"


def _login_as(client, mock_identity, username: str, password: str, role_id: str) -> None:
    mock_identity.set_profile(username, roles=[{"role_id": role_id, "role_name": role_id}])
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


@pytest.fixture
def downstream(monkeypatch):
    calls: list[tuple] = []

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        return httpx.Response(200, json={"data": {"rows": []}, "meta": {"request_id": "x"}})

    async def fake_post(path, *, json_body, method="POST", params=None):
        calls.append((method, path, json_body))
        status = 201 if method == "POST" else 200
        return httpx.Response(
            status, json={"data": {"work_area_id": 7, "field_of_work_id": 7, "name": json_body.get("name")}, "meta": {"request_id": "x"}}
        )

    monkeypatch.setattr(param_mod, "get_api_python", fake_get)
    monkeypatch.setattr(param_mod, "post_api_python", fake_post)
    return calls


@pytest.mark.parametrize("path", [WORK_AREAS, FIELD_OF_WORK])
def test_requires_auth(client, path):
    assert client.get(path).status_code == 401
    assert client.post(path, json={"name": "X"}).status_code == 401


@pytest.mark.parametrize("path,key", [(WORK_AREAS, WA_KEY), (FIELD_OF_WORK, FW_KEY)])
def test_view_only_role_can_read_but_not_write(client, mock_identity, grant_menus, downstream, path, key):
    grant_menus("PHP", key)  # hanya view
    _login_as(client, mock_identity, "php.user", "php12345", "PHP")
    assert client.get(path).status_code == 200
    for method in ("post", "put", "delete"):
        url = path if method == "post" else f"{path}/7"
        kwargs = {} if method == "delete" else {"json": {"name": "X"}}
        r = getattr(client, method)(url, **kwargs)
        assert r.status_code == 403, (method, r.text)
        assert r.json()["error"]["code"] == "MENU_DENIED"
    assert [c[0] for c in downstream] == ["GET"]  # tulis tidak diteruskan ke api-python


def test_role_without_menu_denied(client, mock_identity, grant_menus, downstream):
    grant_menus("KEU", "dashboard.overview")
    _login_as(client, mock_identity, "keu.user", "keu12345", "KEU")
    assert client.get(WORK_AREAS).status_code == 403


def test_adm_crud_proxied_without_branch_injection(client, mock_identity, grant_menus, downstream):
    grant_menus("ADM", WA_KEY, actions=("view", "tambah", "edit", "hapus"))
    _login_as(client, mock_identity, "adm.user", "adm12345", "ADM")
    assert client.post(WORK_AREAS, json={"name": "Wilayah Baru"}).status_code == 201
    assert client.put(f"{WORK_AREAS}/7", json={"name": "Wilayah Ubah"}).status_code == 200
    assert client.delete(f"{WORK_AREAS}/7").status_code == 200
    methods = [(c[0], c[1]) for c in downstream]
    assert methods == [
        ("POST", "/api/fundraising/parameter/work-areas"),
        ("PUT", "/api/fundraising/parameter/work-areas/7"),
        ("DELETE", "/api/fundraising/parameter/work-areas/7"),
    ]
    # master global: body tidak disisipi branch_code
    assert "branch_code" not in downstream[0][2]
