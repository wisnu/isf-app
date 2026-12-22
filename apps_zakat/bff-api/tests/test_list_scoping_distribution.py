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


# Transaction lists use branch_code rather than scope_branch in api-python.
TRANSACTION_LISTS = [
    (f"/api/distribution/{resource}", "date_from", "date_to")
    for resource in (
        "proposal", "regular-program", "non-regular-program",
        "realization-memo/regular", "realization-memo/non-regular",
        "realization/regular", "realization/non-regular",
    )
] + [("/api/distribution/realization-return", "begin_date", "end_date")]
NO_PRIMARY = {**SINGLE, "primary_branch": None}


@pytest.mark.parametrize("url,start,end", TRANSACTION_LISTS)
@pytest.mark.parametrize(
    "session,expected",
    [(SINGLE, "001"), (ALL, None), ({**ALL, "primary_branch": None}, None), (NO_PRIMARY, None)],
    ids=["single", "all", "all-without-primary", "missing-primary"],
)
def test_transaction_list_branch_scope(calls, url, start, end, session, expected):
    query = {start: "2026-01-01", end: "2026-02-28", "page": 2, "page_size": 25}
    r = _client(session).get(url, params=query)
    if session == NO_PRIMARY:
        assert r.status_code == 403, r.text
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        assert calls == []
        return
    assert r.status_code == 200, r.text
    assert calls[-1]["path"] == url
    assert calls[-1]["params"] == ({**query, "branch_code": expected} if expected else query)


@pytest.mark.parametrize("session,expected", [(SINGLE, "001"), (ALL, "002")])
def test_return_list_explicit_branch(calls, session, expected):
    r = _client(session).get("/api/distribution/realization-return", params={"branch_code": "002"})
    assert r.status_code == 200, r.text
    assert calls[-1]["params"]["branch_code"] == expected


@pytest.mark.parametrize("url", [
    "/api/distribution/regular-program/lookup/mustahiq",
    "/api/distribution/non-regular-program/lookup/mustahiq",
    "/api/distribution/realization-memo/regular/lookup/programs",
    "/api/distribution/realization-memo/non-regular/lookup/programs",
    "/api/distribution/realization/regular/lookup/memos",
    "/api/distribution/realization/non-regular/lookup/memos",
    "/api/distribution/realization-return/lookup/realizations",
])
def test_transaction_lookup_without_primary_denied(calls, url):
    r = _client(NO_PRIMARY).get(url)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


@pytest.mark.parametrize("url", [url for url, _, _ in TRANSACTION_LISTS] + [
    "/api/distribution/monitoring-visits",
])
def test_transaction_create_without_primary_denied(calls, url):
    r = _client(NO_PRIMARY).post(url, json={})
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []
