"""#52 Fase 2 — export di belakang layar: route /api/exports, runner, sweeper, push.

Tanpa DB/jaringan: store in-memory (`FakeStore`) + upstream report-api palsu (httpx.Response).
"""
from __future__ import annotations

import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.services import export_jobs as jobs
from app.shared.config import Settings
from tests.test_security_hardening import _full_client

_GL = [{"menu_key": "finance.reports.general_ledger", "actions": ["view"]}]
_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}
_BODY = {"report": "general_ledger", "format": "csv", "params": {"begin": "2026-01-01", "end": "2026-12-23"}}


def _now():
    return datetime.now(timezone.utc)


class FakeStore:
    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.subs: dict[str, list[dict]] = {}
        self.deleted_subs: list[int] = []
        self.lock_free = True

    def _active(self, job_id):
        return job_id in self.rows and self.rows[job_id]["status"] in ("QUEUED", "RUNNING")

    async def create(self, *, job_id, user_id, report, fmt, title, params, max_active):
        active = sum(1 for r in self.rows.values() if r["user_id"] == user_id and r["status"] in ("QUEUED", "RUNNING"))
        if active >= max_active:
            return None
        row = {"id": job_id, "user_id": user_id, "report": report, "format": fmt, "title": title,
               "params": dict(params), "status": "QUEUED", "bytes_written": 0, "file_name": None,
               "file_size": None, "file_path": None, "error": None, "created_at": _now(),
               "started_at": None, "finished_at": None, "expires_at": None, "heartbeat_at": _now()}
        self.rows[job_id] = row
        return dict(row)

    async def get(self, job_id):
        row = self.rows.get(job_id)
        return dict(row) if row else None

    async def list_for_user(self, user_id):
        rows = [r for r in self.rows.values() if r["user_id"] == user_id and r["status"] != "EXPIRED"]
        return [dict(r) for r in sorted(rows, key=lambda r: r["created_at"], reverse=True)]

    async def mark_running(self, job_id):
        if self.rows.get(job_id, {}).get("status") != "QUEUED":
            return False
        self.rows[job_id].update(status="RUNNING", started_at=_now(), heartbeat_at=_now())
        return True

    async def touch(self, job_id, bytes_written=None):
        if not self._active(job_id):
            return False
        self.rows[job_id]["heartbeat_at"] = _now()
        if bytes_written is not None:
            self.rows[job_id]["bytes_written"] = bytes_written
        return True

    async def mark_done(self, job_id, *, file_name, file_path, file_size, bytes_written, retention_hours):
        if self.rows.get(job_id, {}).get("status") != "RUNNING":
            return False
        now = _now()
        self.rows[job_id].update(status="DONE", file_name=file_name, file_path=file_path, file_size=file_size,
                                 bytes_written=bytes_written, finished_at=now,
                                 expires_at=now + timedelta(hours=retention_hours))
        return True

    async def mark_failed(self, job_id, *, error, retention_hours):
        if not self._active(job_id):
            return False
        now = _now()
        self.rows[job_id].update(status="FAILED", error=error, finished_at=now, file_path=None,
                                 expires_at=now + timedelta(hours=retention_hours))
        return True

    async def delete(self, job_id, user_id):
        row = self.rows.get(job_id)
        if not row or row["user_id"] != user_id:
            return None
        return self.rows.pop(job_id)

    @asynccontextmanager
    async def sweep_lock(self):
        yield self.lock_free

    async def expire_due(self):
        out = []
        for r in self.rows.values():
            if r["status"] in ("DONE", "FAILED") and r["expires_at"] and r["expires_at"] < _now():
                r.update(status="EXPIRED", file_path=None)
                out.append({"id": r["id"], "format": r["format"]})
        return out

    async def fail_stale(self, *, minutes, error, retention_hours):
        out = []
        for r in self.rows.values():
            if r["status"] in ("QUEUED", "RUNNING") and r["heartbeat_at"] < _now() - timedelta(minutes=minutes):
                r.update(status="FAILED", error=error, finished_at=_now(),
                         expires_at=_now() + timedelta(hours=retention_hours))
                out.append({"id": r["id"], "format": r["format"], "user_id": r["user_id"], "title": r["title"]})
        return out

    async def live_ids(self, ids):
        return {i for i in ids if self.rows.get(i, {}).get("status") in ("QUEUED", "RUNNING", "DONE")}

    async def purge_expired(self, *, days):
        return 0

    async def push_subscriptions(self, user_id):
        return list(self.subs.get(user_id, []))

    async def delete_subscription(self, subscription_id):
        self.deleted_subs.append(subscription_id)


@pytest.fixture
def cfg(tmp_path):
    return Settings(app_env="test", session_secret="test-secret-12345", export_dir=str(tmp_path / "exports"))


@pytest.fixture(autouse=True)
def _clean_registry():
    jobs._tasks.clear()
    jobs._cancelled.clear()
    jobs._semaphores.clear()
    yield
    jobs._tasks.clear()
    jobs._cancelled.clear()
    jobs._semaphores.clear()


def _client(session, cfg, store, menus=None):
    c = _full_client(_GL if menus is None else menus, session)
    c.app.state.settings = cfg
    c.app.state.export_store = store
    return c


def _upstream(response: httpx.Response, calls: list | None = None):
    @asynccontextmanager
    async def fake(path, params):
        if calls is not None:
            calls.append((path, dict(params)))
        yield response
    return fake


def _csv_response(body=b"a,b\n1,2\n", name="bukubesar_2026.csv"):
    return httpx.Response(200, content=body, headers={"content-disposition": f'attachment; filename="{name}"'})


# ── Config ───────────────────────────────────────────────────────────────────
def test_config_endpoint_returns_effective_values(cfg):
    c = _client(_SINGLE, cfg.model_copy(update={"export_retention_hours": 48, "export_max_active_per_user": 3}),
                FakeStore())
    r = c.get("/api/exports/config")
    assert r.status_code == 200
    assert r.json()["data"] == {"retention_hours": 48, "max_active_per_user": 3}


@pytest.mark.parametrize("raw,expected", [("12", 12), ("0", 24), ("169", 24), ("abc", 24), ("168", 168)])
def test_retention_env_bounded(monkeypatch, raw, expected):
    monkeypatch.setenv("EXPORT_RETENTION_HOURS", raw)
    assert Settings().export_retention_hours == expected


def test_max_active_env_invalid_defaults(monkeypatch):
    monkeypatch.setenv("EXPORT_MAX_ACTIVE_PER_USER", "x")
    assert Settings().export_max_active_per_user == 2


def test_config_requires_login(cfg):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.test_security_hardening import _FakeDB

    app = create_app(cfg)
    app.state.auth_db = _FakeDB([])
    r = TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}).get("/api/exports/config")
    assert r.status_code == 401


# ── Create: validasi, RBAC, limit ────────────────────────────────────────────
def test_create_single_branch_stores_primary_branch(cfg):
    store = FakeStore()
    with patch.object(jobs, "start_job") as start:
        r = _client(_SINGLE, cfg, store).post("/api/exports", json=_BODY)
    assert r.status_code == 202, r.text
    data = r.json()["data"]
    assert data["status"] == "QUEUED"
    assert data["params"] == {"begin": "2026-01-01", "end": "2026-12-23", "branch": "001"}
    assert data["title"] == "Buku Besar · 001 · 01-01-2026 s/d 23-12-2026"
    assert "file_path" not in data and "user_id" not in data
    start.assert_called_once()
    assert store.rows[data["id"]]["user_id"] == "U1"


def test_create_all_access_konsolidasi_and_scope_dropped_for_csv(cfg):
    store = FakeStore()
    body = {**_BODY, "params": {**_BODY["params"], "branch": "ALL", "scope": "summary", "account": "420102"}}
    with patch.object(jobs, "start_job"):
        r = _client(_ALL, cfg, store).post("/api/exports", json=body)
    assert r.status_code == 202, r.text
    data = r.json()["data"]
    assert data["params"] == {"begin": "2026-01-01", "end": "2026-12-23", "account": "420102"}
    assert data["title"].startswith("Buku Besar · Semua Cabang · Akun 420102")


def test_create_xlsx_keeps_scope(cfg):
    store = FakeStore()
    body = {**_BODY, "format": "xlsx", "params": {**_BODY["params"], "scope": "detail"}}
    with patch.object(jobs, "start_job"):
        r = _client(_ALL, cfg, store).post("/api/exports", json=body)
    assert r.json()["data"]["params"]["scope"] == "detail"


def test_create_single_other_branch_403(cfg):
    store = FakeStore()
    body = {**_BODY, "params": {**_BODY["params"], "branch": "009"}}
    with patch.object(jobs, "start_job") as start:
        r = _client(_SINGLE, cfg, store).post("/api/exports", json=body)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    start.assert_not_called()
    assert not store.rows


def test_create_without_menu_403(cfg):
    store = FakeStore()
    with patch.object(jobs, "start_job") as start:
        r = _client(_ALL, cfg, store, menus=[{"menu_key": "finance.coa", "actions": ["view"]}]).post(
            "/api/exports", json=_BODY)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"
    start.assert_not_called()


@pytest.mark.parametrize("body", [
    {**_BODY, "params": {**_BODY["params"], "evil": "1"}},
    {**_BODY, "format": "pdf"},
    {**_BODY, "report": "trial_balance"},
    {**_BODY, "params": {"begin": "2026-13-01", "end": "2026-12-23"}},
    {**_BODY, "params": {"begin": "2026-12-24", "end": "2026-12-23"}},
    {**_BODY, "params": {"begin": "2026-01-01"}},
    {**_BODY, "params": {**_BODY["params"], "account": "../../etc"}},
    {**_BODY, "params": {**_BODY["params"], "scope": "all"}},
    {**_BODY, "extra": 1},
])
def test_create_validation_422(cfg, body):
    store = FakeStore()
    with patch.object(jobs, "start_job") as start:
        r = _client(_ALL, cfg, store).post("/api/exports", json=body)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    start.assert_not_called()


def test_create_limit_429(cfg):
    store = FakeStore()
    c = _client(_SINGLE, cfg, store)
    with patch.object(jobs, "start_job"):
        assert c.post("/api/exports", json=_BODY).status_code == 202
        assert c.post("/api/exports", json=_BODY).status_code == 202
        r = c.post("/api/exports", json=_BODY)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "TOO_MANY_JOBS"
    assert "Maksimal 2 export" in r.json()["error"]["message"]


def test_create_limit_follows_config(cfg):
    store = FakeStore()
    c = _client(_SINGLE, cfg.model_copy(update={"export_max_active_per_user": 1}), store)
    with patch.object(jobs, "start_job"):
        assert c.post("/api/exports", json=_BODY).status_code == 202
        assert c.post("/api/exports", json=_BODY).status_code == 429


# ── List / get ───────────────────────────────────────────────────────────────
def _seed(store, user_id="U1", status="DONE", fmt="csv", branch="001", expires_in=timedelta(hours=1), **extra):
    job_id = str(uuid.uuid4())
    now = _now()
    params = {"begin": "2026-01-01", "end": "2026-12-23"}
    if branch:
        params["branch"] = branch
    store.rows[job_id] = {"id": job_id, "user_id": user_id, "report": "general_ledger", "format": fmt,
                          "title": "Buku Besar", "params": params, "status": status, "bytes_written": 3,
                          "file_name": "bukubesar.csv", "file_size": 3, "file_path": f"{job_id}.{fmt}",
                          "error": None, "created_at": now, "started_at": now, "finished_at": now,
                          "expires_at": now + expires_in if expires_in is not None else None,
                          "heartbeat_at": now, **extra}
    return job_id


def test_list_only_own_non_expired(cfg):
    store = FakeStore()
    mine = _seed(store)
    _seed(store, status="EXPIRED")
    _seed(store, user_id="OTHER")
    r = _client(_SINGLE, cfg, store).get("/api/exports")
    assert r.status_code == 200
    assert [j["id"] for j in r.json()["data"]] == [mine]


def test_get_not_owner_404(cfg):
    store = FakeStore()
    other = _seed(store, user_id="OTHER")
    c = _client(_SINGLE, cfg, store)
    assert c.get(f"/api/exports/{other}").status_code == 404
    assert c.get("/api/exports/not-a-uuid").status_code == 404


# ── Download ─────────────────────────────────────────────────────────────────
def _write_file(cfg, job_id, fmt="csv", body=b"a,b"):
    path = jobs.file_path_for(job_id, fmt, cfg)
    path.write_bytes(body)
    return path


def test_download_done_attachment(cfg):
    store = FakeStore()
    job_id = _seed(store)
    _write_file(cfg, job_id)
    r = _client(_SINGLE, cfg, store).get(f"/api/exports/{job_id}/download")
    assert r.status_code == 200
    assert r.content == b"a,b"
    assert r.headers["content-disposition"].startswith("attachment")
    assert "bukubesar.csv" in r.headers["content-disposition"]


def test_download_not_owner_404(cfg):
    store = FakeStore()
    job_id = _seed(store, user_id="OTHER")
    _write_file(cfg, job_id)
    assert _client(_SINGLE, cfg, store).get(f"/api/exports/{job_id}/download").status_code == 404


@pytest.mark.parametrize("status", ["QUEUED", "RUNNING", "FAILED"])
def test_download_not_ready_409(cfg, status):
    store = FakeStore()
    job_id = _seed(store, status=status)
    r = _client(_SINGLE, cfg, store).get(f"/api/exports/{job_id}/download")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "NOT_READY"


@pytest.mark.parametrize("status,expires_in", [("EXPIRED", timedelta(hours=1)), ("DONE", timedelta(seconds=-1))])
def test_download_expired_410(cfg, status, expires_in):
    store = FakeStore()
    job_id = _seed(store, status=status, expires_in=expires_in)
    _write_file(cfg, job_id)
    r = _client(_SINGLE, cfg, store).get(f"/api/exports/{job_id}/download")
    assert r.status_code == 410
    assert r.json()["error"]["code"] == "EXPIRED"


def test_download_menu_revoked_403(cfg):
    store = FakeStore()
    job_id = _seed(store)
    _write_file(cfg, job_id)
    c = _client(_SINGLE, cfg, store, menus=[{"menu_key": "finance.coa", "actions": ["view"]}])
    r = c.get(f"/api/exports/{job_id}/download")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"


def test_download_consolidated_job_after_downgrade_to_single_403(cfg):
    store = FakeStore()
    job_id = _seed(store, branch=None)
    _write_file(cfg, job_id)
    r = _client(_SINGLE, cfg, store).get(f"/api/exports/{job_id}/download")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"


# ── Runner ───────────────────────────────────────────────────────────────────
async def _create_job(store, user_id="U1", fmt="csv", params=None):
    params = params or {"begin": "2026-01-01", "end": "2026-12-23", "branch": "001"}
    return await store.create(job_id=str(uuid.uuid4()), user_id=user_id, report="general_ledger", fmt=fmt,
                              title="Buku Besar · 001", params=params, max_active=5)


def test_runner_done_writes_file_and_pushes(cfg):
    store = FakeStore()
    store.subs["U1"] = [{"id": 7, "endpoint": "https://fcm.googleapis.com/x", "p256dh": "k", "auth": "a"}]
    calls: list = []
    deliver = AsyncMock(return_value="ok")
    pushed_cfg = cfg.model_copy(update={"vapid_public_key": "p", "vapid_private_key": "k", "vapid_subject": "mailto:x"})

    async def go():
        job = await _create_job(store, params={"begin": "2026-01-01", "end": "2026-12-23", "branch": "001",
                                               "scope": "detail"})
        with patch.object(jobs, "open_upstream", _upstream(_csv_response(name="../../evil name?.csv"), calls)), \
                patch("app.services.push_notifier.deliver", deliver):
            await jobs.run_job(job, store, pushed_cfg)
        return job["id"]

    job_id = asyncio.run(go())
    row = store.rows[job_id]
    assert row["status"] == "DONE"
    assert row["file_name"] == "evil name.csv"
    assert row["file_path"] == f"{job_id}.csv"
    assert row["bytes_written"] == row["file_size"] == len(b"a,b\n1,2\n")
    assert row["expires_at"] - row["finished_at"] == timedelta(hours=24)
    assert jobs.file_path_for(job_id, "csv", cfg).read_bytes() == b"a,b\n1,2\n"
    assert not jobs.part_path_for(job_id, "csv", cfg).exists()
    # scope tidak diteruskan untuk CSV; branch diteruskan
    assert calls == [("/api/finance/report/general-ledger/export.csv",
                      {"begin": "2026-01-01", "end": "2026-12-23", "branch": "001"})]
    sub, payload, _ = deliver.await_args.args
    assert sub["id"] == 7
    assert payload == {"title": "Export siap diunduh", "body": "Buku Besar · 001", "url": "/exports"}


def test_runner_retention_from_config_at_finish(cfg):
    store = FakeStore()

    async def go():
        job = await _create_job(store)
        with patch.object(jobs, "open_upstream", _upstream(_csv_response())):
            await jobs.run_job(job, store, cfg.model_copy(update={"export_retention_hours": 6}))
        return job["id"]

    row = store.rows[asyncio.run(go())]
    assert row["expires_at"] - row["finished_at"] == timedelta(hours=6)


def test_runner_upstream_error_failed_with_safe_message(cfg):
    store = FakeStore()
    deliver = AsyncMock(return_value="gone")
    store.subs["U1"] = [{"id": 9, "endpoint": "e", "p256dh": "k", "auth": "a"}]
    pushed_cfg = cfg.model_copy(update={"vapid_public_key": "p", "vapid_private_key": "k", "vapid_subject": "mailto:x"})
    upstream = httpx.Response(422, json={"error": {"code": "REPORT_TOO_LARGE", "message": "Data terlalu besar"}})

    async def go():
        job = await _create_job(store)
        with patch.object(jobs, "open_upstream", _upstream(upstream)), \
                patch("app.services.push_notifier.deliver", deliver):
            await jobs.run_job(job, store, pushed_cfg)
        return job["id"]

    job_id = asyncio.run(go())
    row = store.rows[job_id]
    assert row["status"] == "FAILED"
    assert row["error"] == "Export gagal: Data terlalu besar"
    assert row["expires_at"] is not None
    assert not list(jobs.export_dir(cfg).iterdir())
    assert deliver.await_args.args[1]["title"] == "Export gagal"
    assert store.deleted_subs == [9]  # endpoint 410 → subscription dihapus


def test_runner_non_json_error_and_exception_generic(cfg):
    store = FakeStore()

    @asynccontextmanager
    async def boom(path, params):
        raise RuntimeError("password=secret host=db")
        yield  # pragma: no cover

    async def go():
        a = await _create_job(store)
        with patch.object(jobs, "open_upstream", _upstream(httpx.Response(503, content=b"<html>"))):
            await jobs.run_job(a, store, cfg)
        b = await _create_job(store)
        with patch.object(jobs, "open_upstream", boom):
            await jobs.run_job(b, store, cfg)
        return a["id"], b["id"]

    a, b = asyncio.run(go())
    assert store.rows[a]["error"] == "Export gagal: server laporan mengembalikan status 503."
    assert store.rows[b]["error"] == jobs.MSG_GENERIC
    assert "secret" not in store.rows[b]["error"]


class _SlowStream(httpx.AsyncByteStream):
    def __init__(self, started: asyncio.Event):
        self.started = started

    async def __aiter__(self):
        yield b"part1"
        self.started.set()
        await asyncio.sleep(30)
        yield b"part2"


def test_delete_cancels_running_job_and_removes_part(cfg):
    store = FakeStore()

    async def go():
        started = asyncio.Event()
        job = await _create_job(store)
        response = httpx.Response(200, stream=_SlowStream(started))
        with patch.object(jobs, "open_upstream", _upstream(response)):
            task = jobs.start_job(job, store, cfg)
            await asyncio.wait_for(started.wait(), 5)
            assert store.rows[job["id"]]["status"] == "RUNNING"
            assert jobs.part_path_for(job["id"], "csv", cfg).exists()
            row = await jobs.delete_job(store, job["id"], "U1", cfg)
            assert row is not None
            await asyncio.sleep(0)
            return job["id"], task

    job_id, task = asyncio.run(go())
    assert task.cancelled()
    assert job_id not in store.rows
    assert not jobs.part_path_for(job_id, "csv", cfg).exists()


def test_delete_route_not_owner_404_and_owner_204(cfg):
    store = FakeStore()
    other = _seed(store, user_id="OTHER")
    mine = _seed(store)
    path = _write_file(cfg, mine)
    c = _client(_SINGLE, cfg, store)
    assert c.delete(f"/api/exports/{other}").status_code == 404
    assert other in store.rows
    assert c.delete(f"/api/exports/{mine}").status_code == 204
    assert mine not in store.rows
    assert not path.exists()


def test_heartbeat_abort_when_row_removed_elsewhere(cfg, monkeypatch):
    """Baris dihapus dari instance lain → heartbeat membatalkan runner tanpa menandai FAILED."""
    store = FakeStore()
    monkeypatch.setattr(jobs, "HEARTBEAT_SECONDS", 0.01)

    async def go():
        started = asyncio.Event()
        job = await _create_job(store)
        with patch.object(jobs, "open_upstream", _upstream(httpx.Response(200, stream=_SlowStream(started)))):
            task = jobs.start_job(job, store, cfg)
            await asyncio.wait_for(started.wait(), 5)
            store.rows.pop(job["id"])
            await asyncio.wait_for(task, 5)
        return job["id"], task

    job_id, task = asyncio.run(go())
    assert not task.cancelled()
    assert not jobs.part_path_for(job_id, "csv", cfg).exists()


def test_shutdown_marks_running_job_failed(cfg):
    store = FakeStore()

    async def go():
        started = asyncio.Event()
        job = await _create_job(store)
        with patch.object(jobs, "open_upstream", _upstream(httpx.Response(200, stream=_SlowStream(started)))):
            jobs.start_job(job, store, cfg)
            await asyncio.wait_for(started.wait(), 5)
            await jobs.shutdown_jobs()
        return job["id"]

    row = store.rows[asyncio.run(go())]
    assert row["status"] == "FAILED"
    assert row["error"] == jobs.MSG_RESTARTED


# ── Sweeper ──────────────────────────────────────────────────────────────────
def _age(path, seconds=3600):
    old = time.time() - seconds
    os.utime(path, (old, old))


def test_sweeper_expired_stale_orphans(cfg):
    store = FakeStore()
    expired = _seed(store, expires_in=timedelta(seconds=-5))
    expired_file = _write_file(cfg, expired)
    fresh = _seed(store)
    fresh_file = _write_file(cfg, fresh)
    _age(fresh_file)
    stale = _seed(store, status="RUNNING", expires_in=None, heartbeat_at=_now() - timedelta(minutes=10))
    stale_part = jobs.part_path_for(stale, "csv", cfg)
    stale_part.write_bytes(b"x")
    orphan = jobs.file_path_for(str(uuid.uuid4()), "xlsx", cfg)
    orphan.write_bytes(b"x")
    _age(orphan)
    young_orphan = jobs.file_path_for(str(uuid.uuid4()), "csv", cfg)
    young_orphan.write_bytes(b"x")
    foreign = jobs.export_dir(cfg) / "README.txt"
    foreign.write_text("jangan dihapus")
    _age(foreign)

    stats = asyncio.run(jobs.sweep_once(store, cfg))

    assert store.rows[expired]["status"] == "EXPIRED" and not expired_file.exists()
    assert store.rows[stale]["status"] == "FAILED"
    assert store.rows[stale]["error"] == jobs.MSG_RESTARTED
    assert not stale_part.exists()
    assert not orphan.exists()
    assert young_orphan.exists()  # terlalu baru — bisa saja baris sedang dibuat
    assert fresh_file.exists() and store.rows[fresh]["status"] == "DONE"
    assert foreign.exists()
    assert stats["expired"] == 1 and stats["stale"] == 1 and stats["orphans"] == 1


def test_sweeper_skips_without_lock(cfg):
    store = FakeStore()
    store.lock_free = False
    expired = _seed(store, expires_in=timedelta(seconds=-5))
    assert asyncio.run(jobs.sweep_once(store, cfg))["skipped"] is True
    assert store.rows[expired]["status"] == "DONE"


# ── Helper ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("disposition,expected", [
    ('attachment; filename="bukubesar_2026.csv"', "bukubesar_2026.csv"),
    ('attachment; filename="../../etc/passwd"', "passwd.csv"),
    ("attachment; filename*=UTF-8''buku%20besar%2F..%2Fx.csv", "x.csv"),
    ('attachment; filename="laporan.xlsx"', "laporan.csv"),
    (None, "fallback.csv"),
    ('attachment; filename="...."', "fallback.csv"),
])
def test_sanitize_file_name(disposition, expected):
    assert jobs.sanitize_file_name(disposition, "csv", "fallback") == expected


def test_file_path_only_from_uuid(cfg):
    with pytest.raises(ValueError):
        jobs.file_path_for("../../etc/passwd", "csv", cfg)
    with pytest.raises(ValueError):
        jobs.file_path_for(str(uuid.uuid4()), "sh", cfg)
