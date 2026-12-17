from __future__ import annotations

import io
from openpyxl import load_workbook

from app.modules.finance.upload.zis_multi_bank.parse import (
    extract_donor_name,
    parse_excel_bytes,
)
from app.modules.finance.upload.zis_multi_bank.template import build_template


def _append_rows_to_template(rows: list[list]) -> bytes:
    raw = build_template()
    wb = load_workbook(io.BytesIO(raw))
    ws = wb['UploadMultiBank']
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_template_roundtrip_xlsx():
    data = _append_rows_to_template([
        [
            '1110001', '01/12/2026', 'TRANSFER DARI BUDI SANTOSO', 'REF-001', 500000,
            300000, 200000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        ],
        [
            '2220002', '02/12/2026', 'TRF DARI - SITI AMINAH', 'REF-002', 250000,
            0, 0, 0, 0, 250000, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        ],
    ])
    res = parse_excel_bytes(
        'multi-bank.xlsx',
        data,
        known_accounts={'1110001', '2220002'},
        existing_keys=set(),
        donor_map={'BUDI SANTOSO': 101},
        default_donor_id=1,
    )
    assert res.summary.total_record == 2
    assert res.summary.total_valid == 2
    assert res.summary.total_invalid == 0
    assert res.summary.total_amount == 750000.0
    assert res.invalid_rows == []

    assert res.rows[0].donor_id == 101
    assert res.rows[0].is_donor_registered == 'T'
    assert res.rows[0].donor_name_from_desc == 'BUDI SANTOSO'
    assert res.rows[0].transaction_date == '2026-12-01'

    assert res.rows[1].donor_id == 1
    assert res.rows[1].is_donor_registered == 'F'
    assert res.rows[1].donor_name_from_desc == 'SITI AMINAH'


def test_parse_donor_name_5_patterns():
    assert extract_donor_name('DARI AHMAD FAUZI TRANSFER KE LAZ') == 'AHMAD FAUZI'
    assert extract_donor_name('TRANSFER SMS DARI RINA WIJAYA') == 'RINA WIJAYA'
    assert extract_donor_name('TRANSFER DARI HENDRA KUSUMA') == 'HENDRA KUSUMA'
    assert extract_donor_name('TRF DARI - DEWI LESTARI') == 'DEWI LESTARI'
    assert extract_donor_name('TRF DARI AGUS SALIM') == 'AGUS SALIM'
    assert extract_donor_name('SETOR TUNAI RUTIN') == ''


def test_parse_validation_errors_and_skip_zero():
    existing = {('2026-12-01', 'DUPLIKAT', 100000.0, 'REF-DUP')}
    data = _append_rows_to_template([
        # Baris 0 -> harus di-skip
        ['1110001', '01/12/2026', 'ZERO', 'REF-0', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        # Tanggal invalid + rekening tidak dikenal + nominal mismatch
        ['9999999', '2026/99/99', 'BAD ROW', 'REF-1', 500000, 100000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        # Duplikat existing DB
        ['1110001', '01/12/2026', 'DUPLIKAT', 'REF-DUP', 100000, 0, 0, 0, 0, 100000, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    ])
    res = parse_excel_bytes(
        'bad.xlsx',
        data,
        known_accounts={'1110001'},
        existing_keys=existing,
        donor_map={},
        default_donor_id=1,
    )
    assert res.summary.total_record == 2
    assert res.summary.total_valid == 0
    assert res.summary.total_invalid == 2
    assert not res.rows[0].is_valid
    assert 'tanggal' in res.rows[0].process_message.lower()
    assert 'rekening' in res.rows[0].process_message.lower()
    assert 'nominal' in res.rows[0].process_message.lower()
    assert not res.rows[1].is_valid
    assert 'pernah' in res.rows[1].process_message.lower()


def test_parse_stops_on_two_empty_rows():
    data = _append_rows_to_template([
        ['1110001', '01/12/2026', 'BARIS 1', 'R1', 100000, 100000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        [None, None, None],
        [None, None, None],
        ['1110001', '02/12/2026', 'SETELAH 2 KOSONG', 'R2', 200000, 200000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    ])
    res = parse_excel_bytes(
        'stop.xlsx',
        data,
        known_accounts={'1110001'},
        existing_keys=set(),
        donor_map={},
        default_donor_id=1,
    )
    assert res.summary.total_record == 1
    assert res.rows[0].reference_no == 'R1'


def test_xlsx_content_with_xls_name_is_parsed_by_content():
    """Ekspor bank sering salah ekstensi: isi xlsx bernama .xls tetap terbaca."""
    data = _append_rows_to_template([
        ['1110001', '01/12/2026', 'TRF DARI BUDI', 'REF-1', 1000, 1000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    ])
    res = parse_excel_bytes(
        'mutasi.xls', data,
        known_accounts={'1110001'}, existing_keys=set(), donor_map={}, default_donor_id=1,
    )
    assert res.summary.total_record == 1 and res.summary.total_amount == 1000.0


def test_non_excel_content_rejected():
    import pytest

    with pytest.raises(ValueError, match='bukan Excel'):
        parse_excel_bytes(
            'mutasi.xls', b'<html>bukan excel</html>',
            known_accounts=set(), existing_keys=set(), donor_map={}, default_donor_id=1,
        )
