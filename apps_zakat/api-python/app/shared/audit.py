"""Tulis `isf_auth.audit_log` dari api-python (pool auth DB terpisah).

Dipakai jalur yang audit-nya WAJIB (fail-closed), mis. pemetaan login↔karyawan (K7):
bila gagal menulis, pemanggil membatalkan (kompensasi) perubahan di business DB.
Payload hanya metadata — tanpa PII/secret.
"""

from __future__ import annotations

import json
from typing import Any

from app.shared.db import get_isf_auth_pool


async def write_audit(event: str, *, user_id: str, payload: dict[str, Any] | None = None) -> None:
    async with get_isf_auth_pool().acquire() as conn:
        await conn.execute(
            "INSERT INTO isf_auth.audit_log (event, user_id, payload) VALUES ($1, $2, CAST($3 AS jsonb))",
            event,
            user_id,
            json.dumps(payload) if payload is not None else None,
        )
