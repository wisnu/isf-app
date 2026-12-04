"""Fundraising reports service — 8 laporan penghimpunan dari DWH views (portal zakat).

  B1 donor-data         dwh.v_fund_donor
  B2 top-donor          dwh.v_fund_donor_transaction (GROUP BY donor)
  B3 donor-transaction  dwh.v_fund_donor_transaction (+ ringkasan Rutin / Non Rutin)
  B4 collection-target  dwh.v_fund_collection_target + dwh.v_fund_collection_by_product
  B5 hc-upload          dwh.v_hc_batch_item + dwh.v_hc_passed_report (4 daftar)
  B6 hc-recap           dwh.v_hc_batch_item (SUM per donor)
  B7 marketer-data      dwh.v_fund_marketer
  B8 marketer-target    dwh.v_fund_marketer_target

Keputusan (docs/todos/2026-12-04-009-fund-collection-target-reports/README.md):
  - Q3: laporan transaksi HANYA authstatus='T' (filter di service; view menyimpan kolom authstatus).
        B2/B3 jumlah `amount` mentah (paritas legacy); B4/B8 `signed_amount`.
  - Q2: realisasi B4 per tahun target (year(actualdate) = year).
  - Q4: filter wajib (rentang tanggal <= 366 hari utk B2/B3/B6), CAP ekspor 100.000 baris.
  - Q7: B7 menerapkan filter join_date (fund.marketer.joindate).
  - Q8: scope cabang via `branch` (di-resolve BFF; user single terkunci). Target B4 global; realisasi mengikuti cabang.
  - Q9: top-donor `limit` opsional 1–1000.

Semua nilai user lewat bind parameter ($n); tidak ada interpolasi string dari input.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.shared.db import fetch_all_dwh, fetch_one_dwh, ping_dwh

CAP = 100_000
MAX_RANGE_DAYS = 366
POSTED = "T"  # transaction.authstatus terposting (Q3)

DONOR_TYPES = {"I", "C"}
MARKETER_TYPES = {"I", "E"}
MARKETER_TYPE_LABEL = {"I": "Internal", "E": "Eksternal"}
HC_TABS = ("donation_rows", "new_donors", "resigned_donors", "not_yet_si")

_AMOUNT_KEYS = ("amount_zakat", "amount_infaq", "amount_anak_asuh", "amount_anak_yatim", "amount_wakaf", "amount_qurban")
_COMMIT_KEYS = ("commitment_zakat", "commitment_infaq", "commitment_anak_asuh", "commitment_anak_yatim", "commitment_wakaf", "commitment_qurban")


class ReportParamError(ValueError):
    """Parameter laporan tidak valid → 422 VALIDATION_ERROR (pesan aman untuk client)."""


class ReportNotFound(LookupError):
    """Data acuan tidak ada → 404 NOT_FOUND."""


class ReportTooLarge(Exception):
    """Hasil ekspor melebihi CAP → 422 REPORT_TOO_LARGE."""

    def __init__(self, total: int):
        super().__init__(f"Hasil {total:,} baris melebihi batas {CAP:,}. Persempit rentang tanggal atau filter.")
        self.total = total


# ── validasi ─────────────────────────────────────────────────────────────────

def validate_range(date_from: date, date_to: date, *, max_days: int | None = MAX_RANGE_DAYS) -> None:
    if date_from > date_to:
        raise ReportParamError("Tanggal awal tidak boleh lebih besar dari tanggal akhir")
    if max_days is not None and (date_to - date_from).days + 1 > max_days:
        raise ReportParamError(f"Rentang tanggal maksimal {max_days} hari")


def validate_optional_range(date_from: date | None, date_to: date | None) -> None:
    if (date_from is None) != (date_to is None):
        raise ReportParamError("Tanggal gabung dari dan sampai harus diisi berpasangan")
    if date_from is not None and date_to is not None:
        validate_range(date_from, date_to, max_days=None)


def validate_choice(value: str | None, allowed: set[str], label: str, *, required: bool = False) -> str | None:
    v = (value or "").strip().upper()
    if not v:
        if required:
            raise ReportParamError(f"{label} wajib diisi")
        return None
    if v not in allowed:
        raise ReportParamError(f"{label} tidak valid (pilihan: {', '.join(sorted(allowed))})")
    return v


def validate_year(year: int) -> None:
    if not 2000 <= year <= 2100:
        raise ReportParamError("Tahun harus antara 2000 dan 2100")


# ── util ─────────────────────────────────────────────────────────────────────

def _num(v: Any) -> float:
    if v is None:
        return 0.0
    return float(v) if isinstance(v, Decimal) else float(v)


def _like_escape(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class _Where:
    """Pembangun klausa WHERE dengan placeholder berurutan ($1..$n) — semua nilai lewat bind."""

    def __init__(self) -> None:
        self.args: list[Any] = []
        self.parts: list[str] = []

    def add(self, template: str, *values: Any) -> None:
        """template memakai `{}` untuk tiap nilai, mis. 'branch_code = {}'."""
        holders = []
        for v in values:
            self.args.append(v)
            holders.append(f"${len(self.args)}")
        self.parts.append(template.format(*holders))

    def raw(self, clause: str) -> None:
        self.parts.append(clause)

    @property
    def sql(self) -> str:
        return " AND ".join(self.parts) if self.parts else "TRUE"

    def next_ph(self) -> str:
        return f"${len(self.args) + 1}"


def _tx_where(date_from: date, date_to: date, branch: str | None) -> _Where:
    """Filter umum transaksi donor: authstatus 'T', rentang tanggal inklusif, bukan donor default, cabang donor."""
    w = _Where()
    w.add("authstatus = {}", POSTED)
    w.add("actual_date >= CAST({} AS DATE)", date_from)
    w.add("actual_date < CAST({} AS DATE) + INTERVAL '1 day'", date_to)
    w.raw("NOT is_default_donor")
    if branch:
        w.add("branch_code = {}", branch)
    return w


async def _count(query: str, *args: Any) -> int:
    row = await fetch_one_dwh(query, *args)
    return int(row["n"]) if row else 0


def _page_meta(rows: list[dict], total: int, page: int, page_size: int, **extra: Any) -> dict:
    return {"rows": rows, "total": total, "capped": total > CAP, "page": page, "page_size": page_size, **extra}


# ── B1. Data Donatur ─────────────────────────────────────────────────────────

_DONOR_SELECT = """
  donor_no, donor_type, donor_type_label, work_identity_number, donor_name,
  address_street, address_kelurahan, address_kecamatan, address_city,
  phone_number, mobile_phone, fax, email,
  gender_label AS gender,
  CAST(join_date AS VARCHAR) AS join_date,
  marital_label AS marital_state,
  birth_place,
  CAST(birth_date AS VARCHAR) AS birth_date,
  npwp, npwz,
  donor_group_label AS donor_group,
  status_label AS status,
  is_internal_employee_label AS is_internal_employee,
  work_area_initial_name, work_area_name, work_unit, work_business_area, work_position,
  field_of_work_name,
  economic_sector_label AS economic_sector,
  corporate_name, job_position, office_address, office_kelurahan, office_kecamatan, office_city,
  office_phone_number
"""


def _donor_where(donor_type: str | None, jf: date | None, jt: date | None, branch: str | None) -> _Where:
    w = _Where()
    w.raw("NOT is_default_donor")
    if donor_type:
        w.add("donor_type = {}", donor_type)
    if jf is not None and jt is not None:
        w.add("join_date >= CAST({} AS DATE)", jf)
        w.add("join_date <= CAST({} AS DATE)", jt)
    if branch:
        w.add("branch_code = {}", branch)
    return w


async def donor_data_count(donor_type=None, jf=None, jt=None, branch=None) -> int:
    w = _donor_where(donor_type, jf, jt, branch)
    return await _count(f"SELECT count(*) AS n FROM dwh.v_fund_donor WHERE {w.sql}", *w.args)


async def donor_data_rows(donor_type=None, jf=None, jt=None, branch=None, *, limit: int = CAP) -> list[dict]:
    w = _donor_where(donor_type, jf, jt, branch)
    return await fetch_all_dwh(
        f"SELECT {_DONOR_SELECT} FROM dwh.v_fund_donor WHERE {w.sql} "
        f"ORDER BY donor_name, donor_id LIMIT {int(limit)}",
        *w.args,
    )


async def donor_data_page(donor_type, jf, jt, page, page_size, branch=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await donor_data_count(donor_type, jf, jt, branch)
    w = _donor_where(donor_type, jf, jt, branch)
    ph_l, ph_o = f"${len(w.args) + 1}", f"${len(w.args) + 2}"
    rows = await fetch_all_dwh(
        f"SELECT {_DONOR_SELECT} FROM dwh.v_fund_donor WHERE {w.sql} "
        f"ORDER BY donor_name, donor_id LIMIT {ph_l} OFFSET {ph_o}",
        *w.args, page_size, (page - 1) * page_size,
    )
    return _page_meta(rows, total, page, page_size)


# ── B2. Top Donatur ──────────────────────────────────────────────────────────

_DONOR_TYPE_LABEL = {"I": "Donatur Individu", "C": "Donatur Korporat"}


def _with_type_label(rows: list[dict]) -> list[dict]:
    for r in rows:
        r["donor_type_label"] = _DONOR_TYPE_LABEL.get(r.get("donor_type"), r.get("donor_type"))
    return rows


def _top_donor_cte(w: _Where) -> str:
    return (
        "WITH agg AS ("
        " SELECT donor_id, donor_no, donor_name, donor_type, work_identity_number, SUM(amount) AS total_donation"
        f" FROM dwh.v_fund_donor_transaction WHERE {w.sql}"
        " GROUP BY donor_id, donor_no, donor_name, donor_type, work_identity_number"
        "), ranked AS ("
        " SELECT CAST(ROW_NUMBER() OVER (ORDER BY total_donation DESC, donor_no) AS INTEGER) AS rank,"
        " donor_no, donor_name, donor_type, work_identity_number, total_donation FROM agg)"
    )


async def top_donor_count(date_from: date, date_to: date, branch=None, limit: int | None = None) -> int:
    w = _tx_where(date_from, date_to, branch)
    n = await _count(f"{_top_donor_cte(w)} SELECT count(*) AS n FROM ranked", *w.args)
    return min(n, limit) if limit else n


async def top_donor_rows(date_from: date, date_to: date, branch=None, limit: int | None = None,
                         *, row_limit: int = CAP) -> list[dict]:
    w = _tx_where(date_from, date_to, branch)
    args = list(w.args)
    cond = ""
    if limit:
        args.append(limit)
        cond = f" WHERE rank <= ${len(args)}"
    rows = await fetch_all_dwh(
        f"{_top_donor_cte(w)} SELECT rank, donor_no, donor_name, donor_type, work_identity_number, total_donation"
        f" FROM ranked{cond} ORDER BY rank LIMIT {int(row_limit)}",
        *args,
    )
    return _with_type_label(rows)


async def top_donor_page(date_from, date_to, page, page_size, branch=None, limit=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await top_donor_count(date_from, date_to, branch, limit)
    w = _tx_where(date_from, date_to, branch)
    args = list(w.args)
    cond = ""
    if limit:
        args.append(limit)
        cond = f" WHERE rank <= ${len(args)}"
    args += [page_size, (page - 1) * page_size]
    rows = await fetch_all_dwh(
        f"{_top_donor_cte(w)} SELECT rank, donor_no, donor_name, donor_type, work_identity_number, total_donation"
        f" FROM ranked{cond} ORDER BY rank LIMIT ${len(args) - 1} OFFSET ${len(args)}",
        *args,
    )
    return _page_meta(_with_type_label(rows), total, page, page_size)


# ── B3. Transaksi Per Donatur ────────────────────────────────────────────────

_DONOR_TX_SELECT = """
  donor_no, donor_name, work_identity_number,
  CAST(CAST(actual_date AS DATE) AS VARCHAR) AS transaction_date,
  amount, account_name,
  CASE WHEN donor_group = 'R' THEN 'Rutin' ELSE 'Non Rutin' END AS donor_kind
"""


def _donor_tx_where(date_from, date_to, donor_id, branch) -> _Where:
    w = _tx_where(date_from, date_to, branch)
    if donor_id:
        w.add("donor_id = {}", donor_id)
    return w


async def donor_transaction_count(date_from, date_to, donor_id=None, branch=None) -> int:
    w = _donor_tx_where(date_from, date_to, donor_id, branch)
    return await _count(f"SELECT count(*) AS n FROM dwh.v_fund_donor_transaction WHERE {w.sql}", *w.args)


async def donor_transaction_summary(date_from, date_to, donor_id=None, branch=None) -> dict:
    w = _donor_tx_where(date_from, date_to, donor_id, branch)
    row = await fetch_one_dwh(
        "SELECT COALESCE(SUM(amount) FILTER (WHERE donor_group = 'R'), 0) AS total_routine,"
        " COALESCE(SUM(amount) FILTER (WHERE donor_group IS DISTINCT FROM 'R'), 0) AS total_non_routine,"
        " COALESCE(SUM(amount), 0) AS total"
        f" FROM dwh.v_fund_donor_transaction WHERE {w.sql}",
        *w.args,
    )
    row = row or {}
    return {k: _num(row.get(k)) for k in ("total_routine", "total_non_routine", "total")}


async def donor_transaction_rows(date_from, date_to, donor_id=None, branch=None, *, limit: int = CAP) -> list[dict]:
    w = _donor_tx_where(date_from, date_to, donor_id, branch)
    return await fetch_all_dwh(
        f"SELECT {_DONOR_TX_SELECT} FROM dwh.v_fund_donor_transaction WHERE {w.sql} "
        f"ORDER BY donor_no, actual_date, transaction_item_id LIMIT {int(limit)}",
        *w.args,
    )


async def donor_transaction_page(date_from, date_to, donor_id, page, page_size, branch=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await donor_transaction_count(date_from, date_to, donor_id, branch)
    summary = await donor_transaction_summary(date_from, date_to, donor_id, branch)
    w = _donor_tx_where(date_from, date_to, donor_id, branch)
    rows = await fetch_all_dwh(
        f"SELECT {_DONOR_TX_SELECT} FROM dwh.v_fund_donor_transaction WHERE {w.sql} "
        f"ORDER BY donor_no, actual_date, transaction_item_id "
        f"LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}",
        *w.args, page_size, (page - 1) * page_size,
    )
    return _page_meta(rows, total, page, page_size, summary=summary)


# ── B4. Target Penghimpunan ──────────────────────────────────────────────────

async def collection_target_data(year: int, branch: str | None = None) -> dict | None:
    """Semua baris (jumlah produk kecil) + ringkasan. Realisasi per tahun target (Q2), authstatus 'T' (Q3),
    mengikuti cabang; target global (Q8)."""
    if not await ping_dwh():
        return None
    period = await fetch_one_dwh(
        "SELECT period_id, period_year, period_code FROM dwh.v_fund_collection_target "
        "WHERE period_year = $1 ORDER BY period_id LIMIT 1",
        year,
    )
    if not period:
        raise ReportNotFound(f"Belum ada data target penghimpunan untuk tahun {year}")
    targets = await fetch_all_dwh(
        "SELECT product_id, product_name, target_amount FROM dwh.v_fund_collection_target "
        "WHERE period_id = $1 ORDER BY product_name, product_id",
        period["period_id"],
    )
    w = _Where()
    w.add("year = {}", year)
    w.add("authstatus = {}", POSTED)
    if branch:
        w.add("branch_code = {}", branch)
    real = await fetch_all_dwh(
        "SELECT product_id, SUM(signed_amount) AS realization_amount "
        f"FROM dwh.v_fund_collection_by_product WHERE {w.sql} GROUP BY product_id",
        *w.args,
    )
    real_by_product = {r["product_id"]: _num(r["realization_amount"]) for r in real}
    rows: list[dict] = []
    for t in targets:
        target = _num(t["target_amount"])
        realization = real_by_product.get(t["product_id"], 0.0)
        rows.append({
            "product_id": t["product_id"],
            "product_name": t["product_name"],
            "target_amount": target,
            "realization_amount": realization,
            "achievement_percent": round(realization / target * 100, 2) if target > 0 else None,
        })
    total_target = sum(r["target_amount"] for r in rows)
    total_real = sum(r["realization_amount"] for r in rows)
    return {
        "year": year,
        "period_code": period["period_code"],
        "rows": rows,
        "total": len(rows),
        "summary": {
            "total_target": total_target,
            "total_realization": total_real,
            "achievement_percent": round(total_real / total_target * 100, 2) if total_target > 0 else None,
        },
    }


# ── B5. Upload Data Human Capital (4 daftar) ─────────────────────────────────

_DONATION_COLS = "donor_no, employee_number, donor_name, " + ", ".join(_AMOUNT_KEYS)


def _hc_where(batch_id: int, branch: str | None, extra: str | None = None) -> _Where:
    w = _Where()
    w.add("batch_id = {}", batch_id)
    if branch:
        w.add("branch_code = {}", branch)
    if extra:
        w.raw(extra)
    return w


_HC_LISTS: dict[str, tuple[str, str, str | None, str]] = {
    # tab: (view, select, extra where, order by)
    "donation_rows": ("dwh.v_hc_batch_item", _DONATION_COLS, None, "donor_no, batch_item_id"),
    "new_donors": ("dwh.v_hc_batch_item", "DISTINCT ON (donor_no) donor_no, employee_number, donor_name",
                   "is_create_employee_data = 'T'", "donor_no, batch_item_id"),
    "resigned_donors": ("dwh.v_hc_batch_item", "DISTINCT ON (donor_no) donor_no, employee_number, donor_name",
                        "(" + " OR ".join(f"{k} < 0" for k in _AMOUNT_KEYS) + ")", "donor_no, batch_item_id"),
    "not_yet_si": ("dwh.v_hc_passed_report",
                   "donor_no, work_identity_number, donor_name, " + ", ".join(_COMMIT_KEYS),
                   None, "donor_no, report_id"),
}


async def hc_batch_header(batch_id: int) -> dict:
    row = await fetch_one_dwh(
        "SELECT batchid AS batch_id, batchperioddesc AS batch_period_desc, "
        "CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS batch_date "
        "FROM transaction.humancapitalbatch WHERE batchid = $1",
        batch_id,
    )
    if not row:
        raise ReportNotFound("Batch upload Human Capital tidak ditemukan")
    return row


async def hc_list_count(tab: str, batch_id: int, branch: str | None = None) -> int:
    view, _sel, extra, _order = _HC_LISTS[tab]
    w = _hc_where(batch_id, branch, extra)
    if tab in ("new_donors", "resigned_donors"):
        return await _count(f"SELECT count(DISTINCT donor_no) AS n FROM {view} WHERE {w.sql}", *w.args)
    return await _count(f"SELECT count(*) AS n FROM {view} WHERE {w.sql}", *w.args)


async def hc_list_rows(tab: str, batch_id: int, branch: str | None = None, *,
                       limit: int = CAP, offset: int = 0) -> list[dict]:
    view, sel, extra, order = _HC_LISTS[tab]
    w = _hc_where(batch_id, branch, extra)
    if tab in ("new_donors", "resigned_donors"):
        # DISTINCT ON harus diurutkan oleh kolom distinct lebih dulu; bungkus agar urutan akhir = donor_no.
        sql = (f"SELECT * FROM (SELECT {sel} FROM {view} WHERE {w.sql} ORDER BY {order}) d "
               f"ORDER BY donor_no LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}")
    else:
        sql = (f"SELECT {sel} FROM {view} WHERE {w.sql} ORDER BY {order} "
               f"LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}")
    return await fetch_all_dwh(sql, *w.args, int(limit), int(offset))


async def hc_donation_summary(batch_id: int, branch: str | None = None) -> dict:
    w = _hc_where(batch_id, branch)
    cols = ", ".join(f"COALESCE(SUM({k}), 0) AS {k}" for k in _AMOUNT_KEYS)
    row = await fetch_one_dwh(f"SELECT {cols} FROM dwh.v_hc_batch_item WHERE {w.sql}", *w.args) or {}
    out = {k: _num(row.get(k)) for k in _AMOUNT_KEYS}
    out["total"] = sum(out.values())
    return out


async def hc_upload_page(batch_id: int, page: int, page_size: int, branch=None, tab: str | None = None) -> dict | None:
    """Tanpa `tab`: keempat daftar (halaman `page`, ukuran `page_size`) + hitungan. Dengan `tab`: hanya daftar itu."""
    if not await ping_dwh():
        return None
    header = await hc_batch_header(batch_id)
    tabs = (tab,) if tab else HC_TABS
    out: dict[str, Any] = {"batch": header, "page": page, "page_size": page_size, "tab": tab}
    for t in HC_TABS:
        out[t] = None
    for t in tabs:
        total = await hc_list_count(t, batch_id, branch)
        rows = await hc_list_rows(t, batch_id, branch, limit=page_size, offset=(page - 1) * page_size)
        out[t] = {"rows": rows, "total": total}
    out["summary"] = await hc_donation_summary(batch_id, branch) if (not tab or tab == "donation_rows") else None
    return out


# ── B6. Rekap Data Human Capital ─────────────────────────────────────────────

def _recap_where(date_from: date, date_to: date, branch: str | None) -> _Where:
    w = _Where()
    w.add("batch_date >= CAST({} AS DATE)", date_from)
    w.add("batch_date < CAST({} AS DATE) + INTERVAL '1 day'", date_to)  # batas akhir inklusif (aman utk timestamp)
    if branch:
        w.add("branch_code = {}", branch)
    return w


_RECAP_GROUP = "donor_id, donor_no, donor_name, employee_number"
_RECAP_SELECT = (
    "donor_no, employee_number, donor_name, "
    + ", ".join(f"SUM({k}) AS {k}" for k in _AMOUNT_KEYS)
)


async def hc_recap_count(date_from, date_to, branch=None) -> int:
    w = _recap_where(date_from, date_to, branch)
    return await _count(
        f"SELECT count(*) AS n FROM (SELECT 1 FROM dwh.v_hc_batch_item WHERE {w.sql} GROUP BY {_RECAP_GROUP}) g",
        *w.args,
    )


async def hc_recap_summary(date_from, date_to, branch=None) -> dict:
    w = _recap_where(date_from, date_to, branch)
    cols = ", ".join(f"COALESCE(SUM({k}), 0) AS {k}" for k in _AMOUNT_KEYS)
    row = await fetch_one_dwh(f"SELECT {cols} FROM dwh.v_hc_batch_item WHERE {w.sql}", *w.args) or {}
    out = {k: _num(row.get(k)) for k in _AMOUNT_KEYS}
    out["total"] = sum(out.values())
    return out


async def hc_recap_rows(date_from, date_to, branch=None, *, limit: int = CAP, offset: int = 0) -> list[dict]:
    w = _recap_where(date_from, date_to, branch)
    return await fetch_all_dwh(
        f"SELECT {_RECAP_SELECT} FROM dwh.v_hc_batch_item WHERE {w.sql} GROUP BY {_RECAP_GROUP} "
        f"ORDER BY donor_no, employee_number LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}",
        *w.args, int(limit), int(offset),
    )


async def hc_recap_page(date_from, date_to, page, page_size, branch=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await hc_recap_count(date_from, date_to, branch)
    summary = await hc_recap_summary(date_from, date_to, branch)
    rows = await hc_recap_rows(date_from, date_to, branch, limit=page_size, offset=(page - 1) * page_size)
    return _page_meta(rows, total, page, page_size, summary=summary)


# ── B7. Data Marketer (ZIS Account Manager) ──────────────────────────────────

def _marketer_where(marketer_type: str, jf: date | None, jt: date | None, branch: str | None) -> _Where:
    w = _Where()
    w.add("marketer_type = {}", marketer_type)
    if jf is not None and jt is not None:
        w.add("join_date >= CAST({} AS DATE)", jf)
        w.add("join_date <= CAST({} AS DATE)", jt)
    if branch:
        w.add("branch_code = {}", branch)
    return w


async def marketer_data_count(marketer_type, jf=None, jt=None, branch=None) -> int:
    w = _marketer_where(marketer_type, jf, jt, branch)
    return await _count(f"SELECT count(*) AS n FROM dwh.v_fund_marketer WHERE {w.sql}", *w.args)


async def marketer_data_rows(marketer_type, jf=None, jt=None, branch=None, *, limit: int = CAP, offset: int = 0) -> list[dict]:
    w = _marketer_where(marketer_type, jf, jt, branch)
    return await fetch_all_dwh(
        "SELECT marketer_code, marketer_name, marketer_address FROM dwh.v_fund_marketer "
        f"WHERE {w.sql} ORDER BY marketer_code, marketer_id LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}",
        *w.args, int(limit), int(offset),
    )


async def marketer_data_page(marketer_type, jf, jt, page, page_size, branch=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await marketer_data_count(marketer_type, jf, jt, branch)
    rows = await marketer_data_rows(marketer_type, jf, jt, branch, limit=page_size, offset=(page - 1) * page_size)
    return _page_meta(rows, total, page, page_size)


# ── B8. Target ZIS Account Manager ───────────────────────────────────────────

def _marketer_target_where(year: int, branch: str | None) -> _Where:
    w = _Where()
    w.add("year = {}", year)
    if branch:
        w.add("branch_code = {}", branch)
    return w


_MT_SELECT = (
    "marketer_name, marketer_type, "
    "CASE marketer_type WHEN 'I' THEN 'Internal' WHEN 'E' THEN 'Eksternal' ELSE marketer_type END AS marketer_type_label, "
    "target_amount, realization_amount"
)
_MT_ORDER = "marketer_type DESC, marketer_name ASC, marketer_id"


async def marketer_target_count(year, branch=None) -> int:
    w = _marketer_target_where(year, branch)
    return await _count(f"SELECT count(*) AS n FROM dwh.v_fund_marketer_target WHERE {w.sql}", *w.args)


async def marketer_target_summary(year, branch=None) -> dict:
    w = _marketer_target_where(year, branch)
    row = await fetch_one_dwh(
        "SELECT COALESCE(SUM(target_amount), 0) AS total_target, COALESCE(SUM(realization_amount), 0) AS total_realization "
        f"FROM dwh.v_fund_marketer_target WHERE {w.sql}",
        *w.args,
    ) or {}
    return {"total_target": _num(row.get("total_target")), "total_realization": _num(row.get("total_realization"))}


async def marketer_target_rows(year, branch=None, *, limit: int = CAP, offset: int = 0) -> list[dict]:
    w = _marketer_target_where(year, branch)
    return await fetch_all_dwh(
        f"SELECT {_MT_SELECT} FROM dwh.v_fund_marketer_target WHERE {w.sql} ORDER BY {_MT_ORDER} "
        f"LIMIT ${len(w.args) + 1} OFFSET ${len(w.args) + 2}",
        *w.args, int(limit), int(offset),
    )


async def marketer_target_page(year, page, page_size, branch=None) -> dict | None:
    if not await ping_dwh():
        return None
    total = await marketer_target_count(year, branch)
    summary = await marketer_target_summary(year, branch)
    rows = await marketer_target_rows(year, branch, limit=page_size, offset=(page - 1) * page_size)
    return _page_meta(rows, total, page, page_size, year=year, summary=summary)


# ── Lookup ───────────────────────────────────────────────────────────────────

async def lookup_donors(q: str, branch: str | None = None) -> list[dict]:
    """Cari donatur (nama/nomor) — min 2 karakter, maks 20, ter-scope cabang, tanpa donor default."""
    term = q.strip()
    if len(term) < 2:
        raise ReportParamError("Kata kunci minimal 2 karakter")
    w = _Where()
    w.raw("NOT is_default_donor")
    w.args.append(f"%{_like_escape(term)}%")
    w.raw(f"(donor_name ILIKE ${len(w.args)} OR donor_no ILIKE ${len(w.args)})")
    if branch:
        w.add("branch_code = {}", branch)
    return await fetch_all_dwh(
        f"SELECT donor_id, donor_no, donor_name FROM dwh.v_fund_donor WHERE {w.sql} "
        "ORDER BY donor_name, donor_id LIMIT 20",
        *w.args,
    )


async def lookup_hc_batches() -> list[dict] | None:
    if not await ping_dwh():
        return None
    return await fetch_all_dwh(
        "SELECT batchid AS batch_id, batchperioddesc AS batch_period_desc, "
        "CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS batch_date "
        "FROM transaction.humancapitalbatch ORDER BY transactiondate DESC, batchid DESC LIMIT 200"
    )
