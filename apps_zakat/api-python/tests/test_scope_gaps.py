"""S1 lanjutan — celah scoping branch yang tersisa (branch `fix/scope-gaps`).

Tanpa Postgres: fungsi DB di-monkeypatch untuk menangkap SQL + params.

- donation-confirm list: `scope_branch` → filter `a.branchcode` di SELECT + COUNT, mengalahkan
  `branch_code`/`is_all_branch` client; tanpa scope → filter opsional `branch_code`.
- list BSZ: `scope_branch` → `d.branchcode` (cabang donatur) di SELECT + COUNT.
- lookup donatur transaksi umum (finance): `scope_branch` → `branchcode = $n`.
- `bsz/available-transactions?donor_id=` & `proposal/total-by-mustahiq?mustahiq_id=`:
  ID di luar scope → 404 tanpa menyentuh service.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.distribution import scope_guard
from app.modules.distribution.proposal import router as proposal_router
from app.modules.finance.transaction.general import router as general_router
from app.modules.finance.transaction.general import service as general_svc
from app.modules.fundraising import donation_confirm_router as dc_router
from app.modules.fundraising import donation_confirm_service as dc_svc
from app.modules.fundraising.bsz import router as bsz_router
from app.modules.fundraising.bsz import service as bsz_svc

BRANCH = "002"


class _Capture:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    async def fetch_one(self, sql, *args):
        self.calls.append((sql, args))
        return {"c": 0}

    async def fetch_all(self, sql, *args):
        self.calls.append((sql, args))
        return []

    def get_pool(self):
        cap = self

        class _Conn:
            async def fetch(self, sql, *args):
                cap.calls.append((sql, args))
                return []

            async def fetchval(self, sql, *args):
                cap.calls.append((sql, args))
                return 0

        class _Acq:
            async def __aenter__(self):
                return _Conn()

            async def __aexit__(self, *exc):
                return False

        return SimpleNamespace(acquire=lambda: _Acq())


@pytest.fixture
def cap(monkeypatch):
    c = _Capture()
    monkeypatch.setattr(dc_svc, "fetch_one", c.fetch_one)
    monkeypatch.setattr(dc_svc, "fetch_all", c.fetch_all)
    monkeypatch.setattr(bsz_svc, "get_pool", c.get_pool)
    monkeypatch.setattr(general_svc, "get_pool", c.get_pool)
    return c


def _branch_param(sql: str, args: tuple, column: str):
    """Nilai yang dirujuk `<column> = $n`, atau None bila filter tidak ada."""
    m = re.search(re.escape(column) + r" = \$(\d+)", sql)
    return args[int(m.group(1)) - 1] if m else None


def _assert_placeholders(sql: str, args: tuple) -> None:
    assert max((int(n) for n in re.findall(r"\$(\d+)", sql)), default=0) == len(args)


# ── donation-confirm list ─────────────────────────────────────────────────────

def _dc(**kw):
    return dc_svc.list_transactions(begin_date="2026-01-01", end_date="2026-12-31", **kw)


@pytest.mark.asyncio
@pytest.mark.parametrize("client_kw", [
    {},
    {"is_all_branch": True},
    {"branch_code": "009"},
    {"branch_code": "009", "is_all_branch": True},
], ids=["plain", "is_all_branch", "other_branch", "other_branch+all"])
async def test_donation_confirm_scope_filters_select_and_count(cap, client_kw):
    await _dc(scope_branch=BRANCH, search_text="x", search_category=2, **client_kw)
    assert len(cap.calls) == 2  # COUNT + SELECT
    for sql, args in cap.calls:
        assert _branch_param(sql, args, "a.branchcode") == BRANCH
        assert "009" not in args
        _assert_placeholders(sql, args)


@pytest.mark.asyncio
async def test_donation_confirm_all_access_no_filter(cap):
    await _dc(is_all_branch=True, branch_code="009")
    for sql, args in cap.calls:
        assert _branch_param(sql, args, "a.branchcode") is None
    cap.calls.clear()
    await _dc()
    for sql, args in cap.calls:
        assert _branch_param(sql, args, "a.branchcode") is None


@pytest.mark.asyncio
async def test_donation_confirm_all_access_optional_branch_filter(cap):
    await _dc(branch_code="009")
    assert len(cap.calls) == 2
    for sql, args in cap.calls:
        assert _branch_param(sql, args, "a.branchcode") == "009"
        _assert_placeholders(sql, args)


def test_donation_confirm_router_forwards_scope(monkeypatch):
    got: dict = {}

    async def fake_list(**kw):
        got.update(kw)
        return SimpleNamespace(rows=[], pagination=SimpleNamespace(model_dump=lambda: {}))

    async def fake_ping():
        return True

    monkeypatch.setattr(dc_router, "list_transactions", fake_list)
    monkeypatch.setattr(dc_router, "ping", fake_ping)
    app = FastAPI()
    app.include_router(dc_router.router, prefix="/api")
    r = TestClient(app).get(
        "/api/fundraising/donation-confirm",
        params={"begin_date": "2026-01-01", "end_date": "2026-12-31", "scope_branch": BRANCH},
    )
    assert r.status_code == 200, r.text
    assert got["scope_branch"] == BRANCH


# ── list BSZ ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_bsz_list_scoped(cap):
    await bsz_svc.list_bsz(donor_id=5, begin_date="2026-01-01", end_date=None,
                           limit=25, page=1, scope_branch=BRANCH)
    assert len(cap.calls) == 2  # COUNT + SELECT
    for sql, args in cap.calls:
        assert _branch_param(sql, args, "d.branchcode") == BRANCH
        _assert_placeholders(sql, args)


@pytest.mark.asyncio
async def test_bsz_list_all_access(cap):
    await bsz_svc.list_bsz(donor_id=None, begin_date=None, end_date=None, limit=25, page=1)
    for sql, args in cap.calls:
        assert "branchcode =" not in sql


# ── lookup donatur transaksi umum (finance) ───────────────────────────────────

@pytest.mark.asyncio
async def test_general_lookup_donor_scoped(cap):
    await general_svc.lookup_donor(search="ab", scope_branch=BRANCH)
    ((sql, args),) = cap.calls
    assert _branch_param(sql, args, "branchcode") == BRANCH
    _assert_placeholders(sql, args)
    cap.calls.clear()
    await general_svc.lookup_donor(search="", scope_branch=BRANCH)
    ((sql, args),) = cap.calls
    assert _branch_param(sql, args, "branchcode") == BRANCH


@pytest.mark.asyncio
async def test_general_lookup_donor_all_access(cap):
    await general_svc.lookup_donor(search="ab")
    ((sql, args),) = cap.calls
    assert "branchcode" not in sql


# ── router: ID lewat query param, di luar scope → 404 ─────────────────────────

@pytest.fixture
def routers(monkeypatch):
    """App berisi router target; `in_scope` palsu: hanya ID 1 milik cabang BRANCH."""
    checked: list = []
    svc_calls: list = []

    async def fake_in_scope(entity, entity_id, scope_branch):
        checked.append((entity, entity_id, scope_branch))
        return not scope_branch or (scope_branch == BRANCH and entity_id == 1)

    async def fake_ping():
        return True

    async def fake_total(mustahiq_id):
        svc_calls.append(("total", mustahiq_id))
        return 0

    async def fake_avail(donor_id, b, e):
        svc_calls.append(("avail", donor_id))
        return []

    async def fake_list_bsz(**kw):
        svc_calls.append(("list_bsz", kw))
        return SimpleNamespace(rows=[], pagination=SimpleNamespace(model_dump=lambda: {}))

    async def fake_lookup_donor(search="", scope_branch=None):
        svc_calls.append(("gt_donor", scope_branch))
        return []

    for mod in (proposal_router, bsz_router):
        monkeypatch.setattr(mod, "in_scope", fake_in_scope)
        monkeypatch.setattr(mod, "ping", fake_ping)
    monkeypatch.setattr(proposal_router, "get_total_by_mustahiq", fake_total)
    monkeypatch.setattr(bsz_router, "get_available_transactions", fake_avail)
    monkeypatch.setattr(bsz_router, "list_bsz", fake_list_bsz)
    monkeypatch.setattr(general_svc, "lookup_donor", fake_lookup_donor)

    app = FastAPI()
    for r in (proposal_router.router, bsz_router.router, general_router.router):
        app.include_router(r, prefix="/api")
    return SimpleNamespace(client=TestClient(app), checked=checked, svc=svc_calls)


_AVAIL = "/api/fundraising/bsz/available-transactions?begin_date=2026-01-01&end_date=2026-12-31&donor_id="
_TOTAL = "/api/distribution/proposal/total-by-mustahiq?mustahiq_id="


@pytest.mark.parametrize("url,entity", [(_AVAIL, scope_guard.DONOR), (_TOTAL, scope_guard.MUSTAHIQ)],
                         ids=["bsz-available-transactions", "proposal-total-by-mustahiq"])
def test_id_out_of_scope_is_404(routers, url, entity):
    r = routers.client.get(f"{url}2&scope_branch={BRANCH}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
    assert routers.checked == [(entity, 2, BRANCH)]
    assert routers.svc == []


@pytest.mark.parametrize("url", [_AVAIL, _TOTAL], ids=["bsz-available-transactions", "proposal-total-by-mustahiq"])
def test_id_in_scope_or_all_access_ok(routers, url):
    assert routers.client.get(f"{url}1&scope_branch={BRANCH}").status_code == 200
    assert routers.client.get(f"{url}2").status_code == 200
    assert len(routers.svc) == 2


def test_bsz_list_router_forwards_scope(routers):
    assert routers.client.get(f"/api/fundraising/bsz?scope_branch={BRANCH}").status_code == 200
    assert routers.svc[-1][1]["scope_branch"] == BRANCH


def test_general_lookup_donor_router_forwards_scope(routers):
    assert routers.client.get(f"/api/transaction/general/lookup/donor?search=a&scope_branch={BRANCH}").status_code == 200
    assert routers.svc[-1] == ("gt_donor", BRANCH)
