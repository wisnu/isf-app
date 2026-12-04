"""Rate limit percobaan login gagal (S4).

Dua batas, keduanya dalam window `login_rate_limit_window_seconds` (default 15 menit):

1. Per (username, IP): maksimal `login_rate_limit_max` (default 5) kegagalan.
2. Per username saja (semua IP): maksimal `login_rate_limit_user_max` (default 20)
   kegagalan — supaya penyerang yang merotasi IP (botnet/proxy) tidak mendapat
   percobaan tak terbatas untuk satu akun.

Melebihi salah satu → 429 `TOO_MANY_ATTEMPTS` + audit `login_rate_limited`.
Login sukses menghapus hitungan (username, IP) tsb dan hitungan per-username.

Trade-off batas per-username (lockout): siapa pun yang tahu sebuah username bisa
sengaja gagal login 20× dari IP mana saja untuk mengunci akun itu (termasuk
pemiliknya, walau password benar) sampai window berakhir. Dampaknya dibatasi:
lockout hanya 15 menit, otomatis pulih, tercatat di audit (`login_rate_limited`),
dan batasnya 4× lebih longgar dari batas per-IP sehingga pengguna yang salah
ketik tidak terkena. `LOGIN_RATE_LIMIT_USER_MAX=0` mematikan batas ini.

Penyimpanan: tabel `isf_auth.login_failure` (bukan in-memory) karena BFF bisa
berjalan dengan beberapa worker/container — hitungan in-memory per proses bisa
dilewati dengan menyebar request ke worker lain dan hilang saat restart
(masalah yang sama dengan cache menu, S13). Volume tulis kecil (hanya saat
gagal) dan baris kadaluarsa dibuang saat insert. Hitungan per-username disimpan
sebagai baris dengan ip = `ANY_IP` ("*", tidak mungkin jadi alamat IP asli)
sehingga memakai method & index (username, ip, failed_at) yang sudah ada.

IP klien = `request.client.host`. Di balik reverse proxy (Traefik) uvicorn
dijalankan dengan `--proxy-headers --forwarded-allow-ips=$FORWARDED_ALLOW_IPS`
(lihat Dockerfile) sehingga nilai ini adalah IP asli dari X-Forwarded-For —
hanya bila request datang dari proxy tepercaya.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Request

from app.services import auth as auth_svc

DEFAULT_MAX_FAILURES = 5
DEFAULT_USER_MAX_FAILURES = 20
DEFAULT_WINDOW_SECONDS = 15 * 60

# Penanda baris hitungan per-username (semua IP).
ANY_IP = "*"

RATE_LIMIT_CODE = "TOO_MANY_ATTEMPTS"
RATE_LIMIT_MSG = "Terlalu banyak percobaan login gagal. Silakan coba lagi dalam 15 menit."


def _cfg(request: Request) -> tuple[int, int, int]:
    return (
        auth_svc._setting(request, "login_rate_limit_max", DEFAULT_MAX_FAILURES),
        auth_svc._setting(request, "login_rate_limit_user_max", DEFAULT_USER_MAX_FAILURES),
        auth_svc._setting(request, "login_rate_limit_window_seconds", DEFAULT_WINDOW_SECONDS),
    )


def _now_dt() -> datetime:
    return datetime.fromtimestamp(auth_svc._now(), tz=timezone.utc)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


async def is_limited(request: Request, username: str) -> bool:
    max_failures, user_max, window = _cfg(request)
    since = _now_dt() - timedelta(seconds=window)
    db = request.app.state.auth_db
    if await db.count_login_failures(username, client_ip(request), since) >= max_failures:
        return True
    if user_max > 0:
        return await db.count_login_failures(username, ANY_IP, since) >= user_max
    return False


async def record_failure(request: Request, username: str) -> None:
    _, user_max, window = _cfg(request)
    now = _now_dt()
    prune_before = now - timedelta(seconds=window)
    db = request.app.state.auth_db
    await db.record_login_failure(username, client_ip(request), now, prune_before)
    if user_max > 0:
        await db.record_login_failure(username, ANY_IP, now, prune_before)


async def clear_failures(request: Request, username: str) -> None:
    db = request.app.state.auth_db
    await db.clear_login_failures(username, client_ip(request))
    await db.clear_login_failures(username, ANY_IP)
