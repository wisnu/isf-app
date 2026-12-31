"""Log JSON per permintaan. File ini identik di bff-api, api-python, dan report-api."""

from __future__ import annotations

import asyncio
import json
import logging
import time

import pytest
from fastapi import APIRouter, BackgroundTasks, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app.shared.errors import install_error_handling
from app.shared.request_log import RequestLogMiddleware, install_request_log


@pytest.fixture
def lines():
    out: list[dict] = []

    class Capture(logging.Handler):
        def emit(self, record):
            assert "\n" not in record.getMessage()
            out.append(json.loads(record.getMessage()))

    handler = Capture()
    log = logging.getLogger("app.request")
    log.addHandler(handler)
    yield out
    log.removeHandler(handler)


@pytest.fixture
def client(lines):
    app = FastAPI()
    install_error_handling(app)

    @app.get("/donor/{donor_id}")
    async def donor(donor_id: int):
        return {}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("rahasia")

    @app.get("/background")
    async def background(tasks: BackgroundTasks):
        tasks.add_task(time.sleep, 0.3)
        return {}

    @app.get("/stream")
    async def stream():
        async def parts():
            yield b"a"
            await asyncio.sleep(0.1)
            yield b"b"
        return StreamingResponse(parts())

    @app.get("/broken")
    async def broken():
        async def parts():
            yield b"a"
            raise RuntimeError("putus")
        return StreamingResponse(parts())

    @app.get("/health")
    def health():
        return {}

    @app.get("/ready")
    def ready():
        raise RuntimeError("mati")

    inner = APIRouter(prefix="/visit")
    inner.add_api_route("/{visit_id}/file/{name:path}", health)
    outer = APIRouter(prefix="/distribution")
    outer.include_router(inner)
    app.include_router(outer, prefix="/api")
    app.include_router(inner, prefix="/cabang/{branch}")

    install_request_log(app, "uji")
    return TestClient(app, raise_server_exceptions=False)


def test_satu_baris_tanpa_data_pribadi(client, lines):
    client.get("/donor/98765?search=Budi&nik=3201", headers={"X-Request-ID": "abc-1"})
    [row] = lines
    assert row.pop("ts").endswith("+00:00")
    assert row.pop("duration_ms") >= 0
    assert row == {
        "event": "request", "service": "uji", "request_id": "abc-1",
        "method": "GET", "route": "/donor/{donor_id}", "status": 200,
    }


def test_rute_bertingkat_lengkap_tanpa_nilai_parameter(client, lines):
    client.get("/api/distribution/visit/98765/file/a/Budi.pdf")
    client.get("/cabang/RAHASIA/visit/98765/file/Budi.pdf")
    assert lines[0]["route"] == "/api/distribution/visit/{visit_id}/file/{name}"
    assert lines[1]["route"].endswith("/{visit_id}/file/{name}")
    assert not any(v in json.dumps(lines) for v in ("98765", "Budi", "RAHASIA"))


def test_status_gagal_tetap_tercatat(client, lines):
    client.get("/donor/bukan-angka")
    client.get("/tidak-ada/3201")
    res = client.get("/boom")
    assert [(r["route"], r["status"]) for r in lines] == [("/donor/{donor_id}", 422), (None, 404), ("/boom", 500)]
    assert lines[2]["request_id"] == res.headers["X-Request-ID"]
    assert "rahasia" not in json.dumps(lines)


def test_durasi_mencakup_stream_bukan_background(client, lines):
    client.get("/background")
    client.get("/stream")
    assert lines[0]["duration_ms"] < 250
    assert lines[1]["duration_ms"] >= 95


def test_respons_terputus_ditandai(client, lines):
    client.get("/broken")
    [row] = lines
    assert (row["status"], row["complete"]) == (200, False)


def test_health_hanya_dicatat_bila_gagal(client, lines):
    client.get("/health")
    assert lines == []
    client.get("/ready")
    assert [(r["route"], r["status"]) for r in lines] == [("/ready", 500)]


def test_access_log_uvicorn_diganti(client):
    assert logging.getLogger("uvicorn.access").disabled is True


def test_terpasang_di_aplikasi_sebagai_lapisan_terluar():
    try:
        from app.main import create_app
        app = create_app()
    except ImportError:
        from app.main import app
    assert app.user_middleware[0].cls is RequestLogMiddleware
