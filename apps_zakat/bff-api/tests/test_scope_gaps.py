"""S1 lanjutan — celah scoping branch yang tersisa (branch `fix/scope-gaps`).

- donation-confirm list: hak lintas cabang dari session, bukan `is_all_branch` client.
  single-branch → `scope_branch=<primary>`, `branch_code`/`is_all_branch` client dibuang;
  all-access → tanpa `scope_branch`, `is_all_branch` tidak pernah diteruskan.
- list BSZ, `bsz/available-transactions?donor_id=`, `proposal/total-by-mustahiq?mustahiq_id=`
  dan lookup donatur form transaksi umum (finance) meneruskan `scope_branch`.
"""

from __future__ import annotations

import pytest

from tests.test_branch_scoping_distribution import ALL, SINGLE, _client, calls  # noqa: F401
from tests.test_branch_scoping_finance import _ALL, _SINGLE, _run

DC = "/api/fundraising/donation-confirm"
_DC_QS = "?begin_date=2026-01-01&end_date=2026-12-31"


# ── donation-confirm list ─────────────────────────────────────────────────────

@pytest.mark.parametrize("extra", [
    "",
    "&is_all_branch=1",
    "&branch_code=009",
    "&branch_code=009&is_all_branch=true",
])
def test_donation_confirm_single_branch_scoped_and_ignores_client(calls, extra):
    r = _client(SINGLE).get(DC + _DC_QS + extra)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == DC
    assert got["params"]["scope_branch"] == "001"
    assert "is_all_branch" not in got["params"]
    assert "branch_code" not in got["params"]
    assert got["params"]["begin_date"] == "2026-01-01"


def test_donation_confirm_all_access_unscoped_by_default(calls):
    r = _client(ALL).get(DC + _DC_QS + "&is_all_branch=1&branch_code=009")
    assert r.status_code == 200, r.text
    p = calls[-1]["params"]
    assert "scope_branch" not in p
    assert "is_all_branch" not in p
    # is_all_branch dicentang → filter cabang client tidak dipakai
    assert "branch_code" not in p


def test_donation_confirm_all_access_may_filter_branch(calls):
    r = _client(ALL).get(DC + _DC_QS + "&branch_code=009")
    assert r.status_code == 200, r.text
    p = calls[-1]["params"]
    assert "scope_branch" not in p
    assert "is_all_branch" not in p
    assert p["branch_code"] == "009"


# ── BSZ list, available-transactions, proposal total-by-mustahiq ─────────────

SCOPED = [
    ("/api/fundraising/bsz?page=2&donor_id=5", "/api/fundraising/bsz", {"page": 2, "donor_id": 5}),
    ("/api/fundraising/bsz/available-transactions?donor_id=5&begin_date=2026-01-01&end_date=2026-12-31",
     "/api/fundraising/bsz/available-transactions", {"donor_id": 5, "begin_date": "2026-01-01"}),
    ("/api/distribution/proposal/total-by-mustahiq?mustahiq_id=7",
     "/api/distribution/proposal/total-by-mustahiq", {"mustahiq_id": 7}),
]
_IDS = [s[1] for s in SCOPED]


@pytest.mark.parametrize("url,down,extra", SCOPED, ids=_IDS)
def test_single_branch_sends_scope(calls, url, down, extra):
    r = _client(SINGLE).get(url)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == down
    assert got["params"]["scope_branch"] == "001"
    for k, v in extra.items():
        assert got["params"][k] == v


@pytest.mark.parametrize("url,down,extra", SCOPED, ids=_IDS)
def test_all_access_sends_no_scope(calls, url, down, extra):
    r = _client(ALL).get(url)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == down
    assert "scope_branch" not in got["params"]
    for k, v in extra.items():
        assert got["params"][k] == v


# ── finance: lookup donatur form transaksi umum ───────────────────────────────

_GT_DONOR = "/api/finance/transaction/general/lookup/donor?search=ab"


def test_general_lookup_donor_single_branch_scoped():
    r, cs = _run(_SINGLE, "GET", _GT_DONOR, None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["url"] == "/api/transaction/general/lookup/donor"
    assert call["params"] == {"scope_branch": "001", "search": "ab"}


def test_general_lookup_donor_all_access_unscoped():
    r, cs = _run(_ALL, "GET", _GT_DONOR, None)
    assert r.status_code == 200, r.text
    (call,) = cs
    assert call["params"] == {"search": "ab"}
