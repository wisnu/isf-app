"""Log JSON: satu baris per permintaan HTTP ke stdout. File ini identik di bff-api,
api-python, dan report-api.

    {"ts": "...", "event": "request", "service": "bff-api", "request_id": "...",
     "method": "GET", "route": "/api/x/{id}", "status": 200, "duration_ms": 12.3}

- `route` = pola rute, bukan alamat asli; query string, body, IP, dan user sengaja
  TIDAK dicatat (bisa memuat data pribadi). `null` = tidak ada rute yang cocok atau
  ditolak sebelum routing.
- `duration_ms` = sampai byte terakhir terkirim; BackgroundTask tidak ikut terhitung.
- `"complete": false` hanya muncul bila respons terputus di tengah jalan.
- Health check dan preflight CORS yang berhasil tidak dicatat.
- Menggantikan access log uvicorn, yang mencatat query string.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timezone

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.request")

_QUIET_PATHS = frozenset({"/health", "/ready"})


def _route_template(scope: Scope) -> str | None:
    """Pola rute lengkap. FastAPI hanya menyimpan pola relatif terhadap router terdalam,
    jadi awalannya (mis. `/api/finance`) diambil dari alamat, kecuali bila awalan itu
    sendiri memuat parameter: nilainya tidak boleh ikut tercatat."""
    template = getattr(scope.get("route"), "path_format", None)
    if template is None:
        return None
    params = scope.get("path_params") or {}
    tail = template
    for name, value in params.items():
        if "{" + name + "}" not in template:
            return template
        tail = tail.replace("{" + name + "}", str(value))
    path = scope["path"]
    return path[: len(path) - len(tail)] + template if path.endswith(tail) else template


class RequestLogMiddleware:
    def __init__(self, app: ASGIApp, service: str) -> None:
        self.app = app
        self.service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status: int | None = None
        request_id: str | None = None
        logged = False

        def write(complete: bool) -> None:
            nonlocal logged
            logged = True
            quiet = scope["path"] in _QUIET_PATHS or scope["method"] == "OPTIONS"
            if quiet and complete and status is not None and status < 400:
                return
            entry = {
                "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "event": "request",
                "service": self.service,
                "request_id": request_id or (scope.get("state") or {}).get("request_id"),
                "method": scope["method"],
                "route": _route_template(scope),
                "status": status,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            }
            if not complete:
                entry["complete"] = False
            logger.info(json.dumps(entry))

        async def send_logged(message: Message) -> None:
            nonlocal status, request_id
            if message["type"] == "http.response.start":
                status = message["status"]
                for name, value in message.get("headers", []):
                    if name.lower() == b"x-request-id":
                        request_id = value.decode("latin-1")
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False) and not logged:
                write(True)

        try:
            await self.app(scope, receive, send_logged)
        except Exception:
            if not logged:
                # Belum ada respons → handler global di luar middleware ini mengirim 500.
                complete = status is None
                status = status or 500
                write(complete)
            raise
        finally:
            if not logged:
                write(False)


def install_request_log(app: FastAPI, service: str) -> None:
    """Panggil setelah semua `add_middleware` lain, agar menjadi lapisan terluar."""
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logging.getLogger("uvicorn.access").disabled = True
    app.add_middleware(RequestLogMiddleware, service=service)
