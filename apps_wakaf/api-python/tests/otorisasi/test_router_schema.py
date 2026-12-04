"""Router otorisasi: batas schema, scope_branch 404, route terpasang di /api."""
from __future__ import annotations

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app import main as api_main
from app.modules.finance.monitoring.authorization import repo
from app.modules.finance.monitoring.authorization import schema

P = '/api/finance/monitoring/authorization'


def test_schema_limits():
    with pytest.raises(ValidationError):
        schema.RejectIn(notes='')
    with pytest.raises(ValidationError):
        schema.RejectIn(notes='x' * 501)
    schema.RejectIn(notes='x' * 500)
    with pytest.raises(ValidationError):
        schema.ApproveIn(notes='x' * 501)
    for cls in (schema.BulkApproveIn, schema.BulkRejectIn):
        kw = {'notes': 'n'}
        with pytest.raises(ValidationError):
            cls(ids=[], **kw)
        with pytest.raises(ValidationError):
            cls(ids=list(range(101)), **kw)
        cls(ids=list(range(100)), **kw)


def test_routes_mounted_and_scope_branch_404(monkeypatch):
    seen = {}

    async def get_submission(sid, scope_branch=None):
        seen['scope'] = scope_branch
        return None

    monkeypatch.setattr(repo, 'get_submission', get_submission)
    c = TestClient(api_main.app)
    r = c.get(f'{P}/submission/5', params={'scope_branch': '001'})
    assert r.status_code == 404 and seen['scope'] == '001'
    r = c.post(f'{P}/submission/5/approve', params={'authorizer_id': 'SPV1', 'scope_branch': '001'}, json={})
    assert r.status_code == 404


def test_bulk_empty_ids_422():
    r = TestClient(api_main.app).post(f'{P}/bulk/reject', params={'authorizer_id': 'X'}, json={'ids': [], 'notes': 'n'})
    assert r.status_code == 422
