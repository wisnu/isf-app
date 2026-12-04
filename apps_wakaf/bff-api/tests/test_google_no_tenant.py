"""M4 — callback Google: user tanpa tenant TIDAK boleh mendapat session."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.modules.core import auth_google as mod


class _Audit:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def log(self, event, **kw):
        self.events.append((event, kw))


def _make(memberships):
    audit = _Audit()
    provider = SimpleNamespace(
        exchange_code=None,
        verify_id_token=lambda _t: {"email": "Budi@Example.org", "email_verified": True},
        email_allowed=lambda _e: True,
    )

    async def _exchange(code, verifier):
        return {"id_token": "t"}

    provider.exchange_code = _exchange

    async def _resolve(_claims):
        return "BUDI", False

    provider.resolve_user = _resolve

    class _DB:
        async def get_user_tenants(self, _uid):
            return memberships

        async def get_user_by_id(self, _uid):
            return {"session_version": 0}

    class _Identity:
        async def fetch_profile(self, _email):
            return {"roles": [], "branches": [], "menus": []}

    request = SimpleNamespace(
        session={"google_state": "s", "google_pkce_verifier": "v"},
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=SimpleNamespace(frontend_base_url="http://fe"),
                google_provider=provider,
                auth_db=_DB(),
                audit=audit,
                identity_client=_Identity(),
            )
        ),
        headers={},
        client=SimpleNamespace(host="1.2.3.4"),
    )
    return request, audit


@pytest.fixture
def spies(monkeypatch):
    calls = []

    async def _limited(*_a, **_k):
        return False

    async def _noop(*_a, **_k):
        return None

    monkeypatch.setattr(mod.login_rate_limit, "is_limited", _limited)
    monkeypatch.setattr(mod.login_rate_limit, "record_failure", _noop)
    monkeypatch.setattr(mod.login_rate_limit, "clear_failures", _noop)
    monkeypatch.setattr(mod, "establish_session", lambda *a, **k: calls.append(k))
    return calls


async def test_no_tenant_blocks_session_and_redirects_to_login(spies):
    request, audit = _make([])
    resp = await mod.google_callback(request, code="c", state="s")
    assert resp.status_code == 302
    assert resp.headers["location"] == "http://fe/login?sso_error=no_tenant"
    assert spies == []  # establish_session TIDAK dipanggil
    assert "user_id" not in request.session
    event, kw = audit.events[-1]
    assert event == "login_blocked_no_tenant"
    assert "budi@example.org" not in str(kw["payload"]).lower()  # email di-mask


async def test_with_tenant_establishes_session(spies):
    request, audit = _make([{"id": "T1", "is_default": True}])
    resp = await mod.google_callback(request, code="c", state="s")
    assert resp.status_code == 302
    assert resp.headers["location"] == "http://fe/"
    assert len(spies) == 1 and spies[0]["active_tenant_id"] == "T1"
    assert audit.events[-1][0] == "login_success"
