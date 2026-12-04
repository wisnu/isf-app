"""S1 lanjutan — BFF meneruskan `scope_branch` di route LIST & LOOKUP
mustahiq, donatur, mitra, monitoring kunjungan (data cabang / PII).

Memakai app kecil + login palsu (`establish_session`) dari
`test_branch_scoping_distribution`.

- user single-branch → `scope_branch=<primary_branch>` terkirim, param lain tetap utuh
- user all-access     → tanpa `scope_branch`
- lookup master nasional (provinsi, bank, negara, marketer, ...) → tidak di-scope
"""

from __future__ import annotations

import pytest

from tests.test_branch_scoping_distribution import ALL, SINGLE, _client, calls  # noqa: F401

# (url BFF, path downstream, param non-scope yang wajib tetap diteruskan)
SCOPED = [
    ("/api/distribution/mustahiq/corporate?search=a&page=2", "/api/distribution/mustahiq/corporate",
     {"search": "a", "page": 2}),
    ("/api/distribution/mustahiq/personal?search=a", "/api/distribution/mustahiq/personal", {"search": "a"}),
    ("/api/distribution/partner?search=a", "/api/distribution/partner", {"search": "a"}),
    ("/api/distribution/monitoring-visits?begin_date=2026-01-01&end_date=2026-12-31",
     "/api/distribution/monitoring-visits", {"begin_date": "2026-01-01", "end_date": "2026-12-31"}),
    ("/api/distribution/monitoring-visits/lookup/mustahiq?search=a",
     "/api/distribution/monitoring-visits/lookup/mustahiq", {"search": "a"}),
    ("/api/distribution/monitoring-visits/lookup/programs?mustahiq_id=7",
     "/api/distribution/monitoring-visits/lookup/programs", {"mustahiq_id": 7}),
    ("/api/distribution/proposal/lookup/mustahiq?search=a", "/api/distribution/proposal/lookup/mustahiq",
     {"search": "a"}),
    ("/api/distribution/regular-program/lookup/mustahiq?search=a",
     "/api/distribution/regular-program/lookup/mustahiq", {"search": "a"}),
    ("/api/distribution/non-regular-program/lookup/mustahiq?search=a",
     "/api/distribution/non-regular-program/lookup/mustahiq", {"search": "a"}),
    ("/api/fundraising/donors/corporate?search=a&status=A", "/api/fundraising/donors/corporate",
     {"search": "a", "status": "A"}),
    ("/api/fundraising/donors/individual?search=a&status=A", "/api/fundraising/donors/individual",
     {"search": "a", "status": "A"}),
    ("/api/fundraising/bsz/lookup/donor?q=a", "/api/fundraising/bsz/lookup/donor", {"q": "a"}),
]

# Lookup master nasional (tanpa kolom branch) → sengaja tidak di-scope.
UNSCOPED = [
    "/api/distribution/mustahiq/lookup/provinces",
    "/api/distribution/mustahiq/lookup/banks",
    "/api/fundraising/donors/lookup/provinces",
    "/api/fundraising/donors/lookup/countries",
    "/api/fundraising/donors/lookup/marketers",
    "/api/fundraising/donors/lookup/field-of-work",
    "/api/fundraising/donors/lookup/work-areas",
]

_IDS = [s[0].split("?")[0] for s in SCOPED]


@pytest.mark.parametrize("url,down,extra", SCOPED, ids=_IDS)
def test_single_branch_sends_scope_on_list_and_lookup(calls, url, down, extra):
    c = _client(SINGLE)
    r = c.get(url)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == down
    assert got["params"].get("scope_branch") == "001"
    for k, v in extra.items():
        assert got["params"].get(k) == v, (k, got)


@pytest.mark.parametrize("url,down,extra", SCOPED, ids=_IDS)
def test_all_access_sends_no_scope_on_list_and_lookup(calls, url, down, extra):
    c = _client(ALL)
    r = c.get(url)
    assert r.status_code == 200, r.text
    got = calls[-1]
    assert got["path"] == down
    assert "scope_branch" not in got["params"]
    for k, v in extra.items():
        assert got["params"].get(k) == v, (k, got)


@pytest.mark.parametrize("url", UNSCOPED)
def test_national_master_lookup_not_scoped(calls, url):
    c = _client(SINGLE)
    assert c.get(url).status_code == 200
    assert "scope_branch" not in calls[-1]["params"]


def test_single_branch_without_primary_branch_denied_on_list(calls):
    c = _client({"user_id": "X", "roles": ["R"], "branch_access": "single"})
    r = c.get("/api/fundraising/donors/individual")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []
