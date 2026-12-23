"""Session middleware tests without a database or network."""
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.services.server_session import MemorySessionStore, ServerSessionMiddleware, now, token_hash


def make_app(store):
    app = FastAPI()
    app.state.session_store = store
    app.add_middleware(ServerSessionMiddleware, max_age=28800, idle=1800, secure=False)

    @app.post("/login")
    async def login(request: Request):
        request.session.update(user_id="user", roles=["private"])
        request.state.rotate_session = True
        request.state.auth_method = "password"
        return {}

    @app.post("/logout")
    async def logout(request: Request):
        request.session.clear()
        return {}

    @app.get("/me")
    async def me(request: Request):
        return request.session

    return TestClient(app)


def test_opaque_rotation_logout_and_shared_worker():
    store = MemorySessionStore()
    a, b = make_app(store), make_app(store)
    a.cookies.set("isf_session", "legacy", domain="testserver.local", path="/")
    response = a.post("/login")
    token = a.cookies["isf_sid"]
    assert len(token) >= 43 and "private" not in token
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=Lax" in response.headers["set-cookie"]
    assert "isf_session=" in response.headers["set-cookie"]
    row = next(iter(store.rows.values()))
    assert row["token_hash"] == token_hash(token)
    assert row["auth_method"] == "password"
    b.cookies.set("isf_sid", token, domain="testserver.local", path="/")
    assert b.get("/me").json()["user_id"] == "user"
    a.post("/login")
    assert a.cookies["isf_sid"] != token
    assert b.get("/me").json() == {}
    a.post("/logout")
    assert not store.rows and not a.cookies.get("isf_sid")


def test_expiry_and_idle():
    store = MemorySessionStore()
    client = make_app(store)
    client.post("/login")
    next(iter(store.rows.values()))["last_seen_at"] = now() - timedelta(minutes=31)
    assert client.get("/me").json() == {}
    client.post("/login")
    row = max(store.rows.values(), key=lambda row: row["id"])
    row["expires_at"] = now() - timedelta(seconds=1)
    assert client.get("/me").json() == {}


def test_legacy_cookie_never_authenticates():
    client = make_app(MemorySessionStore())
    client.cookies.set("isf_session", "signed-legacy")
    assert client.get("/me").json() == {}


def test_production_without_store_does_not_persist_session():
    app = FastAPI()
    app.add_middleware(ServerSessionMiddleware, max_age=28800, idle=1800,
                       secure=True, require_store=True)

    @app.post("/login")
    async def login(request: Request):
        request.session["user_id"] = "user"
        return {}

    @app.get("/me")
    async def me(request: Request):
        return request.session

    client = TestClient(app, base_url="https://testserver")
    assert "set-cookie" not in client.post("/login").headers
    assert client.get("/me").json() == {}
