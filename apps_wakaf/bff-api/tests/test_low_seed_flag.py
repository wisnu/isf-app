"""L-c: seed akun demo hanya bila SEED_DEV_USERS=true DAN bukan production."""

from __future__ import annotations

import asyncio

import asyncpg
from fastapi.testclient import TestClient

from app.main import create_app
from app.shared.config import Settings


def test_seed_dev_users_defaults_to_false(monkeypatch):
    monkeypatch.delenv("SEED_DEV_USERS", raising=False)
    assert Settings(_env_file=None).seed_dev_users is False


def _count_users(dsn: str) -> int:
    async def _q():
        conn = await asyncpg.connect(dsn)
        try:
            return await conn.fetchval("SELECT count(*) FROM isf_auth.users")
        finally:
            await conn.close()

    return asyncio.run(_q())


def test_no_seed_when_flag_off(settings):
    cfg = settings.model_copy(update={"seed_dev_users": False})
    with TestClient(create_app(cfg)):
        assert _count_users(cfg.isf_auth_database_url) == 0


def test_seed_when_flag_on_in_non_prod(settings):
    cfg = settings.model_copy(update={"seed_dev_users": True})
    with TestClient(create_app(cfg)):
        assert _count_users(cfg.isf_auth_database_url) >= 1
