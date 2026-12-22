"""WebAuthn route tests using test DB and mocked cryptographic verification."""
from types import SimpleNamespace

from app.modules.core import passkey
from tests.test_session_security import _login_cookie

ORIGIN = "http://localhost:5174"
HEADERS = {"Origin": ORIGIN}
CREDENTIAL = {"rawId": "Y3JlZA", "response": {"userHandle": "aGFuZGxl"}}


def test_config_origin_and_options(client, settings):
    assert client.get("/api/auth/passkey/config").json()["data"] == {"enabled": False}
    settings.webauthn_origins = ORIGIN
    assert client.get("/api/auth/passkey/config").json()["data"] == {"enabled": True}
    assert client.post("/api/auth/passkey/login/options", headers={"Origin": "https://invalid.example"}).status_code == 400
    options = client.post("/api/auth/passkey/login/options", headers=HEADERS).json()["data"]
    assert options["userVerification"] == "required"
    assert not options.get("allowCredentials")


def test_registration_and_login(client, settings, monkeypatch):
    settings.webauthn_origins = ORIGIN
    _login_cookie(client)
    response = client.post("/api/auth/passkey/register/options", json={}, headers=HEADERS)
    assert response.status_code == 200
    options = response.json()["data"]
    assert options["authenticatorSelection"]["residentKey"] == "required"
    assert options["authenticatorSelection"]["userVerification"] == "required"
    monkeypatch.setattr(passkey.webauthn, "verify_registration_response", lambda **kwargs: SimpleNamespace(
        credential_id=b"cred", credential_public_key=b"public", sign_count=1,
    ))
    payload = {"credential": CREDENTIAL, "name": "Test key"}
    result = client.post("/api/auth/passkey/register/verify", json=payload, headers=HEADERS)
    assert result.status_code == 200
    item = result.json()["data"]
    assert item["name"] == "Test key"
    assert client.post("/api/auth/passkey/register/verify", json=payload, headers=HEADERS).status_code == 400
    assert client.get("/api/auth/passkeys").json()["data"][0]["id"] == item["id"]
    client.cookies.clear()
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
    assertion = {"rawId": "Y3JlZA", "response": {"userHandle": options["user"]["id"]}}
    monkeypatch.setattr(passkey.webauthn, "verify_authentication_response",
                        lambda **kwargs: SimpleNamespace(new_sign_count=2))
    result = client.post("/api/auth/passkey/login/verify", json={"credential": assertion}, headers=HEADERS)
    assert result.status_code == 200
    assert result.json()["data"]["user"]["username"] == "ADMIN"
    assert client.get("/api/auth/sessions").json()["data"][0]["auth_method"] == "passkey"
    assert client.post("/api/auth/passkey/login/verify", json={"credential": assertion}, headers=HEADERS).status_code == 401
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
    monkeypatch.setattr(passkey.webauthn, "verify_authentication_response",
                        lambda **kwargs: SimpleNamespace(new_sign_count=1))
    assert client.post("/api/auth/passkey/login/verify", json={"credential": assertion}, headers=HEADERS).status_code == 401


def test_stale_registration_requires_password(client, settings, monkeypatch):
    settings.webauthn_origins = ORIGIN
    _login_cookie(client)
    original = passkey.time.time()
    monkeypatch.setattr(passkey.time, "time", lambda: original + 601)
    assert client.post("/api/auth/passkey/register/options", json={}, headers=HEADERS).status_code == 401
    assert client.post("/api/auth/passkey/register/options", json={"password": "admin123"}, headers=HEADERS).status_code == 200


def test_options_not_counted_but_blocked_after_verify_failures(client, settings):
    settings.webauthn_origins = ORIGIN
    for _ in range(settings.login_rate_limit_max + 3):  # IP kantor bersama: opsi tidak membuat terkunci
        assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
    for _ in range(settings.login_rate_limit_max):
        client.post("/api/auth/passkey/login/options", headers=HEADERS)
        bad = client.post("/api/auth/passkey/login/verify", json={"credential": {}}, headers=HEADERS)
        assert bad.status_code == 401
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 429


def test_registration_limit(client, settings):
    from app.shared import db

    settings.webauthn_origins = ORIGIN
    _login_cookie(client)

    async def seed_credentials():
        user = await client.app.state.auth_db.get_user_by_username("ADMIN")
        await db.execute(
            """INSERT INTO isf_auth.webauthn_credential
               (user_id,credential_id,public_key,rp_id,name)
               SELECT $1,convert_to(n::text,'UTF8'),'key'::bytea,'localhost','key'
               FROM generate_series(1,10) n""", user["id"],
        )

    client.portal.call(seed_credentials)
    response = client.post("/api/auth/passkey/register/options", json={}, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PASSKEY_LIMIT"


def test_passkey_admission_requires_active_profile_and_membership(client, settings, mock_identity, monkeypatch):
    from app.shared import db

    settings.webauthn_origins = ORIGIN
    _login_cookie(client)
    options = client.post("/api/auth/passkey/register/options", json={}, headers=HEADERS).json()["data"]
    monkeypatch.setattr(passkey.webauthn, "verify_registration_response", lambda **kwargs: SimpleNamespace(
        credential_id=b"cred", credential_public_key=b"public", sign_count=0,
    ))
    assert client.post("/api/auth/passkey/register/verify", json={"credential": CREDENTIAL}, headers=HEADERS).status_code == 200
    monkeypatch.setattr(passkey.webauthn, "verify_authentication_response",
                        lambda **kwargs: SimpleNamespace(new_sign_count=0))
    assertion = {"rawId": "Y3JlZA", "response": {"userHandle": options["user"]["id"]}}

    def attempt():
        client.cookies.clear()
        assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
        response = client.post("/api/auth/passkey/login/verify", json={"credential": assertion}, headers=HEADERS)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
        assert client.get("/api/auth/me").status_code == 401

    mock_identity.set_profile("ADMIN", status="inactive")
    attempt()
    mock_identity.set_profile("ADMIN")

    async def remove_membership():
        user = await client.app.state.auth_db.get_user_by_username("ADMIN")
        await db.execute("DELETE FROM isf_auth.tenant_memberships WHERE user_id=$1", user["id"])

    client.portal.call(remove_membership)
    attempt()


def test_anonymous_session_creation_limited_per_ip(client, settings, monkeypatch):
    """M1 review #21: endpoint publik tidak boleh membuat baris sesi anonim tanpa batas."""
    from app.services import server_session

    settings.webauthn_origins = ORIGIN
    monkeypatch.setattr(server_session, "ANON_SESSIONS_PER_IP_PER_MINUTE", 3)
    for _ in range(3):
        client.cookies.clear()
        assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 429
    # Sesi anonim yang sudah ada boleh dipakai ulang (tidak membuat baris baru).
    client.cookies.clear()
    monkeypatch.setattr(server_session, "ANON_SESSIONS_PER_IP_PER_MINUTE", 10)
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200
    monkeypatch.setattr(server_session, "ANON_SESSIONS_PER_IP_PER_MINUTE", 0)
    assert client.post("/api/auth/passkey/login/options", headers=HEADERS).status_code == 200


def test_force_logout_revokes_passkeys_and_session_rows(client, settings, monkeypatch):
    """M2/L2 review #21: pemulihan akun (force-logout) mencabut passkey + baris sesi + push."""
    from app.modules.appadmin import admin as admin_mod
    from app.services import auth as auth_mod
    from app.shared import db
    from tests.test_session_security import _as

    target = _login_cookie(client)
    admin = _login_cookie(client, "FINANCE.A", "finance123")

    async def _menus(roles, db_):
        return [{"menu_key": "appadmin.users.edit", "actions": ["edit"]}]

    async def _target_roles(target_user_id):
        return set()

    monkeypatch.setattr(auth_mod, "get_menus_for_roles", _menus)
    monkeypatch.setattr(admin_mod, "_fetch_target_roles", _target_roles)

    async def seed():
        user = await client.app.state.auth_db.get_user_by_username("ADMIN")
        await db.execute(
            """INSERT INTO isf_auth.webauthn_credential (user_id,credential_id,public_key,rp_id,name)
               VALUES ($1,'cred-x'::bytea,'key'::bytea,'localhost','key')""", user["id"],
        )
        await db.execute(
            """INSERT INTO isf_auth.push_subscription(user_id,endpoint,p256dh,auth,session_id)
               SELECT user_id, 'https://fcm.googleapis.com/fcm/send/x' || id, 'k', 'a', id
               FROM isf_auth.user_session WHERE user_id=$1""", user["id"],
        )
        return user["id"]

    user_id = client.portal.call(seed)
    assert _as(client, admin).post("/api/appadmin/users/admin/force-logout").status_code == 200

    async def counts():
        return [await db.fetch_one(q, user_id) for q in (
            "SELECT COUNT(*) AS n FROM isf_auth.webauthn_credential WHERE user_id=$1",
            "SELECT COUNT(*) AS n FROM isf_auth.user_session WHERE user_id=$1",
            "SELECT COUNT(*) AS n FROM isf_auth.push_subscription WHERE user_id=$1",
        )]

    assert [r["n"] for r in client.portal.call(counts)] == [0, 0, 0]
    assert _as(client, target).get("/api/auth/me").status_code == 401
