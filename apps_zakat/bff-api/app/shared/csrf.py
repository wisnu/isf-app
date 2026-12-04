"""S10 — proteksi CSRF berbasis header custom.

Browser tidak bisa mengirim header custom lintas-origin tanpa preflight CORS, dan
preflight hanya lolos untuk origin di `CORS_ORIGIN`. Jadi request mutasi
(POST/PUT/PATCH/DELETE) ke `/api/*` wajib membawa `X-Requested-With:
XMLHttpRequest` — dikirim otomatis oleh `web-vue/src/shared/api/client.ts`.
Form HTML / `<img>` / navigasi dari situs lain tidak bisa menambah header ini.

Pengecualian: method aman (GET/HEAD/OPTIONS, termasuk callback OAuth Google yang
berupa GET redirect) dan path di luar `/api/` (mis. `/health`).
"""

from __future__ import annotations

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.shared.response import err

CSRF_HEADER = "X-Requested-With"
CSRF_HEADER_VALUE = "XMLHttpRequest"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
PROTECTED_PREFIX = "/api/"


class CSRFMiddleware:
    """ASGI murni: tolak mutasi `/api/*` tanpa header custom → 403 CSRF_REJECTED."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self._rejected(scope):
            response = JSONResponse(
                status_code=403,
                content=err(
                    "CSRF_REJECTED",
                    "Permintaan ditolak: header keamanan (X-Requested-With) tidak ada. "
                    "Muat ulang halaman lalu coba lagi.",
                ),
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _rejected(scope: Scope) -> bool:
        if scope.get("method", "GET").upper() in SAFE_METHODS:
            return False
        if not scope.get("path", "").startswith(PROTECTED_PREFIX):
            return False
        value = Headers(scope=scope).get(CSRF_HEADER, "")
        return value.strip().lower() != CSRF_HEADER_VALUE.lower()
