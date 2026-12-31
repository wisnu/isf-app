from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.modules.distribution.dashboard.schema import (
    MemoPipelineCard,
    MemoPipelineDetail,
    MemoPipelineDetailLine,
    MemoPipelineRealization,
    MemoPipelineResponse,
    MemoPipelineStage,
    MemoPipelineStageList,
    MemoPipelineSummary,
    Pagination,
    PipelineMode,
    StageSort,
)
from app.shared.db import fetch_all, fetch_one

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


DEFAULT_SORT: dict[str, StageSort] = {
    key: 'newest' if key == 'done' else 'oldest' for key, _ in STAGES
}
ORDER_BY = {
    'oldest': 'memo_date ASC, realmemoid ASC',
    'newest': 'memo_date DESC, realmemoid DESC',
    'amount': "CASE WHEN stage = 'done' THEN realmemoamount ELSE remaining_amount END DESC, realmemoid ASC",
    # Default kanban order differs for completed and unfinished stages.
    'kanban': """CASE WHEN stage <> 'done' THEN memo_date END ASC,
                 CASE WHEN stage <> 'done' THEN realmemoid END ASC,
                 CASE WHEN stage = 'done' THEN memo_date END DESC,
                 CASE WHEN stage = 'done' THEN realmemoid END DESC""",
}


def _build_query(
    memo_type: str | None,
    branch_code: str | None,
    mode: PipelineMode = 'open',
    search: str | None = None,
    aged_only: bool = False,
    over_realized_only: bool = False,
    open_since: date | None = None,
) -> tuple[str, list]:
    # $1/$2 = date_from/date_to (diisi pemanggil), $3 mode, $4 aged_only, $5 over_realized_only,
    # $6 open_since (batas bawah tanggal memo tahap belum selesai di mode open; None = tanpa batas).
    params: list = [None, None, mode, aged_only, over_realized_only, open_since]
    extra = ''
    if memo_type:
        params.append(memo_type)
        extra += f' AND rm.realizationmemotype = ${len(params)}'
    if branch_code:
        params.append(branch_code)
        extra += f' AND rm.branchcode = ${len(params)}'
    if search:
        # Pencarian literal: escape wildcard LIKE agar '%'/'_' dari user tidak jadi pola.
        literal = search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        params.append(f'%{literal}%')
        n = len(params)
        extra += f" AND (rm.realmemonumber ILIKE ${n} ESCAPE '\\' OR rm.realmemosubject ILIKE ${n} ESCAPE '\\')"
    # `extra` hanya berisi placeholder $n (konstanta kode), bukan input user.
    sql = f"""
WITH base AS (
  SELECT rm.realmemoid, rm.realmemonumber, rm.realmemosubject,
         CAST(rm.realmemodate AS DATE) AS memo_date,
         rm.realizationmemotype, rm.branchcode, rm.realmemoamount
  FROM program.realizationmemo rm
  WHERE (($3 = 'open' AND (CAST($6 AS DATE) IS NULL OR CAST(rm.realmemodate AS DATE) >= CAST($6 AS DATE)
                            OR CAST(rm.realmemodate AS DATE) BETWEEN $1 AND $2))
         OR CAST(rm.realmemodate AS DATE) BETWEEN $1 AND $2){extra}
), agg AS (
  SELECT b.realmemoid,
         COUNT(r.realizationid) AS realization_count,
         COALESCE(SUM(r.realizationamount), 0) AS realized_amount,
         COALESCE(BOOL_OR(r.statusreceivables = 'Y'
                  AND COALESCE(r.statusreclpj, 'T') <> 'Y'), FALSE) AS has_pending_lpj,
         CURRENT_DATE - MIN(CAST(r.realizationdate AS DATE)) FILTER (
             WHERE r.statusreceivables = 'Y' AND COALESCE(r.statusreclpj, 'T') <> 'Y'
         ) AS lpj_pending_days,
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
              ELSE 'done' END AS stage,
         GREATEST(b.realmemoamount - a.realized_amount, 0) AS remaining_amount,
         COALESCE(a.realized_amount > b.realmemoamount, FALSE) AS over_realized,
         a.lpj_pending_days,
         GREATEST(CURRENT_DATE - b.memo_date, 0) AS age_days
  FROM base b JOIN agg a ON a.realmemoid = b.realmemoid
), scoped AS (
  SELECT * FROM staged
  WHERE CASE WHEN $3 = 'open' AND stage <> 'done'
              THEN CAST($6 AS DATE) IS NULL OR memo_date >= CAST($6 AS DATE)
              ELSE memo_date BETWEEN $1 AND $2 END
), filtered AS (
  SELECT * FROM scoped
  WHERE (NOT $4 OR stage NOT IN ('memo', 'partial') OR age_days > 90)
    AND (NOT $5 OR over_realized)
)
"""
    return sql, params


_CARD_COLUMNS = """
       realmemoid AS memo_id,
       realmemonumber AS memo_number,
       realmemosubject AS memo_subject,
       memo_date,
       realizationmemotype AS memo_type,
       branchcode AS branch_code,
       realmemoamount AS memo_amount,
       realized_amount,
       realization_count,
       age_days,
       has_return,
       remaining_amount,
       over_realized,
       lpj_pending_days
"""


def _iso(val) -> str | None:
    if val is None:
        return None
    try:
        return val.strftime('%Y-%m-%d')
    except AttributeError:
        return str(val)[:10]


def _f(val) -> float:
    return float(val) if val is not None else 0.0


def _card(r) -> MemoPipelineCard:
    memo_amount = Decimal(str(r['memo_amount'] or 0))
    realized_amount = Decimal(str(r['realized_amount'] or 0))
    return MemoPipelineCard(
        memo_id=r['memo_id'],
        memo_number=r['memo_number'],
        memo_subject=r['memo_subject'],
        memo_date=_iso(r['memo_date']),
        memo_type=r['memo_type'],
        branch_code=r['branch_code'],
        memo_amount=float(memo_amount),
        realized_amount=float(realized_amount),
        realization_count=int(r['realization_count']),
        age_days=int(r['age_days'] or 0),
        has_return=bool(r['has_return']),
        remaining_amount=_f(r['remaining_amount']),
        realized_pct=float(max(round(realized_amount * 100 / memo_amount, 1), 0)) if memo_amount > 0 else 0,
        over_realized=bool(r['over_realized']),
        lpj_pending_days=r['lpj_pending_days'],
    )


async def get_memo_pipeline(
    date_from: date,
    date_to: date,
    memo_type: str | None = None,
    branch_code: str | None = None,
    mode: PipelineMode = 'open',
    search: str | None = None,
    aged_only: bool = False,
    over_realized_only: bool = False,
    open_since: date | None = None,
) -> MemoPipelineResponse:
    sql, params = _build_query(memo_type, branch_code, mode, search, aged_only, over_realized_only, open_since)
    params[0], params[1] = date_from, date_to
    rows = await fetch_all(
        sql + f""",
summary AS (
  SELECT COUNT(*) FILTER (WHERE stage IN ('memo', 'partial')) AS open_count,
         COALESCE(SUM(remaining_amount) FILTER (WHERE stage IN ('memo', 'partial')), 0) AS open_remaining_amount,
         COUNT(*) FILTER (WHERE stage IN ('memo', 'partial') AND age_days > 90) AS aged_count,
         COUNT(*) FILTER (WHERE stage = 'awaiting_lpj') AS awaiting_lpj_count,
         COUNT(*) FILTER (WHERE over_realized) AS over_realized_count
  FROM scoped
), ranked AS (
  SELECT filtered.*,
         ROW_NUMBER() OVER (PARTITION BY stage ORDER BY {ORDER_BY['kanban']}) AS rn,
         COUNT(*) OVER (PARTITION BY stage) AS stage_count,
         SUM(realmemoamount) OVER (PARTITION BY stage) AS stage_total,
         SUM(remaining_amount) OVER (PARTITION BY stage) AS stage_remaining,
         COUNT(*) FILTER (WHERE stage IN ('memo', 'partial') AND age_days > 90)
             OVER (PARTITION BY stage) AS stage_aged_count
  FROM filtered
)
SELECT stage, {_CARD_COLUMNS}, stage_count, stage_total, stage_remaining, stage_aged_count,
       summary.*
FROM summary LEFT JOIN ranked ON rn <= {ITEM_LIMIT}
ORDER BY stage, rn
""",
        *params,
    )

    by_stage = {
        key: MemoPipelineStage(stage=key, label=label, default_sort=DEFAULT_SORT[key])
        for key, label in STAGES
    }
    summary = MemoPipelineSummary(**rows[0]) if rows else MemoPipelineSummary()
    for r in rows:
        if r['stage'] is None:
            continue
        st = by_stage[r['stage']]
        st.count = int(r['stage_count'])
        st.total_amount = _f(r['stage_total'])
        st.remaining_amount = _f(r['stage_remaining'])
        st.aged_count = int(r['stage_aged_count'])
        st.items.append(_card(r))
    return MemoPipelineResponse(
        mode=mode,
        open_since=open_since.isoformat() if open_since else None,
        summary=summary,
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        item_limit=ITEM_LIMIT,
        stages=[by_stage[key] for key, _ in STAGES],
    )


async def get_memo_pipeline_stage(
    stage: str,
    date_from: date,
    date_to: date,
    memo_type: str | None = None,
    branch_code: str | None = None,
    mode: PipelineMode = 'open',
    search: str | None = None,
    aged_only: bool = False,
    over_realized_only: bool = False,
    sort: StageSort | None = None,
    page: int = 1,
    page_size: int = 25,
    open_since: date | None = None,
) -> MemoPipelineStageList:
    sql, params = _build_query(memo_type, branch_code, mode, search, aged_only, over_realized_only, open_since)
    params[0], params[1] = date_from, date_to
    order = ORDER_BY[sort or DEFAULT_SORT[stage]]
    params.append(stage)
    stage_param = len(params)
    params.extend([page_size, (page - 1) * page_size])
    rows = await fetch_all(
        sql + f""",
selected AS (
  SELECT * FROM filtered WHERE stage = ${stage_param}
), totals AS (
  SELECT COUNT(*) AS total FROM selected
), paged AS (
  SELECT * FROM selected
  ORDER BY {order}
  LIMIT ${stage_param + 1} OFFSET ${stage_param + 2}
)
SELECT {_CARD_COLUMNS}, total
FROM totals LEFT JOIN paged ON TRUE
ORDER BY {order}
""",
        *params,
    )
    total = int(rows[0]['total']) if rows else 0
    return MemoPipelineStageList(
        rows=[_card(r) for r in rows if r['memo_id'] is not None],
        pagination=Pagination(page=page, page_size=page_size, total=total,
                              total_pages=max(1, -(-total // page_size))),
    )


# ── Detail satu memo (panel detail kartu kanban) ─────────────────────────────

_STAGE_LABELS = dict(STAGES)


async def get_memo_pipeline_detail(
    memo_id: int,
    memo_type: str | None = None,
) -> MemoPipelineDetail | None:
    """Header memo + rincian mustahiq + daftar realisasi; stage via `classify_stage`.

    `memo_type` (bila diisi BFF sesuai hak menu) membatasi jenis memo → None/404 bila beda.
    Scope cabang dicek router (`in_scope`) sebelum fungsi ini dipanggil.
    """
    params: list = [memo_id]
    extra = ''
    if memo_type:
        params.append(memo_type)
        extra = ' AND rm.realizationmemotype = $2'
    head = await fetch_one(
        f"""
        SELECT rm.realmemoid AS memo_id,
               rm.realmemonumber AS memo_number,
               rm.realmemosubject AS memo_subject,
               CAST(rm.realmemodate AS DATE) AS memo_date,
               rm.realizationmemotype AS memo_type,
               rm.realmemofrom AS memo_from,
               rm.realmemoto AS memo_to,
               rm.branchcode AS branch_code,
               rm.userinput AS user_input,
               rm.realmemoamount AS memo_amount,
               GREATEST(CURRENT_DATE - CAST(rm.realmemodate AS DATE), 0) AS age_days
        FROM program.realizationmemo rm
        WHERE rm.realmemoid = $1{extra}
        """,
        *params,
    )
    if head is None:
        return None

    detail_rows = await fetch_all(
        """
        SELECT d.realmemodetailid AS memo_detail_id,
               c.customername AS mustahiq_name,
               p.productname AS product_name,
               mp.mustahiqproductname AS program_detail_name,
               d.realmemodetailamount AS amount
        FROM program.realizationmemodetail d
        JOIN program.mustahiqproduct mp ON mp.mustahiqproductid = d.mustahiqproductid
        JOIN program.product p ON p.productid = mp.productid
        JOIN program.mustahiq m ON m.mustahiqid = mp.mustahiqid
        JOIN program.customer c ON c.customerid = m.customerid
        WHERE d.realmemoid = $1
        ORDER BY d.realmemodetailid
        """,
        memo_id,
    )

    real_rows = await fetch_all(
        """
        SELECT r.realizationid AS realization_id,
               CAST(r.realizationdate AS DATE) AS realization_date,
               r.realizationdescription AS realization_description,
               r.realizationlocation AS realization_location,
               r.realizationamount AS realization_amount,
               r.statusreceivables AS status_receivables,
               r.statusreclpj AS status_reclpj,
               COALESCE((SELECT SUM(rr.returnamount) FROM program.realizationreturn rr
                         WHERE rr.realizationid = r.realizationid), 0) AS return_amount,
               (SELECT COUNT(*) FROM program.realizationreturn rr
                 WHERE rr.realizationid = r.realizationid) AS return_count
        FROM program.realization r
        WHERE r.realmemoid = $1
        ORDER BY r.realizationdate, r.realizationid
        """,
        memo_id,
    )

    realizations = [
        MemoPipelineRealization(
            realization_id=r['realization_id'],
            realization_date=_iso(r['realization_date']),
            realization_description=r['realization_description'],
            realization_location=r['realization_location'],
            realization_amount=_f(r['realization_amount']),
            status_receivables=r['status_receivables'],
            status_reclpj=r['status_reclpj'],
            return_amount=_f(r['return_amount']),
            return_count=int(r['return_count'] or 0),
        )
        for r in real_rows
    ]
    # Klasifikasi pakai Decimal mentah agar identik dengan CASE SQL kanban (hindari galat float).
    realized_dec = sum((Decimal(r['realization_amount'] or 0) for r in real_rows), Decimal(0))
    memo_dec = Decimal(head['memo_amount'] or 0)
    pending_lpj = any(
        x.status_receivables == 'Y' and (x.status_reclpj or 'T') != 'Y' for x in realizations
    )
    stage = classify_stage(len(realizations), realized_dec, memo_dec, pending_lpj)
    memo_amount = _f(head['memo_amount'])
    realized = float(realized_dec)

    return MemoPipelineDetail(
        memo_id=head['memo_id'],
        memo_number=head['memo_number'],
        memo_subject=head['memo_subject'],
        memo_date=_iso(head['memo_date']),
        memo_type=head['memo_type'],
        memo_from=head['memo_from'],
        memo_to=head['memo_to'],
        branch_code=head['branch_code'],
        user_input=head['user_input'],
        memo_amount=memo_amount,
        realized_amount=realized,
        return_amount=sum(x.return_amount for x in realizations),
        age_days=max(int(head['age_days'] or 0), 0),
        stage=stage,
        stage_label=_STAGE_LABELS[stage],
        details=[
            MemoPipelineDetailLine(
                memo_detail_id=d['memo_detail_id'],
                mustahiq_name=d['mustahiq_name'],
                product_name=d['product_name'],
                program_detail_name=d['program_detail_name'],
                amount=_f(d['amount']),
            )
            for d in detail_rows
        ],
        realizations=realizations,
    )
