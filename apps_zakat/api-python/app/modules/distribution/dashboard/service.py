from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.modules.distribution.dashboard.schema import (
    MemoPipelineCard,
    MemoPipelineResponse,
    MemoPipelineStage,
)
from app.shared.db import fetch_all

ITEM_LIMIT = 50

# Urutan & label kolom tetap.
STAGES: list[tuple[str, str]] = [
    ('memo', 'Memo'),
    ('partial', 'Realisasi Sebagian'),
    ('awaiting_lpj', 'Menunggu LPJ'),
    ('done', 'Selesai'),
]


def classify_stage(
    realization_count: int,
    realized_amount: Decimal | float | int,
    memo_amount: Decimal | float | int,
    has_pending_lpj: bool,
) -> str:
    """Identik dengan CASE stage di SQL `_build_query` (jaga tetap sinkron)."""
    if realization_count == 0:
        return 'memo'
    if realized_amount < memo_amount:
        return 'partial'
    if has_pending_lpj:
        return 'awaiting_lpj'
    return 'done'


def _build_query(memo_type: str | None, branch_code: str | None) -> tuple[str, list]:
    params: list = [None, None]  # $1/$2 = date_from/date_to, diisi pemanggil
    extra = ''
    if memo_type:
        params.append(memo_type)
        extra += f' AND rm.realizationmemotype = ${len(params)}'
    if branch_code:
        params.append(branch_code)
        extra += f' AND rm.branchcode = ${len(params)}'
    # `extra` hanya berisi placeholder $n (konstanta kode), bukan input user.
    sql = f"""
WITH base AS (
  SELECT rm.realmemoid, rm.realmemonumber, rm.realmemosubject,
         CAST(rm.realmemodate AS DATE) AS memo_date,
         rm.realizationmemotype, rm.branchcode, rm.realmemoamount
  FROM program.realizationmemo rm
  WHERE CAST(rm.realmemodate AS DATE) >= $1
    AND CAST(rm.realmemodate AS DATE) <= $2{extra}
), agg AS (
  SELECT b.realmemoid,
         COUNT(r.realizationid) AS realization_count,
         COALESCE(SUM(r.realizationamount), 0) AS realized_amount,
         COALESCE(BOOL_OR(r.statusreceivables = 'Y'
                  AND COALESCE(r.statusreclpj, 'T') <> 'Y'), FALSE) AS has_pending_lpj,
         COALESCE(BOOL_OR(EXISTS (SELECT 1 FROM program.realizationreturn rr
                                  WHERE rr.realizationid = r.realizationid)), FALSE) AS has_return
  FROM base b LEFT JOIN program.realization r ON r.realmemoid = b.realmemoid
  GROUP BY b.realmemoid
), staged AS (
  SELECT b.realmemoid, b.realmemonumber, b.realmemosubject, b.memo_date,
         b.realizationmemotype, b.branchcode, b.realmemoamount,
         a.realization_count, a.realized_amount, a.has_pending_lpj, a.has_return,
         CASE WHEN a.realization_count = 0 THEN 'memo'
              WHEN a.realized_amount < b.realmemoamount THEN 'partial'
              WHEN a.has_pending_lpj THEN 'awaiting_lpj'
              ELSE 'done' END AS stage
  FROM base b JOIN agg a ON a.realmemoid = b.realmemoid
), ranked AS (
  SELECT staged.*,
         ROW_NUMBER() OVER (PARTITION BY stage
                            ORDER BY memo_date DESC, realmemoid DESC) AS rn,
         CAST(COUNT(*) OVER (PARTITION BY stage) AS INTEGER) AS stage_count,
         SUM(realmemoamount) OVER (PARTITION BY stage) AS stage_total
  FROM staged
)
SELECT stage,
       realmemoid AS memo_id,
       realmemonumber AS memo_number,
       realmemosubject AS memo_subject,
       memo_date,
       realizationmemotype AS memo_type,
       branchcode AS branch_code,
       realmemoamount AS memo_amount,
       realized_amount,
       realization_count,
       GREATEST(CURRENT_DATE - memo_date, 0) AS age_days,
       has_return,
       stage_count,
       stage_total
FROM ranked
WHERE rn <= {ITEM_LIMIT}
ORDER BY stage, rn
"""
    return sql, params


def _iso(val) -> str | None:
    if val is None:
        return None
    try:
        return val.strftime('%Y-%m-%d')
    except AttributeError:
        return str(val)[:10]


def _f(val) -> float:
    return float(val) if val is not None else 0.0


async def get_memo_pipeline(
    date_from: date,
    date_to: date,
    memo_type: str | None = None,
    branch_code: str | None = None,
) -> MemoPipelineResponse:
    sql, params = _build_query(memo_type, branch_code)
    params[0], params[1] = date_from, date_to
    rows = await fetch_all(sql, *params)

    by_stage: dict[str, MemoPipelineStage] = {
        key: MemoPipelineStage(stage=key, label=label) for key, label in STAGES
    }
    for r in rows:
        st = by_stage.get(r['stage'])
        if st is None:
            continue
        st.count = int(r['stage_count'])
        st.total_amount = _f(r['stage_total'])
        st.items.append(MemoPipelineCard(
            memo_id=r['memo_id'],
            memo_number=r['memo_number'],
            memo_subject=r['memo_subject'],
            memo_date=_iso(r['memo_date']),
            memo_type=r['memo_type'],
            branch_code=r['branch_code'],
            memo_amount=_f(r['memo_amount']),
            realized_amount=_f(r['realized_amount']),
            realization_count=int(r['realization_count']),
            age_days=max(int(r['age_days'] or 0), 0),
            has_return=bool(r['has_return']),
        ))
    return MemoPipelineResponse(
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        item_limit=ITEM_LIMIT,
        stages=[by_stage[key] for key, _ in STAGES],
    )
