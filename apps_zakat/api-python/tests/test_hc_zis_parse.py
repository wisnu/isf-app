"""Parser Upload ZIS Rutin (HC) — paritas legacy fUploadHCTrans_data.py."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.modules.finance.upload.hc_zis.parse import _to_iso_date, parse_hc_zis_file

HEADER = [
    'PA', 'PSubarea', 'BusA', 'Business area description', 'Cost Ctr', 'NIP', 'Pernr', 'Nama',
    'Work Contract', 'Birth place', 'KANWIL', 'No Telp', 'Birth date', 'Gender Key',
    'Marital Status Key', 'Position', 'Organizational Unit', 'ZAKAT', 'INFAQ-SHODAQOH',
    'PROGRAM ANAK ASUH', 'POTONGAN ANAK YATIM', 'WAKAF', 'TAQURMA', 'TOTAL ZIS',
]


def _row(nip: str, name: str, amounts: list[float], gender='Male', marital='Marrd.', birth=33895):
    return ['0001', '0000', 'bd00', 'Kc Palembang', '11300V', nip, '0006', name, 'Tetap',
            'PALEMBANG', 'Kantor Pusat', '0813 1', birth, gender, marital, 'rm', 'unit',
            *amounts, sum(amounts)]


def _xlsx(rows: list[list], period='PERIODE OKTOBER 2026') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.cell(1, 1, 'RINCIAN ZAKAT INFAQ & SADAQAH PEGAWAI')
    ws.cell(2, 1, period)
    for c, h in enumerate(HEADER, start=1):
        ws.cell(7, c, h)
    for r, values in enumerate(rows, start=8):
        for c, v in enumerate(values, start=1):
            if v is not None:
                ws.cell(r, c, v)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_period_from_a2_rows_until_col_a_empty_and_amounts_negated():
    grand_total_row = [None] * 16 + ['GRAND TOTAL', 0, -150000, 0, 0, 0, 0, -150000]
    data = _xlsx([
        _row('111', 'ANGGA', [0, 0, 0, 0, 0, 0]),
        _row('222', 'RIKA', [-100000, -50000, 0, 0, 0, 0], gender='Female', marital='Single'),
        grand_total_row,
    ])
    res = parse_hc_zis_file('zis.xlsx', data)

    assert res.batch_period_desc == 'PERIODE OKTOBER 2026'
    assert [i.employee_number for i in res.items] == ['111', '222']
    rika = res.items[1]
    assert (rika.zakat_amount, rika.infaq_amount, rika.total_amount) == (100000, 50000, 150000)
    assert (rika.gender, rika.marital_status) == ('P', 'B')
    assert rika.business_area_code == 'BD00'
    assert rika.birth_date == '1992-10-18'  # serial Excel 33895
    assert res.items[0].zakat_amount == 0 and str(res.items[0].zakat_amount) == '0.0'  # bukan -0.0
    t = res.totals
    assert (t.zakat_count, t.infaq_count, t.grand_count, t.grand_total) == (1, 1, 2, 150000)


@pytest.mark.parametrize('name', ['zis.xlsx', 'zis.xls', 'ZIS-HC.XLS'])
def test_parser_chosen_by_content_not_extension(name):
    res = parse_hc_zis_file(name, _xlsx([_row('1', 'X', [-5, 0, 0, 0, 0, 0])]))
    assert res.totals.grand_total == 5


def test_non_excel_content_or_extension_rejected():
    with pytest.raises(ValueError, match='bukan Excel'):
        parse_hc_zis_file('zis.xls', b'<html>bukan excel</html>')
    with pytest.raises(ValueError, match='tidak didukung'):
        parse_hc_zis_file('zis.csv', _xlsx([_row('1', 'X', [-5, 0, 0, 0, 0, 0])]))


def test_missing_period_rejected():
    with pytest.raises(ValueError, match='A2'):
        parse_hc_zis_file('zis.xlsx', _xlsx([_row('1', 'X', [-1, 0, 0, 0, 0, 0])], period=''))


def test_no_data_rows_rejected():
    with pytest.raises(ValueError, match='Tidak ada baris'):
        parse_hc_zis_file('zis.xlsx', _xlsx([]))


def test_empty_nip_rejected():
    with pytest.raises(ValueError, match='NIP'):
        parse_hc_zis_file('zis.xlsx', _xlsx([_row('', 'X', [-1, 0, 0, 0, 0, 0])]))


@pytest.mark.parametrize('raw, expected', [
    (33895, '1992-10-18'),
    (33895.0, '1992-10-18'),
    (datetime(1990, 1, 2), '1990-01-02'),
    ('18.10.1992', '1992-10-18'),
    ('', ''),
    ('bukan tanggal', ''),
])
def test_birth_date_to_iso(raw, expected):
    assert _to_iso_date(raw) == expected


def test_compute_totals_ignores_client_totals():
    from app.modules.finance.upload.hc_zis.parse import compute_totals

    res = parse_hc_zis_file('zis.xlsx', _xlsx([
        _row('1', 'A', [-10, -5, 0, 0, -7, 0]),
        _row('2', 'B', [0, 0, 0, 0, 0, 0]),
    ]))
    t = compute_totals(res.items)
    assert (t.zakat_amount, t.infaq_amount, t.wakaf_amount, t.grand_total) == (10, 5, 7, 22)
    assert (t.zakat_count, t.wakaf_count, t.grand_count) == (1, 1, 2)


def test_compute_totals_excludes_negative_corrections():
    """Koreksi negatif tidak diposting → tidak dihitung di rekap / grand total (issue #1, opsi a)."""
    from app.modules.finance.upload.hc_zis.parse import compute_totals

    # Nilai sel file dinegasi parser: sel +89000 → nominal -89000 (baris koreksi).
    res = parse_hc_zis_file('zis.xlsx', _xlsx([
        _row('1', 'A', [0, -66000, 0, -50000, 0, 0]),
        _row('2', 'B', [0, 89000, 0, 90000, 0, 0]),
        _row('3', 'C', [0, -10000, 0, 20000, 0, 0]),
    ]))
    t = compute_totals(res.items)
    assert (t.infaq_amount, t.infaq_count) == (76000, 2)
    assert (t.anak_yatim_amount, t.anak_yatim_count) == (50000, 1)
    assert t.grand_total == 126000
    assert t.grand_count == 3
