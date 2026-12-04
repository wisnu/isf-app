"""S1 lanjutan — scoping branch untuk LIST & LOOKUP mustahiq, donatur, mitra, monitoring.

Tanpa Postgres: `fetch_one`/`fetch_all`/pool di-monkeypatch untuk menangkap SQL + params.

- `scope_branch` terisi → filter `<kolom branch> = $n` ada di SELECT **dan** COUNT,
  dan `$n` menunjuk ke nilai branch (bukan ke LIMIT/OFFSET).
- tanpa `scope_branch` (all-access) → tidak ada filter branch.
- router meneruskan query param `scope_branch` ke service.
"""

from __future__ import annotations

import importlib
import re
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.modules.distribution.monitoring import service as monitoring_svc
from app.modules.distribution.mustahiq import service as mustahiq_svc
from app.modules.distribution.non_regular_program import service as nonreg_svc
from app.modules.distribution.partner import service as partner_svc
from app.modules.distribution.proposal import service as proposal_svc
from app.modules.distribution.regular_program import service as reg_svc
from app.modules.fundraising.bsz import service as bsz_svc
from app.modules.fundraising.donors import service as donors_svc

BRANCH = "002"


class _Capture:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    async def fetch_one(self, sql, *args):
        self.calls.append((sql, args))
        return {"c": 0, "total": 0}

    async def fetch_all(self, sql, *args):
        self.calls.append((sql, args))
        return []

    # bsz memakai get_pool().acquire() → conn.fetch
    def get_pool(self):
        cap = self

        class _Conn:
            async def fetch(self, sql, *args):
                cap.calls.append((sql, args))
                return []

        class _Acq:
            async def __aenter__(self):
                return _Conn()

            async def __aexit__(self, *exc):
                return False

        return SimpleNamespace(acquire=lambda: _Acq())


@pytest.fixture
def cap(monkeypatch):
    c = _Capture()
    for mod in (monitoring_svc, mustahiq_svc, nonreg_svc, partner_svc, proposal_svc,
                reg_svc, donors_svc):
        monkeypatch.setattr(mod, "fetch_one", c.fetch_one, raising=False)
        monkeypatch.setattr(mod, "fetch_all", c.fetch_all, raising=False)
    monkeypatch.setattr(bsz_svc, "get_pool", c.get_pool)
    return c


# (id, factory(scope_branch) → coroutine, ekspresi kolom branch, jumlah query yang wajib terfilter)
CASES = [
    ("mustahiq-corporate", lambda s: mustahiq_svc.list_corporate(search="a", scope_branch=s), "c.branchcode", 2),
    ("mustahiq-personal", lambda s: mustahiq_svc.list_personal(search="a", scope_branch=s), "c.branchcode", 2),
    ("partner", lambda s: partner_svc.list_partners(search="a", scope_branch=s), "p.branchcode", 2),
    ("donor-corporate", lambda s: donors_svc.list_corporate(search="a", status="A", scope_branch=s), "d.branchcode", 2),
    ("donor-individual", lambda s: donors_svc.list_individual(search="a", status="A", scope_branch=s), "d.branchcode", 2),
    ("monitoring-list", lambda s: monitoring_svc.list_visits("2026-01-01", "2026-12-31", scope_branch=s),
     "COALESCE(mp.branchcode, c.branchcode)", 2),
    ("monitoring-lookup-mustahiq", lambda s: monitoring_svc.lookup_mustahiq(search="a", scope_branch=s), "c.branchcode", 1),
    ("monitoring-lookup-programs", lambda s: monitoring_svc.lookup_programs(mustahiq_id=7, search="a", scope_branch=s),
     "mp.branchcode", 1),
    ("proposal-lookup-mustahiq", lambda s: proposal_svc.lookup_mustahiq(search="a", scope_branch=s), "c.branchcode", 1),
    ("regular-lookup-mustahiq", lambda s: reg_svc.lookup_mustahiq(search="a", scope_branch=s), "c.branchcode", 1),
    ("nonregular-lookup-mustahiq", lambda s: nonreg_svc.lookup_mustahiq(search="a", scope_branch=s), "c.branchcode", 1),
    ("bsz-lookup-donor", lambda s: bsz_svc.lookup_donor("a", scope_branch=s), "branchcode", 1),
]


def _max_placeholder(sql: str) -> int:
    return max((int(n) for n in re.findall(r"\$(\d+)", sql)), default=0)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
async def test_scoped_adds_branch_filter_to_select_and_count(cap, case):
    _, factory, column, n_queries = case
    await factory(BRANCH)
    assert len(cap.calls) == n_queries
    pat = re.compile(re.escape(column) + r" = \$(\d+)")
    for sql, args in cap.calls:
        m = pat.search(sql)
        assert m, f"filter {column} tidak ada di:\n{sql}"
        assert args[int(m.group(1)) - 1] == BRANCH
        assert _max_placeholder(sql) == len(args)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
async def test_all_access_has_no_branch_filter(cap, case):
    _, factory, column, n_queries = case
    await factory(None)
    assert len(cap.calls) == n_queries
    for sql, args in cap.calls:
        assert "branchcode =" not in sql
        assert BRANCH not in args
        assert _max_placeholder(sql) == len(args)


@pytest.mark.asyncio
async def test_list_count_uses_same_filter_as_rows(cap):
    """Pagination `total` ikut terfilter: COUNT dan SELECT memakai params scope yang sama."""
    await mustahiq_svc.list_personal(scope_branch=BRANCH)
    (count_sql, count_args), (rows_sql, rows_args) = cap.calls
    assert "COUNT" in count_sql
    assert rows_args[: len(count_args)] == count_args


# ── router meneruskan scope_branch ────────────────────────────────────────────

ROUTES = [
    ("app.modules.distribution.mustahiq.router", "list_corporate", "/api/distribution/mustahiq/corporate", "list"),
    ("app.modules.distribution.mustahiq.router", "list_personal", "/api/distribution/mustahiq/personal", "list"),
    ("app.modules.distribution.partner.router", "list_partners", "/api/distribution/partner", "list"),
    ("app.modules.distribution.monitoring.router", "list_visits",
     "/api/distribution/monitoring-visits?begin_date=2026-01-01&end_date=2026-12-31", "list"),
    ("app.modules.distribution.monitoring.router", "lookup_mustahiq",
     "/api/distribution/monitoring-visits/lookup/mustahiq", "items"),
    ("app.modules.distribution.monitoring.router", "lookup_programs",
     "/api/distribution/monitoring-visits/lookup/programs", "items"),
    ("app.modules.distribution.proposal.router", "lookup_mustahiq", "/api/distribution/proposal/lookup/mustahiq", "items"),
    ("app.modules.distribution.regular_program.router", "lookup_mustahiq",
     "/api/distribution/regular-program/lookup/mustahiq", "items"),
    ("app.modules.distribution.non_regular_program.router", "lookup_mustahiq",
     "/api/distribution/non-regular-program/lookup/mustahiq", "items"),
    ("app.modules.fundraising.donors.router", "list_corporate", "/api/fundraising/donors/corporate", "list"),
    ("app.modules.fundraising.donors.router", "list_individual", "/api/fundraising/donors/individual", "list"),
    ("app.modules.fundraising.bsz.router", "lookup_donor", "/api/fundraising/bsz/lookup/donor?q=a", "items"),
]


def _client(module) -> TestClient:
    app = FastAPI()
    for obj in vars(module).values():
        if isinstance(obj, APIRouter):
            app.include_router(obj, prefix="/api")
    return TestClient(app)


@pytest.mark.parametrize("scoped", [True, False], ids=["single-branch", "all-access"])
@pytest.mark.parametrize("route", ROUTES, ids=[r[2].split("?")[0] for r in ROUTES])
def test_router_forwards_scope_branch(monkeypatch, route, scoped):
    mod_name, fn_name, url, kind = route
    mod = importlib.import_module(mod_name)
    seen: dict = {}

    async def fake_ping():
        return True

    async def fake_service(*args, **kwargs):
        seen.update(kwargs)
        if kind == "items":
            return []
        page = SimpleNamespace(model_dump=lambda: {})
        return SimpleNamespace(rows=[], pagination=page, model_dump=lambda: {})

    monkeypatch.setattr(mod, "ping", fake_ping)
    monkeypatch.setattr(mod, fn_name, fake_service)
    if scoped:
        url += ("&" if "?" in url else "?") + f"scope_branch={BRANCH}"
    resp = _client(mod).get(url)
    assert resp.status_code == 200, resp.text
    assert seen.get("scope_branch") == (BRANCH if scoped else None)
