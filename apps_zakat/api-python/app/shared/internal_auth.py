"""Autentikasi antar-service (S7): shared secret `X-Internal-Token` dari BFF.

Service ini (api-python / report-api) hanya boleh dipanggil oleh BFF. BFF mengirim
header `X-Internal-Token` berisi `INTERNAL_API_TOKEN`; middleware menolak request
tanpa token yang cocok dengan 401 `UNAUTHORIZED`, kecuali probe `/health` & `/ready`.

- `APP_ENV=production`: token WAJIB (≥ 16 karakter) — startup gagal bila tidak.
- Dev: token kosong → middleware nonaktif + peringatan di log.
"""

from __future__ import annotations

import hmac
import logging

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.shared.response import err

INTERNAL_TOKEN_HEADER = "X-Internal-Token"
PUBLIC_PATHS: frozenset[str] = frozenset({"/health", "/ready"})
MIN_TOKEN_LENGTH = 16

_HEADER_KEY = INTERNAL_TOKEN_HEADER.lower().encode("latin-1")
_logger = logging.getLogger(__name__)


def validate_internal_token(app_env: str, token: str | None) -> str:
    """Kembalikan token yang dipakai ('' = middleware nonaktif).

    Production tanpa token / token pendek → RuntimeError (startup gagal)."""
    token = (token or "").strip()
    if app_env == "production" and len(token) < MIN_TOKEN_LENGTH:
        raise RuntimeError(
            "INTERNAL_API_TOKEN wajib di production — set secret acak minimal "
            f"{MIN_TOKEN_LENGTH} karakter (sama dengan yang dipakai BFF)"
        )
    if not token:
        _logger.warning(
            "INTERNAL_API_TOKEN kosong — autentikasi antar-service NONAKTIF (hanya untuk dev)"
        )
    return token


class InternalTokenMiddleware:
    """Middleware ASGI murni (aman untuk StreamingResponse & BackgroundTasks)."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._token = token.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._token or scope.get("path") in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        provided = b""
        for key, value in scope.get("headers") or ():
            if key == _HEADER_KEY:
                provided = value
                break

        if not hmac.compare_digest(provided, self._token):
            response = JSONResponse(
                status_code=401,
                content=err("UNAUTHORIZED", "Token antar-service tidak valid"),
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


def install_internal_auth(app, app_env: str, token: str | None) -> str:
    """Validasi konfigurasi lalu pasang middleware (bila token di-set)."""
    effective = validate_internal_token(app_env, token)
    if effective:
        app.add_middleware(InternalTokenMiddleware, token=effective)
    return effective
