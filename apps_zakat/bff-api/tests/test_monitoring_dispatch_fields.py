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
_MENU = [{"menu_key": "finance.monitoring.authorization", "actions": ["view", "edit"]}]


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


def _empty_list():
    return httpx.Response(
        200, json={"data": [], "pagination": {"page": 1, "limit": 25, "total": 0, "total_pages": 0}}
    )


def test_pending_list_requests_pending_and_processing():
    mock = AsyncMock(return_value=_empty_list())
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        r = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/pending/")
    assert r.status_code == 200
    params = mock.await_args.kwargs["params"]
    assert params["status"] == "PENDING,PROCESSING"
    # scoping branch sesi tetap diteruskan
    assert params["branch"] == _SINGLE["primary_branch"]
    assert params["branch_access"] == "single"


def test_pending_list_ignores_client_status_param():
    """Klien tidak bisa memperluas list Otorisasi ke status lain lewat query."""
    mock = AsyncMock(return_value=_empty_list())
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        r = _full_client(_MENU, _SINGLE).get(
            "/api/finance/monitoring/authorization/pending/?status=AUTHORIZED"
        )
    assert r.status_code == 200
    assert mock.await_args.kwargs["params"]["status"] == "PENDING,PROCESSING"


def test_history_accepts_processing_filter():
    mock = AsyncMock(return_value=_empty_list())
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        r = _full_client(_MENU, _SINGLE).get(
            "/api/finance/monitoring/authorization/my-submissions/?status=PROCESSING"
        )
    assert r.status_code == 200
    params = mock.await_args.kwargs["params"]
    assert params["status"] == "PROCESSING"
    assert params["submitted_by"]


def test_history_invalid_status_422_forwarded():
    downstream = httpx.Response(
        422, json={"error": {"code": "VALIDATION_ERROR", "message": "Status tidak valid", "details": None}}
    )
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=downstream)):
        r = _full_client(_MENU, _SINGLE).get(
            "/api/finance/monitoring/authorization/my-submissions/?status=BOGUS"
        )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_history_detail_loads_full_payload_for_owner():
    row = {**_ROW, "submitted_by": "U1", "entity_type": "hc_zis_upload", "payload": {"items": [{"amount": 10}]}}
    mock = AsyncMock(return_value=httpx.Response(200, json={"data": row, "meta": {}}))
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        result = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/my-submissions/7")
    assert result.status_code == 200
    assert result.json()["data"]["payload"] == row["payload"]
    assert mock.await_args.kwargs["params"] == {"submitted_by": "U1"}


def test_history_detail_denies_other_owner():
    row = {**_ROW, "submitted_by": "OTHER"}
    mock = AsyncMock(return_value=httpx.Response(200, json={"data": row}))
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        result = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/my-submissions/7")
    assert result.status_code == 404


def test_history_detail_denies_hidden_entity():
    row = {**_ROW, "submitted_by": "U1", "entity_type": "donor_individual"}
    mock = AsyncMock(return_value=httpx.Response(200, json={"data": row}))
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        result = _full_client(_MENU, _SINGLE).get("/api/finance/monitoring/authorization/my-submissions/7")
    assert result.status_code == 404
