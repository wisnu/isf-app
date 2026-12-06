"""Import absensi Excel: guard upload (ekstensi, signature, ukuran, zip) dan parser format legacy."""

from __future__ import annotations

import asyncio
import io
import zipfile
from datetime import date, time

import pytest

from app.core.uploads import UploadError
from app.modules.hr.attendance import import_parser as ip


class FakeUpload:
    def __init__(self, data: bytes, filename: str) -> None:
        self._buf = io.BytesIO(data)
        self.filename = filename

    async def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


def _xlsx(nip="1234", rows=()) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B7"] = int(nip)
    for i, (day, arrive, ret, sym) in enumerate(rows):
        r = 12 + i
        ws.cell(row=r, column=1, value=day)
        ws.cell(row=r, column=2, value=arrive)
        ws.cell(row=r, column=5, value=ret)
        ws.cell(row=r, column=12, value=sym)
    ws.cell(row=12 + len(rows), column=1, value="TOTAL")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _run(coro):
    return asyncio.run(coro)


def test_rejects_unsupported_extension():
    with pytest.raises(UploadError) as ei:
        _run(ip.read_excel_upload(FakeUpload(b"PK\x03\x04junk", "absen.exe")))
    assert ei.value.status == 415


def test_rejects_xlsx_extension_with_non_zip_content():
    with pytest.raises(UploadError) as ei:
        _run(ip.read_excel_upload(FakeUpload(b"<html>not excel</html>", "absen.xlsx")))
    assert ei.value.status == 415


def test_rejects_xls_extension_with_zip_content():
    with pytest.raises(UploadError) as ei:
        _run(ip.read_excel_upload(FakeUpload(b"PK\x03\x04" + b"0" * 40, "absen.xls")))
    assert ei.value.status == 415


def test_rejects_empty_file():
    with pytest.raises(UploadError) as ei:
        _run(ip.read_excel_upload(FakeUpload(b"", "absen.xlsx")))
    assert ei.value.status == 422


def test_rejects_oversized_upload_while_streaming():
    big = b"PK\x03\x04" + b"0" * (ip.MAX_IMPORT_BYTES + 10)
    with pytest.raises(UploadError) as ei:
        _run(ip.read_excel_upload(FakeUpload(big, "absen.xlsx")))
    assert ei.value.status == 413


def test_accepts_valid_xlsx_signature_and_returns_bytes():
    data = _xlsx(rows=[("01/12/2026", "08:00", "17:00", "H")])
    got, ext = _run(ip.read_excel_upload(FakeUpload(data, "absen.xlsx")))
    assert ext == "xlsx" and got == data


def test_zip_entry_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(ip, "_MAX_ZIP_ENTRIES", 2)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(3):
            zf.writestr(f"f{i}.xml", "x")
    with pytest.raises(UploadError) as ei:
        ip.check_signature(buf.getvalue(), "xlsx")
    assert ei.value.status == 413


def test_corrupt_xls_gives_generic_422_without_parser_details():
    bad = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"SECRETJUNK" * 20
    with pytest.raises(UploadError) as ei:
        ip.parse_single_employee_sheet(bad, "xls")
    assert ei.value.status == 422 and "SECRET" not in ei.value.message


def test_parse_legacy_layout_nip_b7_rows_from_12_stop_at_total():
    data = _xlsx(nip="1234", rows=[
        ("01/12/2026", "08:20", "17:30", "H"),
        ("02/12/2026", "-", "-", "C"),
        ("03/12/2026", time(7, 55), time(18, 0), 1),
    ])
    sheet = ip.parse_single_employee_sheet(data, "xlsx")
    assert sheet.nip == "1234"
    assert [r.attendance_date for r in sheet.rows] == [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
    assert sheet.rows[0].arrive_time == time(8, 20) and sheet.rows[0].return_time == time(17, 30)
    assert sheet.rows[1].arrive_time is None and sheet.rows[1].symbol == "C"
    assert sheet.rows[2].symbol == "1"  # kode numerik dinormalisasi jadi teks
    assert all(r.error is None for r in sheet.rows)


def test_bad_row_is_marked_not_fatal():
    data = _xlsx(rows=[("31-12-2026", "08:00", "17:00", "H"), ("01/12/2026", "25:99", "17:00", "H")])
    sheet = ip.parse_single_employee_sheet(data, "xlsx")
    assert [r.error for r in sheet.rows] == ["FORMAT_TIDAK_VALID", "FORMAT_TIDAK_VALID"]


def test_missing_nip_or_empty_data_is_rejected():
    import openpyxl

    wb = openpyxl.Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(UploadError) as ei:
        ip.parse_single_employee_sheet(buf.getvalue(), "xlsx")
    assert ei.value.status == 422
    with pytest.raises(UploadError):
        ip.parse_single_employee_sheet(_xlsx(nip="1234", rows=()), "xlsx")
