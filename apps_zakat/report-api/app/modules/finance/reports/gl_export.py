"""Export Buku Besar #52 — xlsx (openpyxl write_only, ke file sementara) & CSV.

Writer bersifat sinkron dan dipanggil batch demi batch lewat `asyncio.to_thread`
oleh router, sehingga event loop tidak terblok. Tidak ada CAP: bila jumlah baris
melebihi `sheet_rows`, baris berlanjut di sheet berikutnya (`Detail (2)`, …).
Semua teks lewat `safe_cell` (formula injection, B16).
"""

from __future__ import annotations

import csv
import io
import os
import re
import tempfile
from datetime import date, datetime
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

# Batas baris DATA per sheet (Excel maks 1.048.576 baris termasuk header).
GL_SHEET_ROWS = 1_000_000

_MONEY_FMT = "#,##0.00"
_DATE_FMT = "DD-MM-YYYY"
_INT_FMT = "#,##0"

FLAT_HEADERS: list[tuple[str, int]] = [
    ("Kode Akun", 11),
    ("Nama Akun", 32),
    ("Tanggal", 12),
    ("No. Transaksi", 26),
    ("Keterangan", 48),
    ("Sub Akun", 30),
    ("Lawan", 30),
    ("Debet", 18),
    ("Kredit", 18),
    ("Saldo Berjalan", 20),
]

_BLOCK_HEADERS: list[tuple[str, int]] = [
    ("Tanggal", 12),
    ("No. Transaksi", 26),
    ("Keterangan", 48),
    ("Sub Akun", 30),
    ("Lawan", 30),
    ("Debet", 18),
    ("Kredit", 18),
    ("Saldo", 20),
]

_SUMMARY_HEADERS: list[tuple[str, int]] = [
    ("Kode Akun", 11),
    ("Nama Akun", 40),
    ("Tipe", 6),
    ("Saldo Awal", 20),
    ("Debet", 20),
    ("Kredit", 20),
    ("Mutasi Bersih", 20),
    ("Saldo Akhir", 20),
    ("Jumlah Baris", 14),
]

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.]+")


def _dmy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


def gl_filename(
    branch: str | None, begin: str, end: str, account: str | None, ext: str, summary: bool = False
) -> str:
    """bukubesar-<cabang|KONSOLIDASI>-<YYYYMMDD>-<YYYYMMDD>[-<akun>][-ringkasan].<ext>"""
    parts = [
        "bukubesar",
        _SAFE_NAME.sub("", branch) if branch else "KONSOLIDASI",
        begin.replace("-", ""),
        end.replace("-", ""),
    ]
    if account:
        parts.append(_SAFE_NAME.sub("", account))
    if summary:
        parts.append("ringkasan")
    return "-".join(p for p in parts if p) + f".{ext}"


def _iso_to_date(iso: str | None) -> date | None:
    return date.fromisoformat(iso) if iso else None


class GlXlsxWriter:
    """mode: 'summary' (sheet Ringkasan), 'flat' (Ringkasan + Detail datar),
    'block' (format buku besar satu akun)."""

    def __init__(
        self,
        mode: str,
        accounts: list[dict],
        branch_label: str,
        begin: str,
        end: str,
        printed_at: datetime | None = None,
        sheet_rows: int = GL_SHEET_ROWS,
    ):
        if mode not in ("summary", "flat", "block"):
            raise ValueError(mode)
        self.mode = mode
        self.accounts = accounts
        self.branch_label = branch_label
        self.period = f"{_dmy(begin)} s/d {_dmy(end)}"
        self.printed = (printed_at or datetime.now()).strftime("%d-%m-%Y %H:%M:%S")
        self.sheet_rows = sheet_rows
        self.expected_rows = sum(a["row_count"] for a in accounts)
        self.rows_written = 0
        self.sheet_names: list[str] = []
        self._wb = Workbook(write_only=True)
        self._ws = None
        self._in_sheet = 0
        self._sheet_no = 0
        self._header_row = 1
        self._styles: dict[tuple, Any] = {}

    # ── util sel ────────────────────────────────────────────────────────────
    def _style(self, bold: bool, fmt: str | None, header: bool):
        """StyleArray per kombinasi gaya, didaftarkan sekali per workbook.
        Mengisi font/format per sel memicu lookup gaya yang mahal (±3x lebih
        lambat untuk ratusan ribu baris); salinan StyleArray jauh lebih murah."""
        key = (bold, fmt, header)
        sa = self._styles.get(key)
        if sa is None:
            proto = Cell(self._ws, row=1, column=1)
            if header:
                proto.font = Font(bold=True, color="FFFF00")
                proto.fill = PatternFill(start_color="0000FF", end_color="0000FF", fill_type="solid")
            elif bold:
                proto.font = Font(bold=True)
            if fmt:
                proto.number_format = fmt
            sa = self._styles[key] = proto._style
        return sa

    def _c(self, value: Any, *, bold=False, fmt: str | None = None, header=False):
        if not (bold or fmt or header):
            return safe_cell(value)
        return Cell(
            self._ws, row=1, column=1, value=safe_cell(value),
            style_array=self._style(bold, fmt, header),
        )

    def _money(self, v, bold=False):
        return self._c(float(v or 0), bold=bold, fmt=_MONEY_FMT)

    def _new_sheet(self, title: str, widths: list[int], freeze: str | None = None):
        self._ws = self._wb.create_sheet(title=title)
        self.sheet_names.append(title)
        for i, w in enumerate(widths, 1):
            self._ws.column_dimensions[get_column_letter(i)].width = w
        if freeze:
            self._ws.freeze_panes = freeze
        return self._ws

    def _head(self, lines: list[tuple[str, Any]]):
        for label, value in lines:
            self._ws.append([self._c(label, bold=True), self._c(value)])

    # ── Ringkasan ───────────────────────────────────────────────────────────
    def _write_summary(self):
        n_head = 6
        self._new_sheet("Ringkasan", [w for _, w in _SUMMARY_HEADERS], freeze=f"A{n_head + 3}")
        self._head([
            ("BUKU BESAR — RINGKASAN PER AKUN", ""),
            ("Cabang", self.branch_label),
            ("Periode", self.period),
            ("Waktu Cetak", self.printed),
            ("Jumlah Akun", len(self.accounts)),
            ("Jumlah Baris Transaksi", self.expected_rows),
        ])
        self._ws.append([])
        self._ws.append([self._c(h, header=True) for h, _ in _SUMMARY_HEADERS])
        td = tc = 0.0
        for a in self.accounts:
            td += a["total_debit"]
            tc += a["total_credit"]
            self._ws.append([
                safe_cell(a["account_code"]), safe_cell(a["account_name"]),
                safe_cell(a["account_type"]),
                self._money(a["opening_balance"]), self._money(a["total_debit"]),
                self._money(a["total_credit"]), self._money(a["net"]),
                self._money(a["closing_balance"]), self._c(a["row_count"], fmt=_INT_FMT),
            ])
        self._ws.append([
            self._c("TOTAL", bold=True), None, None, None,
            self._money(td, True), self._money(tc, True), None, None,
            self._c(self.expected_rows, bold=True, fmt=_INT_FMT),
        ])

    # ── Detail datar ────────────────────────────────────────────────────────
    def _flat_sheet(self):
        self._close_autofilter()
        self._sheet_no += 1
        title = "Detail" if self._sheet_no == 1 else f"Detail ({self._sheet_no})"
        self._new_sheet(title, [w for _, w in FLAT_HEADERS], freeze="A2")
        self._ws.append([self._c(h, header=True) for h, _ in FLAT_HEADERS])
        self._header_row = 1
        self._in_sheet = 0

    def _close_autofilter(self):
        if self._ws is not None and self.mode == "flat" and self._sheet_no:
            last = self._header_row + self._in_sheet
            self._ws.auto_filter.ref = (
                f"A{self._header_row}:{get_column_letter(len(FLAT_HEADERS))}{last}"
            )

    def _flat_row(self, r: dict) -> list:
        return [
            safe_cell(r["account_code"]), safe_cell(r.get("account_name")),
            self._c(_iso_to_date(r["journal_date"]), fmt=_DATE_FMT),
            safe_cell(r["transactionno"]), safe_cell(r["description"]),
            safe_cell(r["subaccount"]), safe_cell(r["lawan"]),
            self._money(r["debit"]), self._money(r["credit"]),
            self._money(r["running_balance"]),
        ]

    # ── Blok satu akun ──────────────────────────────────────────────────────
    def _block_sheet(self):
        self._sheet_no += 1
        title = "Buku Besar" if self._sheet_no == 1 else f"Buku Besar ({self._sheet_no})"
        acc = self.accounts[0] if self.accounts else None
        self._new_sheet(title, [w for _, w in _BLOCK_HEADERS])
        if self._sheet_no == 1:
            label = f"{acc['account_code']} - {acc['account_name'] or ''}" if acc else "-"
            self._head([
                ("BUKU BESAR", ""),
                ("Akun", label),
                ("Cabang", self.branch_label),
                ("Periode", self.period),
                ("Waktu Cetak", self.printed),
                ("Jumlah Baris Transaksi", self.expected_rows),
            ])
            self._ws.append([])
            row = [None] * len(_BLOCK_HEADERS)
            row[2] = self._c("Saldo Awal", bold=True)
            row[7] = self._money(acc["opening_balance"] if acc else 0, True)
            self._ws.append(row)
        else:
            self._head([("BUKU BESAR (lanjutan)", "")])
        self._ws.append([self._c(h, header=True) for h, _ in _BLOCK_HEADERS])
        self._in_sheet = 0

    def _block_row(self, r: dict) -> list:
        return [
            self._c(_iso_to_date(r["journal_date"]), fmt=_DATE_FMT),
            safe_cell(r["transactionno"]), safe_cell(r["description"]),
            safe_cell(r["subaccount"]), safe_cell(r["lawan"]),
            self._money(r["debit"]), self._money(r["credit"]),
            self._money(r["running_balance"]),
        ]

    def _block_footer(self):
        acc = self.accounts[0] if self.accounts else None
        if acc is None:
            return
        tot = [None] * len(_BLOCK_HEADERS)
        tot[2] = self._c("Total / Mutasi Bersih", bold=True)
        tot[5] = self._money(acc["total_debit"], True)
        tot[6] = self._money(acc["total_credit"], True)
        tot[7] = self._money(acc["net"], True)
        self._ws.append(tot)
        end = [None] * len(_BLOCK_HEADERS)
        end[2] = self._c("Saldo Akhir", bold=True)
        end[7] = self._money(acc["closing_balance"], True)
        self._ws.append(end)

    # ── API ─────────────────────────────────────────────────────────────────
    def start(self) -> None:
        if self.mode in ("summary", "flat"):
            self._write_summary()
        if self.mode == "flat":
            self._flat_sheet()
        elif self.mode == "block":
            self._block_sheet()

    def write_rows(self, rows: Iterable[dict]) -> None:
        if self.mode == "summary":
            return
        flat = self.mode == "flat"
        for r in rows:
            if self._in_sheet >= self.sheet_rows:
                self._flat_sheet() if flat else self._block_sheet()
            self._ws.append(self._flat_row(r) if flat else self._block_row(r))
            self._in_sheet += 1
            self.rows_written += 1

    def finish(self) -> str:
        """Tutup workbook ke file sementara; return path (caller menghapus)."""
        if self.mode == "block":
            self._block_footer()
        self._close_autofilter()
        fd, path = tempfile.mkstemp(prefix="gl-", suffix=".xlsx")
        os.close(fd)
        try:
            self._wb.save(path)
        except BaseException:
            os.unlink(path)
            raise
        return path


# ── CSV ──────────────────────────────────────────────────────────────────────

CSV_BOM = "﻿"


def _num(v) -> str:
    return f"{float(v or 0):.2f}"


def csv_header() -> str:
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="\r\n").writerow([h for h, _ in FLAT_HEADERS])
    return CSV_BOM + buf.getvalue()


def csv_rows(rows: Iterable[dict]) -> str:
    """Baris datar: pemisah ';', angka tanpa pemisah ribuan (titik desimal),
    tanggal ISO. Teks lewat safe_cell (CSV juga dibuka Excel)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    for r in rows:
        w.writerow([
            safe_cell(r["account_code"]), safe_cell(r.get("account_name") or ""),
            r["journal_date"] or "", safe_cell(r["transactionno"] or ""),
            safe_cell(r["description"] or ""), safe_cell(r["subaccount"] or ""),
            safe_cell(r["lawan"] or ""),
            _num(r["debit"]), _num(r["credit"]), _num(r["running_balance"]),
        ])
    return buf.getvalue()
