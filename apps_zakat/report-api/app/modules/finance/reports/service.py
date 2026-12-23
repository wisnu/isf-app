"""Report service — laporan jurnal harian (fase view-based).

Baca via pool **dwh** (read-only). Sumber: dwh.v_journal_daily (membungkus
transaction.* legacy) + enterprise.cabang untuk daftar cabang. Fase berikut
bisa diganti tabel ETL independen tanpa ubah kontrak.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import NamedTuple

from app.shared.db import fetch_all_dwh, fetch_one_dwh, ping_dwh

# Batas baris aman untuk export sync (lihat spec; async = fase 2).
CAP = 50_000


def _dmy(iso: str | None) -> str:
    """ISO 'YYYY-MM-DD' → tampil 'DD-MM-YYYY' (untuk header laporan)."""
    if not iso:
        return ""
    parts = str(iso).split("-")
    return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else str(iso)


async def dwh_health() -> bool:
    return await ping_dwh()


def _journal_where(branch: str | None, begin: str, end: str) -> tuple[str, list]:
    """Bangun WHERE + args positional. branch None → semua cabang.
    begin/end ISO string → date object (asyncpg meng-encode param ::date)."""
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "journal_date >= $1::date AND journal_date < ($2::date + INTERVAL '1 day')"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    return clause, args


async def journal_daily_count(branch: str | None, begin: str, end: str) -> int:
    clause, args = _journal_where(branch, begin, end)
    row = await fetch_one_dwh(
        f"SELECT count(*) AS n FROM dwh.v_journal_daily WHERE {clause}", *args
    )
    return int(row["n"]) if row else 0


_SELECT_COLS = """
    to_char(journal_date, 'YYYY-MM-DD') AS journal_date,
    journal_no, transactionno, account_branch_code,
    account_code, account_name, subaccountcode, subaccountname, description,
    COALESCE(debit_ekuiv, 0)::float8  AS debit_ekuiv,
    COALESCE(credit_ekuiv, 0)::float8 AS credit_ekuiv,
    inputer
"""

_ORDER = "ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC"


async def journal_daily_page(
    branch: str | None, begin: str, end: str, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    total = await journal_daily_count(branch, begin, end)
    clause, args = _journal_where(branch, begin, end)
    offset = (page - 1) * page_size
    args_page = [*args, page_size, offset]
    sql = (
        f"SELECT {_SELECT_COLS} FROM dwh.v_journal_daily WHERE {clause} "
        f"{_ORDER} LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}"
    )
    rows = await fetch_all_dwh(sql, *args_page)
    return {
        "rows": rows,
        "total": total,
        "capped": total > CAP,
        "page": page,
        "page_size": page_size,
    }


async def journal_daily_rows(branch: str | None, begin: str, end: str) -> list[dict] | None:
    """Semua baris (sampai CAP) untuk export. None bila DB down."""
    if not await ping_dwh():
        return None
    clause, args = _journal_where(branch, begin, end)
    sql = (
        f"SELECT {_SELECT_COLS} FROM dwh.v_journal_daily WHERE {clause} "
        f"{_ORDER} LIMIT {CAP}"
    )
    return await fetch_all_dwh(sql, *args)


async def list_branches(scope: str) -> list[dict] | None:
    """scope='all' → semua cabang aktif; selain itu → satu cabang (kode)."""
    if not await ping_dwh():
        return None
    if scope == "all":
        return await fetch_all_dwh(
            "SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang "
            "WHERE status_aktif = 'T' ORDER BY kode_cabang"
        )
    return await fetch_all_dwh(
        "SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang "
        "WHERE kode_cabang = $1",
        scope,
    )


# ── List Transaksi Umum (GT) — grouped master-detail ─────────────────────────

def _gt_where(branch: str | None, begin: str, end: str) -> tuple[str, list]:
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "actualdate >= $1::date AND actualdate < ($2::date + INTERVAL '1 day')"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    return clause, args


async def general_transaction_page(
    branch: str | None, begin: str, end: str, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    clause, args = _gt_where(branch, begin, end)

    tx_total_row = await fetch_one_dwh(
        f"SELECT count(DISTINCT transactionid) AS n FROM dwh.v_general_transaction WHERE {clause}",
        *args,
    )
    item_total_row = await fetch_one_dwh(
        f"SELECT count(*) AS n FROM dwh.v_general_transaction WHERE {clause}", *args
    )
    tx_total = int(tx_total_row["n"]) if tx_total_row else 0
    item_total = int(item_total_row["n"]) if item_total_row else 0

    offset = (page - 1) * page_size
    headers = await fetch_all_dwh(
        f"""
        SELECT transactionid, transactionno,
               to_char(min(transactiondate), 'YYYY-MM-DD') AS transactiondate,
               to_char(min(actualdate), 'YYYY-MM-DD')      AS actualdate,
               min(header_description)                     AS description,
               min(inputer)                                AS inputer
        FROM dwh.v_general_transaction WHERE {clause}
        GROUP BY transactionid, transactionno
        ORDER BY min(actualdate), transactionid
        LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}
        """,
        *args, page_size, offset,
    )
    ids = [h["transactionid"] for h in headers]
    items_by_tx: dict[int, list] = {i: [] for i in ids}
    if ids:
        item_rows = await fetch_all_dwh(
            """
            SELECT transactionid, refaccountno, refaccountname, mutationtype,
                   COALESCE(amount, 0)::float8 AS amount, item_description,
                   budget_code, budget_item_description
            FROM dwh.v_general_transaction
            WHERE transactionid = ANY($1::int[])
            ORDER BY transactionid
            """,
            ids,
        )
        for r in item_rows:
            items_by_tx.setdefault(r["transactionid"], []).append(
                {k: v for k, v in r.items() if k != "transactionid"}
            )

    transactions = [
        {
            "transactionno": h["transactionno"],
            "transactiondate": h["transactiondate"],
            "actualdate": h["actualdate"],
            "description": h["description"],
            "inputer": h["inputer"],
            "items": items_by_tx.get(h["transactionid"], []),
        }
        for h in headers
    ]
    return {
        "transactions": transactions,
        "total": tx_total,
        "item_total": item_total,
        "capped": item_total > CAP,
        "page": page,
        "page_size": page_size,
    }


async def general_transaction_rows(branch: str | None, begin: str, end: str) -> list[dict] | None:
    """Semua item rows (sampai CAP) untuk export, ordered per transaksi."""
    if not await ping_dwh():
        return None
    clause, args = _gt_where(branch, begin, end)
    return await fetch_all_dwh(
        f"""
        SELECT transactionid, transactionno,
               to_char(transactiondate, 'YYYY-MM-DD') AS transactiondate,
               to_char(actualdate, 'YYYY-MM-DD')      AS actualdate,
               header_description, inputer,
               refaccountno, refaccountname, mutationtype,
               COALESCE(amount, 0)::float8 AS amount, item_description,
               budget_code, budget_item_description
        FROM dwh.v_general_transaction WHERE {clause}
        ORDER BY actualdate, transactionid
        LIMIT {CAP}
        """,
        *args,
    )


async def general_transaction_item_count(branch: str | None, begin: str, end: str) -> int:
    clause, args = _gt_where(branch, begin, end)
    row = await fetch_one_dwh(
        f"SELECT count(*) AS n FROM dwh.v_general_transaction WHERE {clause}", *args
    )
    return int(row["n"]) if row else 0


# ── Transaksi Kas/Bank Harian (fDailyCash) — per rekening + running balance ──

async def list_cash_accounts(branch: str) -> list[dict] | None:
    if not await ping_dwh():
        return None
    return await fetch_all_dwh(
        "SELECT accountno AS account_no, accountname AS account_name, "
        "cashaccounttype AS account_type FROM transaction.cashaccountall "
        "WHERE branchcode = $1 AND status = 'A' ORDER BY accountname",
        branch,
    )


# H5: rekening harus milik cabang yang diminta (sumber kebenaran sama dengan
# list_cash_accounts: transaction.cashaccountall.branchcode). Rekening cabang lain
# → tidak ada baris (saldo awal, total, dan rows semuanya kosong).
_ACCOUNT_IN_BRANCH = (
    "account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)"
)


def _cash_where(account: str, branch: str, begin: str, end: str) -> tuple[str, list]:
    args: list = [account, branch, date.fromisoformat(begin), date.fromisoformat(end)]
    clause = (
        f"account_no = $1 AND {_ACCOUNT_IN_BRANCH} AND actualdate >= $3::date "
        "AND actualdate < ($4::date + INTERVAL '1 day')"
    )
    return clause, args

_NET = "CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END"


async def _cash_begin_balance(account: str, branch: str, begin: str) -> float:
    row = await fetch_one_dwh(
        f"SELECT COALESCE(SUM({_NET}), 0)::float8 AS bal FROM dwh.v_cash_mutation "
        f"WHERE account_no = $1 AND {_ACCOUNT_IN_BRANCH} AND actualdate < $3::date",
        account, branch, date.fromisoformat(begin),
    )
    return float(row["bal"]) if row else 0.0


_CASH_ITEM_COLS = """
    to_char(actualdate, 'YYYY-MM-DD') AS actualdate, transactionno, mutationtype,
    COALESCE(amount, 0)::float8 AS amount, reference_no, description, auth_status, inputer
"""
_CASH_ORDER = "ORDER BY actualdate, transactionitemid"


async def _cash_sums(clause: str, args: list) -> tuple[float, float, int]:
    row = await fetch_one_dwh(
        f"""SELECT
              COALESCE(SUM(CASE WHEN mutationtype='D' THEN amount ELSE 0 END), 0)::float8 AS d,
              COALESCE(SUM(CASE WHEN mutationtype='C' THEN amount ELSE 0 END), 0)::float8 AS c,
              count(*) AS n
            FROM dwh.v_cash_mutation WHERE {clause}""",
        *args,
    )
    return (float(row["d"]), float(row["c"]), int(row["n"])) if row else (0.0, 0.0, 0)


def _attach_running_balance(rows: list[dict], start_balance: float) -> None:
    bal = start_balance
    for r in rows:
        bal += r["amount"] if r["mutationtype"] == "D" else -r["amount"]
        r["balance"] = bal


async def cash_mutation_page(
    account: str, branch: str, begin: str, end: str, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    clause, args = _cash_where(account, branch, begin, end)
    begin_balance = await _cash_begin_balance(account, branch, begin)
    total_debit, total_credit, total = await _cash_sums(clause, args)

    offset = (page - 1) * page_size
    # Saldo pada awal page = saldo awal + net dari baris-baris sebelum offset.
    prefix_row = await fetch_one_dwh(
        f"""SELECT COALESCE(SUM(net), 0)::float8 AS s FROM (
              SELECT {_NET} AS net FROM dwh.v_cash_mutation WHERE {clause}
              {_CASH_ORDER} LIMIT ${len(args) + 1}
            ) q""",
        *args, offset,
    )
    start_balance = begin_balance + (float(prefix_row["s"]) if prefix_row else 0.0)

    rows = await fetch_all_dwh(
        f"SELECT {_CASH_ITEM_COLS} FROM dwh.v_cash_mutation WHERE {clause} "
        f"{_CASH_ORDER} LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}",
        *args, page_size, offset,
    )
    _attach_running_balance(rows, start_balance)

    return {
        "account_no": account,
        "begin_balance": begin_balance,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "end_balance": begin_balance + total_debit - total_credit,
        "rows": rows,
        "total": total,
        "capped": total > CAP,
        "page": page,
        "page_size": page_size,
    }


async def cash_mutation_export(account: str, branch: str, begin: str, end: str) -> dict | None:
    """Semua rows (sampai CAP) + running balance penuh + ringkasan, utk export."""
    if not await ping_dwh():
        return None
    clause, args = _cash_where(account, branch, begin, end)
    begin_balance = await _cash_begin_balance(account, branch, begin)
    total_debit, total_credit, _total = await _cash_sums(clause, args)
    rows = await fetch_all_dwh(
        f"SELECT {_CASH_ITEM_COLS} FROM dwh.v_cash_mutation WHERE {clause} "
        f"{_CASH_ORDER} LIMIT {CAP}",
        *args,
    )
    _attach_running_balance(rows, begin_balance)
    return {
        "account_no": account,
        "begin_balance": begin_balance,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "end_balance": begin_balance + total_debit - total_credit,
        "rows": rows,
    }


async def cash_mutation_item_count(account: str, branch: str, begin: str, end: str) -> int:
    clause, args = _cash_where(account, branch, begin, end)
    row = await fetch_one_dwh(
        f"SELECT count(*) AS n FROM dwh.v_cash_mutation WHERE {clause}", *args
    )
    return int(row["n"]) if row else 0


async def cash_account_label(account: str, branch: str) -> str:
    row = await fetch_one_dwh(
        "SELECT accountname FROM transaction.cashaccountall "
        "WHERE accountno = $1 AND branchcode = $2",
        account, branch,
    )
    name = row["accountname"] if row else None
    return f"{account} - {name}" if name else account


# ── Rekapitulasi Transaksi Kas/Bank (fSummaryCash) — per akun, group valuta ──

async def cash_summary(branch: str, begin: str, end: str) -> dict | None:
    if not await ping_dwh():
        return None
    rows = await fetch_all_dwh(
        """
        SELECT account_no, account_name, currency_code,
          SUM(CASE WHEN mutationtype='D' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS debit,
          SUM(CASE WHEN mutationtype='C' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS credit,
          SUM(CASE WHEN actualdate < $2::date
                   THEN (CASE WHEN mutationtype='D' THEN amount ELSE -amount END)
                   ELSE 0 END)::float8 AS begin_balance
        FROM dwh.v_cash_summary_src
        WHERE branch_code = $1 AND actualdate < ($3::date + INTERVAL '1 day')
        GROUP BY account_no, account_name, currency_code
        ORDER BY currency_code, account_no
        """,
        branch, date.fromisoformat(begin), date.fromisoformat(end),
    )

    groups: list[dict] = []
    by_ccy: dict[str, dict] = {}
    grand = {"begin_balance": 0.0, "total_debit": 0.0, "total_credit": 0.0, "total_end": 0.0}
    for r in rows:
        total = r["debit"] - r["credit"]
        end_balance = r["begin_balance"] + total
        item = {
            "account_no": r["account_no"],
            "account_name": r["account_name"],
            "begin_balance": r["begin_balance"],
            "debit": r["debit"],
            "credit": r["credit"],
            "total": total,
            "end_balance": end_balance,
        }
        ccy = r["currency_code"] or "-"
        g = by_ccy.get(ccy)
        if g is None:
            g = {
                "currency": ccy,
                "rows": [],
                "subtotal": {"begin_balance": 0.0, "debit": 0.0, "credit": 0.0, "total": 0.0, "end_balance": 0.0},
            }
            by_ccy[ccy] = g
            groups.append(g)
        g["rows"].append(item)
        st = g["subtotal"]
        st["begin_balance"] += item["begin_balance"]
        st["debit"] += item["debit"]
        st["credit"] += item["credit"]
        st["total"] += total
        st["end_balance"] += end_balance
        # Grand total — semua IDR (rate=1); konversi multi-valuta menyusul.
        grand["begin_balance"] += item["begin_balance"]
        grand["total_debit"] += item["debit"]
        grand["total_credit"] += item["credit"]
        grand["total_end"] += end_balance

    return {"groups": groups, "grand": grand, "period": _period(begin, end)}


def _period(begin: str, end: str) -> str:
    return begin if begin == end else f"{begin} s/d {end}"


# ── Monitoring Saldo Kas/Bank Bulanan (fSummaryCashMonthly) ──────────────────

_CASHTYPE_LABEL = {"A": "BANK", "R": "KAS CABANG", "P": "PETTY CASH"}
MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


async def cash_monthly(branch: str, year: int) -> dict | None:
    if not await ping_dwh():
        return None
    # 12 tanggal akhir bulan kalender utk year → param $2..$13.
    month_ends = [date(year, m, calendar.monthrange(year, m)[1]) for m in range(1, 13)]
    net = "CASE WHEN mutationtype='D' THEN amount ELSE -amount END"
    cols = ",\n".join(
        f"SUM(CASE WHEN actualdate <= ${i + 2}::date THEN {net} ELSE 0 END)::float8 AS balance_{i + 1}"
        for i in range(12)
    )
    sql = f"""
        SELECT account_no, account_name, account_type,
               {cols}
        FROM dwh.v_cash_summary_src
        WHERE branch_code = $1 AND actualdate <= $13::date
        GROUP BY account_no, account_name, account_type
        ORDER BY account_type, account_no
    """
    rows = await fetch_all_dwh(sql, branch, *month_ends)

    groups: list[dict] = []
    by_type: dict[str, dict] = {}
    for r in rows:
        balances = [r[f"balance_{m}"] for m in range(1, 13)]
        atype = r["account_type"] or "-"
        g = by_type.get(atype)
        if g is None:
            g = {
                "type": atype,
                "type_label": _CASHTYPE_LABEL.get(atype, "LAINNYA"),
                "rows": [],
                "totals": [0.0] * 12,
            }
            by_type[atype] = g
            groups.append(g)
        g["rows"].append(
            {"account_no": r["account_no"], "account_name": r["account_name"], "balances": balances}
        )
        for m in range(12):
            g["totals"][m] += balances[m]

    return {"groups": groups, "year": year, "months": MONTHS_ID}


# ── Saldo sadar-penutupan (Tutup Buku) ────────────────────────────────────────
#
# L = last_closed_date = (hari akuntansi aktif − 1). dailybalance hanya valid
# s.d. L (diisi saat Tutup Buku); transaksi tanggal > L hanya ada di jurnal.
#   saldo(X) = balancecumulative dailybalance terakhir <= min(X, L)
#              + Δjurnal(L+1 .. X)
# dailybalance TIDAK PERNAH dibaca untuk tanggal > L; jurnal TIDAK PERNAH dibaca
# untuk tanggal <= L → tidak ada hitung ganda, dan opening benar walau begin-1 > L.

_NO_CLOSED_DATE = date(1900, 1, 1)  # sentinel: belum ada hari yang ditutup


class RangeSplit(NamedTuple):
    """Pemecahan rentang [begin, end] terhadap L (semua tanggal inklusif)."""

    last_closed: date  # L (sentinel bila None)
    open_db_at: date  # tanggal cum dailybalance untuk opening = min(begin-1, L)
    open_journal: tuple[date, date] | None  # Δjurnal (L+1 .. begin-1) atau None
    db_mut: tuple[date, date] | None  # mutasi dailybalance [begin, min(end, L)]
    journal_mut: tuple[date, date] | None  # mutasi jurnal [max(begin, L+1), end]
    close_db_at: date  # min(end, L)
    close_journal: tuple[date, date] | None  # Δjurnal (L+1 .. end)


def _split_range(begin: date, end: date, last_closed: date | None) -> RangeSplit:
    """Fungsi murni: bagi rentang laporan menjadi bagian dailybalance (<= L)
    dan bagian jurnal (> L). last_closed None → seluruhnya dari jurnal."""
    lc = last_closed if last_closed is not None else _NO_CLOSED_DATE
    day = timedelta(days=1)
    open_at = begin - day
    return RangeSplit(
        last_closed=lc,
        open_db_at=min(open_at, lc),
        open_journal=(lc + day, open_at) if open_at > lc else None,
        db_mut=(begin, min(end, lc)) if begin <= lc else None,
        journal_mut=(max(begin, lc + day), end) if end > lc else None,
        close_db_at=min(end, lc),
        close_journal=(lc + day, end) if end > lc else None,
    )


async def _last_closed_date() -> date | None:
    """L = hari aktif (accountingday periode_status='A') − 1; bila tidak ada hari
    aktif → max(dailybalance.datevalue); bila dailybalance kosong → None."""
    row = await fetch_one_dwh(
        "SELECT CAST(MIN(datevalue) AS DATE) AS active_day "
        "FROM transaction.accountingday WHERE periode_status = 'A'"
    )
    if row and row.get("active_day"):
        return row["active_day"] - timedelta(days=1)
    row = await fetch_one_dwh(
        "SELECT CAST(MAX(datevalue) AS DATE) AS last_day FROM transaction.dailybalance"
    )
    return row["last_day"] if row and row.get("last_day") else None


def _journal_delta_sql(lo: str, hi: str, ekuiv: bool) -> str:
    """Subquery baris jurnal per accountinstance untuk tanggal (lo, hi] — langsung
    (bertanda balance_sign) + cermin CPA (fl_cpa_accountinstance). lo/hi = nomor
    placeholder ('4' → $4). ekuiv → dikali nilai_kurs. Kolom: accountinstance_id,
    journal_date, amount_debit, amount_credit, bal."""
    k = " * ji.nilai_kurs" if ekuiv else ""
    rng = (
        f"j.journal_date >= (${lo}::date + INTERVAL '1 day') "
        f"AND j.journal_date < (${hi}::date + INTERVAL '1 day')"
    )
    return f"""
                SELECT ji.accountinstance_id AS accountinstance_id, j.journal_date AS journal_date,
                       ji.amount_debit{k} AS amount_debit, ji.amount_credit{k} AS amount_credit,
                       (ji.amount_credit - ji.amount_debit){k} * COALESCE(ai.balance_sign, 1) AS bal
                FROM transaction.journal j
                JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal
                JOIN transaction.accountinstance ai ON ai.accountinstance_id = ji.accountinstance_id
                WHERE {rng}
                UNION ALL
                SELECT ai2.accountinstance_id, j.journal_date,
                       ji.amount_debit{k}, ji.amount_credit{k},
                       (ji.amount_credit - ji.amount_debit){k} AS bal
                FROM transaction.journal j
                JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal
                JOIN transaction.accountinstance ai1 ON ai1.accountinstance_id = ji.accountinstance_id
                JOIN transaction.accountinstance ai2 ON ai2.accountinstance_id = ai1.fl_cpa_accountinstance
                WHERE {rng}"""


# ── Trial Balance (fTrialBalance) — neraca saldo per detail account ───────────
#
# Legacy-faithful (GetTrialBalancePerCabang.py, cabang `onlydetail`), dengan
# koreksi Tutup Buku (lihat blok "Saldo sadar-penutupan"):
#   opening  = cum dailybalance(min(begin-1, L)) + Δjurnal(L+1 .. begin-1)
#   debit/kredit = dailybalance [begin, min(end, L)] + jurnal [max(begin, L+1), end]
#   closing  = cum dailybalance(min(end, L)) + Δjurnal(L+1 .. end)

_ACCTYPE_LABEL = {
    "A": "AKTIVA",
    "L": "KEWAJIBAN",
    "E": "DANA / EKUITAS",
    "I": "PENDAPATAN",
    "X": "BEBAN",
}
_ACCTYPE_ORDER = {"A": 0, "L": 1, "E": 2, "I": 3, "X": 4}


class ReportValidationError(ValueError):
    """Param tidak valid (mis. begin > end) → 422 di router."""


def _tb_per_instance_sql(branch: str | None, with_journal: bool) -> str:
    """Query agregat per (account_code, branch_code).
    Positional args: $1=min(begin-1,L), $2=min(end,L), $3=begin, $4=L, $5=end,
    [$6=branch]. Jurnal hanya dibaca untuk (L, end] (with_journal = end > L);
    tanpa jurnal, $4/$5 tidak dikirim dan branch menjadi $4."""
    branch_no = 6 if with_journal else 4
    branch_clause = f"AND ai.branch_code = ${branch_no}" if branch else ""

    if with_journal:
        journ_cte = f""",
        journ AS (
            SELECT accountinstance_id,
                   SUM(CASE WHEN journal_date >= $3::date THEN amount_debit  ELSE 0 END) AS debit,
                   SUM(CASE WHEN journal_date >= $3::date THEN amount_credit ELSE 0 END) AS credit,
                   SUM(CASE WHEN journal_date < $3::date THEN bal ELSE 0 END) AS open_balance,
                   SUM(bal) AS balance
            FROM ({_journal_delta_sql('4', '5', False)}
            ) u
            GROUP BY accountinstance_id
        )"""
        journ_join = "LEFT JOIN journ jn ON jn.accountinstance_id = i.accountinstance_id"
        j_debit = "SUM(COALESCE(jn.debit, 0))::float8   AS j_debit"
        j_credit = "SUM(COALESCE(jn.credit, 0))::float8  AS j_credit"
        j_open = "SUM(COALESCE(jn.open_balance, 0))::float8 AS j_open"
        j_balance = "SUM(COALESCE(jn.balance, 0))::float8 AS j_balance"
    else:
        journ_cte = ""
        journ_join = ""
        j_debit = "0::float8 AS j_debit"
        j_credit = "0::float8 AS j_credit"
        j_open = "0::float8 AS j_open"
        j_balance = "0::float8 AS j_balance"

    return f"""
        WITH inst AS (
            SELECT ai.accountinstance_id, ai.account_code, ai.branch_code
            FROM transaction.accountinstance ai
            WHERE 1=1 {branch_clause}
        ),
        bal_begin AS (
            SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative
            FROM transaction.dailybalance d
            WHERE d.datevalue <= $1::date
            ORDER BY d.accountinstance_id, d.datevalue DESC
        ),
        bal_end AS (
            SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative
            FROM transaction.dailybalance d
            WHERE d.datevalue <= $2::date
            ORDER BY d.accountinstance_id, d.datevalue DESC
        ),
        mut AS (
            SELECT accountinstance_id, SUM(debit) AS debit, SUM(credit) AS credit
            FROM transaction.dailybalance
            WHERE datevalue >= $3::date AND datevalue <= $2::date
            GROUP BY accountinstance_id
        ){journ_cte}
        SELECT a.account_code, a.account_name, a.account_type, i.branch_code,
               SUM(COALESCE(bb.balancecumulative, 0))::float8 AS opening_balance,
               SUM(COALESCE(be.balancecumulative, 0))::float8 AS closing_balance,
               SUM(COALESCE(m.debit, 0))::float8  AS debit,
               SUM(COALESCE(m.credit, 0))::float8 AS credit,
               {j_debit}, {j_credit}, {j_open}, {j_balance}
        FROM inst i
        JOIN transaction.account a ON a.account_code = i.account_code
        LEFT JOIN bal_begin bb ON bb.accountinstance_id = i.accountinstance_id
        LEFT JOIN bal_end be   ON be.accountinstance_id = i.accountinstance_id
        LEFT JOIN mut m        ON m.accountinstance_id = i.accountinstance_id
        {journ_join}
        WHERE a.is_detail = 'T' AND a.account_type IN ('A','L','E','I','X')
        GROUP BY a.account_code, a.account_name, a.account_type, i.branch_code
        ORDER BY i.branch_code, a.account_code
    """


async def trial_balance(
    branch: str | None, begin: str, end: str, today: date
) -> dict | None:
    """`today` dipertahankan demi kompatibilitas router; tidak lagi menentukan
    sumber data (sekarang ditentukan last_closed_date)."""
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    if b > e:
        raise ReportValidationError("Rentang tanggal filter salah (awal > akhir).")
    if not await ping_dwh():
        return None

    last_closed = await _last_closed_date()
    sp = _split_range(b, e, last_closed)
    with_journal = sp.close_journal is not None
    sql = _tb_per_instance_sql(branch, with_journal)
    args: list = [sp.open_db_at, sp.close_db_at, b]
    if with_journal:
        args += [sp.last_closed, e]
    if branch:
        args.append(branch)
    rows = await fetch_all_dwh(sql, *args)

    consolidated = branch is None
    by_acct: dict = {}
    order: list = []
    for r in rows:
        key = r["account_code"] if consolidated else (r["account_code"], r["branch_code"])
        agg = by_acct.get(key)
        debit = r["debit"] + (r["j_debit"] if with_journal else 0.0)
        credit = r["credit"] + (r["j_credit"] if with_journal else 0.0)
        closing_balance = r["closing_balance"] + (r["j_balance"] if with_journal else 0.0)
        opening_balance = r["opening_balance"] + (r["j_open"] if with_journal else 0.0)
        if agg is None:
            agg = {
                "account_code": r["account_code"],
                "account_name": r["account_name"],
                "account_type": r["account_type"],
                "branch_code": None if consolidated else r["branch_code"],
                "opening_balance": 0.0,
                "debit": 0.0,
                "credit": 0.0,
                "closing_balance": 0.0,
            }
            by_acct[key] = agg
            order.append(key)
        agg["opening_balance"] += opening_balance
        agg["debit"] += debit
        agg["credit"] += credit
        agg["closing_balance"] += closing_balance

    # group per account_type
    groups: list[dict] = []
    by_type: dict[str, dict] = {}
    grand = {"opening_balance": 0.0, "debit": 0.0, "credit": 0.0, "closing_balance": 0.0}
    for key in order:
        a = by_acct[key]
        atype = a["account_type"]
        g = by_type.get(atype)
        if g is None:
            g = {
                "type": atype,
                "type_label": _ACCTYPE_LABEL.get(atype, atype),
                "rows": [],
                "subtotal": {"opening_balance": 0.0, "debit": 0.0, "credit": 0.0, "closing_balance": 0.0},
            }
            by_type[atype] = g
            groups.append(g)
        g["rows"].append(a)
        for k in ("opening_balance", "debit", "credit", "closing_balance"):
            g["subtotal"][k] += a[k]
            grand[k] += a[k]

    groups.sort(key=lambda g: _ACCTYPE_ORDER.get(g["type"], 99))
    return {
        "groups": groups,
        "grand_total": grand,
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": consolidated,
        "with_journal": with_journal,
        "last_closed_date": last_closed.isoformat() if last_closed else None,
    }


# ── Neraca (fNeraca / neraca5.py) — hierarkis via accounthierarchy ────────────
#
# Saldo per account = rollup balancecumulative semua child (accounthierarchy)
# pada max(datevalue <= tanggal). Tipe A/L/E, level < maxlevel, indent per level.
# Dua kolom: posisi tanggal + pembanding akhir periode sebelumnya.

_NERACA_MAXLEVEL = 99  # level "semua"


def _prev_period_end(t: date, period_type: str) -> date:
    """Akhir periode sebelumnya. Tahunan → 31 Des thn lalu; Bulanan → akhir bln lalu."""
    if period_type == "T":
        first = date(t.year, 1, 1)
    else:
        first = date(t.year, t.month, 1)
    return date.fromordinal(first.toordinal() - 1)


def _neraca_balance_cte(
    label: str, db_param: int, last_param: int, hi_param: int, branch_param: int | None
) -> str:
    """CTE rollup saldo per parent account pada tanggal laporan.
    Per instance: cum dailybalance(min(t,L)) [$db_param] + Δjurnal(L [$last_param] .. t [$hi_param]).
    branch_param None → semua cabang (consolidated)."""
    branch_clause = f"AND ai.branch_code = ${branch_param}" if branch_param else ""
    return f"""
        maxd_{label} AS (
            SELECT accountinstance_id, MAX(datevalue) AS maxdate
            FROM transaction.dailybalance
            WHERE datevalue <= ${db_param}::date
            GROUP BY accountinstance_id
        ),
        cum_{label} AS (
            SELECT d1.accountinstance_id, d1.balancecumulative AS balance
            FROM transaction.dailybalance d1
            JOIN maxd_{label} d2 ON d2.accountinstance_id = d1.accountinstance_id
                                AND d1.datevalue = d2.maxdate
        ),
        jd_{label} AS (
            SELECT accountinstance_id, SUM(bal) AS balance
            FROM ({_journal_delta_sql(str(last_param), str(hi_param), False)}
            ) u
            GROUP BY accountinstance_id
        ),
        bal_{label} AS (
            SELECT h.fl_parentaccountcode AS account_code,
                   SUM(COALESCE(c.balance, 0) + COALESCE(jd.balance, 0)) AS balance
            FROM transaction.accounthierarchy h
            JOIN transaction.accountinstance ai ON h.fl_childaccountcode = ai.account_code
            LEFT JOIN cum_{label} c ON c.accountinstance_id = ai.accountinstance_id
            LEFT JOIN jd_{label} jd ON jd.accountinstance_id = ai.accountinstance_id
            WHERE 1=1 {branch_clause}
            GROUP BY h.fl_parentaccountcode
        )"""


async def balance_sheet(
    branch: str | None, tanggal: str, period_type: str, level: int, today: date
) -> dict | None:
    t = date.fromisoformat(tanggal)
    if t > today:
        raise ReportValidationError("Tanggal tidak boleh lebih besar dari hari ini.")
    jp = "T" if (period_type or "T").upper().startswith("T") else "B"
    prev = _prev_period_end(t, jp)
    maxlevel = level if level and level > 0 else _NERACA_MAXLEVEL
    if not await ping_dwh():
        return None

    last_closed = await _last_closed_date()
    lc = _split_range(t, t, last_closed).last_closed
    # args: $1=min(tanggal,L), $2=min(prev,L), $3=maxlevel, $4=L, $5=tanggal, $6=prev, [$7=branch]
    branch_param = 7 if branch else None
    sql = f"""
        WITH {_neraca_balance_cte('now', 1, 4, 5, branch_param)},
        {_neraca_balance_cte('prev', 2, 4, 6, branch_param)}
        SELECT ac.account_code, ac.account_name, ac.account_level, ac.account_type,
               COALESCE(b.balance, 0)::float8  AS balance,
               COALESCE(bp.balance, 0)::float8 AS balance_prev
        FROM transaction.account ac
        LEFT JOIN bal_now b   ON b.account_code = ac.account_code
        LEFT JOIN bal_prev bp ON bp.account_code = ac.account_code
        WHERE ac.account_type IN ('A','L','E') AND ac.account_level < $3
        ORDER BY ac.account_code
    """
    args: list = [min(t, lc), min(prev, lc), maxlevel, lc, t, prev]
    if branch:
        args.append(branch)
    rows = await fetch_all_dwh(sql, *args)

    aktiva: list[dict] = []
    pasiva: list[dict] = []
    tot_a = tot_a_prev = tot_p = tot_p_prev = 0.0
    for r in rows:
        item = {
            "account_code": r["account_code"],
            "account_name": r["account_name"],
            "account_level": r["account_level"],
            "account_type": r["account_type"],
            "balance": r["balance"],
            "balance_prev": r["balance_prev"],
        }
        if r["account_type"] == "A":
            aktiva.append(item)
            if r["account_level"] == 0:
                tot_a += r["balance"]
                tot_a_prev += r["balance_prev"]
        else:  # L, E
            pasiva.append(item)
            if r["account_level"] == 0:
                tot_p += r["balance"]
                tot_p_prev += r["balance_prev"]

    selisih = tot_a - tot_p
    return {
        "aktiva": aktiva,
        "pasiva": pasiva,
        "total_aktiva": tot_a,
        "total_aktiva_prev": tot_a_prev,
        "total_pasiva": tot_p,
        "total_pasiva_prev": tot_p_prev,
        "selisih": selisih,
        "status_balance": "BALANCE" if abs(selisih) < 0.01 else "TIDAK BALANCE",
        "date": _dmy(tanggal),
        "date_prev": _dmy(prev.isoformat()),
        "period_type": "Tahunan" if jp == "T" else "Bulanan",
        "consolidated": branch is None,
    }


# ── Arus Kas (fArusKas / S_ArusKas.py) — config-driven via BalanceSumItem ─────
#
# Mutasi per item (group AK_MUT) = net signed (A/X → debit-credit, else
# credit-debit) × nilai_kurs atas journalitem dalam [begin, end]. Saldo kas awal
# (group AK_BAL 'kasbalance') = rolled-up balancecumulative_ekuiv pada begin-1.
# Layout 3 seksi (Operasi/Investasi/Pendanaan) di-port faithful dari S_ArusKas.


async def _balancesum_mutations(
    branch: str | None, begin: date, end: date, group_code: str
) -> dict:
    """item_code(lower) → {net, debit, credit} movement journalitem dalam [begin,end]
    untuk BalanceSumGroup `group_code` (mis. AK_MUT / PD_MUT)."""
    args: list = [begin, end, group_code]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND ai.branch_code = ${len(args)}"
    sql = f"""
        SELECT v.item_code,
            SUM(CASE WHEN v.account_type IN ('A','X')
                     THEN (ji.amount_debit - ji.amount_credit) * ji.nilai_kurs
                     ELSE (ji.amount_credit - ji.amount_debit) * ji.nilai_kurs END)::float8 AS net,
            SUM(ji.amount_debit  * ji.nilai_kurs)::float8 AS debit,
            SUM(ji.amount_credit * ji.nilai_kurs)::float8 AS credit
        FROM dwh.v_aruskas_item_account v
        JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
        JOIN transaction.journalitem ji     ON ji.accountinstance_id = ai.accountinstance_id
        JOIN transaction.journal j           ON j.journal_no = ji.fl_journal
        WHERE v.group_code = $3
          AND j.journal_date >= $1::date
          AND j.journal_date < ($2::date + INTERVAL '1 day')
          {branch_clause}
        GROUP BY v.item_code
    """
    rows = await fetch_all_dwh(sql, *args)
    return {r["item_code"]: {"net": r["net"], "debit": r["debit"], "credit": r["credit"]} for r in rows}


async def _balancesum_balance(
    branch: str | None, at: date, group_code: str, last_closed: date | None
) -> dict:
    """item_code(lower) → saldo ekuiv pada tanggal `at`, per item BalanceSumGroup
    `group_code` (mis. AK_BAL / PD_BAL):
    cum dailybalance_ekuiv(min(at, L)) + Δjurnal_ekuiv(L+1 .. at) (langsung + cermin CPA)."""
    lc = _split_range(at, at, last_closed).last_closed
    args: list = [min(at, lc), group_code, lc, at]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND ai.branch_code = ${len(args)}"
    sql = f"""
        WITH cum AS (
            SELECT DISTINCT ON (d.accountinstance_id) d.accountinstance_id, d.balancecumulative_ekuiv AS bal
            FROM transaction.dailybalance d
            WHERE d.datevalue <= $1::date
            ORDER BY d.accountinstance_id, d.datevalue DESC
        ),
        jd AS (
            SELECT accountinstance_id, SUM(bal) AS bal
            FROM ({_journal_delta_sql('3', '4', True)}
            ) u
            GROUP BY accountinstance_id
        )
        SELECT v.item_code,
               COALESCE(SUM(COALESCE(c.bal, 0) + COALESCE(jd.bal, 0)), 0)::float8 AS bal
        FROM dwh.v_aruskas_item_account v
        JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
        LEFT JOIN cum c ON c.accountinstance_id = ai.accountinstance_id
        LEFT JOIN jd ON jd.accountinstance_id = ai.accountinstance_id
        WHERE v.group_code = $2 {branch_clause}
        GROUP BY v.item_code
    """
    rows = await fetch_all_dwh(sql, *args)
    return {r["item_code"]: r["bal"] for r in rows}


async def cash_flow(branch: str | None, begin: str, end: str, today: date) -> dict | None:
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    if b > e:
        raise ReportValidationError("Rentang tanggal filter salah (awal > akhir).")
    if not await ping_dwh():
        return None

    mut = await _balancesum_mutations(branch, b, e, "AK_MUT")
    last_closed = await _last_closed_date()
    opening_d = await _balancesum_balance(
        branch, date.fromordinal(b.toordinal() - 1), "AK_BAL", last_closed
    )
    opening = sum(opening_d.values())

    def mb(item: str) -> float:
        return (mut.get(item) or {}).get("net", 0.0) or 0.0

    def td(item: str) -> float:
        return (mut.get(item) or {}).get("debit", 0.0) or 0.0

    def tc(item: str) -> float:
        return (mut.get(item) or {}).get("credit", 0.0) or 0.0

    operasi = [
        {"label": "Penerimaan Zakat", "value": mb("opscollectionzakat")},
        {"label": "Penerimaan Infaq/Shadaqah", "value": mb("opscollectioninfaq")},
        {"label": "Penerimaan Bagian Amil", "value": mb("opscollectionamil")},
        {"label": "Penyaluran Zakat", "value": -mb("opsdistributionzakat")},
        {"label": "Penyaluran Infaq/Shadaqah",
         "value": -(mb("opsdistributioninfaq") - mb("opsdepresiasikelolaaninfaq"))},
        {"label": "Penggunaan Dana Amil",
         "value": -(mb("opsdistributionamil") - mb("opsdepresiasiassetamil"))},
    ]
    investasi = [
        {"label": "Pembelian Aset Tetap", "value": -td("invassettetap")},
        {"label": "Pembelian Aset Kelolaan", "value": -td("invassetkelolaan")},
        {"label": "Pelepasan Aset Tetap", "value": tc("invassettetap")},
        {"label": "Pelepasan Aset Kelolaan", "value": tc("invassetkelolaan")},
    ]
    pendanaan = [
        {"label": "Piutang Bergulir (Qardh)", "value": -mb("piutangbergulir")},
        {"label": "Piutang Penyaluran", "value": -mb("piutangdistribution")},
        {"label": "Persediaan", "value": -mb("persediaan")},
        {"label": "Barang Berharga", "value": -mb("barangberharga")},
        {"label": "Uang Muka", "value": -mb("uangmuka")},
        {"label": "Biaya Dibayar Dimuka", "value": -mb("biayadibayardimuka")},
        {"label": "Piutang Talangan Dana Zakat", "value": -mb("piutangtalangandanazakat")},
        {"label": "Piutang Talangan Dana Infaq", "value": -mb("piutangtalangandanainfaq")},
        {"label": "Piutang Talangan Dana Amil", "value": -mb("piutangtalangandanaamil")},
        {"label": "Hutang Pihak Ketiga", "value": mb("hutangpihakketiga")},
        {"label": "Biaya Yang Masih Harus Dibayar", "value": mb("biayayangmasihharusdibayar")},
        {"label": "Titipan Dana", "value": mb("titipandana")},
        {"label": "Dana Non Halal", "value": mb("dananonhalal")},
        {"label": "Hutang Pajak", "value": mb("hutangpajak")},
        {"label": "Hutang Talangan Dana Zakat", "value": mb("hutangtalangandanazakat")},
        {"label": "Hutang Talangan Dana Infaq", "value": mb("hutangtalangandanainfaq")},
        {"label": "Hutang Talangan Dana Amil", "value": mb("hutangtalangandanaamil")},
        {"label": "Kewajiban Imbalan Pasca Kerja", "value": mb("kewajibanimbalanpascakerja")},
        {"label": "Liabilitas Lainnya",
         "value": mb("liabilitasjangkapendeklainnya") + mb("liabilitasjangkapanjanglainnya")},
    ]

    def _sec(title: str, lines: list[dict]) -> dict:
        return {"title": title, "lines": lines, "subtotal": sum(x["value"] for x in lines)}

    sections = [
        _sec("Arus Kas dari Aktivitas Operasi", operasi),
        _sec("Arus Kas dari Aktivitas Investasi", investasi),
        _sec("Arus Kas dari Aktivitas Pendanaan", pendanaan),
    ]
    kenaikan = sum(s["subtotal"] for s in sections)
    return {
        "sections": sections,
        "kenaikan_bersih": kenaikan,
        "opening_balance": opening,
        "closing_balance": opening + kenaikan,
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
    }


# ── Buku Besar (fGeneralLedger) — per akun detail + saldo awal/akhir ──────────
#
# Basis = accountinstance (sama dengan Trial Balance, #35):
#   baris  = journalitem langsung + cermin CPA (fl_cpa_accountinstance) — akun
#            Dana (E) menerima baris dari akun I/X pasangannya, seperti legacy
#            fGeneralLedger_data.py:190-213;
#   opening = cum balancecumulative_ekuiv dailybalance(min(begin-1, L))
#             + net jurnal (L+1 .. begin-1)   (lihat "Saldo sadar-penutupan");
#   net     = A/X → debit-credit, else credit-debit; closing = opening + net.
# Nilai ekuivalen (× nilai_kurs) seperti legacy GL; = Trial Balance selama
# nilai_kurs = 1 (zakat: single currency). Total per akun dari agregat
# (gl_account_balances), bukan dari baris preview yang bisa terpotong CAP.


async def list_detail_accounts(branch: str | None) -> list[dict] | None:
    if not await ping_dwh():
        return None
    args: list = []
    where = "a.is_detail = 'T'"
    if branch:
        args.append(branch)
        where += (
            " AND EXISTS (SELECT 1 FROM transaction.accountinstance ai "
            f"WHERE ai.account_code = a.account_code AND ai.branch_code = ${len(args)})"
        )
    return await fetch_all_dwh(
        f"SELECT a.account_code AS code, a.account_name AS name "
        f"FROM transaction.account a WHERE {where} ORDER BY a.account_code",
        *args,
    )


def _gl_parse_dates(begin: str, end: str) -> tuple[date, date]:
    """Tanggal ISO wajib valid dan begin <= end → selain itu ReportValidationError
    (router → 422 INVALID_PARAM, bukan 500)."""
    try:
        b = date.fromisoformat(begin)
        e = date.fromisoformat(end)
    except (TypeError, ValueError):
        raise ReportValidationError("Format tanggal tidak valid (YYYY-MM-DD).") from None
    if b > e:
        raise ReportValidationError("Rentang tanggal filter salah (awal > akhir).")
    return b, e


def _gl_inst_cte(args: list, branch: str | None, account: str | None) -> str:
    """CTE `inst`: accountinstance akun detail dalam scope (cabang = ai.branch_code,
    akun = ai.account_code). Menambah bind ke `args`."""
    clause = ""
    if branch:
        args.append(branch)
        clause += f" AND ai.branch_code = ${len(args)}"
    if account:
        args.append(account)
        clause += f" AND ai.account_code = ${len(args)}"
    return f"""
        inst AS (
            SELECT ai.accountinstance_id, ai.account_code
            FROM transaction.accountinstance ai
            JOIN transaction.account a ON a.account_code = ai.account_code
            WHERE a.is_detail = 'T'{clause}
        )"""


def _gl_lines_sql(lo: str, hi: str, detail: bool, few_instances: bool = False) -> str:
    """Baris jurnal ekuivalen per akun dalam scope `inst`, tanggal [$lo, $hi]:
    posting langsung (journalitem.accountinstance_id) + **cermin CPA** (item milik
    instance yang `fl_cpa_accountinstance`-nya = instance dalam scope; debit/kredit
    disalin apa adanya). Basis sama dengan Trial Balance (H.3) & dailybalance,
    dan setara legacy fGeneralLedger_data.py:190-213 (baris akun CPA ikut tampil).
    detail=True → kolom untuk tampilan baris.

    few_instances=True (scope satu akun, #52) → bentuk UNION ALL yang setara
    (langsung: src = inst; cermin: src.fl_cpa = inst). Dengan bentuk LATERAL
    planner salah taksir dan menelusuri SEMUA item instance lintas tahun lewat
    nested loop (420102: ±4 dtk vs ±1,5 dtk); untuk banyak akun (ringkasan)
    bentuk LATERAL justru lebih cepat, jadi tetap default."""
    extra = (
        ", j.journal_no, ji.journalitem_no, ji.id_journalblock, ji.description,"
        " ji.additionaldescription, ji.subaccountcode, ji.subaccountname"
    )
    cols = extra if detail else ""
    rng = (
        f"j.journal_date >= CAST(${lo} AS DATE) "
        f"AND j.journal_date < CAST(${hi} AS DATE) + INTERVAL '1 day'"
    )
    if few_instances:
        return f"""
            SELECT tgt.account_code, j.journal_date{cols}, tgt.is_mirror,
                   ji.amount_debit * ji.nilai_kurs AS debit,
                   ji.amount_credit * ji.nilai_kurs AS credit
            FROM transaction.journal j
            JOIN transaction.journalitem ji ON ji.fl_journal = j.journal_no
            JOIN (
                SELECT i.accountinstance_id AS src_id, i.account_code, 0 AS is_mirror
                FROM inst i
                UNION ALL
                SELECT cpa.accountinstance_id, i.account_code, 1
                FROM inst i
                JOIN transaction.accountinstance cpa
                  ON cpa.fl_cpa_accountinstance = i.accountinstance_id
            ) AS tgt ON tgt.src_id = ji.accountinstance_id
            WHERE {rng}"""
    return f"""
            SELECT i.account_code, j.journal_date{cols}, tgt.is_mirror,
                   ji.amount_debit * ji.nilai_kurs AS debit,
                   ji.amount_credit * ji.nilai_kurs AS credit
            FROM transaction.journal j
            JOIN transaction.journalitem ji ON ji.fl_journal = j.journal_no
            JOIN transaction.accountinstance src ON src.accountinstance_id = ji.accountinstance_id
            CROSS JOIN LATERAL (
                VALUES (src.accountinstance_id, 0), (src.fl_cpa_accountinstance, 1)
            ) AS tgt(accountinstance_id, is_mirror)
            JOIN inst i ON i.accountinstance_id = tgt.accountinstance_id
            WHERE {rng}"""


def _gl_balances_sql(branch: str | None, account: str | None) -> tuple[str, list]:
    """Agregat per akun. Bind: $1 = tanggal cum dailybalance (min(begin-1, L)),
    $2 = awal baca jurnal (L+1 bila begin-1 > L, else begin), $3 = begin,
    $4 = end, [$5 branch], [$n account]. Return (sql, bind tambahan setelah $4)."""
    args: list = [None, None, None, None]
    inst = _gl_inst_cte(args, branch, account)
    sql = f"""
        WITH {inst},
        opening AS (
            -- cum dailybalance terakhir <= $1 hanya untuk instance DALAM SCOPE
            -- (LATERAL + idx_dailybalance_instance_date; tidak men-sort seluruh
            -- dailybalance seperti DISTINCT ON lama — temuan #7)
            SELECT i.account_code, SUM(COALESCE(c.bal, 0)) AS cum_bal
            FROM inst i
            LEFT JOIN LATERAL (
                SELECT d.balancecumulative_ekuiv AS bal
                FROM transaction.dailybalance d
                WHERE d.accountinstance_id = i.accountinstance_id
                  AND d.datevalue <= CAST($1 AS DATE)
                ORDER BY d.datevalue DESC
                LIMIT 1
            ) c ON TRUE
            GROUP BY i.account_code
        ),
        lines AS ({_gl_lines_sql('2', '4', False)}
        ),
        mov AS (
            SELECT account_code,
                   SUM(CASE WHEN journal_date <  CAST($3 AS DATE) THEN debit  ELSE 0 END) AS pre_debit,
                   SUM(CASE WHEN journal_date <  CAST($3 AS DATE) THEN credit ELSE 0 END) AS pre_credit,
                   SUM(CASE WHEN journal_date >= CAST($3 AS DATE) THEN debit  ELSE 0 END) AS debit,
                   SUM(CASE WHEN journal_date >= CAST($3 AS DATE) THEN credit ELSE 0 END) AS credit,
                   COUNT(*) FILTER (WHERE journal_date >= CAST($3 AS DATE)) AS row_count
            FROM lines
            GROUP BY account_code
        )
        SELECT a.account_code, a.account_name, a.account_type,
               CAST(COALESCE(o.cum_bal, 0) AS float8)     AS cum_balance,
               CAST(COALESCE(m.pre_debit, 0) AS float8)   AS pre_debit,
               CAST(COALESCE(m.pre_credit, 0) AS float8)  AS pre_credit,
               CAST(COALESCE(m.debit, 0) AS float8)       AS debit,
               CAST(COALESCE(m.credit, 0) AS float8)      AS credit,
               CAST(COALESCE(m.row_count, 0) AS integer)  AS row_count
        FROM opening o
        JOIN transaction.account a ON a.account_code = o.account_code
        LEFT JOIN mov m ON m.account_code = o.account_code
        ORDER BY a.account_code
    """
    return sql, args[4:]


def _gl_net(account_type: str | None, debit: float, credit: float) -> float:
    """Mutasi bersih sesuai saldo normal: A/X debit-normal, selain itu kredit-normal
    (legacy fGeneralLedger_data.py:244-247, S_InfoLedger.py:445-448)."""
    return debit - credit if account_type in ("A", "X") else credit - debit


_GL_EPS = 0.005


def _gl_assemble_balances(rows: list[dict], include_idle: bool) -> list[dict]:
    """Fungsi murni: baris SQL agregat → saldo per akun.
    opening = cum dailybalance + net jurnal (L, begin-1]; closing = opening + net.
    include_idle=False → sembunyikan akun tanpa mutasi pada periode. Akun dengan
    saldo awal 0 dan tanpa mutasi selalu dilewati."""
    out: list[dict] = []
    for r in rows:
        atype = r["account_type"]
        opening = r["cum_balance"] + _gl_net(atype, r["pre_debit"], r["pre_credit"])
        net = _gl_net(atype, r["debit"], r["credit"])
        row_count = int(r["row_count"] or 0)
        if row_count == 0:
            if not include_idle or abs(opening) < _GL_EPS:
                continue
        out.append(
            {
                "account_code": r["account_code"],
                "account_name": r["account_name"],
                "account_type": atype,
                "opening_balance": opening,
                "total_debit": r["debit"],
                "total_credit": r["credit"],
                "net": net,
                "closing_balance": opening + net,
                "row_count": row_count,
            }
        )
    return out


async def _gl_balances(
    branch: str | None,
    b: date,
    e: date,
    account: str | None,
    last_closed: date | None,
    include_idle: bool = True,
) -> list[dict]:
    sp = _split_range(b, e, last_closed)
    journal_from = sp.open_journal[0] if sp.open_journal else b
    sql, extra = _gl_balances_sql(branch, account)
    rows = await fetch_all_dwh(sql, sp.open_db_at, journal_from, b, e, *extra)
    return _gl_assemble_balances(rows, include_idle)


async def gl_account_balances(
    branch: str | None,
    begin: str,
    end: str,
    account: str | None = None,
    include_idle: bool = True,
) -> list[dict] | None:
    """Saldo Buku Besar per akun detail — dasar ringkasan (#52) & total GL.

    Return per akun: account_code, account_name, account_type, opening_balance,
    total_debit, total_credit, net, closing_balance, row_count (baris jurnal
    langsung + cermin CPA pada periode). Basis = accountinstance (sama dengan Trial
    Balance): closing_balance == saldo TB pada `end`. Nilai ekuivalen (× nilai_kurs,
    legacy GL). None bila DB tidak tersedia; ReportValidationError bila tanggal salah.
    """
    b, e = _gl_parse_dates(begin, end)
    if not await ping_dwh():
        return None
    return await _gl_balances(branch, b, e, account, await _last_closed_date(), include_idle)


def _gl_rows_sql(branch: str | None, account: str | None) -> tuple[str, list]:
    """Baris detail (preview, dibatasi CAP). Bind: $1 = begin, $2 = end, [branch], [account]."""
    args: list = [None, None]
    inst = _gl_inst_cte(args, branch, account)
    sql = f"""
        WITH {inst},
        lines AS ({_gl_lines_sql('1', '2', True)}
        )
        SELECT x.account_code,
               to_char(x.journal_date, 'YYYY-MM-DD') AS journal_date,
               t.transactionno, x.additionaldescription, x.description,
               x.subaccountcode, x.subaccountname,
               CAST(COALESCE(x.debit, 0) AS float8)  AS debit_ekuiv,
               CAST(COALESCE(x.credit, 0) AS float8) AS credit_ekuiv,
               a.fl_cpa_accountcode AS lawan_code, acpa.account_name AS lawan_name
        FROM lines x
        JOIN transaction.account a ON a.account_code = x.account_code
        LEFT JOIN transaction.transaction t ON t.journalblockid = x.id_journalblock
        LEFT JOIN transaction.account acpa ON acpa.account_code = a.fl_cpa_accountcode
        ORDER BY x.account_code, CAST(x.journal_date AS DATE), t.transactionno,
                 x.journal_no, x.journalitem_no, x.is_mirror
        LIMIT {CAP + 1}
    """
    return sql, args[2:]


def _gl_line_out(r: dict) -> dict:
    """Baris SQL detail → baris tampilan (keterangan + tambahan, sub akun, lawan)."""
    desc = r["description"] or ""
    if r["additionaldescription"]:
        desc = f"{desc} ({r['additionaldescription']})"
    sub = " - ".join(p for p in [r["subaccountcode"], r["subaccountname"]] if p)
    return {
        "journal_date": r["journal_date"],
        "transactionno": r["transactionno"],
        "description": desc,
        "subaccount": sub,
        "debit": r["debit_ekuiv"],
        "credit": r["credit_ekuiv"],
        "lawan": " - ".join(p for p in [r["lawan_code"], r["lawan_name"]] if p),
    }


def _gl_attach_rows(accounts: list[dict], rows: list[dict]) -> None:
    """Tempel baris detail ke akun (mutasi `accounts`). Total/saldo TIDAK dihitung
    dari baris (baris bisa terpotong CAP) — sudah dari agregat."""
    by_code = {a["account_code"]: a for a in accounts}
    for a in accounts:
        a["rows"] = []
    for r in rows:
        acc = by_code.get(r["account_code"])
        if acc is None:
            continue
        acc["rows"].append(_gl_line_out(r))


async def general_ledger(
    branch: str | None, begin: str, end: str, account: str | None
) -> dict | None:
    b, e = _gl_parse_dates(begin, end)
    if not await ping_dwh():
        return None

    accounts = await _gl_balances(branch, b, e, account, await _last_closed_date())

    sql, extra = _gl_rows_sql(branch, account)
    rows = await fetch_all_dwh(sql, b, e, *extra)
    capped = len(rows) > CAP
    _gl_attach_rows(accounts, rows[:CAP])

    return {
        "accounts": accounts,
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
        "capped": capped,
    }


# ── Perubahan Dana (S_PerubahanDana) — laporan per dana (config PD_MUT/PD_BAL) ─
#
# Mutasi item PD_MUT + saldo awal PD_BAL (begin-1). Penerimaan zakat dipecah
# Badan/Perorangan via rc_code (DON02 / DON01+null) atas akun item 'zakatcoll'.


async def _zakat_collection_split(
    branch: str | None, begin: date, end: date
) -> tuple[float, float]:
    """(corporate=DON02, personal=DON01+null) atas akun item PD_MUT 'zakatcoll'."""
    args: list = [begin, end]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND ac.branch_code = ${len(args)}"
    sql = f"""
        SELECT ji.rc_code AS rc, SUM((ji.amount_credit - ji.amount_debit) * ji.nilai_kurs)::float8 AS amount
        FROM transaction.journal j
        JOIN transaction.journalitem ji     ON j.journal_no = ji.fl_journal
        JOIN transaction.accountinstance ac ON ji.accountinstance_id = ac.accountinstance_id
        WHERE j.journal_date >= $1::date AND j.journal_date < ($2::date + INTERVAL '1 day')
          AND EXISTS (
            SELECT 1 FROM dwh.v_aruskas_item_account v
            WHERE v.group_code = 'PD_MUT' AND v.item_code = 'zakatcoll'
              AND v.account_code = ac.account_code
          )
          {branch_clause}
        GROUP BY ji.rc_code
    """
    rows = await fetch_all_dwh(sql, *args)
    by_rc = {(r["rc"] or ""): r["amount"] for r in rows}
    corporate = by_rc.get("DON02", 0.0) or 0.0
    personal = (by_rc.get("DON01", 0.0) or 0.0) + (by_rc.get("", 0.0) or 0.0)
    return corporate, personal


async def fund_changes(branch: str | None, begin: str, end: str) -> dict | None:
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    if b > e:
        raise ReportValidationError("Rentang tanggal filter salah (awal > akhir).")
    if not await ping_dwh():
        return None

    mut = await _balancesum_mutations(branch, b, e, "PD_MUT")
    last_closed = await _last_closed_date()
    bal = await _balancesum_balance(
        branch, date.fromordinal(b.toordinal() - 1), "PD_BAL", last_closed
    )
    corporate, personal = await _zakat_collection_split(branch, b, e)

    def mb(item: str) -> float:
        return (mut.get(item) or {}).get("net", 0.0) or 0.0

    def bb(item: str) -> float:
        return bal.get(item, 0.0) or 0.0

    def _fund(name: str, collection: list[dict], distribution: list[dict], opening_balance: float) -> dict:
        tp = sum(x["value"] for x in collection)
        td = sum(x["value"] for x in distribution)
        surplus = tp - td
        return {
            "fund": name,
            "collection": collection,
            "distribution": distribution,
            "total_collection": tp,
            "total_distribution": td,
            "surplus": surplus,
            "opening_balance": opening_balance,
            "closing_balance": opening_balance + surplus,
        }

    zakat = _fund(
        "Dana Zakat",
        [
            {"label": "Penerimaan dari Muzakki Badan/Perusahaan", "value": corporate},
            {"label": "Penerimaan dari Muzakki Perorangan", "value": personal},
            {"label": "Bagi Hasil/Penempatan Dana Zakat", "value": mb("bagihasilzakat")},
        ],
        [
            {"label": "Hak Amil dari Zakat", "value": mb("zakatdistamil")},
            {"label": "Fakir", "value": mb("zakatdistfakir")},
            {"label": "Riqab", "value": mb("zakatdistriqob")},
            {"label": "Gharimin", "value": mb("zakatdistghorimin")},
            {"label": "Mualaf", "value": mb("zakatdistmualaf")},
            {"label": "Fisabilillah", "value": mb("zakatdistfisabilillah")},
            {"label": "Ibnu Sabil", "value": mb("zakatdistibnusabil")},
        ],
        bb("zakatbeginbalance"),
    )
    infaq = _fund(
        "Dana Infaq/Shadaqah",
        [
            {"label": "Penerimaan Infaq Terikat", "value": mb("infaqterikatcoll")},
            {"label": "Hasil Kelolaan Infaq Terikat", "value": mb("infaqterikatkelolaan")},
            {"label": "Penerimaan Infaq Tidak Terikat", "value": mb("infaqtakterikatcoll")},
            {"label": "Bagi Hasil Infaq Tidak Terikat", "value": mb("bagihasiltterikat")},
            {"label": "Hasil Kelolaan Infaq Tidak Terikat", "value": mb("infaqtterikatkelolaan")},
        ],
        [
            {"label": "Penyaluran Infaq Terikat", "value": mb("infaqterikatdist")},
            {"label": "Hak Amil atas Infaq Terikat", "value": mb("amilbalanceterikat")},
            {"label": "Penyaluran Infaq Tidak Terikat", "value": mb("infaqtakterikatdist")},
            {"label": "Hak Amil atas Infaq Tidak Terikat", "value": mb("amilbalancetterikat")},
        ],
        bb("infaqterikatbeginbalance") + bb("infaqumumbeginbalance"),
    )
    nonhalal = _fund(
        "Dana Non Halal",
        [{"label": "Penerimaan Dana Non Halal", "value": mb("fasumcoll")}],
        [{"label": "Penyaluran Dana Non Halal", "value": mb("fasumdist")}],
        bb("fasumbeginbalance"),
    )
    amil = _fund(
        "Dana Amil",
        [
            {"label": "Bagian Amil dari Dana Zakat", "value": mb("amilporsizakat")},
            {"label": "Bagian Amil dari Infaq Terikat", "value": mb("amilporsiinfaqterikat")},
            {"label": "Bagian Amil dari Infaq Tidak Terikat", "value": mb("amilporsiinfaqtakterikat")},
            {"label": "Penerimaan Langsung Amil", "value": mb("amilcollectionlangsung")},
            {"label": "Bagi Hasil Bank Syariah", "value": mb("bhsyariahcoll")},
            {"label": "Bagi Hasil Deposito/Investasi/Kelolaan",
             "value": mb("bhdepositocoll") + mb("bhinvestcoll") + mb("danakelolaancoll")},
            {"label": "Pendapatan Lain-lain", "value": mb("pendlain2coll")},
        ],
        [
            {"label": "Beban Amil", "value": mb("amilcost")},
            {"label": "Beban Amil Lainnya", "value": mb("amilothercost")},
        ],
        bb("amilbeginbalance"),
    )

    funds = [zakat, infaq, nonhalal, amil]
    return {
        "funds": funds,
        "total_closing_balance": sum(f["closing_balance"] for f in funds),
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
    }


# ── Perubahan Dana Detail (S_PerubahanDanaDetil) — rincian per akun ───────────


async def _balancesum_member_mutations(
    branch: str | None, begin: date, end: date, group_code: str
) -> dict:
    """item_code(lower) → {account_code: {name, net}} — movement per akun member."""
    args: list = [begin, end, group_code]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND ai.branch_code = ${len(args)}"
    sql = f"""
        SELECT v.item_code, v.account_code, a.account_name AS account_name,
            SUM(CASE WHEN v.account_type IN ('A','X')
                     THEN (ji.amount_debit - ji.amount_credit) * ji.nilai_kurs
                     ELSE (ji.amount_credit - ji.amount_debit) * ji.nilai_kurs END)::float8 AS net
        FROM dwh.v_aruskas_item_account v
        JOIN transaction.account a          ON a.account_code = v.account_code
        JOIN transaction.accountinstance ai ON ai.account_code = v.account_code
        JOIN transaction.journalitem ji     ON ji.accountinstance_id = ai.accountinstance_id
        JOIN transaction.journal j           ON j.journal_no = ji.fl_journal
        WHERE v.group_code = $3
          AND j.journal_date >= $1::date
          AND j.journal_date < ($2::date + INTERVAL '1 day')
          {branch_clause}
        GROUP BY v.item_code, v.account_code, a.account_name
    """
    rows = await fetch_all_dwh(sql, *args)
    out: dict = {}
    for r in rows:
        out.setdefault(r["item_code"], {})[r["account_code"]] = {
            "account_name": r["account_name"],
            "net": r["net"],
        }
    return out


async def _zakat_collection_split_members(
    branch: str | None, begin: date, end: date
) -> tuple[dict, dict]:
    """(corporate, personal) per akun: {account_code: {name, net}}; DON02 vs DON01+null."""
    args: list = [begin, end]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND ac.branch_code = ${len(args)}"
    sql = f"""
        SELECT a.account_code, a.account_name, ji.rc_code AS rc,
               SUM((ji.amount_credit - ji.amount_debit) * ji.nilai_kurs)::float8 AS net
        FROM transaction.journal j
        JOIN transaction.journalitem ji     ON j.journal_no = ji.fl_journal
        JOIN transaction.accountinstance ac ON ji.accountinstance_id = ac.accountinstance_id
        JOIN transaction.account a          ON a.account_code = ac.account_code
        WHERE j.journal_date >= $1::date AND j.journal_date < ($2::date + INTERVAL '1 day')
          AND EXISTS (
            SELECT 1 FROM dwh.v_aruskas_item_account v
            WHERE v.group_code = 'PD_MUT' AND v.item_code = 'zakatcoll'
              AND v.account_code = a.account_code
          )
          {branch_clause}
        GROUP BY a.account_code, a.account_name, ji.rc_code
    """
    rows = await fetch_all_dwh(sql, *args)
    corp: dict = {}
    pers: dict = {}
    for r in rows:
        target = corp if (r["rc"] or "") == "DON02" else pers
        ex = target.get(r["account_code"])
        if ex:
            ex["net"] += r["net"]
        else:
            target[r["account_code"]] = {"account_name": r["account_name"], "net": r["net"]}
    return corp, pers


def _detail_section(title: str, members: dict) -> dict:
    """{account_code:{name,net}} → {title, rows:[...], total}."""
    rows = [
        {"account_code": code, "account_name": m["account_name"], "value": m["net"]}
        for code, m in sorted(members.items())
    ]
    return {"title": title, "rows": rows, "total": sum(r["value"] for r in rows)}


async def fund_changes_detail(branch: str | None, begin: str, end: str) -> dict | None:
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    if b > e:
        raise ReportValidationError("Rentang tanggal filter salah (awal > akhir).")
    if not await ping_dwh():
        return None

    mm = await _balancesum_member_mutations(branch, b, e, "PD_MUT")
    corp, pers = await _zakat_collection_split_members(branch, b, e)

    def mem(item: str) -> dict:
        return mm.get(item, {})

    funds = [
        {
            "fund": "Dana Zakat",
            "sections": [
                _detail_section("Penerimaan Zakat dari Muzakki Badan/Perusahaan", corp),
                _detail_section("Penerimaan Zakat dari Muzakki Perorangan", pers),
                _detail_section("Bagi Hasil Penempatan Zakat", mem("bagihasilzakat")),
                _detail_section("Penyaluran Zakat - Amil", mem("zakatdistamil")),
                _detail_section("Penyaluran Zakat - Fakir", mem("zakatdistfakir")),
                _detail_section("Penyaluran Zakat - Riqab", mem("zakatdistriqob")),
                _detail_section("Penyaluran Zakat - Gharimin", mem("zakatdistghorimin")),
                _detail_section("Penyaluran Zakat - Mualaf", mem("zakatdistmualaf")),
                _detail_section("Penyaluran Zakat - Fisabilillah", mem("zakatdistfisabilillah")),
                _detail_section("Penyaluran Zakat - Ibnu Sabil", mem("zakatdistibnusabil")),
            ],
        },
        {
            "fund": "Dana Infaq/Shadaqah",
            "sections": [
                _detail_section("Penerimaan Infaq Terikat", mem("infaqterikatcoll")),
                _detail_section("Hasil Pengelolaan Infaq Terikat", mem("infaqterikatkelolaan")),
                _detail_section("Penerimaan Infaq Tidak Terikat", mem("infaqtakterikatcoll")),
                _detail_section("Bagi Hasil Penempatan Infaq", mem("bagihasiltterikat")),
                _detail_section("Hasil Pengelolaan Infaq Tidak Terikat", mem("infaqtterikatkelolaan")),
                _detail_section("Penyaluran Infaq Terikat", mem("infaqterikatdist")),
                _detail_section("Hak Amil atas Infaq Terikat", mem("amilbalanceterikat")),
                _detail_section("Penyaluran Infaq Tidak Terikat", mem("infaqtakterikatdist")),
                _detail_section("Hak Amil atas Infaq Tidak Terikat", mem("amilbalancetterikat")),
            ],
        },
        {
            "fund": "Dana Non Halal",
            "sections": [
                _detail_section("Penerimaan Non Halal", mem("fasumcoll")),
                _detail_section("Penyaluran Non Halal", mem("fasumdist")),
            ],
        },
        {
            "fund": "Dana Amil",
            "sections": [
                _detail_section("Bagian Amil atas Penerimaan Zakat", mem("zakatamil")),
                _detail_section("Bagian Amil atas Infaq Terikat", mem("amilporsiinfaqterikat")),
                _detail_section("Bagian Amil atas Infaq Tidak Terikat", mem("amilporsiinfaqtakterikat")),
                _detail_section("Penerimaan Amil Langsung", mem("amilcollectionlangsung")),
                _detail_section("Penerimaan Bagi Hasil Syariah", mem("bhsyariahcoll")),
                _detail_section(
                    "Penerimaan Hasil Kelolaan",
                    {**mem("bhdepositocoll"), **mem("bhinvestcoll"), **mem("danakelolaancoll")},
                ),
                _detail_section("Pendapatan Lain-lain", mem("pendlain2coll")),
                _detail_section("Beban Amil", mem("amilcost")),
                _detail_section("Beban Amil Lainnya", mem("amilothercost")),
            ],
        },
    ]
    return {
        "funds": funds,
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
    }


# ── Penerimaan / Pengeluaran Amil (fCashInReport / fCashOutReport) ────────────

_AMIL_VIEW = {"in": "dwh.v_amil_cashin", "out": "dwh.v_amil_cashout"}


def _amil_where(branch: str | None, begin: str, end: str) -> tuple[str, list]:
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "actualdate >= $1::date AND actualdate <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    return clause, args


async def amil_cash(
    kind: str, branch: str | None, begin: str, end: str, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    view = _AMIL_VIEW[kind]
    clause, args = _amil_where(branch, begin, end)
    tot = await fetch_one_dwh(
        f"SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM {view} WHERE {clause}", *args
    )
    total = int(tot["n"]) if tot else 0
    extra = ", budgetcode, budgetitemdescription" if kind == "out" else ""
    args_page = args + [page_size, (page - 1) * page_size]
    rows = await fetch_all_dwh(
        f"SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name, "
        f"description, amount, referenceno, transactionno, inputer, channel{extra} "
        f"FROM {view} WHERE {clause} ORDER BY actualdate, transactionno "
        f"LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}",
        *args_page,
    )
    return {
        "rows": rows,
        "total": total,
        "total_amount": float(tot["s"]) if tot else 0.0,
        "page": page,
        "page_size": page_size,
    }


async def amil_cash_rows(kind: str, branch: str | None, begin: str, end: str) -> list[dict] | None:
    if not await ping_dwh():
        return None
    view = _AMIL_VIEW[kind]
    clause, args = _amil_where(branch, begin, end)
    extra = ", budgetcode, budgetitemdescription" if kind == "out" else ""
    return await fetch_all_dwh(
        f"SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name, "
        f"description, amount, referenceno, transactionno, inputer, channel{extra} "
        f"FROM {view} WHERE {clause} ORDER BY actualdate, transactionno LIMIT {CAP}",
        *args,
    )


async def amil_cash_count(kind: str, branch: str | None, begin: str, end: str) -> int:
    if not await ping_dwh():
        return 0
    clause, args = _amil_where(branch, begin, end)
    row = await fetch_one_dwh(f"SELECT count(*) n FROM {_AMIL_VIEW[kind]} WHERE {clause}", *args)
    return int(row["n"]) if row else 0


# ── Penyaluran Dana (fDistributionReport) ────────────────────────────────────

_FUND_LABEL = {"1": "Zakat", "2": "Infaq", "3": "Wakaf", "4": "Amil", "5": "Non Halal"}
_ASHNAF_LABEL = {
    "F": "Fakir", "M": "Miskin", "A": "Amil", "R": "Riqab", "G": "Gharimin",
    "S": "Fisabilillah", "I": "Ibnu Sabil", "U": "Muallaf",
}
_DISTCAT_LABEL = {"E": "Ekonomi", "S": "Sosial", "K": "Kesehatan", "P": "Pendidikan", "D": "Dakwah"}


def _dist_where(branch: str | None, begin: str, end: str, fund: str | None) -> tuple[str, list]:
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "actualdate >= $1::date AND actualdate <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    if fund:
        args.append(fund)
        clause += f" AND fund_entity::text = ${len(args)}"
    return clause, args


_DIST_COLS = (
    "to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_code, branch_name, product_name, "
    "account_name, description, ashnaf, distribution_category, fund_entity, channel, amount, "
    "donorname, referenceno, inputer, transactionno, bank_account_no, bank_account_name, "
    "budgetcode, budgetitemdescription"
)


def _dist_decorate(r: dict) -> dict:
    d = dict(r)
    fund = str(r.get("fund_entity") or "").strip()
    ashnaf = str(r.get("ashnaf") or "").strip()
    cat = str(r.get("distribution_category") or "").strip()
    d["fund_label"] = _FUND_LABEL.get(fund, fund)
    d["ashnaf_label"] = _ASHNAF_LABEL.get(ashnaf, ashnaf)
    d["category_label"] = _DISTCAT_LABEL.get(cat, cat)
    d["budget"] = " - ".join(p for p in [r.get("budgetcode"), r.get("budgetitemdescription")] if p)
    return d


async def distribution_count(branch: str | None, begin: str, end: str, fund: str | None) -> int:
    if not await ping_dwh():
        return 0
    clause, args = _dist_where(branch, begin, end, fund)
    row = await fetch_one_dwh(f"SELECT count(*) n FROM dwh.v_distribution WHERE {clause}", *args)
    return int(row["n"]) if row else 0


async def distribution_page(
    branch: str | None, begin: str, end: str, fund: str | None, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    clause, args = _dist_where(branch, begin, end, fund)
    tot = await fetch_one_dwh(
        f"SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_distribution WHERE {clause}",
        *args,
    )
    args_page = args + [page_size, (page - 1) * page_size]
    rows = await fetch_all_dwh(
        f"SELECT {_DIST_COLS} FROM dwh.v_distribution WHERE {clause} "
        f"ORDER BY actualdate, branch_name, transactionno LIMIT ${len(args)+1} OFFSET ${len(args)+2}",
        *args_page,
    )
    return {
        "rows": [_dist_decorate(r) for r in rows],
        "total": int(tot["n"]) if tot else 0,
        "total_amount": float(tot["s"]) if tot else 0.0,
        "page": page,
        "page_size": page_size,
    }


async def distribution_rows(branch: str | None, begin: str, end: str, fund: str | None) -> list[dict] | None:
    if not await ping_dwh():
        return None
    clause, args = _dist_where(branch, begin, end, fund)
    rows = await fetch_all_dwh(
        f"SELECT {_DIST_COLS} FROM dwh.v_distribution WHERE {clause} "
        f"ORDER BY actualdate, branch_name, transactionno LIMIT {CAP}",
        *args,
    )
    return [_dist_decorate(r) for r in rows]


# ── Penghimpunan Dana (fCollectionReport) ────────────────────────────────────

_COLL_COLS = (
    "to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_name, account_name, description, "
    "fund_entity, channel, amount, donorname, marketerid, referenceno, inputer, transactionno, "
    "bank_account_no, bank_account_name"
)


def _coll_where(branch: str | None, begin: str, end: str, fund: str | None) -> tuple[str, list]:
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "actualdate >= $1::date AND actualdate <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    if fund:
        args.append(fund)
        clause += f" AND fund_entity::text = ${len(args)}"
    return clause, args


def _coll_decorate(r: dict) -> dict:
    d = dict(r)
    d["fund_label"] = _FUND_LABEL.get(str(r.get("fund_entity") or "").strip(), r.get("fund_entity") or "")
    return d


async def collection_count(branch: str | None, begin: str, end: str, fund: str | None) -> int:
    if not await ping_dwh():
        return 0
    clause, args = _coll_where(branch, begin, end, fund)
    row = await fetch_one_dwh(f"SELECT count(*) n FROM dwh.v_collection WHERE {clause}", *args)
    return int(row["n"]) if row else 0


async def collection_page(
    branch: str | None, begin: str, end: str, fund: str | None, page: int, page_size: int
) -> dict | None:
    if not await ping_dwh():
        return None
    clause, args = _coll_where(branch, begin, end, fund)
    tot = await fetch_one_dwh(
        f"SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_collection WHERE {clause}", *args
    )
    args_page = args + [page_size, (page - 1) * page_size]
    rows = await fetch_all_dwh(
        f"SELECT {_COLL_COLS} FROM dwh.v_collection WHERE {clause} "
        f"ORDER BY actualdate, branch_name, transactionno LIMIT ${len(args)+1} OFFSET ${len(args)+2}",
        *args_page,
    )
    return {
        "rows": [_coll_decorate(r) for r in rows],
        "total": int(tot["n"]) if tot else 0,
        "total_amount": float(tot["s"]) if tot else 0.0,
        "page": page,
        "page_size": page_size,
    }


async def collection_rows(branch: str | None, begin: str, end: str, fund: str | None) -> list[dict] | None:
    if not await ping_dwh():
        return None
    clause, args = _coll_where(branch, begin, end, fund)
    rows = await fetch_all_dwh(
        f"SELECT {_COLL_COLS} FROM dwh.v_collection WHERE {clause} "
        f"ORDER BY actualdate, branch_name, transactionno LIMIT {CAP}",
        *args,
    )
    return [_coll_decorate(r) for r in rows]


async def collection_rekap(branch: str | None, begin: str, end: str) -> list[dict] | None:
    """Per dana: saldo awal (actualdate<begin) + movement [begin,end] + akhir + jumlah donor."""
    if not await ping_dwh():
        return None
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    bargs: list = [b]
    bclause = "actualdate < $1::date"
    margs: list = [b, e]
    mclause = "actualdate >= $1::date AND actualdate <= $2::date"
    if branch:
        bargs.append(branch)
        bclause += f" AND branch_code = ${len(bargs)}"
        margs.append(branch)
        mclause += f" AND branch_code = ${len(margs)}"
    begin_rows = await fetch_all_dwh(
        f"SELECT fund_entity, COALESCE(SUM(amount),0)::float8 bal FROM dwh.v_collection "
        f"WHERE {bclause} GROUP BY fund_entity", *bargs
    )
    mut_rows = await fetch_all_dwh(
        f"SELECT fund_entity, COALESCE(SUM(amount),0)::float8 mut, count(DISTINCT donorid) donors "
        f"FROM dwh.v_collection WHERE {mclause} GROUP BY fund_entity", *margs
    )
    begin_map = {str(r["fund_entity"]).strip(): r["bal"] for r in begin_rows}
    out: list[dict] = []
    grand = {"opening_balance": 0.0, "movement": 0.0, "closing_balance": 0.0, "donors": 0}
    for r in mut_rows:
        key = str(r["fund_entity"]).strip()
        awal = begin_map.get(key, 0.0)
        mut = r["mut"]
        out.append({
            "fund_entity": key,
            "fund_label": _FUND_LABEL.get(key, key),
            "opening_balance": awal,
            "movement": mut,
            "closing_balance": awal + mut,
            "donors": int(r["donors"]),
        })
        grand["opening_balance"] += awal
        grand["movement"] += mut
        grand["closing_balance"] += awal + mut
        grand["donors"] += int(r["donors"])
    out.sort(key=lambda x: x["fund_entity"])
    return {"funds": out, "grand_total": grand}


# ── Piutang Karyawan / Non-Karyawan / Rekap Uang Muka (Summary AR) ────────────
#
# fSummaryEmpAR (type E), fSummaryExtAR (type D + debtor), fSummaryEmpCA (type C).
# Per akun AR: saldo awal (Σ movement bertanda < begin) + debet/kredit periode +
# saldo akhir (= awal + debet − kredit).

_AR_TITLE = {
    "E": "Piutang pada Karyawan",
    "D": "Piutang pada Non-Karyawan",
    "C": "Rekapitulasi Uang Muka Kegiatan",
}


async def ar_summary(ar_type: str, branch: str | None, begin: str, end: str) -> dict | None:
    if not await ping_dwh():
        return None
    b = date.fromisoformat(begin)
    e = date.fromisoformat(end)
    args: list = [ar_type, b, e]
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = f"AND v.branch_code = ${len(args)}"
    sql = f"""
        WITH ar AS (
            SELECT accountno, accountname, debtor_description
            FROM dwh.v_ar_account v
            WHERE v.ar_type = $1 {branch_clause}
        ),
        mut AS (
            SELECT e.accountno,
                SUM(CASE WHEN c.actualdate < $2::date
                         THEN (CASE WHEN d.mutationtype='D' THEN d.amount ELSE -d.amount END)
                         ELSE 0 END) AS opening_balance,
                SUM(CASE WHEN c.actualdate >= $2::date AND c.actualdate <= $3::date AND d.mutationtype='D'
                         THEN d.amount ELSE 0 END) AS debet,
                SUM(CASE WHEN c.actualdate >= $2::date AND c.actualdate <= $3::date AND d.mutationtype='C'
                         THEN d.amount ELSE 0 END) AS kredit
            FROM transaction.accounttransactionitem e
            JOIN transaction.transactionitem d ON d.transactionitemid = e.transactionitemid
            JOIN transaction.transaction c     ON c.transactionid = d.transactionid
            WHERE e.accountno IN (SELECT accountno FROM ar) AND c.actualdate <= $3::date
            GROUP BY e.accountno
        )
        SELECT ar.accountno, ar.accountname, ar.debtor_description,
               COALESCE(m.opening_balance, 0)::float8 AS opening_balance,
               COALESCE(m.debet, 0)::float8 AS debet,
               COALESCE(m.kredit, 0)::float8 AS kredit
        FROM ar LEFT JOIN mut m ON m.accountno = ar.accountno
        ORDER BY ar.accountname
    """
    rows = await fetch_all_dwh(sql, *args)
    out: list[dict] = []
    tot = {"opening_balance": 0.0, "debet": 0.0, "kredit": 0.0, "closing_balance": 0.0}
    for r in rows:
        akhir = r["opening_balance"] + r["debet"] - r["kredit"]
        out.append({
            "accountno": r["accountno"],
            "accountname": r["accountname"],
            "debtor_description": r["debtor_description"],
            "opening_balance": r["opening_balance"],
            "debet": r["debet"],
            "kredit": r["kredit"],
            "closing_balance": akhir,
        })
        tot["opening_balance"] += r["opening_balance"]
        tot["debet"] += r["debet"]
        tot["kredit"] += r["kredit"]
        tot["closing_balance"] += akhir
    return {
        "rows": out,
        "grand_total": tot,
        "ar_type": ar_type,
        "title": _AR_TITLE.get(ar_type, "Ringkasan Piutang"),
        "with_debtor": ar_type == "D",
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
    }


# ── Grup C: List Uang Muka / Realisasi Project (Memo) / Piutang Realisasi ─────

_CA_COLS = (
    "to_char(actualdate,'YYYY-MM-DD') AS actualdate, accountno, accountname, transactionno, "
    "referenceno, description, inputer, amount, ekuiv, currency_name, has_lpj, return_transactionno"
)


def _ca_where(branch, begin, end, employee, lpj):
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "actualdate >= $1::date AND actualdate <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    if employee:
        args.append(employee)
        clause += f" AND employeeidnumber = ${len(args)}"
    if lpj == "S":
        clause += " AND has_lpj = true"
    elif lpj == "B":
        clause += " AND has_lpj = false"
    return clause, args


def _ca_decorate(r: dict) -> dict:
    d = dict(r)
    d["lpj_label"] = "Sudah Ada LPJ" if r.get("has_lpj") else "Belum ada LPJ"
    return d


async def cashadvance_count(branch, begin, end, employee, lpj) -> int:
    if not await ping_dwh():
        return 0
    clause, args = _ca_where(branch, begin, end, employee, lpj)
    row = await fetch_one_dwh(f"SELECT count(*) n FROM dwh.v_cashadvance_trx WHERE {clause}", *args)
    return int(row["n"]) if row else 0


async def cashadvance_page(branch, begin, end, employee, lpj, page, page_size) -> dict | None:
    if not await ping_dwh():
        return None
    clause, args = _ca_where(branch, begin, end, employee, lpj)
    tot = await fetch_one_dwh(
        f"SELECT count(*) n, COALESCE(SUM(ekuiv),0)::float8 s FROM dwh.v_cashadvance_trx WHERE {clause}", *args
    )
    args_page = args + [page_size, (page - 1) * page_size]
    rows = await fetch_all_dwh(
        f"SELECT {_CA_COLS} FROM dwh.v_cashadvance_trx WHERE {clause} "
        f"ORDER BY actualdate, accountname, transactionitemid LIMIT ${len(args)+1} OFFSET ${len(args)+2}",
        *args_page,
    )
    return {
        "rows": [_ca_decorate(r) for r in rows],
        "total": int(tot["n"]) if tot else 0,
        "total_amount": float(tot["s"]) if tot else 0.0,
        "page": page,
        "page_size": page_size,
    }


async def cashadvance_rows(branch, begin, end, employee, lpj) -> list[dict] | None:
    if not await ping_dwh():
        return None
    clause, args = _ca_where(branch, begin, end, employee, lpj)
    rows = await fetch_all_dwh(
        f"SELECT {_CA_COLS} FROM dwh.v_cashadvance_trx WHERE {clause} "
        f"ORDER BY actualdate, accountname, transactionitemid LIMIT {CAP}",
        *args,
    )
    return [_ca_decorate(r) for r in rows]


# ── Monitoring Uang Muka (outstanding / belum LPJ) ────────────────────────────

_MONITOR_CAP = 5000
_MONITOR_BUCKETS = (
    ("d0_30", "0–30 hari", 0, 30),
    ("d31_60", "31–60 hari", 31, 60),
    ("d60_plus", "> 60 hari", 61, None),
)


def _monitor_bucket(age: int) -> str:
    for key, _label, lo, hi in _MONITOR_BUCKETS:
        if age >= lo and (hi is None or age <= hi):
            return key
    return _MONITOR_BUCKETS[0][0]


def build_monitor(rows: list[dict], as_of: str, branch: str | None, truncated: bool = False) -> dict:
    """Fungsi murni: ringkasan + bucket umur + item dari baris outstanding (tanpa DB).

    `follow_up` = UM dengan umur > 30 hari. Field `inputer` sengaja tidak disertakan.
    """
    items: list[dict] = []
    for r in rows:
        age = max(int(r.get("age_days") or 0), 0)
        ekuiv = float(r.get("ekuiv") or 0)
        items.append({
            "transaction_item_id": r.get("transactionitemid"),
            "transaction_no": r.get("transactionno"),
            "reference_no": r.get("referenceno"),
            "actual_date": r.get("actual_date"),
            "age_days": age,
            "bucket": _monitor_bucket(age),
            "branch_code": r.get("branch_code"),
            "account_no": r.get("accountno"),
            "employee_id": r.get("employee_id"),
            "employee_name": r.get("accountname"),
            "description": r.get("description"),
            "amount": float(r.get("amount") or 0),
            "amount_idr": ekuiv,
            "currency": r.get("currency_name"),
        })
    items.sort(key=lambda i: (i["employee_name"] or "", i["actual_date"] or "", i["transaction_item_id"] or 0))

    total = sum(i["amount_idr"] for i in items)
    buckets = []
    for key, label, _lo, _hi in _MONITOR_BUCKETS:
        sel = [i for i in items if i["bucket"] == key]
        amt = sum(i["amount_idr"] for i in sel)
        buckets.append({
            "key": key, "label": label, "count": len(sel), "amount": amt,
            "percent": round(amt * 100.0 / total, 1) if total else 0.0,
        })
    fu = [i for i in items if i["bucket"] != "d0_30"]
    return {
        "as_of": as_of,
        "branch": branch,
        "summary": {
            "outstanding_count": len(items),
            "outstanding_amount": total,
            "employee_count": len({i["account_no"] for i in items}),
            "follow_up": {
                "count": len(fu),
                "amount": sum(i["amount_idr"] for i in fu),
                "employee_count": len({i["account_no"] for i in fu}),
            },
        },
        "buckets": buckets,
        "items": items,
        "truncated": truncated,
    }


async def cash_advance_monitor(branch: str | None) -> dict | None:
    """UM sudah diserahkan & terotorisasi ('T') tetapi belum di-LPJ. Umur dihitung di SQL (date − date)."""
    if not await ping_dwh():
        return None
    args: list = []
    branch_clause = ""
    if branch:
        args.append(branch)
        branch_clause = " WHERE branch_code = $1"
    # CTE MATERIALIZED: filter `has_lpj = false` (NOT EXISTS) bila di-inline membuat planner
    # salah estimasi (rows=1) → nested loop seq scan `transaction` ±20 dtk. View tanpa filter
    # itu cepat (±250 ms, volume UM kecil), jadi materialisasi dulu lalu saring.
    rows = await fetch_all_dwh(
        "WITH ca AS MATERIALIZED ("
        "SELECT actualdate, transactionitemid, transactionno, referenceno, description, branch_code, "
        "accountno, accountname, employee_id, amount, ekuiv, currency_name, has_lpj, authstatus "
        f"FROM dwh.v_cashadvance_trx{branch_clause}) "
        "SELECT to_char(actualdate,'YYYY-MM-DD') AS actual_date, "
        "GREATEST(CURRENT_DATE - CAST(actualdate AS date), 0) AS age_days, "
        "transactionitemid, transactionno, referenceno, description, branch_code, "
        "accountno, accountname, employee_id, amount, ekuiv, currency_name "
        "FROM ca WHERE has_lpj = false AND authstatus = 'T' "
        f"ORDER BY accountname, actualdate, transactionitemid LIMIT {_MONITOR_CAP + 1}",
        *args,
    )
    truncated = len(rows) > _MONITOR_CAP
    return build_monitor(rows[:_MONITOR_CAP], date.today().isoformat(), branch, truncated)


_REALTYPE = {"R": "Rutin", "N": "Non Rutin"}


async def program_realization(branch, begin, end) -> dict | None:
    """Piutang Realisasi Penyaluran: outstanding = realisasi − dilaporkan (LPJ)."""
    if not await ping_dwh():
        return None
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "realizationdate >= $1::date AND realizationdate <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    rows = await fetch_all_dwh(
        f"SELECT to_char(realizationdate,'YYYY-MM-DD') AS realizationdate, memo_number, "
        f"realization_type, description, amount, report_amount, employee_name, input_user, report_user "
        f"FROM dwh.v_program_realization WHERE {clause} ORDER BY realizationdate, memo_number",
        *args,
    )
    out: list[dict] = []
    tot = {"amount": 0.0, "report_amount": 0.0, "outstanding": 0.0}
    for r in rows:
        rep = r["report_amount"] or 0.0
        outstanding = r["amount"] - rep
        d = dict(r)
        d["report_amount"] = rep
        d["outstanding"] = outstanding
        d["type_label"] = _REALTYPE.get(str(r.get("realization_type") or "").strip(), r.get("realization_type") or "")
        out.append(d)
        tot["amount"] += r["amount"]
        tot["report_amount"] += rep
        tot["outstanding"] += outstanding
    return {"rows": out, "grand_total": tot, "begin": _dmy(begin), "end": _dmy(end), "consolidated": branch is None}


async def realization_memo(branch, begin, end, q) -> dict | None:
    """Laporan Realisasi Project (Memo): ringkasan per memo + outstanding."""
    if not await ping_dwh():
        return None
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "memo_date >= $1::date AND memo_date <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    if q:
        args.append(f"%{q.upper()}%")
        clause += f" AND (upper(memo_number) LIKE ${len(args)} OR upper(memo_subject) LIKE ${len(args)})"
    rows = await fetch_all_dwh(
        f"SELECT to_char(memo_date,'YYYY-MM-DD') AS memo_date, memo_number, memo_subject, "
        f"memo_amount, total_realisasi, total_return, realisasi_count "
        f"FROM dwh.v_realization_memo WHERE {clause} ORDER BY memo_date, memo_number LIMIT {CAP}",
        *args,
    )
    out: list[dict] = []
    tot = {"memo_amount": 0.0, "total_realisasi": 0.0, "total_return": 0.0, "outstanding": 0.0}
    for r in rows:
        outstanding = r["memo_amount"] - r["total_realisasi"]
        d = dict(r)
        d["outstanding"] = outstanding
        out.append(d)
        tot["memo_amount"] += r["memo_amount"]
        tot["total_realisasi"] += r["total_realisasi"]
        tot["total_return"] += r["total_return"]
        tot["outstanding"] += outstanding
    return {"rows": out, "grand_total": tot, "begin": _dmy(begin), "end": _dmy(end), "consolidated": branch is None}


# ── Grup D: List Transaksi UPZ (fLaporanUPZ) ─────────────────────────────────

_UPZ_FILTER = (
    "((has_210302 AND amount_credit <> 0 AND account_code <> '210302') "
    "OR (has_110109 AND amount_debit <> 0 AND transactioncode = 'TI'))"
)


async def upz_trx(branch: str | None, begin: str, end: str) -> dict | None:
    if not await ping_dwh():
        return None
    args: list = [date.fromisoformat(begin), date.fromisoformat(end)]
    clause = "journal_date >= $1::date AND journal_date <= $2::date"
    if branch:
        args.append(branch)
        clause += f" AND branch_code = ${len(args)}"
    sql = f"""
        SELECT account_code, account_name,
               to_char(journal_date,'YYYY-MM-DD') AS journal_date,
               transactionno, transactioncode, trxtypedesc,
               additionaldescription, description, subaccountcode, subaccountname,
               amount_debit, amount_credit
        FROM dwh.v_upz_trx
        WHERE {clause} AND {_UPZ_FILTER}
        ORDER BY account_code, journal_date, transactionno
        LIMIT {CAP + 1}
    """
    rows = await fetch_all_dwh(sql, *args)
    capped = len(rows) > CAP
    rows = rows[:CAP]

    accounts: list[dict] = []
    cur: dict | None = None
    grand = {"debit": 0.0, "credit": 0.0}
    for r in rows:
        if cur is None or cur["account_code"] != r["account_code"]:
            cur = {
                "account_code": r["account_code"],
                "account_name": r["account_name"],
                "total_debit": 0.0,
                "total_credit": 0.0,
                "rows": [],
            }
            accounts.append(cur)
        desc = r["description"] or ""
        if r["additionaldescription"]:
            desc = f"{desc} ({r['additionaldescription']})"
        sub = " - ".join(p for p in [r["subaccountcode"], r["subaccountname"]] if p)
        cur["rows"].append({
            "journal_date": r["journal_date"],
            "transactionno": r["transactionno"],
            "trxtype": r["trxtypedesc"] or r["transactioncode"],
            "description": desc,
            "subaccount": sub,
            "debit": r["amount_debit"],
            "credit": r["amount_credit"],
        })
        cur["total_debit"] += r["amount_debit"]
        cur["total_credit"] += r["amount_credit"]
        grand["debit"] += r["amount_debit"]
        grand["credit"] += r["amount_credit"]
    for a in accounts:
        a["net"] = a["total_debit"] - a["total_credit"]

    return {
        "accounts": accounts,
        "grand_total": grand,
        "begin": _dmy(begin),
        "end": _dmy(end),
        "consolidated": branch is None,
        "capped": capped,
    }
