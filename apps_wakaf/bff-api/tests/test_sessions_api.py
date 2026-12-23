"""Device ownership and revocation using the existing auth test DB fixture."""
from app.shared import db
from tests.test_session_security import _as, _login_cookie


def test_revoke_other_device_and_owner_scope(client):
    first = _login_cookie(client)
    second = _login_cookie(client)
    other = _login_cookie(client, "FINANCE.A", "finance123")
    other_id = client.get("/api/auth/sessions").json()["data"][0]["id"]
    rows = _as(client, first).get("/api/auth/sessions").json()["data"]
    assert len(rows) == 2 and sum(row["current"] for row in rows) == 1
    assert all("token_hash" not in row for row in rows)
    revoked_id = next(row["id"] for row in rows if not row["current"])
    current_id = next(row["id"] for row in rows if row["current"])

    async def add_push():
        await db.execute(
            """INSERT INTO isf_auth.push_subscription(user_id,endpoint,p256dh,auth,session_id)
               SELECT user_id, 'https://example.invalid/' || id, 'key', 'auth', id
               FROM isf_auth.user_session WHERE id=ANY($1::bigint[])""",
            [revoked_id, current_id],
        )

    client.portal.call(add_push)
    assert client.delete(f"/api/auth/sessions/{other_id}").status_code == 404
    assert client.post("/api/auth/sessions/revoke-others").json()["data"]["revoked"] == 1
    async def subscriptions():
        return await db.fetch_all("SELECT session_id FROM isf_auth.push_subscription")

    assert client.portal.call(subscriptions) == [{"session_id": current_id}]
    assert _as(client, second).get("/api/auth/me").status_code == 401
    assert _as(client, other).get("/api/auth/me").status_code == 200
    rows = _as(client, first).get("/api/auth/sessions").json()["data"]
    assert len(rows) == 1 and rows[0]["current"]
    assert client.delete(f"/api/auth/sessions/{rows[0]['id']}").status_code == 200
    assert _as(client, first).get("/api/auth/me").status_code == 401
