"""L-b: logout membatalkan session di server (bukan hanya hapus cookie)."""

from __future__ import annotations


def _login(client):
    r = client.post("/api/auth/login", json={"username": "ADMIN", "password": "admin123"})
    assert r.status_code == 200, r.text
    return dict(client.cookies)


def _use(client, cookies):
    client.cookies.clear()
    client.cookies.update(cookies)


def test_stolen_cookie_is_invalid_after_logout(client):
    stolen = _login(client)
    assert stolen, "cookie session harus ada setelah login"
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200

    _use(client, stolen)  # penyerang memutar ulang cookie lama
    assert client.get("/api/auth/me").status_code == 401


def test_logout_only_ends_this_device_session(client):
    """#21: sesi server-side per perangkat — logout B tidak mengeluarkan A."""
    device_a = _login(client)
    client.cookies.clear()
    device_b = _login(client)  # perangkat B
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")  # logout dari B

    _use(client, device_b)
    assert client.get("/api/auth/me").status_code == 401
    _use(client, device_a)
    assert client.get("/api/auth/me").status_code == 200


def test_logout_without_session_is_ok(client):
    assert client.post("/api/auth/logout").status_code == 200


def test_login_works_again_after_logout(client):
    _login(client)
    client.post("/api/auth/logout")
    _login(client)
    assert client.get("/api/auth/me").status_code == 200
