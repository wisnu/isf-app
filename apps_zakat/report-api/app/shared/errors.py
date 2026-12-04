"""Error handling terpusat (S8): pesan aman untuk client, log detail di server.

- `safe_error(e)` — satu-satunya cara mengubah exception menjadi pesan untuk client.
  Pesan validasi bisnis yang kita tulis sendiri (`ValueError`, `LookupError`,
  `PermissionError` tanpa errno) diteruskan apa adanya; exception DB/asyncpg/pydantic/
  umum di-log lengkap (dengan request_id) dan diganti pesan generik.
- `install_error_handling(app)` — middleware request_id + handler global
  `RequestValidationError` (422 `VALIDATION_ERROR`) dan `Exception` (500 `INTERNAL_ERROR`).
- `setup_logging()` — konfigurasi logger root, level dari env `LOG_LEVEL`.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

import asyncpg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.response import (
    REQUEST_ID_HEADER,
    current_request_id,
    err,
    new_request_id,
    reset_request_id,
    set_request_id,
)

logger = logging.getLogger("app.errors")

_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._:-]{1,128}")

GENERIC_ERROR_MESSAGE = "Terjadi kesalahan pada server. Silakan coba lagi atau hubungi administrator."
VALIDATION_ERROR_MESSAGE = "Data yang dikirim tidak valid"

# Exception yang pesannya memang ditulis untuk user (kode kita sendiri).
_USER_FACING = (ValueError, LookupError, PermissionError)
# ...kecuali subclass yang pesannya berasal dari library / input mentah:
#   asyncpg.DataError adalah ValueError, pydantic ValidationError adalah ValueError
#   (berisi input mentah), KeyError/IndexError = bug, UnicodeError berisi byte mentah.
_NEVER_USER_FACING = (
    asyncpg.PostgresError,
    asyncpg.InterfaceError,
    PydanticValidationError,
    KeyError,
    IndexError,
    UnicodeError,
)


def is_user_facing(exc: BaseException) -> bool:
    if isinstance(exc, _NEVER_USER_FACING):
        return False
    if isinstance(exc, PermissionError):
        # PermissionError OS (errno terisi) memuat path file — bukan pesan bisnis.
        return exc.errno is None
    return isinstance(exc, _USER_FACING)


def safe_error(exc: BaseException, *, generic: str = GENERIC_ERROR_MESSAGE) -> str:
    """Pesan aman untuk dikirim ke client. Exception non-bisnis di-log (dengan
    traceback & request_id) lalu diganti `generic`."""
    if is_user_facing(exc):
        message = str(exc).strip()
        if message:
            return message
    logger.error(
        "Unhandled error request_id=%s type=%s",
        current_request_id() or "-",
        type(exc).__name__,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return generic


def _validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Daftar error per field — TANPA `input` mentah / `ctx`."""
    details: list[dict[str, Any]] = []
    for e in exc.errors():
        loc = [str(p) for p in e.get("loc", ())]
        details.append(
            {
                "field": ".".join(p for p in loc if p not in ("body", "query", "path", "header", "cookie"))
                or ".".join(loc),
                "location": loc[0] if loc else None,
                "message": e.get("msg", ""),
                "type": e.get("type", ""),
            }
        )
    return details


def _request_id_of(request: Request) -> str:
    rid = getattr(request.state, "request_id", None) or current_request_id()
    if not rid:
        header = (request.headers.get(REQUEST_ID_HEADER) or "").strip()
        rid = header if _REQUEST_ID_RE.fullmatch(header) else new_request_id()
    return rid


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    rid = _request_id_of(request)
    return JSONResponse(
        status_code=422,
        content=err(
            "VALIDATION_ERROR",
            VALIDATION_ERROR_MESSAGE,
            details=_validation_details(exc),
            request_id=rid,
        ),
        headers={REQUEST_ID_HEADER: rid},
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    rid = _request_id_of(request)
    logger.error(
        "Unhandled exception request_id=%s method=%s path=%s type=%s",
        rid,
        request.method,
        request.url.path,
        type(exc).__name__,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content=err("INTERNAL_ERROR", GENERIC_ERROR_MESSAGE, request_id=rid),
        headers={REQUEST_ID_HEADER: rid},
    )


class RequestIDMiddleware:
    """ASGI murni: ambil `X-Request-ID` (diteruskan BFF) atau buat baru; simpan di
    contextvar + `request.state.request_id`; kembalikan di header response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = None
        for name, value in scope.get("headers", []):
            if name.lower() == b"x-request-id":
                candidate = value.decode("latin-1").strip()
                # Hanya ID "bersih" yang dipakai — cegah log injection / header raksasa.
                if _REQUEST_ID_RE.fullmatch(candidate):
                    rid = candidate
                break
        rid = rid or new_request_id()
        scope.setdefault("state", {})["request_id"] = rid
        token = set_request_id(rid)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", rid.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            reset_request_id(token)


def install_error_handling(app: FastAPI, *, request_id_middleware: bool = True) -> None:
    """Daftarkan middleware request_id + handler global. Panggil sekali setelah
    `app = FastAPI(...)`."""
    if request_id_middleware:
        app.add_middleware(RequestIDMiddleware)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)


class _RequestIDLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = current_request_id() or "-"
        return True


def setup_logging() -> None:
    """Logger root sederhana & terstruktur (key=value). Level dari env `LOG_LEVEL`
    (default INFO). Idempoten."""
    level_name = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"
    level = getattr(logging, level_name, logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)
    if not any(getattr(h, "_isf_handler", False) for h in root.handlers):
        handler = logging.StreamHandler()
        handler._isf_handler = True  # type: ignore[attr-defined]
        handler.addFilter(_RequestIDLogFilter())
        handler.setFormatter(
            logging.Formatter(
                "ts=%(asctime)s level=%(levelname)s logger=%(name)s "
                "request_id=%(request_id)s msg=%(message)s"
            )
        )
        root.addHandler(handler)
