"""L-d: Google SSO — email_verified wajib + allowlist parameter `error`."""

from __future__ import annotations

import asyncio
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import asyncpg
import pytest

from app.services.auth_providers.google import EmailNotVerified, GoogleOAuthProvider


def _callback(app, client, settings, monkeypatch, claims):
    monkeypatch.setattr(settings, "google_oauth_client_id", "fake-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "fake-secret")
    app.state.google_provider.settings = settings
    start = client.get("/api/auth/google/start", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    with patch(
        "app.services.auth_providers.google.GoogleOAuthProvider.exchange_code",
        return_value={"id_token": "fake.id.token"},
    ), patch(
        "app.services.auth_providers.google.GoogleOAuthProvider.verify_id_token",
        return_value=claims,
    ):
        return client.get(
            f"/api/auth/google/callback?code=c&state={state}", follow_redirects=False
        )


def _audit(dsn: str, event: str) -> list[str]:
    async def _q():
        conn = await asyncpg.connect(dsn)
        try:
            rows = await conn.fetch(
                "SELECT payload::text AS p FROM isf_auth.audit_log WHERE event = $1", event
            )
            return [r["p"] for r in rows]
        finally:
            await conn.close()

    return asyncio.run(_q())


@pytest.mark.parametrize("verified", [False, None, "true", 1])
def test_unverified_email_is_rejected(app, client, settings, monkeypatch, verified):
    claims = {"sub": "s1", "email": "x@ihsansolusi.co.id", "name": "X"}
    if verified is not None:
        claims["email_verified"] = verified
    cb = _callback(app, client, settings, monkeypatch, claims)
    assert cb.status_code == 302
    assert "sso_error=email_not_verified" in cb.headers["location"]
    assert "isf_session" not in cb.headers.get("set-cookie", "") or "user_id" not in client.get(
        "/api/auth/me"
    ).text


def test_resolve_user_refuses_unverified_email_linking():
    class _DB:
        async def get_provider_link(self, *_):
            return None

        async def get_user_by_username(self, *_):  # pragma: no cover - tak boleh dipanggil
            raise AssertionError("tidak boleh mencari akun berdasarkan email tak terverifikasi")

    provider = GoogleOAuthProvider.__new__(GoogleOAuthProvider)
    provider.db = _DB()
    with pytest.raises(EmailNotVerified):
        asyncio.run(
            provider.resolve_user({"sub": "s", "email": "a@b.co", "email_verified": False})
        )


def test_known_provider_error_is_passed_through(app, client, settings):
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert r.headers["location"].endswith("/login?sso_error=access_denied")


def test_unknown_provider_error_is_not_reflected(app, client, settings):
    evil = "<script>alert(1)</script>&x=1#y"
    r = client.get("/api/auth/google/callback", params={"error": evil}, follow_redirects=False)
    loc = r.headers["location"]
    assert loc.endswith("/login?sso_error=provider_error")
    assert "script" not in loc


def test_provider_error_audit_is_truncated(app, client, settings):
    client.get(
        "/api/auth/google/callback", params={"error": "A" * 5000}, follow_redirects=False
    )
    rows = _audit(settings.isf_auth_database_url, "sso_login_failed")
    assert rows
    assert all(len(p) < 200 for p in rows)
    assert not any("A" * 65 in p for p in rows)


def test_redirect_value_is_url_encoded():
    from app.modules.core.auth_google import _redirect_with_error

    r = _redirect_with_error("http://f", "a&b=c d")
    assert r.headers["location"] == "http://f/login?sso_error=a%26b%3Dc%20d"
