"""BFF otorisasi zakat meneruskan field dispatch (S14) ke UI apa adanya.

UI otorisasi butuh `dispatch_error` (penanda PERLU_CEK_MANUAL), `dispatch_started_at`, dan
`dispatched_at` untuk menampilkan "Perlu cek manual" dan menghentikan auto-refresh.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _SINGLE, _full_client

_ROW = {
    "id": 7,
    "entity_type": "penghimpunan",
    "status": "PROCESSING",
    "payload": {},
    "dispatch_error": "PERLU_CEK_MANUAL: dispatcher dimulai tetapi tidak tercatat selesai",
    "dispatch_started_at": "2026-12-04T01:02:03+00:00",
    "dispatched_at": None,
}
_DISPATCH_FIELDS = ("dispatch_error", "dispatch_started_at", "dispatched_at")
_MENU = [{"menu_key": "finance.monitoring.authorization", "actions": ["view"]}]


def test_pending_list_forwards_dispatch_fields():
    downstream = httpx.Response(
        200, json={"data": [_ROW], "pagination": {"page": 1, "limit": 25, "total": 1, "total_pages": 1}}
    )
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=downstream)):
        r = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/pending/")
    assert r.status_code == 200
    row = r.json()["data"]["rows"][0]
    for f in _DISPATCH_FIELDS:
        assert f in row and row[f] == _ROW[f]


def test_submission_detail_forwards_dispatch_fields():
    downstream = httpx.Response(200, json={"data": _ROW, "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=downstream)):
        r = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/submission/7")
    assert r.status_code == 200
    data = r.json()["data"]
    for f in _DISPATCH_FIELDS:
        assert f in data and data[f] == _ROW[f]
