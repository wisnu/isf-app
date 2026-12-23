"""Export laporan di belakang layar (#52 Fase 2).

- State job di `isf_auth.export_job` (auth DB) — `PgExportStore`.
- File hasil di `EXPORT_DIR/<uuid>.<format>` (volume container bff-api). Path file HANYA
  dibangun dari UUID job + format allowlist — tidak ada input user di path.
- Runner: `asyncio.create_task` di proses BFF, membaca stream dari endpoint export
  report-api yang sudah ada lalu menulis per chunk ke `<id>.<ext>.part` dan rename
  atomik saat selesai. Semaphore global membatasi job paralel per proses.
- Sweeper (startup + tiap 10 menit, advisory lock): EXPIRED, heartbeat basi, file yatim.
- Notifikasi web push saat DONE/FAILED (pakai `push_notifier.deliver`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, AsyncIterator, Protocol
from urllib.parse import unquote

import httpx

from app.services.proxy import internal_client
from app.shared import db
from app.shared.config import settings as default_settings

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("QUEUED", "RUNNING")
FORMATS = ("xlsx", "csv")
MEDIA_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}

MAX_PARALLEL_JOBS = 3
UPSTREAM_TIMEOUT = 900.0  # detik per operasi baca (xlsx lengkap ±170 dtk sebelum byte pertama)
HEARTBEAT_SECONDS = 2.0
STALE_AFTER_MINUTES = 5
SWEEP_INTERVAL_SECONDS = 600
PURGE_EXPIRED_AFTER_DAYS = 30
ORPHAN_MIN_AGE_SECONDS = 600
_SWEEP_LOCK_ID = 203052

MSG_RESTARTED = "Export terhenti karena server dimulai ulang, silakan ulangi"
MSG_TIMEOUT = "Export melebihi batas waktu. Persempit periode atau pilih format CSV, lalu ulangi."
MSG_GENERIC = "Export gagal karena kesalahan server. Silakan ulangi atau hubungi administrator."
MSG_NO_DATA = "Export gagal: server laporan tidak mengirim data."

_FILE_RE = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.(xlsx|csv)(\.part)?$")


# ── Registry laporan ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReportSpec:
    key: str
    label: str
    menu_key: str
    paths: dict[str, str]
    params: tuple[str, ...]
    required: tuple[str, ...]
    # Param yang hanya diteruskan untuk format tertentu (lainnya diabaikan diam-diam).
    format_only: dict[str, tuple[str, ...]] = field(default_factory=dict)
    file_stem: str = "export"


REPORTS: dict[str, ReportSpec] = {
    "general_ledger": ReportSpec(
        key="general_ledger",
        label="Buku Besar",
        menu_key="finance.reports.general_ledger",
        paths={
            "xlsx": "/api/finance/report/general-ledger/export.xlsx",
            "csv": "/api/finance/report/general-ledger/export.csv",
        },
        params=("begin", "end", "branch", "account", "scope"),
        required=("begin", "end"),
        format_only={"scope": ("xlsx",)},
        file_stem="bukubesar",
    ),
}

_ACCOUNT_RE = re.compile(r"^[A-Za-z0-9._-]{1,30}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9]{1,10}$")


def _parse_date(value: Any, name: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Parameter '{name}' harus berformat YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Parameter '{name}' bukan tanggal yang valid") from None


def validate_params(spec: ReportSpec, raw: Any) -> dict[str, str]:
    """Allowlist + validasi nilai. Raise ValueError (pesan aman untuk user)."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("Field 'params' harus berupa objek")
    unknown = sorted(set(raw) - set(spec.params))
    if unknown:
        raise ValueError(f"Parameter tidak dikenal: {', '.join(unknown)}")
    clean: dict[str, str] = {}
    for key, value in raw.items():
        if value is None or value == "":
            continue
        if not isinstance(value, str):
            raise ValueError(f"Parameter '{key}' harus berupa teks")
        clean[key] = value.strip()
    missing = [k for k in spec.required if k not in clean]
    if missing:
        raise ValueError(f"Parameter wajib: {', '.join(missing)}")
    begin = _parse_date(clean["begin"], "begin")
    end = _parse_date(clean["end"], "end")
    if begin > end:
        raise ValueError("Tanggal awal tidak boleh setelah tanggal akhir")
    if "account" in clean and not _ACCOUNT_RE.fullmatch(clean["account"]):
        raise ValueError("Parameter 'account' tidak valid")
    if "branch" in clean and clean["branch"].upper() != "ALL" and not _BRANCH_RE.fullmatch(clean["branch"]):
        raise ValueError("Parameter 'branch' tidak valid")
    if "scope" in clean and clean["scope"] not in ("detail", "summary"):
        raise ValueError("Parameter 'scope' harus 'detail' atau 'summary'")
    return clean


def _dmy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


def build_title(spec: ReportSpec, params: dict[str, str]) -> str:
    parts = [spec.label, params.get("branch") or "Semua Cabang"]
    if params.get("account"):
        parts.append(f"Akun {params['account']}")
    parts.append(f"{_dmy(params['begin'])} s/d {_dmy(params['end'])}")
    return " · ".join(parts)


def upstream_params(spec: ReportSpec, fmt: str, params: dict[str, Any]) -> dict[str, str]:
    return {
        k: v for k, v in params.items()
        if v not in (None, "") and fmt in spec.format_only.get(k, (fmt,))
    }


# ── Config ───────────────────────────────────────────────────────────────────


def retention_hours(cfg=None) -> int:
    return int((cfg or default_settings).export_retention_hours)


def max_active_per_user(cfg=None) -> int:
    return int((cfg or default_settings).export_max_active_per_user)


def export_dir(cfg=None) -> Path:
    path = Path((cfg or default_settings).export_dir)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def parse_job_id(value: str) -> str | None:
    """UUID kanonik (lowercase) atau None — satu-satunya sumber nama file."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def file_name_for(job_id: str, fmt: str) -> str:
    job_id = parse_job_id(job_id)
    if job_id is None or fmt not in FORMATS:
        raise ValueError("job id/format tidak valid")
    return f"{job_id}.{fmt}"


def file_path_for(job_id: str, fmt: str, cfg=None) -> Path:
    return export_dir(cfg) / file_name_for(job_id, fmt)


def part_path_for(job_id: str, fmt: str, cfg=None) -> Path:
    return export_dir(cfg) / f"{file_name_for(job_id, fmt)}.part"


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning("Export file delete failed type=%s", type(exc).__name__)


def remove_job_files(job_id: str, fmt: str, cfg=None) -> None:
    for path in (file_path_for(job_id, fmt, cfg), part_path_for(job_id, fmt, cfg)):
        _unlink(path)


_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._ ()-]+")


def sanitize_file_name(disposition: str | None, fmt: str, fallback_stem: str) -> str:
    """Nama file dari Content-Disposition upstream → hanya basename aman + ekstensi format."""
    name = ""
    if disposition:
        star = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", disposition)
        plain = re.search(r'filename\s*=\s*"([^"]*)"', disposition) or re.search(r"filename\s*=\s*([^;]+)", disposition)
        if star:
            name = unquote(star.group(1).strip())
        elif plain:
            name = plain.group(1).strip()
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _UNSAFE_NAME.sub("_", name).strip(" ._")
    stem = name[: -(len(fmt) + 1)] if name.lower().endswith(f".{fmt}") else name.rsplit(".", 1)[0] if "." in name else name
    stem = stem.strip(" ._")[:120] or fallback_stem
    return f"{stem}.{fmt}"


# ── Bentuk publik ────────────────────────────────────────────────────────────


def _iso(value: Any) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else value


def public_job(row: dict) -> dict:
    """Shape kontrak Job — TANPA user_id/file_path/heartbeat_at."""
    params = row.get("params") or {}
    if isinstance(params, str):
        params = json.loads(params)
    return {
        "id": str(row["id"]),
        "report": row["report"],
        "format": row["format"],
        "title": row["title"],
        "params": params,
        "status": row["status"],
        "bytes_written": int(row.get("bytes_written") or 0),
        "file_name": row.get("file_name"),
        "file_size": row.get("file_size"),
        "error": row.get("error"),
        "created_at": _iso(row.get("created_at")),
        "started_at": _iso(row.get("started_at")),
        "finished_at": _iso(row.get("finished_at")),
        "expires_at": _iso(row.get("expires_at")),
    }


# ── Store ────────────────────────────────────────────────────────────────────


class ExportStore(Protocol):
    async def create(self, *, job_id: str, user_id: str, report: str, fmt: str, title: str,
                     params: dict, max_active: int) -> dict | None: ...
    async def get(self, job_id: str) -> dict | None: ...
    async def list_for_user(self, user_id: str) -> list[dict]: ...
    async def mark_running(self, job_id: str) -> bool: ...
    async def touch(self, job_id: str, bytes_written: int | None = None) -> bool: ...
    async def mark_done(self, job_id: str, *, file_name: str, file_path: str, file_size: int,
                        bytes_written: int, retention_hours: int) -> bool: ...
    async def mark_failed(self, job_id: str, *, error: str, retention_hours: int) -> bool: ...
    async def delete(self, job_id: str, user_id: str) -> dict | None: ...
    def sweep_lock(self): ...
    async def expire_due(self) -> list[dict]: ...
    async def fail_stale(self, *, minutes: int, error: str, retention_hours: int) -> list[dict]: ...
    async def live_ids(self, ids: list[str]) -> set[str]: ...
    async def purge_expired(self, *, days: int) -> int: ...
    async def push_subscriptions(self, user_id: str) -> list[dict]: ...
    async def delete_subscription(self, subscription_id: int) -> None: ...


def _row(record) -> dict | None:
    if record is None:
        return None
    out = dict(record)
    out["id"] = str(out["id"])
    if isinstance(out.get("params"), str):
        out["params"] = json.loads(out["params"])
    return out


class PgExportStore:
    """Implementasi Postgres (`isf_auth.export_job`)."""

    async def create(self, *, job_id, user_id, report, fmt, title, params, max_active):
        async with db.get_pool().acquire() as conn:
            async with conn.transaction():
                # Serialisasi per user agar batas job aktif tidak bisa dilewati request paralel.
                await conn.execute("SELECT pg_advisory_xact_lock(CAST($1 AS integer), hashtext($2))",
                                   _SWEEP_LOCK_ID, user_id)
                active = await conn.fetchval(
                    "SELECT COUNT(*) FROM isf_auth.export_job WHERE user_id = $1 AND status IN ('QUEUED','RUNNING')",
                    user_id,
                )
                if active >= max_active:
                    return None
                record = await conn.fetchrow(
                    """
                    INSERT INTO isf_auth.export_job (id, user_id, report, format, title, params, status, heartbeat_at)
                    VALUES (CAST($1 AS uuid), $2, $3, $4, $5, CAST($6 AS jsonb), 'QUEUED', NOW())
                    RETURNING *
                    """,
                    job_id, user_id, report, fmt, title, json.dumps(params),
                )
                return _row(record)

    async def get(self, job_id):
        return _row(await db.fetch_one("SELECT * FROM isf_auth.export_job WHERE id = CAST($1 AS uuid)", job_id))

    async def list_for_user(self, user_id):
        rows = await db.fetch_all(
            "SELECT * FROM isf_auth.export_job WHERE user_id = $1 AND status <> 'EXPIRED' "
            "ORDER BY created_at DESC LIMIT 100",
            user_id,
        )
        return [_row(r) for r in rows]

    async def mark_running(self, job_id):
        res = await db.execute(
            "UPDATE isf_auth.export_job SET status = 'RUNNING', started_at = NOW(), heartbeat_at = NOW() "
            "WHERE id = CAST($1 AS uuid) AND status = 'QUEUED'",
            job_id,
        )
        return res.endswith(" 1")

    async def touch(self, job_id, bytes_written=None):
        res = await db.execute(
            "UPDATE isf_auth.export_job SET heartbeat_at = NOW(), "
            "bytes_written = COALESCE($2, bytes_written) "
            "WHERE id = CAST($1 AS uuid) AND status IN ('QUEUED','RUNNING')",
            job_id, bytes_written,
        )
        return res.endswith(" 1")

    async def mark_done(self, job_id, *, file_name, file_path, file_size, bytes_written, retention_hours):
        res = await db.execute(
            """
            UPDATE isf_auth.export_job
            SET status = 'DONE', file_name = $2, file_path = $3, file_size = $4, bytes_written = $5,
                error = NULL, finished_at = NOW(), heartbeat_at = NOW(),
                expires_at = NOW() + make_interval(hours => $6)
            WHERE id = CAST($1 AS uuid) AND status = 'RUNNING'
            """,
            job_id, file_name, file_path, file_size, bytes_written, retention_hours,
        )
        return res.endswith(" 1")

    async def mark_failed(self, job_id, *, error, retention_hours):
        res = await db.execute(
            """
            UPDATE isf_auth.export_job
            SET status = 'FAILED', error = $2, file_path = NULL, finished_at = NOW(),
                expires_at = NOW() + make_interval(hours => $3)
            WHERE id = CAST($1 AS uuid) AND status IN ('QUEUED','RUNNING')
            """,
            job_id, error[:500], retention_hours,
        )
        return res.endswith(" 1")

    async def delete(self, job_id, user_id):
        return _row(await db.fetch_one(
            "DELETE FROM isf_auth.export_job WHERE id = CAST($1 AS uuid) AND user_id = $2 RETURNING *",
            job_id, user_id,
        ))

    @asynccontextmanager
    async def sweep_lock(self):
        async with db.get_pool().acquire() as conn:
            acquired = await conn.fetchval("SELECT pg_try_advisory_lock(CAST($1 AS bigint))", _SWEEP_LOCK_ID)
            try:
                yield bool(acquired)
            finally:
                if acquired:
                    await conn.execute("SELECT pg_advisory_unlock(CAST($1 AS bigint))", _SWEEP_LOCK_ID)

    async def expire_due(self):
        rows = await db.fetch_all(
            "UPDATE isf_auth.export_job SET status = 'EXPIRED', file_path = NULL "
            "WHERE status IN ('DONE','FAILED') AND expires_at < NOW() RETURNING id, format"
        )
        return [_row(r) for r in rows]

    async def fail_stale(self, *, minutes, error, retention_hours):
        rows = await db.fetch_all(
            """
            UPDATE isf_auth.export_job
            SET status = 'FAILED', error = $2, file_path = NULL, finished_at = NOW(),
                expires_at = NOW() + make_interval(hours => $3)
            WHERE status IN ('QUEUED','RUNNING')
              AND COALESCE(heartbeat_at, created_at) < NOW() - make_interval(mins => $1)
            RETURNING id, format, user_id, title
            """,
            minutes, error, retention_hours,
        )
        return [_row(r) for r in rows]

    async def live_ids(self, ids):
        if not ids:
            return set()
        rows = await db.fetch_all(
            "SELECT CAST(id AS text) AS id FROM isf_auth.export_job "
            "WHERE id = ANY(CAST($1 AS uuid[])) AND status IN ('QUEUED','RUNNING','DONE')",
            ids,
        )
        return {r["id"] for r in rows}

    async def purge_expired(self, *, days):
        res = await db.execute(
            "DELETE FROM isf_auth.export_job WHERE status = 'EXPIRED' "
            "AND COALESCE(finished_at, created_at) < NOW() - make_interval(days => $1)",
            days,
        )
        try:
            return int(res.rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    async def push_subscriptions(self, user_id):
        return await db.fetch_all(
            "SELECT id, endpoint, p256dh, auth FROM isf_auth.push_subscription WHERE user_id = $1 ORDER BY id",
            user_id,
        )

    async def delete_subscription(self, subscription_id):
        await db.execute("DELETE FROM isf_auth.push_subscription WHERE id = $1", subscription_id)


def get_store(app) -> ExportStore:
    store = getattr(app.state, "export_store", None)
    if store is None:
        store = PgExportStore()
        app.state.export_store = store
    return store


# ── Runner ───────────────────────────────────────────────────────────────────

_tasks: dict[str, asyncio.Task] = {}
_cancelled: set[str] = set()
_semaphores: dict[int, asyncio.Semaphore] = {}


def _semaphore() -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    sem = _semaphores.get(loop_id)
    if sem is None:
        sem = _semaphores[loop_id] = asyncio.Semaphore(MAX_PARALLEL_JOBS)
    return sem


class JobAborted(Exception):
    """Baris job hilang / bukan RUNNING lagi (dihapus dari instance lain)."""


class UpstreamFailed(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@asynccontextmanager
async def open_upstream(path: str, params: dict) -> AsyncIterator[httpx.Response]:
    """Stream GET ke report-api (dipatch di test)."""
    url = f"{default_settings.report_api_base_url}{path}"
    timeout = httpx.Timeout(UPSTREAM_TIMEOUT, connect=10.0)
    async with internal_client(timeout=timeout) as client:
        async with client.stream("GET", url, params=params) as response:
            yield response


async def _upstream_error(response: httpx.Response) -> str:
    """Pesan aman dari body error report-api (envelope `{error:{message}}`), dipotong."""
    try:
        body = await response.aread()
        message = json.loads(body[:20000]).get("error", {}).get("message")
    except Exception:  # noqa: BLE001 — body non-JSON
        message = None
    if isinstance(message, str) and message.strip():
        clean = re.sub(r"[\x00-\x1f]+", " ", message).strip()[:300]
        return f"Export gagal: {clean}"
    return f"Export gagal: server laporan mengembalikan status {response.status_code}."


async def _wait_slot(store: ExportStore, job_id: str) -> None:
    """Tunggu slot semaphore sambil menjaga heartbeat QUEUED (agar tidak dianggap basi)."""
    sem = _semaphore()
    while True:
        try:
            await asyncio.wait_for(sem.acquire(), timeout=60)
            return
        except asyncio.TimeoutError:
            if not await store.touch(job_id):
                raise JobAborted() from None


async def _heartbeat(store: ExportStore, job_id: str, progress: dict, owner: asyncio.Task) -> None:
    """Perbarui heartbeat + bytes_written berkala — juga saat menunggu byte pertama dari report-api.

    Baris hilang/bukan RUNNING (dihapus dari instance lain) → batalkan task pemilik."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            alive = await store.touch(job_id, progress["written"])
        except Exception as exc:  # noqa: BLE001 — DB sesaat gagal: coba lagi di detak berikutnya
            logger.warning("Export heartbeat failed job_id=%s type=%s", job_id, type(exc).__name__)
            continue
        if not alive:
            progress["aborted"] = True
            owner.cancel()
            return


async def run_job(job: dict, store: ExportStore, cfg=None) -> None:
    """Eksekusi satu job sampai DONE/FAILED. Aman dibatalkan (`task.cancel()`)."""
    cfg = cfg or default_settings
    job_id, fmt = job["id"], job["format"]
    spec = REPORTS[job["report"]]
    part = part_path_for(job_id, fmt, cfg)
    final = file_path_for(job_id, fmt, cfg)
    acquired = False
    beat: asyncio.Task | None = None
    progress = {"written": 0, "aborted": False}
    outcome: tuple[str, str] | None = None  # ("DONE"|"FAILED", judul job)
    try:
        try:
            await _wait_slot(store, job_id)
            acquired = True
            if not await store.mark_running(job_id):
                raise JobAborted()
            beat = asyncio.create_task(_heartbeat(store, job_id, progress, asyncio.current_task()))
            params = upstream_params(spec, fmt, job["params"])
            async with open_upstream(spec.paths[fmt], params) as response:
                if response.status_code != 200:
                    raise UpstreamFailed(await _upstream_error(response))
                file_name = sanitize_file_name(
                    response.headers.get("content-disposition"), fmt,
                    f"{spec.file_stem}_{params.get('begin', '')}_{params.get('end', '')}",
                )
                fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as fh:
                    async for chunk in response.aiter_bytes():
                        if chunk:
                            fh.write(chunk)
                            progress["written"] += len(chunk)
                    fh.flush()
                    os.fsync(fh.fileno())
            if progress["written"] == 0:
                raise UpstreamFailed(MSG_NO_DATA)
            beat.cancel()
            os.replace(part, final)
            if not await store.mark_done(
                job_id, file_name=file_name, file_path=final.name, file_size=final.stat().st_size,
                bytes_written=progress["written"], retention_hours=retention_hours(cfg),
            ):
                raise JobAborted()
            outcome = ("DONE", job["title"])
        except asyncio.CancelledError:
            if not progress["aborted"]:
                raise
            # Dibatalkan oleh heartbeat sendiri (baris hilang) → perlakukan sebagai abort biasa.
            asyncio.current_task().uncancel()
            raise JobAborted() from None
    except asyncio.CancelledError:
        remove_job_files(job_id, fmt, cfg)
        if job_id not in _cancelled:
            # Shutdown proses: tandai gagal agar user tahu harus mengulang.
            with suppress(Exception):
                await store.mark_failed(job_id, error=MSG_RESTARTED, retention_hours=retention_hours(cfg))
        raise
    except JobAborted:
        remove_job_files(job_id, fmt, cfg)
    except Exception as exc:  # noqa: BLE001 — semua kegagalan → FAILED dengan pesan aman
        remove_job_files(job_id, fmt, cfg)
        if isinstance(exc, UpstreamFailed):
            message = exc.message
        elif isinstance(exc, httpx.TimeoutException):
            message = MSG_TIMEOUT
        else:
            message = MSG_GENERIC
            logger.warning("Export job failed job_id=%s type=%s", job_id, type(exc).__name__)
        try:
            if await store.mark_failed(job_id, error=message, retention_hours=retention_hours(cfg)):
                outcome = ("FAILED", job["title"])
        except Exception as db_exc:  # noqa: BLE001
            logger.warning("Export job mark_failed error job_id=%s type=%s", job_id, type(db_exc).__name__)
    finally:
        if beat is not None:
            beat.cancel()
        if acquired:
            _semaphore().release()
    if outcome is not None:
        await notify(store, job["user_id"], outcome[0], outcome[1], cfg)


def start_job(job: dict, store: ExportStore, cfg=None) -> asyncio.Task:
    task = asyncio.create_task(run_job(job, store, cfg), name=f"export-{job['id']}")
    _tasks[job["id"]] = task

    def _done(t: asyncio.Task, job_id: str = job["id"]) -> None:
        if _tasks.get(job_id) is t:
            _tasks.pop(job_id, None)
        _cancelled.discard(job_id)
        if not t.cancelled() and t.exception() is not None:
            logger.warning("Export task crashed job_id=%s type=%s", job_id, type(t.exception()).__name__)

    task.add_done_callback(_done)
    return task


def cancel_job_task(job_id: str) -> bool:
    task = _tasks.get(job_id)
    if task is None or task.done():
        return False
    _cancelled.add(job_id)
    task.cancel()
    return True


async def delete_job(store: ExportStore, job_id: str, user_id: str, cfg=None) -> dict | None:
    """Hapus job milik user: batalkan task lokal, hapus baris + file. None = bukan milik/tidak ada.

    Task di instance lain berhenti sendiri saat heartbeat mendapati barisnya hilang."""
    row = await store.delete(job_id, user_id)
    if row is None:
        return None
    task = _tasks.get(job_id)
    if cancel_job_task(job_id) and task is not None:
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5)
        except BaseException:  # noqa: BLE001 — CancelledError/timeout: file tetap dihapus di bawah
            pass
    remove_job_files(job_id, row["format"], cfg)
    return row


async def shutdown_jobs() -> None:
    """Lifespan shutdown: batalkan task (ditandai FAILED oleh run_job) sebelum pool ditutup."""
    tasks = [t for t in _tasks.values() if not t.done()]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks, timeout=5)


# ── Notifikasi ───────────────────────────────────────────────────────────────


async def notify(store: ExportStore, user_id: str, status: str, job_title: str, cfg=None) -> None:
    cfg = cfg or default_settings
    if not getattr(cfg, "push_enabled", False):
        return
    from app.services.push_notifier import deliver  # import lambat: hindari siklus impor

    payload = {
        "title": "Export siap diunduh" if status == "DONE" else "Export gagal",
        "body": job_title,
        "url": "/exports",
    }
    try:
        for sub in await store.push_subscriptions(user_id):
            if await deliver(sub, payload, cfg) == "gone":
                await store.delete_subscription(sub["id"])
    except Exception as exc:  # noqa: BLE001 — push opsional; FE juga polling
        logger.warning("Export push failed type=%s", type(exc).__name__)


# ── Sweeper ──────────────────────────────────────────────────────────────────


async def sweep_once(store: ExportStore, cfg=None) -> dict:
    cfg = cfg or default_settings
    stats = {"expired": 0, "stale": 0, "orphans": 0, "purged": 0, "skipped": False}
    async with store.sweep_lock() as acquired:
        if not acquired:
            stats["skipped"] = True
            return stats
        for row in await store.expire_due():
            remove_job_files(row["id"], row["format"], cfg)
            stats["expired"] += 1
        for row in await store.fail_stale(minutes=STALE_AFTER_MINUTES, error=MSG_RESTARTED,
                                          retention_hours=retention_hours(cfg)):
            remove_job_files(row["id"], row["format"], cfg)
            stats["stale"] += 1
            if row.get("user_id"):
                await notify(store, row["user_id"], "FAILED", row.get("title") or "Export", cfg)
        stats["orphans"] = await _sweep_orphans(store, cfg)
        stats["purged"] = await store.purge_expired(days=PURGE_EXPIRED_AFTER_DAYS)
    return stats


async def _sweep_orphans(store: ExportStore, cfg) -> int:
    """Hapus file `<uuid>.<fmt>[.part]` tanpa job hidup. File lain di EXPORT_DIR tidak disentuh."""
    directory = export_dir(cfg)
    now = time.time()
    candidates: dict[str, list[Path]] = {}
    for entry in directory.iterdir():
        match = _FILE_RE.match(entry.name)
        if not match or not entry.is_file():
            continue
        try:
            if now - entry.stat().st_mtime < ORPHAN_MIN_AGE_SECONDS:
                continue
        except FileNotFoundError:
            continue
        candidates.setdefault(match.group(1), []).append(entry)
    if not candidates:
        return 0
    live = await store.live_ids(list(candidates))
    removed = 0
    for job_id, paths in candidates.items():
        if job_id in live:
            continue
        for path in paths:
            _unlink(path)
            removed += 1
    return removed


async def run_sweeper(store: ExportStore, cfg=None) -> None:
    while True:
        try:
            stats = await sweep_once(store, cfg)
            if any(stats[k] for k in ("expired", "stale", "orphans", "purged")):
                logger.info("Export sweep %s", stats)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Export sweep failed type=%s", type(exc).__name__)
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
