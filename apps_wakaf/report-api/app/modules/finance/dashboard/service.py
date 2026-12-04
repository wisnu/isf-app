"""Dashboard service — data riil per cabang (v2) + dummy summary lama.

Scope cabang (L-g/L-k, A11): setiap fungsi menerima `branch`.
- `branch` terisi → hanya data cabang tsb (filter `= $n`, parameter asyncpg).
- `branch=None`  → agregat seluruh cabang. Hanya dipakai BFF untuk route
  Dashboard Konsolidasi (menu `dashboard.consolidated` + branch_access='all');
  route dashboard biasa di BFF SELALU mengirim branch.
Sumber: view `dwh.v_dashboard_*` (infra/db/migrations/dwh/v_dashboard_branch.sql —
portal-neutral, view legacy `dashboard.*` mziss_wakaf identik dengan zakat).
Wakaf: endpoint penghimpunan/* (stub, tidak dipakai FE) dihapus — lihat specs § Wakaf.
"""

from __future__ import annotations

import asyncio
from datetime import date as _date

from app.modules.finance.dashboard.schema import (
    # Legacy
    AsnafItem, Channel, DashboardSummary, Kpis, KpiPair, Trend, Transaction,
    # v2
    AccountItem, AsnafItem2, BranchSummaryItem, BudgetItem, KpiCardData, MemoItem,
    TrendPoint,
)
from app.shared.db import fetch_all, fetch_one, ping


# ── Helpers ──────────────────────────────────────────────────────────────────

def resolve_period(month: int | None, year: int | None) -> tuple[int, int]:
    """Default periode = bulan berjalan, dievaluasi per request (bukan saat import)."""
    today = _date.today()
    return (month or today.month), (year or today.year)


def _prev_month(month: int, year: int) -> tuple[int, int]:
    if month == 1:
        return 12, year - 1
    return month - 1, year


def _last_6_months(month: int, year: int) -> list[tuple[int, int]]:
    """Returns [(month, year), ...] oldest→newest, length 6."""
    result = []
    for i in range(5, -1, -1):
        m = month - i
        y = year
        while m <= 0:
            m += 12
            y -= 1
        result.append((m, y))
    return result


def _pct(realization: float, budget: float) -> float:
    if budget <= 0:
        return 0.0
    return min(999.0, round(realization / budget * 100, 1))


def _branch_filter(column: str, branch: str | None, position: int) -> tuple[str, tuple]:
    """Klausa `AND <column> = $<position>` + argumennya; kosong bila branch None.

    `column` HANYA konstanta kode (nama kolom), nilai cabang selalu parameter asyncpg.
    """
    if branch is None:
        return "", ()
    return f" AND {column} = ${position}", (branch,)


_CASHTYPE_LABEL: dict[str, str] = {
    "B": "Bank",
    "G": "Kas Besar",
    "K": "Kas Kecil",
}


# ── Real-DB query functions ───────────────────────────────────────────────────

async def _sum_fund_range(
    months: list[tuple[int, int]], branch: str | None
) -> dict[tuple[int, int], float]:
    """Agregasi penerimaan untuk rentang bulan sekaligus (hindari N+1 query ke view)."""
    if not months:
        return {}
    keys = [y * 12 + m for m, y in months]
    clause, args = _branch_filter("branch_code", branch, 3)
    rows = await fetch_all(
        f"""
        SELECT fund_year AS y, fund_month AS m, COALESCE(SUM(fund_amount), 0) AS total
        FROM dwh.v_dashboard_fund_monthly
        WHERE (fund_year * 12 + fund_month) BETWEEN $1 AND $2{clause}
        GROUP BY 1, 2
        """,
        min(keys), max(keys), *args,
    )
    return {(int(r["m"]), int(r["y"])): float(r["total"] or 0) for r in rows}


async def _sum_dist_range(
    months: list[tuple[int, int]], branch: str | None
) -> dict[tuple[int, int], float]:
    """Agregasi penyaluran untuk rentang bulan sekaligus (hindari N+1 query ke view)."""
    if not months:
        return {}
    keys = [y * 12 + m for m, y in months]
    clause, args = _branch_filter("branch_code", branch, 3)
    rows = await fetch_all(
        f"""
        SELECT dist_year AS y, dist_month AS m, COALESCE(SUM(dist_amount), 0) AS total
        FROM dwh.v_dashboard_dist_monthly
        WHERE (dist_year * 12 + dist_month) BETWEEN $1 AND $2{clause}
        GROUP BY 1, 2
        """,
        min(keys), max(keys), *args,
    )
    return {(int(r["m"]), int(r["y"])): float(r["total"] or 0) for r in rows}


async def _balance_total(branch: str | None) -> float:
    clause, args = _branch_filter("branchcode", branch, 1)
    row = await fetch_one(
        f"""
        SELECT COALESCE(SUM(balance), 0) AS total
        FROM transaction.cashaccountall
        WHERE status = 'A'{clause}
        """,
        *args,
    )
    return float(row["total"]) if row else 0.0


async def _authorization_pending(branch: str | None) -> int:
    clause, args = _branch_filter("branchcode", branch, 1)
    row = await fetch_one(
        f"""
        SELECT COUNT(*) AS total
        FROM transaction.transaction
        WHERE authstatus = 'O'{clause}
        """,
        *args,
    )
    return int(row["total"]) if row else 0


def _kpi_card(current: float, prev: float, fmt: str = "currency") -> KpiCardData:
    if prev > 0:
        delta = round((current - prev) / prev * 100, 1)
    else:
        delta = None
    return KpiCardData(total=current, delta_pct=delta, format=fmt)


async def _trend_6month(month: int, year: int, branch: str | None) -> list[TrendPoint]:
    # Batch 6 bulan dalam 2 query range tunggal (bukan 12 query terpisah).
    months = _last_6_months(month, year)
    fund_map, dist_map = await asyncio.gather(
        _sum_fund_range(months, branch),
        _sum_dist_range(months, branch),
    )
    return [
        TrendPoint(
            label=f"{y}-{m:02d}",
            collection=fund_map.get((m, y), 0.0),
            distribution=dist_map.get((m, y), 0.0),
        )
        for m, y in months
    ]


async def _asnaf_dist(month: int, year: int, branch: str | None) -> list[AsnafItem2]:
    clause, args = _branch_filter("branch_code", branch, 3)
    rows = await fetch_all(
        f"""
        SELECT ashnaf_name AS label, CAST(COALESCE(SUM(count_ashnaf), 0) AS INTEGER) AS cnt
        FROM dwh.v_dashboard_ashnaf_monthly
        WHERE realization_month = $1 AND realization_year = $2{clause}
        GROUP BY ashnaf_name
        ORDER BY cnt DESC
        """,
        month, year, *args,
    )
    return [AsnafItem2(label=r["label"], count=r["cnt"]) for r in rows]


async def _budget_list(year: int, branch: str | None) -> list[BudgetItem]:
    clause, args = _branch_filter("branch_code", branch, 2)
    rows = await fetch_all(
        f"""
        SELECT
            owner_id,
            owner_name,
            SUM(budget_amount)                       AS budget,
            SUM(COALESCE(budget_realization, 0))     AS realization
        FROM dwh.v_dashboard_budget_yearly
        WHERE budget_year = $1{clause}
        GROUP BY owner_id, owner_name
        ORDER BY budget DESC
        LIMIT 8
        """,
        year, *args,
    )
    result: list[BudgetItem] = []
    for r in rows:
        ang = float(r["budget"] or 0)
        real = float(r["realization"] or 0)
        result.append(BudgetItem(
            owner_id=r["owner_id"],
            owner_name=r["owner_name"] or "–",
            budget=ang,
            realization=real,
            pct=_pct(real, ang),
        ))
    return result


async def _account_list(branch: str | None = None) -> list[AccountItem]:
    # H5: user single-branch hanya boleh melihat rekening cabangnya (branch dari BFF).
    clause, args = _branch_filter("branchcode", branch, 1)
    rows = await fetch_all(
        f"""
        SELECT
            accountno, accountname,
            cashaccounttype,
            bankname,
            balance
        FROM transaction.cashaccountall
        WHERE status = 'A'{clause}
        ORDER BY
            CASE cashaccounttype WHEN 'B' THEN 1 WHEN 'G' THEN 2 ELSE 3 END,
            accountname
        """,
        *args,
    )
    return [
        AccountItem(
            account_no=r["accountno"],
            account_name=r["accountname"] or "–",
            account_type=_CASHTYPE_LABEL.get(r["cashaccounttype"] or "", "Lainnya"),
            bank_name=r["bankname"],
            balance=float(r["balance"] or 0),
        )
        for r in rows
    ]


async def _recent_memo(branch: str | None) -> list[MemoItem]:
    clause, args = _branch_filter("branchcode", branch, 1)
    rows = await fetch_all(
        f"""
        SELECT
            realmemoid, realmemonumber, realmemosubject,
            realmemoamount, realizationmemotype,
            TO_CHAR(realmemodate, 'YYYY-MM-DD') AS memo_date
        FROM program.realizationmemo
        WHERE 1 = 1{clause}
        ORDER BY realmemodate DESC NULLS LAST
        LIMIT 5
        """,
        *args,
    )
    return [
        MemoItem(
            memo_id=r["realmemoid"],
            memo_number=r["realmemonumber"],
            subject=r["realmemosubject"],
            amount=float(r["realmemoamount"]) if r["realmemoamount"] is not None else None,
            memo_type=r["realizationmemotype"] or "N",
            memo_date=r["memo_date"],
        )
        for r in rows
    ]


async def _mustahiq_count(month: int, year: int, branch: str | None) -> int:
    """Approx: sum count_ashnaf from distribution view for the period."""
    clause, args = _branch_filter("branch_code", branch, 3)
    row = await fetch_one(
        f"""
        SELECT CAST(COALESCE(SUM(count_ashnaf), 0) AS INTEGER) AS total
        FROM dwh.v_dashboard_ashnaf_monthly
        WHERE realization_month = $1 AND realization_year = $2{clause}
        """,
        month, year, *args,
    )
    return int(row["total"]) if row else 0


# ── Per-chart functions (FE fetches each widget independently) ───────────────
# Masing-masing mengembalikan shape yang diharapkan `useFetch` FE, atau None
# bila DB down (→ 503 di router).

async def get_finance_kpis(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    prev_m, prev_y = _prev_month(month, year)
    pair = [(prev_m, prev_y), (month, year)]
    fund_map, dist_map, balance, otorisasi = await asyncio.gather(
        _sum_fund_range(pair, branch),
        _sum_dist_range(pair, branch),
        _balance_total(branch),
        _authorization_pending(branch),
    )
    cur_fund = fund_map.get((month, year), 0.0)
    prev_fund = fund_map.get((prev_m, prev_y), 0.0)
    cur_dist = dist_map.get((month, year), 0.0)
    prev_dist = dist_map.get((prev_m, prev_y), 0.0)
    return {
        "period": f"{year}-{month:02d}",
        "kpis": {
            "collection": _kpi_card(cur_fund, prev_fund).model_dump(),
            "distribution": _kpi_card(cur_dist, prev_dist).model_dump(),
            "balance": KpiCardData(total=balance, format="currency").model_dump(),
            "authorization_pending": KpiCardData(total=otorisasi, format="count").model_dump(),
        },
    }


async def get_finance_trend(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    return {"trend": [p.model_dump() for p in await _trend_6month(month, year, branch)]}


async def get_finance_asnaf(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    return {"asnaf": [a.model_dump() for a in await _asnaf_dist(month, year, branch)]}


async def get_finance_budget(year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    return {"budget": [a.model_dump() for a in await _budget_list(year, branch)]}


async def get_finance_account(branch: str | None = None) -> dict | None:
    if not await ping():
        return None
    return {"account": [r.model_dump() for r in await _account_list(branch)]}


async def get_fund_distribution_kpis(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    prev_m, prev_y = _prev_month(month, year)
    dist_map, mustahiq, otorisasi = await asyncio.gather(
        _sum_dist_range([(prev_m, prev_y), (month, year)], branch),
        _mustahiq_count(month, year, branch),
        _authorization_pending(branch),
    )
    cur_dist = dist_map.get((month, year), 0.0)
    prev_dist = dist_map.get((prev_m, prev_y), 0.0)
    return {
        "period": f"{year}-{month:02d}",
        "kpis": {
            "distribution": _kpi_card(cur_dist, prev_dist).model_dump(),
            "mustahiq": KpiCardData(total=mustahiq, format="count").model_dump(),
            "authorization_pending": KpiCardData(total=otorisasi, format="count").model_dump(),
        },
    }


async def get_fund_distribution_budget(year: int, branch: str | None) -> dict | None:
    if not await ping():
        return None
    return {"budget": [a.model_dump() for a in await _budget_list(year, branch)]}


async def get_fund_distribution_memo(branch: str | None) -> dict | None:
    if not await ping():
        return None
    return {"recent_memo": [m.model_dump() for m in await _recent_memo(branch)]}


# ── Konsolidasi: ringkasan per cabang (seluruh cabang) ───────────────────────

async def get_consolidated_by_branch(month: int, year: int) -> dict | None:
    """Ringkasan per cabang untuk Dashboard Konsolidasi (BFF: all-access saja)."""
    if not await ping():
        return None
    key = year * 12 + month
    branches, fund, dist, balance, pending = await asyncio.gather(
        fetch_all(
            "SELECT branchcode, branchname FROM transaction.branch ORDER BY branchcode"
        ),
        fetch_all(
            """
            SELECT branch_code, COALESCE(SUM(fund_amount), 0) AS total
            FROM dwh.v_dashboard_fund_monthly
            WHERE (fund_year * 12 + fund_month) = $1
            GROUP BY branch_code
            """,
            key,
        ),
        fetch_all(
            """
            SELECT branch_code, COALESCE(SUM(dist_amount), 0) AS total
            FROM dwh.v_dashboard_dist_monthly
            WHERE (dist_year * 12 + dist_month) = $1
            GROUP BY branch_code
            """,
            key,
        ),
        fetch_all(
            """
            SELECT branchcode, COALESCE(SUM(balance), 0) AS total
            FROM transaction.cashaccountall
            WHERE status = 'A'
            GROUP BY branchcode
            """
        ),
        fetch_all(
            """
            SELECT branchcode, COUNT(*) AS total
            FROM transaction.transaction
            WHERE authstatus = 'O'
            GROUP BY branchcode
            """
        ),
    )
    fund_m = {r["branch_code"]: float(r["total"] or 0) for r in fund}
    dist_m = {r["branch_code"]: float(r["total"] or 0) for r in dist}
    bal_m = {r["branchcode"]: float(r["total"] or 0) for r in balance}
    pend_m = {r["branchcode"]: int(r["total"] or 0) for r in pending}

    names = {r["branchcode"]: r["branchname"] for r in branches}
    codes = list(names)
    # Cabang yang punya data tetapi tidak ada di master branch tetap ditampilkan.
    for extra in (fund_m, dist_m, bal_m, pend_m):
        codes += [c for c in extra if c is not None and c not in names and c not in codes]

    items = [
        BranchSummaryItem(
            branch_code=c,
            branch_name=names.get(c),
            collection=fund_m.get(c, 0.0),
            distribution=dist_m.get(c, 0.0),
            balance=bal_m.get(c, 0.0),
            authorization_pending=pend_m.get(c, 0),
        ).model_dump()
        for c in codes
    ]
    return {"period": f"{year}-{month:02d}", "branches": items}


# ── Daftar cabang (opsi filter dashboard) ────────────────────────────────────
# Wakaf: api-python wakaf belum punya lookup cabang (zakat memakai
# /api/finance/master/bank/lookup/branches) → disediakan report-api (read-only).
# Scope (single → primary saja) tetap diputuskan BFF dari session.

async def get_branch_list() -> dict | None:
    if not await ping():
        return None
    rows = await fetch_all(
        "SELECT branchcode, branchname FROM transaction.branch"
        " WHERE isactive = 'T' ORDER BY branchcode"
    )
    return {
        "branches": [
            {"branch_code": r["branchcode"], "branch_name": r["branchname"]}
            for r in rows
            if r["branchcode"]
        ]
    }


# ── Legacy dummy (kept for existing /summary endpoint) ───────────────────────

_DUMMY: dict[str, DashboardSummary] = {
    "perusahaan_a": DashboardSummary(
        tenant_id="perusahaan_a",
        tenant_name="Lembaga ZISWAF A",
        period="2026-05",
        kpis=Kpis(
            penerimaan=KpiPair(total=1_250_000_000, delta_pct=12.4),
            penyaluran=KpiPair(total=875_000_000, delta_pct=-3.2),
            saldo=KpiPair(total=4_800_000_000, delta_pct=8.1),
            donatur_baru=KpiPair(total=142, delta_pct=21.5),
        ),
        trend=Trend(
            labels=["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05"],
            penerimaan=[820_000_000, 905_000_000, 980_000_000, 1_100_000_000, 1_112_000_000, 1_250_000_000],
            penyaluran=[610_000_000, 680_000_000, 740_000_000, 810_000_000, 905_000_000, 875_000_000],
        ),
        asnaf_distribution=[
            AsnafItem(label="Fakir", amount=245_000_000),
            AsnafItem(label="Miskin", amount=198_000_000),
            AsnafItem(label="Amil", amount=87_500_000),
            AsnafItem(label="Mualaf", amount=52_000_000),
            AsnafItem(label="Riqab", amount=0),
            AsnafItem(label="Gharimin", amount=78_000_000),
            AsnafItem(label="Fi Sabilillah", amount=132_000_000),
            AsnafItem(label="Ibnu Sabil", amount=82_500_000),
        ],
        fundraising_channels=[
            Channel(label="Transfer Bank", actual=720_000_000, target=800_000_000),
            Channel(label="Gerai & Booth", actual=240_000_000, target=200_000_000),
            Channel(label="Payroll", actual=180_000_000, target=250_000_000),
            Channel(label="E-Wallet", actual=110_000_000, target=150_000_000),
        ],
        recent_transactions=[
            Transaction(id="tx_a01", date="2026-05-19", type="Zakat Mal", channel="Transfer Bank", amount=15_000_000, donor="Budi Santoso"),
            Transaction(id="tx_a02", date="2026-05-19", type="Infaq", channel="E-Wallet", amount=250_000, donor="Siti Aminah"),
        ],
    ),
    "perusahaan_b": DashboardSummary(
        tenant_id="perusahaan_b",
        tenant_name="Lembaga ZISWAF B",
        period="2026-05",
        kpis=Kpis(
            penerimaan=KpiPair(total=920_000_000, delta_pct=6.8),
            penyaluran=KpiPair(total=640_000_000, delta_pct=14.2),
            saldo=KpiPair(total=2_950_000_000, delta_pct=4.5),
            donatur_baru=KpiPair(total=89, delta_pct=-5.3),
        ),
        trend=Trend(
            labels=["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05"],
            penerimaan=[640_000_000, 715_000_000, 760_000_000, 820_000_000, 861_000_000, 920_000_000],
            penyaluran=[420_000_000, 480_000_000, 525_000_000, 580_000_000, 560_000_000, 640_000_000],
        ),
        asnaf_distribution=[
            AsnafItem(label="Fakir", amount=178_000_000),
            AsnafItem(label="Miskin", amount=152_000_000),
        ],
        fundraising_channels=[
            Channel(label="Transfer Bank", actual=520_000_000, target=600_000_000),
        ],
        recent_transactions=[
            Transaction(id="tx_b01", date="2026-05-19", type="Infaq", channel="E-Wallet", amount=500_000, donor="Dewi Lestari"),
        ],
    ),
}


def get_summary(tenant_id: str) -> DashboardSummary | None:
    return _DUMMY.get(tenant_id)
