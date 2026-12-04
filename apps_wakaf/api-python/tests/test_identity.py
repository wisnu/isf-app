"""Identity profile (appadmin.identity) — roles/branches dari enterprise.*, menu+aksi dari isf_auth."""

import pytest
from fastapi.testclient import TestClient

from app import main as api_main
from app.modules.appadmin.identity import service as identity_service
from app.modules.appadmin.identity.schema import ProfileResponse


class _FakeDB:
    """In-memory stand-in for asyncpg helpers. Routes by query substring."""

    def __init__(self, *, user=None, roles=None, branches=None, menus=None):
        self.user = user
        self.roles = roles or []
        self.branches = branches or []
        self.menus = menus or []
        self.isf_auth_calls: list[tuple] = []

    async def fetch_one(self, query, *args):
        if "FROM enterprise.userapp" in query:
            return self.user
        raise AssertionError(f"unexpected fetch_one: {query!r}")

    async def fetch_all(self, query, *args):
        if "FROM enterprise.listperanuser" in query:
            return self.roles
        if "FROM enterprise.listcabangdiizinkan" in query:
            return self.branches
        raise AssertionError(f"unexpected fetch_all: {query!r}")

    async def fetch_all_isf_auth(self, query, *args):
        if "FROM isf_auth.role_menu_permission" in query:
            self.isf_auth_calls.append(args)
            return self.menus
        raise AssertionError(f"unexpected fetch_all_isf_auth: {query!r}")


@pytest.fixture
def patch_db(monkeypatch):
    def _patch(fake: _FakeDB) -> _FakeDB:
        monkeypatch.setattr(identity_service, "fetch_one", fake.fetch_one)
        monkeypatch.setattr(identity_service, "fetch_all", fake.fetch_all)
        monkeypatch.setattr(identity_service, "fetch_all_isf_auth", fake.fetch_all_isf_auth)
        return fake
    return _patch


@pytest.mark.asyncio
async def test_profile_unknown_user_returns_none(patch_db):
    patch_db(_FakeDB(user=None))
    result = await identity_service.get_profile("GHOST")
    assert result is None


@pytest.mark.asyncio
async def test_profile_user_no_roles_skips_menu_lookup(patch_db):
    fake = patch_db(_FakeDB(
        user={"id_user": "U1", "status_profil": "A", "kode_cabang": "CB01"},
    ))
    result = await identity_service.get_profile("U1")
    assert isinstance(result, ProfileResponse)
    assert result.user_id == "U1"
    assert result.status == "active"
    assert result.roles == []
    assert result.menus == []
    assert fake.isf_auth_calls == []


@pytest.mark.asyncio
async def test_profile_normal_user_returns_menus_with_actions(patch_db):
    fake = patch_db(_FakeDB(
        user={"id_user": "U1", "status_profil": "A", "kode_cabang": "CB01"},
        roles=[
            {"id_peran": "FINANCE_HEAD", "nama_peran": "Finance Head", "level_peranuser": 9},
        ],
        branches=[{"kode_cabang": "CB01"}, {"kode_cabang": "CB02"}],
        menus=[
            {"menu_key": "dashboard.overview", "actions": ["lihat"]},
            {"menu_key": "finance.master.coa", "actions": ["edit", "lihat"]},
        ],
    ))
    result = await identity_service.get_profile("U1")
    assert result is not None
    assert [r.id_peran for r in result.roles] == ["FINANCE_HEAD"]
    assert result.roles[0].level == 9
    assert result.menus == [
        {"menu_key": "dashboard.overview", "actions": ["lihat"]},
        {"menu_key": "finance.master.coa", "actions": ["edit", "lihat"]},
    ]
    # Menu dicari untuk semua role user sekaligus.
    assert fake.isf_auth_calls == [(["FINANCE_HEAD"],)]


@pytest.mark.asyncio
async def test_profile_marks_primary_branch_from_userapp(patch_db):
    patch_db(_FakeDB(
        user={"id_user": "U1", "status_profil": "A", "kode_cabang": "CB02"},
        branches=[{"kode_cabang": "CB01"}, {"kode_cabang": "CB02"}],
    ))
    result = await identity_service.get_profile("U1")
    primary = [b for b in result.branches if b.is_primary]
    assert len(primary) == 1
    assert primary[0].kode_cabang == "CB02"
    assert result.primary_branch == "CB02"


@pytest.mark.asyncio
@pytest.mark.parametrize("tipe, expected", [("S", "all"), ("T", "single"), (None, "single")])
async def test_profile_branch_access_from_tipe_akses_cabang(patch_db, tipe, expected):
    patch_db(_FakeDB(
        user={"id_user": "U1", "status_profil": "A", "kode_cabang": "CB01", "tipe_akses_cabang": tipe},
    ))
    result = await identity_service.get_profile("U1")
    assert result.branch_access == expected


@pytest.mark.asyncio
async def test_profile_inactive_status_marked_inactive(patch_db):
    patch_db(_FakeDB(
        user={"id_user": "U1", "status_profil": "N", "kode_cabang": "CB01"},
    ))
    result = await identity_service.get_profile("U1")
    assert result.status == "inactive"


def test_router_unknown_user_returns_404(monkeypatch):
    async def fake_get_profile(user_id: str):
        return None
    monkeypatch.setattr("app.modules.appadmin.identity.router.get_profile", fake_get_profile)
    client = TestClient(api_main.app)
    response = client.get("/api/identity/GHOST/profile")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "USER_NOT_FOUND"


def test_router_normal_user_returns_envelope(monkeypatch):
    async def fake_get_profile(user_id: str):
        return ProfileResponse(
            user_id=user_id, status="active",
            roles=[], branches=[],
            menus=[{"menu_key": "dashboard.overview", "actions": ["lihat"]}],
        )
    monkeypatch.setattr("app.modules.appadmin.identity.router.get_profile", fake_get_profile)
    client = TestClient(api_main.app)
    response = client.get("/api/identity/U1/profile")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["user_id"] == "U1"
    assert body["data"]["menus"] == [{"menu_key": "dashboard.overview", "actions": ["lihat"]}]
    assert "request_id" in body["meta"]
