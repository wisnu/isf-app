"""S7 — BFF mengirim `X-Internal-Token` ke api-python & report-api (tanpa DB).

File ini identik di BFF zakat & wakaf."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import httpx
import pytest

from app.services import proxy as proxy_mod
from app.services.identity_client import IdentityClient
from app.shared.config import Settings, settings

TOKEN = "unit-test-internal-token-0123456789"
HEADER = proxy_mod.INTERNAL_TOKEN_HEADER


@pytest.fixture
def with_token(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_token", TOKEN)


def _capture(monkeypatch) -> list[httpx.Request]:
    """Ganti `httpx.AsyncClient` dengan MockTransport yang merekam request."""
    seen: list[httpx.Request] = []
    real = httpx.AsyncClient

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"data": {}}, headers={"content-type": "application/json"})

    def factory(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(proxy_mod.httpx, "AsyncClient", factory)
    return seen


def test_internal_client_sends_header(with_token, monkeypatch):
    seen = _capture(monkeypatch)

    async def go():
        async with proxy_mod.internal_client(timeout=5.0, headers={"X-Other": "1"}) as c:
            await c.get("http://api-python/api/x")

    asyncio.run(go())
    assert seen[0].headers[HEADER] == TOKEN
    assert seen[0].headers["X-Other"] == "1"


def test_internal_client_header_cannot_be_overridden(with_token, monkeypatch):
    seen = _capture(monkeypatch)

    async def go():
        async with proxy_mod.internal_client(headers={HEADER: "spoof"}) as c:
            await c.get("http://api-python/api/x")

    asyncio.run(go())
    assert seen[0].headers[HEADER] == TOKEN


def test_no_header_when_token_empty(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_token", "")
    seen = _capture(monkeypatch)
    asyncio.run(proxy_mod.get_api_python("/api/x"))
    assert HEADER not in seen[0].headers


def test_all_proxy_helpers_send_header(with_token, monkeypatch):
    seen = _capture(monkeypatch)

    async def go():
        await proxy_mod.get_api_python("/api/a")
        await proxy_mod.get_report_api("/api/b")
        await proxy_mod.stream_report_api("/api/c")
        await proxy_mod.stream_api_python("/api/d")
        await proxy_mod.post_api_python("/api/e", json_body={"x": 1})
        await proxy_mod.post_api_python("/api/f", json_body={}, method="PUT")
        await proxy_mod.post_multipart_api_python("/api/g", data={}, file_content=b"x")
        resp = await proxy_mod.stream_report_export("/api/h")
        # konsumsi body streaming agar client ditutup
        async for _ in resp.body_iterator:
            pass

    asyncio.run(go())
    assert len(seen) == 8
    for req in seen:
        assert req.headers.get(HEADER) == TOKEN, req.url


def test_identity_client_sends_header():
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"data": {"user_id": "HADI"}})

    client = IdentityClient(
        "http://api-python", transport=httpx.MockTransport(handler), internal_token=TOKEN
    )
    assert asyncio.run(client.fetch_profile("HADI")) == {"user_id": "HADI"}
    assert seen[0].headers[HEADER] == TOKEN

    seen.clear()
    asyncio.run(IdentityClient("http://api-python", transport=httpx.MockTransport(handler)).fetch_profile("HADI"))
    assert HEADER not in seen[0].headers


def test_no_inline_httpx_client_in_modules():
    """Semua panggilan internal di `app/modules` wajib lewat `proxy.internal_client`."""
    modules = Path(__file__).resolve().parents[1] / "app" / "modules"
    offenders = [
        f"{p.relative_to(modules)}:{i}"
        for p in modules.rglob("*.py")
        for i, line in enumerate(p.read_text().splitlines(), 1)
        if re.search(r"httpx\.AsyncClient\(", line)
    ]
    assert offenders == []


@pytest.mark.parametrize("token", ["", "   ", "short-token"])
def test_production_without_internal_token_fails_startup(token):
    from app.main import create_app

    cfg = Settings(app_env="production", session_secret="s" * 32, internal_api_token=token)
    with pytest.raises(RuntimeError, match="INTERNAL_API_TOKEN"):
        create_app(cfg)


def test_production_with_internal_token_starts():
    from app.main import create_app

    cfg = Settings(app_env="production", session_secret="s" * 32, internal_api_token=TOKEN)
    assert create_app(cfg) is not None


def test_dev_without_internal_token_allowed():
    from app.main import create_app

    assert create_app(Settings(app_env="test", session_secret="test-secret-12345", internal_api_token="")) is not None
