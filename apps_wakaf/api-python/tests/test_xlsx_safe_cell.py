import io

import openpyxl
import pytest

from app.shared.xlsx import safe_cell


@pytest.mark.parametrize("raw", ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx", '=HYPERLINK("http://x","y")'])
def test_dangerous_prefix_is_quoted(raw):
    assert safe_cell(raw) == "'" + raw


@pytest.mark.parametrize("raw", ["abc", "", "a=b", " =1", 12, 1.5, None, True])
def test_other_values_unchanged(raw):
    assert safe_cell(raw) == raw


def test_written_cell_is_not_a_formula():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.cell(row=1, column=1, value=safe_cell("=1+1"))
    ws.append([safe_cell("=2+2")])
    buf = io.BytesIO()
    wb.save(buf)
    ws2 = openpyxl.load_workbook(io.BytesIO(buf.getvalue())).active
    assert ws2["A1"].data_type != "f" and ws2["A2"].data_type != "f"
