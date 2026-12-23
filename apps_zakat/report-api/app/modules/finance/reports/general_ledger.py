"""Buku Besar #52 — ringkasan per akun, detail berpaging + saldo berjalan,
dan pembaca baris streaming untuk export (tanpa CAP).

Basis angka = `gl_account_balances()` (#35, sama dengan Trial Balance). Total per
akun SELALU dari agregat, tidak pernah dari menjumlah baris. Urutan baris
deterministik dan sama dengan `_gl_rows_sql`: tanggal jurnal, no. transaksi,
journal_no, journalitem_no, is_mirror.
"""

from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from typing import AsyncIterator

from app.modules.finance.reports import service as _svc
from app.modules.finance.reports.service import (
    ReportValidationError,
    _gl_inst_cte,
    _gl_line_out,
    _gl_lines_sql,
    _gl_parse_dates,
)
from app.shared.db import get_dwh_pool

GL_PAGE_SIZES = (25, 50, 100)
GL_Q_MAX = 100
# Baris per FETCH cursor export: kecil agar tiap perintah jauh di bawah
# command_timeout pool (30 dtk) dan memori tetap rendah.
GL_FETCH_ROWS = 5_000
# work_mem lokal transaksi (bukan global pool): sort ±50 rb baris satu akun /
# seluruh baris export muat di memori, tidak tumpah ke disk (420102: ±3 → ±1,6 dtk).
GL_WORK_MEM = "32MB"

_ORDER_COLS = ("jdate", "transactionno", "journal_no", "journalitem_no", "is_mirror")


def _order(prefix: str = "") -> str:
    return ", ".join(f"{prefix}{c}" for c in _ORDER_COLS)


_ORDER = _order()
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


# ── Validasi parameter ───────────────────────────────────────────────────────


def parse_int(value: str | int | None, name: str, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ReportValidationError(f"Parameter {name} harus bilangan bulat.") from None


def parse_page(page: str | int | None, page_size: str | int | None) -> tuple[int, int]:
    p = parse_int(page, "page", 1)
    ps = parse_int(page_size, "page_size", GL_PAGE_SIZES[0])
    if p < 1:
        raise ReportValidationError("Parameter page minimal 1.")
    if ps not in GL_PAGE_SIZES:
        raise ReportValidationError("Parameter page_size harus 25, 50, atau 100.")
    return p, ps


def parse_month(month: str | None, b: date, e: date) -> tuple[date, date] | None:
    """'YYYY-MM' → (awal bulan, awal bulan berikutnya); harus beririsan [b, e]."""
    if not month:
        return None
    m = _MONTH_RE.match(month.strip())
    if not m:
        raise ReportValidationError("Format bulan tidak valid (YYYY-MM).")
    y, mo = int(m.group(1)), int(m.group(2))
    if not 1 <= mo <= 12:
        raise ReportValidationError("Format bulan tidak valid (YYYY-MM).")
    lo = date(y, mo, 1)
    hi = date(y + 1, 1, 1) if mo == 12 else date(y, mo + 1, 1)
    if hi <= b or lo > e:
        raise ReportValidationError("Bulan di luar periode filter.")
    return lo, hi


def parse_q(q: str | None) -> str | None:
    q = (q or "").strip()
    if not q:
        return None
    if len(q) > GL_Q_MAX:
        raise ReportValidationError(f"Kata kunci pencarian maksimal {GL_Q_MAX} karakter.")
    return q


def _like_pattern(q: str) -> str:
    esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


# ── SQL ──────────────────────────────────────────────────────────────────────


_TEXT_COLS = ("description", "additionaldescription", "subaccountcode", "subaccountname")


def _windowed_cte(branch: str | None, account: str | None, args: list, with_text: bool) -> str:
    """CTE `inst`, `lines`, `w` (+ no. transaksi, saldo normal), `r` (cum = saldo
    berjalan TANPA saldo awal, per akun, atas SELURUH baris [begin, end]).
    args[0] = begin, args[1] = end sudah terisi; menambah bind cabang/akun.
    with_text=False → kolom teks tidak ikut di-sort (lebih ringan); diambil
    belakangan per baris tampil lewat `_TEXT_JOIN`."""
    inst = _gl_inst_cte(args, branch, account)
    text = "".join(f" x.{c}," for c in _TEXT_COLS) if with_text else ""
    lines = _gl_lines_sql("1", "2", True, few_instances=account is not None)
    return f"""
        WITH {inst},
        lines AS ({lines}
        ),
        w AS (
            SELECT x.account_code, CAST(x.journal_date AS DATE) AS jdate,
                   t.transactionno, x.journal_no, x.journalitem_no, x.is_mirror,
                  {text}
                   COALESCE(x.debit, 0) AS debit, COALESCE(x.credit, 0) AS credit,
                   CASE WHEN a.account_type IN ('A', 'X')
                        THEN COALESCE(x.debit, 0) - COALESCE(x.credit, 0)
                        ELSE COALESCE(x.credit, 0) - COALESCE(x.debit, 0) END AS net
            FROM lines x
            JOIN transaction.account a ON a.account_code = x.account_code
            LEFT JOIN transaction.transaction t ON t.journalblockid = x.id_journalblock
        ),
        r AS (
            SELECT w.*,
                   SUM(w.net) OVER (
                       PARTITION BY w.account_code ORDER BY {_ORDER}
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                   ) AS cum
            FROM w
        )"""


def _row_cols(with_text: bool) -> str:
    src = "x" if with_text else "ti"
    text = ", ".join(f"{src}.{c}" for c in _TEXT_COLS)
    return f"""
               x.account_code,
               to_char(x.jdate, 'YYYY-MM-DD') AS journal_date,
               x.transactionno, {text},
               CAST(x.debit AS float8)  AS debit_ekuiv,
               CAST(x.credit AS float8) AS credit_ekuiv,
               CAST(x.cum AS float8)    AS cum,
               CAST(x.cum - x.net AS float8) AS cum_before,
               (x.is_mirror = 1) AS is_mirror,
               a.fl_cpa_accountcode AS lawan_code, acpa.account_name AS lawan_name"""


def _row_joins(with_text: bool) -> str:
    text = "" if with_text else """
        JOIN transaction.journalitem ti
          ON ti.fl_journal = x.journal_no AND ti.journalitem_no = x.journalitem_no"""
    return f"""
        JOIN transaction.account a ON a.account_code = x.account_code
        LEFT JOIN transaction.account acpa ON acpa.account_code = a.fl_cpa_accountcode{text}"""


def detail_sql(
    branch: str | None,
    account: str,
    q: str | None,
    month: tuple[date, date] | None,
    page: int,
    page_size: int,
) -> tuple[str, list]:
    """Satu halaman detail akun. Saldo berjalan dihitung atas SELURUH baris akun
    SEBELUM filter q/month; filter hanya memilih baris tampil. Baris dengan
    rn = cnt dan offset >= cnt dikembalikan sebagai `tail` (halaman kosong di
    luar jangkauan → saldo awal halaman = saldo berjalan baris terakhir)."""
    args: list = [None, None]
    cte = _windowed_cte(branch, account, args, with_text=bool(q))
    conds: list[str] = []
    if q:
        args.append(_like_pattern(q))
        n = len(args)
        conds.append(
            "(" + " OR ".join(
                f"COALESCE(r.{c}, '') ILIKE ${n}"
                for c in ("transactionno", *_TEXT_COLS)
            ) + ")"
        )
    if month:
        args.extend(month)
        conds.append(f"r.jdate >= ${len(args) - 1} AND r.jdate < ${len(args)}")
    where = " AND ".join(conds) if conds else "TRUE"
    args.append((page - 1) * page_size)
    off = len(args)
    args.append(page_size)
    lim = len(args)
    sql = f"""{cte},
        f AS (
            SELECT r.*, ROW_NUMBER() OVER (ORDER BY {_ORDER}) AS rn,
                   COUNT(*) OVER () AS cnt
            FROM r
            WHERE {where}
        )
        SELECT {_row_cols(bool(q))},
               CAST(x.rn AS bigint) AS rn, CAST(x.cnt AS bigint) AS cnt,
               (x.rn <= ${off}) AS tail
        FROM f x {_row_joins(bool(q))}
        WHERE (x.rn > ${off} AND x.rn <= ${off} + ${lim})
           OR (x.rn = x.cnt AND ${off} >= x.cnt)
        ORDER BY x.rn
    """
    return sql, args


def export_rows_sql(branch: str | None, account: str | None) -> tuple[str, list]:
    """Seluruh baris detail (semua akun dalam scope / satu akun), urut
    akun lalu urutan GL. Bind: $1 begin, $2 end, [branch], [account]."""
    args: list = [None, None]
    cte = _windowed_cte(branch, account, args, with_text=True)
    sql = f"""{cte}
        SELECT {_row_cols(True)}
        FROM r x {_row_joins(True)}
        ORDER BY x.account_code, {_order('x.')}
    """
    return sql, args[2:]


async def _set_work_mem(conn) -> None:
    await conn.execute(f"SET LOCAL work_mem = '{GL_WORK_MEM}'")


async def _fetch_tuned(sql: str, *args) -> list[dict]:
    async with get_dwh_pool().acquire() as conn:
        async with conn.transaction(readonly=True):
            await _set_work_mem(conn)
            return [dict(r) for r in await conn.fetch(sql, *args)]


# ── Service ──────────────────────────────────────────────────────────────────


def _row_out(r: dict, opening: float) -> dict:
    out = _gl_line_out(r)
    out["running_balance"] = opening + r["cum"]
    out["is_mirror"] = bool(r["is_mirror"])
    return out


async def gl_summary(
    branch: str | None, begin: str, end: str, include_idle: bool = True
) -> dict | None:
    accounts = await _svc.gl_account_balances(branch, begin, end, None, include_idle)
    if accounts is None:
        return None
    return {
        "begin": begin,
        "end": end,
        "consolidated": branch is None,
        "accounts": accounts,
        "totals": summary_totals(accounts),
    }


def summary_totals(accounts: list[dict]) -> dict:
    return {
        "total_debit": sum(a["total_debit"] for a in accounts),
        "total_credit": sum(a["total_credit"] for a in accounts),
        "row_count": sum(a["row_count"] for a in accounts),
        "account_count": len(accounts),
    }


async def _account_stub(account: str) -> dict | None:
    """Akun detail tanpa saldo & tanpa mutasi → objek nol; None bila bukan akun detail."""
    row = await _svc.fetch_one_dwh(
        "SELECT account_code, account_name, account_type FROM transaction.account "
        "WHERE account_code = $1 AND is_detail = 'T'",
        account,
    )
    if not row:
        return None
    return {
        "account_code": row["account_code"],
        "account_name": row["account_name"],
        "account_type": row["account_type"],
        "opening_balance": 0.0,
        "total_debit": 0.0,
        "total_credit": 0.0,
        "net": 0.0,
        "closing_balance": 0.0,
        "row_count": 0,
    }


async def resolve_account(branch: str | None, b: date, e: date, account: str, last_closed) -> dict:
    accounts = await _svc._gl_balances(branch, b, e, account, last_closed)
    if accounts:
        return accounts[0]
    stub = await _account_stub(account)
    if stub is None:
        raise ReportValidationError("Akun tidak ditemukan atau bukan akun detail.")
    return stub


async def gl_detail(
    branch: str | None,
    begin: str,
    end: str,
    account: str | None,
    page: str | int | None = 1,
    page_size: str | int | None = 25,
    q: str | None = None,
    month: str | None = None,
) -> dict | None:
    b, e = _gl_parse_dates(begin, end)
    account = (account or "").strip()
    if not account:
        raise ReportValidationError("Parameter account wajib diisi.")
    pg, ps = parse_page(page, page_size)
    mon = parse_month(month, b, e)
    qq = parse_q(q)
    if not await _svc.ping_dwh():
        return None
    last_closed = await _svc._last_closed_date()
    sql, args = detail_sql(branch, account, qq, mon, pg, ps)
    args[0], args[1] = b, e
    acc, rows = await asyncio.gather(
        resolve_account(branch, b, e, account, last_closed),
        _fetch_tuned(sql, *args),
    )
    return assemble_detail(acc, rows, pg, ps)


def assemble_detail(acc: dict, rows: list[dict], page: int, page_size: int) -> dict:
    """Fungsi murni: baris SQL halaman → payload detail."""
    opening = acc["opening_balance"]
    shown = [r for r in rows if not r["tail"]]
    total = int(rows[0]["cnt"]) if rows else 0
    if shown:
        page_opening = opening + shown[0]["cum_before"]
    elif rows:  # halaman di luar jangkauan → saldo setelah baris terakhir terfilter
        page_opening = opening + rows[-1]["cum"]
    else:
        page_opening = opening
    return {
        "account": acc,
        "rows": [_row_out(r, opening) for r in shown],
        "page": page,
        "page_size": page_size,
        "total": total,
        "page_opening_balance": page_opening,
    }


# ── Export: sesi snapshot + pembaca streaming ────────────────────────────────


class ExportSession:
    """Satu koneksi + transaksi read-only REPEATABLE READ: ringkasan (agregat) dan
    baris detail dibaca dari snapshot yang SAMA, sehingga Σ row_count / total
    debet-kredit ringkasan pasti cocok dengan isi file walau ada posting baru
    selama export berjalan. Baris dibaca lewat server-side cursor per FETCH
    (command_timeout 30 dtk berlaku per FETCH, bukan untuk seluruh export).

    Pakai: `s = await ExportSession.open(...)`, `s.accounts`, `async for batch in
    s.rows()`, lalu `await s.close()` (idempoten)."""

    def __init__(self, branch, b: date, e: date, account: str | None, fetch_rows: int):
        self.branch, self.b, self.e, self.account = branch, b, e, account
        self.fetch_rows = fetch_rows
        self.accounts: list[dict] = []
        self.rows_read = 0
        self._conn = None
        self._tr = None

    @classmethod
    async def open(
        cls,
        branch: str | None,
        b: date,
        e: date,
        account: str | None,
        fetch_rows: int | None = None,
    ) -> "ExportSession":
        self = cls(branch, b, e, account, fetch_rows or GL_FETCH_ROWS)
        pool = get_dwh_pool()
        self._conn = await pool.acquire()
        try:
            self._tr = self._conn.transaction(isolation="repeatable_read", readonly=True)
            await self._tr.start()
            await _set_work_mem(self._conn)
            self.accounts = await self._balances()
        except BaseException:
            await self.close()
            raise
        return self

    async def _balances(self) -> list[dict]:
        conn = self._conn
        lc = await _last_closed_on(conn)
        sp = _svc._split_range(self.b, self.e, lc)
        journal_from = sp.open_journal[0] if sp.open_journal else self.b
        sql, extra = _svc._gl_balances_sql(self.branch, self.account)
        recs = await conn.fetch(sql, sp.open_db_at, journal_from, self.b, self.e, *extra)
        return _svc._gl_assemble_balances([dict(r) for r in recs], True)

    @property
    def expected_rows(self) -> int:
        return sum(a["row_count"] for a in self.accounts)

    async def rows(self) -> AsyncIterator[list[dict]]:
        """Batch baris: kolom tampilan + account_code/account_name + running_balance
        (= saldo awal akun dari agregat + cum)."""
        by_code = {a["account_code"]: a for a in self.accounts}
        sql, extra = export_rows_sql(self.branch, self.account)
        cur = await self._conn.cursor(sql, self.b, self.e, *extra)
        n = self.fetch_rows
        while True:
            recs = await cur.fetch(n)
            if not recs:
                break
            batch = []
            for rec in recs:
                r = dict(rec)
                acc = by_code.get(r["account_code"]) or {}
                out = _row_out(r, acc.get("opening_balance", 0.0))
                out["account_code"] = r["account_code"]
                out["account_name"] = acc.get("account_name")
                batch.append(out)
            self.rows_read += len(batch)
            yield batch
            if len(recs) < n:
                break

    async def close(self) -> None:
        conn, tr = self._conn, self._tr
        self._conn = self._tr = None
        if conn is None:
            return
        try:
            if tr is not None:
                try:
                    await tr.rollback()
                except Exception:
                    pass
        finally:
            await get_dwh_pool().release(conn)


async def _last_closed_on(conn) -> date | None:
    """Sama dengan service._last_closed_date, tetapi di koneksi snapshot."""
    active = await conn.fetchval(
        "SELECT CAST(MIN(datevalue) AS DATE) FROM transaction.accountingday "
        "WHERE periode_status = 'A'"
    )
    if active:
        return active - timedelta(days=1)
    return await conn.fetchval("SELECT CAST(MAX(datevalue) AS DATE) FROM transaction.dailybalance")
