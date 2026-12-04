"""L-f: rate limit change-password + timing oracle login password."""

from __future__ import annotations

import asyncio

import bcrypt

from app.services.auth_providers import password as password_mod
from app.services.auth_providers.password import PasswordProvider


def _login(client, pw="admin123"):
    return client.post("/api/auth/login", json={"username": "ADMIN", "password": pw})


def _change(client, cur, new="newpass123"):
    return client.post(
        "/api/auth/change-password", json={"current_password": cur, "new_password": new}
    )


def test_change_password_rate_limited_after_failures(client):
    assert _login(client).status_code == 200
    for _ in range(5):
        assert _change(client, "salah-terus").status_code == 401
    r = _change(client, "salah-terus")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert "Terlalu banyak" in r.json()["error"]["message"]
    # password benar pun ditolak selama terkunci
    assert _change(client, "admin123").status_code == 429


def test_change_password_success_resets_counter(client):
    assert _login(client).status_code == 200
    for _ in range(4):
        assert _change(client, "salah").status_code == 401
    assert _change(client, "admin123").status_code == 200  # sukses → reset
    assert _login(client, "newpass123").status_code == 200
    for _ in range(4):  # kalau tidak di-reset, ini akan kena 429 di percobaan ke-2
        assert _change(client, "salah").status_code == 401


def test_login_failures_do_not_lock_change_password(client):
    assert _login(client).status_code == 200
    for _ in range(3):
        _change(client, "salah")
    assert _change(client, "admin123").status_code == 200


class _FakeDB:
    async def get_user_by_username(self, _u):
        return None


def test_unknown_user_still_runs_bcrypt(monkeypatch):
    calls = []
    real = bcrypt.checkpw

    def _spy(pw, h):
        calls.append(h)
        return real(pw, h)

    monkeypatch.setattr(password_mod.bcrypt, "checkpw", _spy)
    assert asyncio.run(PasswordProvider(_FakeDB()).authenticate("NOBODY", "x")) is None
    assert calls == [password_mod._DUMMY_HASH]


def test_user_without_credentials_still_runs_bcrypt(monkeypatch):
    calls = []
    monkeypatch.setattr(password_mod.bcrypt, "checkpw", lambda pw, h: calls.append(h) or False)

    class _DB:
        async def get_user_by_username(self, _u):
            return {"id": "U1"}

        async def get_password_hash(self, _id):
            return None

    assert asyncio.run(PasswordProvider(_DB()).authenticate("U", "x")) is None
    assert len(calls) == 1


def test_dummy_hash_is_valid_bcrypt_and_module_constant():
    assert bcrypt.checkpw(b"anything", password_mod._DUMMY_HASH) is False
