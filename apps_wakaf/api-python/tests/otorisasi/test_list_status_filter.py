"""List submission: filter multi-status + allowlist (halaman Otorisasi menampilkan PENDING+PROCESSING).

Tanpa Postgres: `repo.fetch_one/fetch_all` & `repo.list_submissions` di-monkeypatch.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.monitoring.authorization import repo
from app.modules.finance.monitoring.authorization import router as auth_router

URL = '/finance/monitoring/authorization/submissions/'


@pytest.fixture
def captured(monkeypatch):
    calls: list[dict] = []

    async def fake_list(**kw):
        calls.append(kw)
        return [], 0

    monkeypatch.setattr(repo, 'list_submissions', fake_list)
    return calls


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(auth_router.router)
    return TestClient(app)


def test_single_status_still_supported(client, captured):
    r = client.get(URL, params={'status': 'PENDING'})
    assert r.status_code == 200
    assert captured[0]['status'] == ['PENDING']


def test_comma_separated_statuses(client, captured):
    r = client.get(URL, params={'status': 'PENDING,PROCESSING'})
    assert r.status_code == 200
    assert captured[0]['status'] == ['PENDING', 'PROCESSING']


def test_repeated_status_params_dedup_and_case(client, captured):
    r = client.get(URL + '?status=PENDING&status=processing&status=PENDING')
    assert r.status_code == 200
    assert captured[0]['status'] == ['PENDING', 'PROCESSING']


def test_no_status_means_no_filter(client, captured):
    r = client.get(URL)
    assert r.status_code == 200
    assert captured[0]['status'] is None


@pytest.mark.parametrize('bad', ['BOGUS', 'PENDING,BOGUS', "PENDING' OR 1=1--"])
def test_invalid_status_422(client, captured, bad):
    r = client.get(URL, params={'status': bad})
    assert r.status_code == 422
    body = r.json()
    assert body['error']['code'] == 'VALIDATION_ERROR'
    assert 'PROCESSING' in body['error']['details']['allowed']
    assert captured == []  # repo tidak tersentuh


def test_branch_params_still_forwarded(client, captured):
    r = client.get(URL, params={'status': 'PENDING,PROCESSING', 'branch': '002', 'branch_access': 'single'})
    assert r.status_code == 200
    assert captured[0]['branch'] == '002'
    assert captured[0]['branch_access'] == 'single'


# ── repo: status → array param ─────────────────────────────────────────────────

class _Cap:
    def __init__(self):
        self.calls: list[tuple[str, tuple]] = []

    async def fetch_one(self, sql, *args):
        self.calls.append((sql, args))
        return {'n': 0}

    async def fetch_all(self, sql, *args):
        self.calls.append((sql, args))
        return []


@pytest.fixture
def cap(monkeypatch):
    c = _Cap()
    monkeypatch.setattr(repo, 'fetch_one', c.fetch_one)
    monkeypatch.setattr(repo, 'fetch_all', c.fetch_all)
    return c


@pytest.mark.parametrize('arg,expected', [
    (['PENDING', 'PROCESSING'], ['PENDING', 'PROCESSING']),
    ('PENDING', ['PENDING']),  # pemanggil lama (satu string) tetap jalan
    (None, None),
])
def test_repo_status_as_array(cap, arg, expected):
    asyncio.run(repo.list_submissions(status=arg, branch='002', branch_access='single'))
    assert len(cap.calls) == 2  # COUNT + SELECT
    for sql, args in cap.calls:
        assert 'ANY(CAST($3 AS text[]))' in sql
        assert args[2] == expected
        assert 's.branch_code = $5' in sql and args[4] == '002'
