"""Dashboard penghimpunan — agregat realisasi ZIS dari DWH (read-only).

Sumber: `dwh.v_collection` (1 baris per accounttransactionitem kredit `accounttitype='D'`),
`dwh.v_fund_donor`, `dwh.v_fund_collection_target`; antrean dari `otorisasi.submission`,
`transaction.batchupload`, `transaction.transaction`.

Keputusan (docs/todos/2026-12-14-002-dashboard-penghimpunan/specs.md):
- D3 realisasi = `authstatus = 'T'`, `amount` bertanda (C = +, D = −).
- D4 donatur default (`v_fund_donor.is_default_donor`) dikecualikan dari donatur unik/baru/Top 10.
- D5/D6 target tahunan & global; hanya `available` bila cabang efektif = semua cabang dan target > 0.
- Cabang: `branch` terisi → `v_collection.branch_code = $n` (cabang TRANSAKSI); donatur baru memakai
  `v_fund_donor.branch_code` (cabang DONOR, `join_date`) — keduanya berbeda arti.
  `branch=None` → seluruh cabang (BFF hanya mengirim None untuk user branch_access='all').
- Semua nilai user lewat bind parameter asyncpg; `column` di klausa cabang konstanta kode.
- Nama donatur tidak pernah dicatat ke log.
- Addendum A: semua penjumlahan amount (kpis, trend, composition) memakai query HYBRID — ringkasan harian
  `dwh.agg_collection_daily` untuk hari < cutoff (dibaca dari `agg_collection_daily_meta`) ∪ `dwh.v_collection`
  live untuk hari >= cutoff. Meta kosong / tabel belum ada → fallback penuh ke v_collection (perilaku lama).
  `COALESCE(branch_code,'')`/`COALESCE(fund_entity,0)` identik dengan fungsi refresh di migrasi.
- `trx_count`/`unique_donors` tetap live (bulan terpilih saja): butuh DISTINCT lintas baris.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime
from typing import Any

from app.modules.fundraising.dashboard.schema import (
    CompositionItem,
    CompositionResponse,
    HcDelta,
    HcMonth,
    HcStatusResponse,
    HcSummary,
    KpisResponse,
    NewDonors,
    QueueBatches,
    QueueDonationConfirm,
    QueueResponse,
    QueueSubmissions,
    Realized,
    Target,
    TopDonorItem,
    TopDonorsResponse,
    Transactions,
    TrendPoint,
    TrendResponse,
)
from app.shared.db import fetch_all, fetch_all_dwh, fetch_one, fetch_one_dwh, ping, ping_dwh

logger = logging.getLogger("app.fundraising.dashboard")

POSTED = "T"  # transaction.authstatus terposting (D3)
TREND_MONTHS = 12
MAX_TOP_LIMIT = 10

# eFundEntity legacy: 1 Zakat, 2 Infaq, 3 Wakaf, 4 Amil, 5 Non Halal
FUND_ENTITY_LABELS: dict[int, str] = {1: "Zakat", 2: "Infaq", 3: "Wakaf", 4: "Amil", 5: "Non Halal"}
_OTHER_LABEL = "Lainnya"

MENU_SUBMISSIONS = "finance.monitoring.authorization"
MENU_BATCHES = "finance.upload.collection.approve"
MENU_DONATION_CONFIRM = "fundraising.donation.confirm"

# Filter default donor (D4) — subselect konstanta tanpa input user.
_NOT_DEFAULT_DONOR = "donorid NOT IN (SELECT donor_id FROM dwh.v_fund_donor WHERE is_default_donor)"


# ── fungsi murni ─────────────────────────────────────────────────────────────

def resolve_period(month: int | None, year: int | None) -> tuple[int, int]:
    """Default periode = bulan berjalan, dievaluasi per request (bukan saat import)."""
    today = date.today()
    return (month or today.month), (year or today.year)


def _month_start(year: int, month: int) -> datetime:
    return datetime(year, month, 1)


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def period_bounds(month: int, year: int) -> dict[str, datetime]:
    """Batas periode (awal inklusif, akhir eksklusif): bulan ini, bulan lalu, 1 Jan, awal tren 12 bulan."""
    start = _month_start(year, month)
    ny, nm = _shift_month(year, month, 1)
    py, pm = _shift_month(year, month, -1)
    ty, tm = _shift_month(year, month, -(TREND_MONTHS - 1))
    return {
        "start": start,
        "end": _month_start(ny, nm),
        "prev_start": _month_start(py, pm),
        "ytd_start": _month_start(year, 1),
        "trend_start": _month_start(ty, tm),
    }


def delta_pct(amount: float, prev: float) -> float | None:
    if not prev:
        return None
    return round((amount - prev) / prev * 100, 2)


def share_pct(amount: float, total: float) -> float:
    if total <= 0:
        return 0.0
    return round(amount / total * 100, 1)


def achievement_pct(ytd: float, year_target: float) -> float | None:
    if year_target <= 0:
        return None
    return round(ytd / year_target * 100, 1)


def classify_donor_trend(amount: float, prev_amount: float, is_new: bool) -> str:
    if is_new:
        return "new"
    if amount > prev_amount:
        return "up"
    if amount < prev_amount:
        return "down"
    return "same"


def build_trend_buckets(
    month: int,
    year: int,
    realized: dict[tuple[int, int], float],
    year_targets: dict[int, float],
    branch: str | None,
) -> list[TrendPoint]:
    """12 bucket lama→baru yang berakhir di (month, year); bulan kosong = 0 (dihitung di Python)."""
    points: list[TrendPoint] = []
    for i in range(TREND_MONTHS - 1, -1, -1):
        y, m = _shift_month(year, month, -i)
        year_target = year_targets.get(y, 0.0)
        target = round(year_target / 12, 2) if branch is None and year_target > 0 else None
        points.append(TrendPoint(
            month=f"{y}-{m:02d}", realized=round(realized.get((y, m), 0.0), 2), target=target,
        ))
    return points


def _branch_clause(column: str, branch: str | None, position: int) -> tuple[str, tuple]:
    """`AND <column> = $<position>` + argumennya; kosong bila branch None. `column` konstanta kode."""
    if branch is None:
        return "", ()
    return f" AND {column} = ${position}", (branch,)


def _f(value: Any) -> float:
    return round(float(value or 0), 2)


def _day(d: date) -> datetime:
    return datetime(d.year, d.month, d.day)


def split_range(
    start: datetime, end: datetime, cutoff: datetime | None,
) -> tuple[tuple[datetime, datetime] | None, tuple[datetime, datetime] | None]:
    """Pecah [start, end) menjadi (rentang ringkasan harian, rentang live). Rentang kosong → None.

    Ringkasan: hari < cutoff; live: hari >= cutoff. `cutoff=None` (meta kosong) → seluruhnya live.
    """
    if cutoff is None:
        return None, (start, end)
    agg_end = min(end, cutoff)
    live_start = max(start, cutoff)
    return (
        (start, agg_end) if start < agg_end else None,
        (live_start, end) if live_start < end else None,
    )


def _hybrid_source(
    start: datetime, end: datetime, cutoff: datetime | None, branch: str | None, first_param: int,
) -> tuple[str, list]:
    """Subquery `(d TIMESTAMP, fund_entity INT, amount NUMERIC)` untuk [start, end) + argumennya.

    Param bernomor mulai `first_param`. Semua teks SQL konstanta kode; nilai lewat bind parameter.
    """
    agg, live = split_range(start, end, cutoff)
    parts: list[str] = []
    args: list = []
    n = first_param
    if agg is not None:
        clause, bargs = _branch_clause("branch_code", branch, n + 2)
        parts.append(
            "SELECT CAST(actual_date AS TIMESTAMP) AS d, fund_entity, amount "
            f"FROM dwh.agg_collection_daily WHERE actual_date >= ${n} AND actual_date < ${n + 1}{clause}"
        )
        args += [agg[0].date(), agg[1].date(), *bargs]
        n += 2 + len(bargs)
    if live is not None:
        clause, bargs = _branch_clause("branch_code", branch, n + 2)
        parts.append(
            "SELECT actualdate AS d, COALESCE(fund_entity, 0) AS fund_entity, CAST(amount AS NUMERIC) AS amount "
            f"FROM dwh.v_collection WHERE authstatus = '{POSTED}' "
            f"AND actualdate >= ${n} AND actualdate < ${n + 1}{clause}"
        )
        args += [live[0], live[1], *bargs]
    return " UNION ALL ".join(parts), args


async def _load_agg_meta() -> tuple[datetime | None, str | None]:
    """(cutoff, data_as_of ISO) dari meta ringkasan; (None, None) bila kosong/tabel belum ada/error."""
    try:
        row = await fetch_one_dwh(
            "SELECT cutoff_date, refreshed_at FROM dwh.agg_collection_daily_meta WHERE id = 1"
        )
    except Exception as exc:  # tabel belum dimigrasi / izin → fallback penuh ke v_collection
        logger.warning("agg_collection_daily_meta tidak terbaca (%s) — fallback ke v_collection", type(exc).__name__)
        return None, None
    cutoff = (row or {}).get("cutoff_date")
    if not isinstance(cutoff, date):
        return None, None
    as_of = row.get("refreshed_at")
    return _day(cutoff), (as_of.isoformat() if isinstance(as_of, datetime) else None)


# ── query ────────────────────────────────────────────────────────────────────

async def get_kpis(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping_dwh():
        return None
    b = period_bounds(month, year)
    scan_start = min(b["prev_start"], b["ytd_start"])
    cutoff, as_of = await _load_agg_meta()
    # Cabang donor (bukan cabang transaksi) untuk donatur baru.
    dclause, dargs = _branch_clause("branch_code", branch, 3)

    async def sums() -> dict | None:
        # Realisasi periode / bulan lalu / YTD dari sumber hybrid (ringkasan harian + live hari ini).
        source, sargs = _hybrid_source(scan_start, b["end"], cutoff, branch, 5)
        return await fetch_one_dwh(
            f"""
            SELECT
              COALESCE(SUM(amount) FILTER (WHERE d >= $1 AND d < $2), 0) AS realized,
              COALESCE(SUM(amount) FILTER (WHERE d >= $3 AND d < $1), 0) AS prev_realized,
              COALESCE(SUM(amount) FILTER (WHERE d >= $4 AND d < $2), 0) AS ytd_realized
            FROM ({source}) src
            """,
            b["start"], b["end"], b["prev_start"], b["ytd_start"], *sargs,
        )

    async def counts() -> dict | None:
        # DISTINCT lintas baris → tetap live, hanya bulan terpilih.
        clause, bargs = _branch_clause("branch_code", branch, 3)
        return await fetch_one_dwh(
            f"""
            SELECT
              COUNT(DISTINCT transactionno) AS trx_count,
              COUNT(DISTINCT donorid) FILTER (WHERE {_NOT_DEFAULT_DONOR}) AS unique_donors
            FROM dwh.v_collection
            WHERE authstatus = '{POSTED}' AND actualdate >= $1 AND actualdate < $2{clause}
            """,
            b["start"], b["end"], *bargs,
        )

    async def year_target() -> dict | None:
        # D6: target bersifat global — jangan dihitung/dikirim bila cabang ter-scope.
        if branch is not None:
            return None
        return await fetch_one_dwh(
            "SELECT COALESCE(SUM(target_amount), 0) AS total "
            "FROM dwh.v_fund_collection_target WHERE period_year = $1",
            year,
        )

    async def new_donors() -> dict | None:
        return await fetch_one_dwh(
            f"""
            SELECT COUNT(*) AS total FROM dwh.v_fund_donor
            WHERE NOT is_default_donor AND join_date >= $1 AND join_date < $2{dclause}
            """,
            b["start"].date(), b["end"].date(), *dargs,
        )

    r_sums, r_counts, t, n = await asyncio.gather(sums(), counts(), year_target(), new_donors())
    r = {**(r_sums or {}), **(r_counts or {})}
    t, n = t or {}, n or {}

    amount = _f(r.get("realized"))
    prev = _f(r.get("prev_realized"))
    ytd = _f(r.get("ytd_realized"))
    count = int(r.get("trx_count") or 0)
    ytarget = _f(t.get("total"))
    available = branch is None and ytarget > 0  # D6

    return KpisResponse(
        month=month, year=year, branch=branch,
        realized=Realized(amount=amount, prev_amount=prev, delta_pct=delta_pct(amount, prev)),
        target=Target(
            available=available, year_target=ytarget if branch is None else None, ytd_realized=ytd,
            achievement_pct=achievement_pct(ytd, ytarget) if available else None,
        ),
        transactions=Transactions(
            count=count, unique_donors=int(r.get("unique_donors") or 0),
            average_amount=round(amount / count, 2) if count else 0.0,
        ),
        new_donors=NewDonors(count=int(n.get("total") or 0)),
        data_as_of=as_of,
    ).model_dump()


async def get_trend(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping_dwh():
        return None
    b = period_bounds(month, year)
    first_year = b["trend_start"].year
    cutoff, as_of = await _load_agg_meta()
    source, sargs = _hybrid_source(b["trend_start"], b["end"], cutoff, branch, 1)

    rows, target_rows = await asyncio.gather(
        fetch_all_dwh(
            f"""
            SELECT CAST(EXTRACT(YEAR FROM d) AS INTEGER) AS y,
                   CAST(EXTRACT(MONTH FROM d) AS INTEGER) AS m,
                   SUM(amount) AS realized
            FROM ({source}) src
            GROUP BY 1, 2
            """,
            *sargs,
        ),
        fetch_all_dwh(
            """
            SELECT period_year AS y, COALESCE(SUM(target_amount), 0) AS total
            FROM dwh.v_fund_collection_target
            WHERE period_year IN ($1, $2)
            GROUP BY 1
            """,
            first_year, year,
        ),
    )
    realized = {(int(r["y"]), int(r["m"])): float(r["realized"] or 0) for r in rows}
    targets = {int(r["y"]): float(r["total"] or 0) for r in target_rows}
    points = build_trend_buckets(month, year, realized, targets, branch)
    return TrendResponse(
        branch=branch, target_available=any(p.target is not None for p in points), points=points,
        data_as_of=as_of,
    ).model_dump()


async def get_composition(month: int, year: int, branch: str | None) -> dict | None:
    if not await ping_dwh():
        return None
    b = period_bounds(month, year)
    cutoff, as_of = await _load_agg_meta()
    source, sargs = _hybrid_source(b["start"], b["end"], cutoff, branch, 1)
    rows = await fetch_all_dwh(
        f"""
        SELECT fund_entity, SUM(amount) AS amount
        FROM ({source}) src
        GROUP BY fund_entity
        ORDER BY fund_entity
        """,
        *sargs,
    )
    amounts = [(r["fund_entity"], _f(r["amount"])) for r in rows if r["fund_entity"] is not None]
    total = round(sum(a for _, a in amounts), 2)
    return CompositionResponse(
        month=month, year=year, branch=branch, total=total, data_as_of=as_of,
        items=[
            CompositionItem(
                fund_entity=int(fe), label=FUND_ENTITY_LABELS.get(int(fe), _OTHER_LABEL),
                amount=a, share_pct=share_pct(a, total),
            )
            for fe, a in amounts
        ],
    ).model_dump()


async def get_top_donors(month: int, year: int, branch: str | None, limit: int = MAX_TOP_LIMIT) -> dict | None:
    if not await ping_dwh():
        return None
    limit = max(1, min(limit, MAX_TOP_LIMIT))
    b = period_bounds(month, year)
    clause, bargs = _branch_clause("branch_code", branch, 7)
    rows = await fetch_all_dwh(
        f"""
        WITH cur AS (
          SELECT donorid, SUM(amount) AS amount, COUNT(DISTINCT transactionno) AS trx_count
          FROM dwh.v_collection
          WHERE authstatus = '{POSTED}' AND actualdate >= $1 AND actualdate < $2{clause}
            AND donorid IS NOT NULL
          GROUP BY donorid
        ), top AS (
          SELECT c.donorid, c.amount, c.trx_count FROM cur c
          JOIN dwh.v_fund_donor d ON d.donor_id = c.donorid
          WHERE NOT d.is_default_donor AND c.amount > 0
          ORDER BY c.amount DESC, c.donorid ASC LIMIT $3
        ), prev AS (
          SELECT donorid, SUM(amount) AS prev_amount FROM dwh.v_collection
          WHERE authstatus = '{POSTED}' AND actualdate >= $4 AND actualdate < $1{clause}
            AND donorid IN (SELECT donorid FROM top)
          GROUP BY donorid
        )
        SELECT t.donorid AS donor_id, d.donor_name, d.donor_type, t.amount, t.trx_count,
               COALESCE(p.prev_amount, 0) AS prev_amount,
               COALESCE(d.join_date >= $5 AND d.join_date < $6, FALSE) AS is_new
        FROM top t
        JOIN dwh.v_fund_donor d ON d.donor_id = t.donorid
        LEFT JOIN prev p ON p.donorid = t.donorid
        ORDER BY t.amount DESC, t.donorid ASC
        """,
        b["start"], b["end"], limit, b["prev_start"],
        b["start"].date(), b["end"].date(), *bargs,
    )
    items = []
    for i, r in enumerate(rows, start=1):
        amount, prev = _f(r["amount"]), _f(r["prev_amount"])
        items.append(TopDonorItem(
            rank=i, donor_id=int(r["donor_id"]), donor_name=r["donor_name"], donor_type=r["donor_type"],
            amount=amount, transaction_count=int(r["trx_count"] or 0), prev_amount=prev,
            trend=classify_donor_trend(amount, prev, bool(r["is_new"])),
        ))
    return TopDonorsResponse(month=month, year=year, branch=branch, items=items).model_dump()


def _queue_unavailable_note(source: str, exc: Exception) -> None:
    # Hanya nama tipe exception — pesan DB bisa memuat detail data.
    logger.warning("dashboard queue source %s gagal: %s", source, type(exc).__name__)


async def _queue_submissions(branch: str | None) -> QueueSubmissions:
    clause, args = _branch_clause("branch_code", branch, 1)
    row = await fetch_one(
        f"""
        SELECT COUNT(*) FILTER (WHERE status = 'PENDING') AS pending,
               COUNT(*) FILTER (WHERE status = 'PROCESSING') AS processing
        FROM otorisasi.submission
        WHERE entity_type IN ('penghimpunan', 'upload_penghimpunan')
          AND status IN ('PENDING', 'PROCESSING'){clause}
        """,
        *args,
    ) or {}
    return QueueSubmissions(
        pending=int(row.get("pending") or 0), processing=int(row.get("processing") or 0),
        link_menu_key=MENU_SUBMISSIONS,
    )


async def _queue_batches(branch: str | None) -> QueueBatches:
    clause, args = _branch_clause("branchcode", branch, 1)
    row = await fetch_one(
        f"""
        SELECT COUNT(*) FILTER (WHERE authstatus = 'P') AS pending,
               COUNT(*) FILTER (WHERE authstatus = 'Q') AS processing,
               COUNT(*) FILTER (WHERE authstatus = 'F') AS failed
        FROM transaction.batchupload
        WHERE batchuploadtype IN ('B', 'M') AND authstatus IN ('P', 'Q', 'F'){clause}
        """,
        *args,
    ) or {}
    return QueueBatches(
        pending=int(row.get("pending") or 0), processing=int(row.get("processing") or 0),
        failed=int(row.get("failed") or 0), link_menu_key=MENU_BATCHES,
    )


async def _queue_donation_confirm(branch: str | None) -> QueueDonationConfirm:
    clause, args = _branch_clause("t.branchcode", branch, 1)
    row = await fetch_one(
        f"""
        SELECT COUNT(DISTINCT t.transactionid) AS total
        FROM transaction.transaction t
        WHERE t.authstatus = 'F'
          AND EXISTS (
            SELECT 1 FROM transaction.transactionitem x
            JOIN transaction.accounttransactionitem a ON a.transactionitemid = x.transactionitemid
            WHERE x.transactionid = t.transactionid AND x.mutationtype = 'C' AND a.donorid IS NOT NULL
          ){clause}
        """,
        *args,
    ) or {}
    return QueueDonationConfirm(unconfirmed=int(row.get("total") or 0), link_menu_key=MENU_DONATION_CONFIRM)


async def get_queue(
    branch: str | None,
    include_submissions: bool = False,
    include_batches: bool = False,
    include_donation_confirm: bool = False,
) -> dict | None:
    """Antrean kerja saat ini. Sumber tanpa flag → None; sumber gagal → objek dengan `error=True`."""
    if not await ping():
        return None

    async def guarded(source: str, enabled: bool, fn, fallback):
        if not enabled:
            return None
        try:
            return await fn(branch)
        except Exception as exc:  # isolasi: satu sumber gagal tidak menjatuhkan respons
            _queue_unavailable_note(source, exc)
            return fallback

    subs, batches, confirm = await asyncio.gather(
        guarded("submissions", include_submissions, _queue_submissions,
                QueueSubmissions(link_menu_key=MENU_SUBMISSIONS, error=True)),
        guarded("batches", include_batches, _queue_batches,
                QueueBatches(link_menu_key=MENU_BATCHES, error=True)),
        guarded("donation_confirm", include_donation_confirm, _queue_donation_confirm,
                QueueDonationConfirm(link_menu_key=MENU_DONATION_CONFIRM, error=True)),
    )
    return QueueResponse(
        branch=branch, submissions=subs, batches=batches, donation_confirm=confirm,
    ).model_dump()


# ── Addendum B: status upload HC ─────────────────────────────────────────────

# batchperioddesc = 'PERIODE <NAMA_BULAN_ID> <YYYY>'; toleran huruf besar/kecil & spasi berlebih.
_ID_MONTHS = {
    "JANUARI": 1, "FEBRUARI": 2, "MARET": 3, "APRIL": 4, "MEI": 5, "JUNI": 6,
    "JULI": 7, "AGUSTUS": 8, "SEPTEMBER": 9, "OKTOBER": 10, "NOVEMBER": 11, "DESEMBER": 12,
}
_PERIOD_RE = re.compile(r"^\s*PERIODE\s+([A-Za-z]+)\s+(\d{4})\s*$", re.IGNORECASE)


def parse_hc_period(period_desc: str | None, transaction_date: date | datetime | None) -> tuple[int, int] | None:
    """(year, month) dari `batchperioddesc`; fallback ke bulan `transactiondate`; None bila keduanya tak ada."""
    if period_desc:
        m = _PERIOD_RE.match(period_desc)
        if m:
            month = _ID_MONTHS.get(m.group(1).upper())
            if month:
                return int(m.group(2)), month
    if transaction_date:
        return transaction_date.year, transaction_date.month
    return None


def hc_month_status(year: int, month: int, has_batch: bool, today: date) -> str:
    """uploaded | missing (lampau tanpa batch) | due (bulan berjalan) | upcoming (setelah bulan berjalan)."""
    if has_batch:
        return "uploaded"
    cur = (today.year, today.month)
    if (year, month) < cur:
        return "missing"
    if (year, month) == cur:
        return "due"
    return "upcoming"


def _iso_date(v: date | datetime | None) -> str | None:
    return v.date().isoformat() if isinstance(v, datetime) else (v.isoformat() if v else None)


_HC_BATCHES_SQL = """
    SELECT batchid, batchperioddesc, uploaddate, uploaduserid, transactiondate
    FROM transaction.humancapitalbatch
"""

# Agregat item hanya untuk batch yang dibutuhkan ($1 = daftar batchid): tahun terpilih + Desember tahun lalu.
_HC_ITEMS_SQL = """
    SELECT batchid,
           COUNT(*) AS employee_count,
           COUNT(*) FILTER (WHERE iscreateemployeedata = 'T') AS new_employee_count,
           COALESCE(SUM(COALESCE(amountzakat, 0) + COALESCE(amountinfaq, 0) + COALESCE(amountanakasuh, 0)
                        + COALESCE(amountanakyatim, 0) + COALESCE(amountwakaf, 0)
                        + COALESCE(amountqurban, 0)), 0) AS total_amount
    FROM transaction.humancapitalbatchitem
    WHERE batchid = ANY($1)
    GROUP BY batchid
"""


async def get_hc_status(year: int, include_amounts: bool = False, today: date | None = None) -> dict | None:
    """12 bulan status upload HC tahun `year`. Nominal & uploader hanya bila `include_amounts` (all-branch)."""
    today = today or date.today()
    if not await ping():
        return None

    # 1 batch per periode; bila ganda (tak terjadi di dev) ambil batchid terbesar.
    by_period: dict[tuple[int, int], dict] = {}
    for b in await fetch_all(_HC_BATCHES_SQL):
        key = parse_hc_period(b.get("batchperioddesc"), b.get("transactiondate"))
        if key is None or key[0] not in (year, year - 1):
            continue
        if key not in by_period or b["batchid"] > by_period[key]["batchid"]:
            by_period[key] = b
    # Batch pembanding Januari = Desember tahun sebelumnya; periode tahun lalu lain tidak dipakai.
    by_period = {k: v for k, v in by_period.items() if k[0] == year or k == (year - 1, 12)}

    stats: dict[int, dict] = {}
    if by_period:
        rows = await fetch_all(_HC_ITEMS_SQL, [b["batchid"] for b in by_period.values()])
        stats = {r["batchid"]: r for r in rows}

    def figures(key: tuple[int, int]) -> tuple[int, float] | None:
        b = by_period.get(key)
        if not b:
            return None
        st = stats.get(b["batchid"], {})
        return int(st.get("employee_count") or 0), float(st.get("total_amount") or 0)

    months: list[HcMonth] = []
    for m in range(1, 13):
        b = by_period.get((year, m))
        status = hc_month_status(year, m, b is not None, today)
        period = f"{year:04d}-{m:02d}"
        if b is None:
            months.append(HcMonth(period=period, status=status))
            continue
        st = stats.get(b["batchid"], {})
        count, amount = figures((year, m))
        prev_key = (year, m - 1) if m > 1 else (year - 1, 12)
        prev = figures(prev_key)
        delta = None
        if prev is not None:
            delta = HcDelta(
                employee_count=count - prev[0],
                total_amount=round(amount - prev[1], 2) if include_amounts else None,
            )
        months.append(HcMonth(
            period=period, status=status, batch_id=b["batchid"],
            uploaded_at=_iso_date(b.get("uploaddate")),
            uploaded_by=b.get("uploaduserid") if include_amounts else None,
            transaction_date=_iso_date(b.get("transactiondate")),
            employee_count=count,
            new_employee_count=int(st.get("new_employee_count") or 0),
            total_amount=round(amount, 2) if include_amounts else None,
            prev_delta=delta,
        ))

    uploaded = [x for x in months if x.status == "uploaded"]
    last = uploaded[-1] if uploaded else None
    current = None
    if today.year == year:
        current = months[today.month - 1].status
    summary = HcSummary(
        last_period=last.period if last else None,
        last_uploaded_at=last.uploaded_at if last else None,
        uploaded_count=len(uploaded),
        missing_periods=[x.period for x in months if x.status == "missing"],
        current_status=current,
    )
    return HcStatusResponse(year=year, months=months, summary=summary).model_dump()
