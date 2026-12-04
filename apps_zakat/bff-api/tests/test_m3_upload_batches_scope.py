"""M3 — list batch upload penghimpunan diteruskan dengan scope_branch (single-branch)."""
from __future__ import annotations

import pytest

from tests.test_branch_scoping_finance import _ALL, _SINGLE, _run

URL = "/api/finance/upload/fund-collection/batches"


def test_single_branch_list_sends_scope_branch():
    r, calls = _run(_SINGLE, "GET", URL + "?status=P", None)
    assert r.status_code == 200, r.text
    call = next(c for c in calls if c["url"].endswith("/upload/fund-collection/batches"))
    assert call["params"].get("scope_branch") == "001"
    assert call["params"].get("status") == "P"


def test_all_access_list_has_no_scope_branch():
    r, calls = _run(_ALL, "GET", URL, None)
    assert r.status_code == 200, r.text
    call = next(c for c in calls if c["url"].endswith("/upload/fund-collection/batches"))
    assert "scope_branch" not in call["params"]


def test_client_cannot_spoof_scope_branch():
    r, calls = _run(_SINGLE, "GET", URL + "?scope_branch=999", None)
    assert r.status_code == 200, r.text
    call = next(c for c in calls if c["url"].endswith("/upload/fund-collection/batches"))
    assert call["params"].get("scope_branch") == "001"
