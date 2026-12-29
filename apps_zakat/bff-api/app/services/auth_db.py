"""Postgres access layer for portal authentication data (schema `isf_auth`).

Pool dikelola di `app.shared.db`. Method signature + return shape sengaja
dipertahankan supaya caller (routers/auth, auth_providers/*, audit) tidak perlu
diubah saat migrasi dari aiosqlite.
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from app.shared.db import execute, fetch_all, fetch_one, get_pool


def normalize_username(value: str) -> str:
    """Login usernames are stored uppercase and trimmed; comparison case-insensitive di boundary."""
    return (value or "").strip().upper()


class AuthDB:
    """Façade tipis di atas pool isf_auth — agar lifespan + provider tetap pakai
    `app.state.auth_db` seperti sebelumnya."""

    # --- users -----------------------------------------------------------

    async def has_users(self) -> bool:
        async with get_pool().acquire() as conn:
            n = await conn.fetchval("SELECT COUNT(*) FROM isf_auth.users")
            return (n or 0) > 0

    async def create_user(self, *, username: str, display_name: str, status: str = "active") -> str:
        user_id = f"usr_{uuid4().hex[:12]}"
        await execute(
            """
            INSERT INTO isf_auth.users (id, username, display_name, status)
            VALUES ($1, $2, $3, $4)
            """,
            user_id, normalize_username(username), display_name, status,
        )
        return user_id

    async def get_user_by_id(self, user_id: str) -> dict | None:
        return await fetch_one(
            "SELECT * FROM isf_auth.users WHERE id = $1 AND status = 'active'",
            user_id,
        )

    async def get_user_by_username(self, username: str) -> dict | None:
        return await fetch_one(
            "SELECT * FROM isf_auth.users WHERE username = $1 AND status = 'active'",
            normalize_username(username),
        )

    async def migrate_usernames_to_uppercase(self) -> int:
        """Idempotent: rename legacy lowercase rows ke uppercase. Returns count migrated."""
        async with get_pool().acquire() as conn:
            pending = [
                dict(r) for r in await conn.fetch(
                    "SELECT id, username FROM isf_auth.users WHERE username <> UPPER(username)"
                )
            ]
            if not pending:
                return 0
            taken = {
                r["username"]
                for r in await conn.fetch("SELECT username FROM isf_auth.users")
            }
            migrated = 0
            for r in pending:
                target = normalize_username(r["username"])
                if target in taken and target != r["username"]:
                    continue
                await conn.execute(
                    "UPDATE isf_auth.users SET username = $1 WHERE id = $2",
                    target, r["id"],
                )
                taken.discard(r["username"])
                taken.add(target)
                migrated += 1
            return migrated

    async def bump_session_version(self, user_ref: str) -> int | None:
        """Naikkan `session_version` user (by id atau username) → semua session
        lama user tsb jadi 401. Return versi baru, None bila user tidak ada."""
        async with get_pool().acquire() as conn:
            return await conn.fetchval(
                """
                UPDATE isf_auth.users
                SET session_version = session_version + 1
                WHERE id = $1 OR username = $2
                RETURNING session_version
                """,
                user_ref, normalize_username(user_ref),
            )

    # --- login rate limit (S4) --------------------------------------------

    async def count_login_failures(self, username: str, ip: str, since: datetime) -> int:
        async with get_pool().acquire() as conn:
            n = await conn.fetchval(
                """
                SELECT COUNT(*) FROM isf_auth.login_failure
                WHERE username = $1 AND ip = $2 AND failed_at > $3
                """,
                username, ip, since,
            )
            return int(n or 0)

    async def record_login_failure(
        self, username: str, ip: str, at: datetime, prune_before: datetime
    ) -> None:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                # Buang baris kadaluarsa supaya tabel tetap kecil.
                await conn.execute(
                    "DELETE FROM isf_auth.login_failure WHERE failed_at < $1",
                    prune_before,
                )
                await conn.execute(
                    """
                    INSERT INTO isf_auth.login_failure (username, ip, failed_at)
                    VALUES ($1, $2, $3)
                    """,
                    username, ip, at,
                )

    async def clear_login_failures(self, username: str, ip: str) -> None:
        await execute(
            "DELETE FROM isf_auth.login_failure WHERE username = $1 AND ip = $2",
            username, ip,
        )

    # --- credentials -----------------------------------------------------

    async def set_password(self, user_id: str, password_hash: str) -> None:
        await execute(
            """
            INSERT INTO isf_auth.user_credentials (user_id, password_hash, password_changed_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
              password_hash       = EXCLUDED.password_hash,
              password_changed_at = NOW(),
              updated_at          = NOW()
            """,
            user_id, password_hash,
        )

    async def get_password_hash(self, user_id: str) -> str | None:
        async with get_pool().acquire() as conn:
            return await conn.fetchval(
                "SELECT password_hash FROM isf_auth.user_credentials WHERE user_id = $1",
                user_id,
            )

    # --- provider links --------------------------------------------------

    async def get_provider_link(self, provider: str, external_id: str) -> dict | None:
        return await fetch_one(
            "SELECT * FROM isf_auth.user_provider_links WHERE provider = $1 AND external_id = $2",
            provider, external_id,
        )

    async def create_provider_link(
        self, user_id: str, provider: str, external_id: str, email: str | None
    ) -> None:
        await execute(
            """
            INSERT INTO isf_auth.user_provider_links (user_id, provider, external_id, email)
            VALUES ($1, $2, $3, $4)
            """,
            user_id, provider, external_id, email,
        )

    # --- tenants ---------------------------------------------------------

    async def upsert_tenant(self, tenant_id: str, name: str) -> None:
        await execute(
            """
            INSERT INTO isf_auth.tenants (id, name) VALUES ($1, $2)
            ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name
            """,
            tenant_id, name,
        )

    async def get_tenant(self, tenant_id: str) -> dict | None:
        return await fetch_one("SELECT * FROM isf_auth.tenants WHERE id = $1", tenant_id)

    async def add_tenant_membership(
        self, user_id: str, tenant_id: str, *, is_default: bool = False
    ) -> None:
        await execute(
            """
            INSERT INTO isf_auth.tenant_memberships (user_id, tenant_id, is_default)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, tenant_id) DO UPDATE SET is_default = EXCLUDED.is_default
            """,
            user_id, tenant_id, bool(is_default),
        )

    async def get_user_tenants(self, user_id: str) -> list[dict]:
        return await fetch_all(
            """
            SELECT t.id, t.name, tm.is_default
            FROM isf_auth.tenant_memberships tm
            JOIN isf_auth.tenants t ON tm.tenant_id = t.id
            WHERE tm.user_id = $1
            ORDER BY tm.is_default DESC, t.name
            """,
            user_id,
        )

    # --- menus -----------------------------------------------------------

    async def get_menu_cache_version(self) -> int | None:
        """S13: versi global cache menu (`isf_auth.menu_cache_version`, id=1).
        None bila baris belum ada. Error (mis. tabel belum dimigrasi) diteruskan."""
        async with get_pool().acquire() as conn:
            return await conn.fetchval(
                "SELECT version FROM isf_auth.menu_cache_version WHERE id = 1"
            )

    async def bump_menu_cache_version(self) -> int:
        """S13: naikkan versi cache menu → semua worker BFF membuang cache menunya
        (dicek tiap ≤ 5 detik). Return versi baru."""
        async with get_pool().acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO isf_auth.menu_cache_version (id, version, updated_at)
                VALUES (1, 1, NOW())
                ON CONFLICT (id) DO UPDATE
                SET version = isf_auth.menu_cache_version.version + 1,
                    updated_at = NOW()
                RETURNING version
                """
            )

    async def get_menus_by_roles(self, roles: list[str]) -> list[dict]:
        """Return menu permissions for roles as [{menu_key, actions[]}].

        Aggregates across all roles — union of actions per menu_key.
        """
        if not roles:
            return []
        rows = await fetch_all(
            """
            SELECT menu_key,
                   array_agg(DISTINCT action ORDER BY action) AS actions
            FROM isf_auth.role_menu_permission
            WHERE role_id = ANY($1)
            GROUP BY menu_key
            ORDER BY menu_key
            """,
            roles,
        )
        return [{"menu_key": r["menu_key"], "actions": list(r["actions"])} for r in rows]
