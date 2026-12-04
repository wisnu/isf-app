"""Rate limit percobaan login gagal (S4).

Maksimal `login_rate_limit_max` (default 5) kegagalan per (username, IP) dalam
`login_rate_limit_window_seconds` (default 15 menit). Melebihi → 429
`TOO_MANY_ATTEMPTS` + audit `login_rate_limited`. Login sukses menghapus
hitungan untuk (username, IP) tsb.

Penyimpanan: tabel `isf_auth.login_failure` (bukan in-memory) karena BFF bisa
berjalan dengan beberapa worker/container — hitungan in-memory per proses bisa
dilewati dengan menyebar request ke worker lain dan hilang saat restart
(masalah yang sama dengan cache menu, S13). Volume tulis kecil (hanya saat
gagal) dan baris kadaluarsa dibuang saat insert.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Request

from app.services import auth as auth_svc

DEFAULT_MAX_FAILURES = 5
DEFAULT_WINDOW_SECONDS = 15 * 60

RATE_LIMIT_CODE = "TOO_MANY_ATTEMPTS"
RATE_LIMIT_MSG = "Terlalu banyak percobaan login gagal. Silakan coba lagi dalam 15 menit."


def _cfg(request: Request) -> tuple[int, int]:
    return (
        auth_svc._setting(request, "login_rate_limit_max", DEFAULT_MAX_FAILURES),
        auth_svc._setting(request, "login_rate_limit_window_seconds", DEFAULT_WINDOW_SECONDS),
    )


def _now_dt() -> datetime:
    return datetime.fromtimestamp(auth_svc._now(), tz=timezone.utc)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


async def is_limited(request: Request, username: str) -> bool:
    max_failures, window = _cfg(request)
    since = _now_dt() - timedelta(seconds=window)
    db = request.app.state.auth_db
    n = await db.count_login_failures(username, client_ip(request), since)
    return n >= max_failures


async def record_failure(request: Request, username: str) -> None:
    _, window = _cfg(request)
    now = _now_dt()
    db = request.app.state.auth_db
    await db.record_login_failure(
        username, client_ip(request), now, now - timedelta(seconds=window)
    )


async def clear_failures(request: Request, username: str) -> None:
    db = request.app.state.auth_db
    await db.clear_login_failures(username, client_ip(request))
