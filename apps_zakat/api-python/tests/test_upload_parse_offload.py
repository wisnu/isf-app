"""S6 — parse workbook upload dijalankan di worker thread (`asyncio.to_thread`).

Wrapper `*_async` di parse.py memindahkan parse CPU-bound (openpyxl/xlrd) keluar dari
thread event loop, sehingga request lain tetap dilayani selama file besar di-parse.
"""
from __future__ import annotations

import asyncio
import io
import threading

from openpyxl import load_workbook

from app.modules.finance.transaction._shared import parse as shared_parse
from app.modules.finance.upload.hc_zis import parse as hc_parse
from app.modules.finance.upload.zis_multi_bank import parse as zmb_parse
from app.modules.finance.upload.zis_multi_bank.template import build_template


def _spy(monkeypatch, module, name):
    """Ganti fungsi sinkron dengan spy yang mencatat thread pemanggil."""
    calls: list[tuple[int, tuple, dict]] = []
    sentinel = object()

    def spy(*args, **kwargs):
        calls.append((threading.get_ident(), args, kwargs))
        return sentinel

    monkeypatch.setattr(module, name, spy)
    return calls, sentinel


def _run_in_loop(coro_fn):
    async def main():
        return threading.get_ident(), await coro_fn()
    return asyncio.run(main())


def test_shared_parse_file_async_offloads(monkeypatch):
    calls, sentinel = _spy(monkeypatch, shared_parse, "parse_file")
    loop_thread, res = _run_in_loop(
        lambda: shared_parse.parse_file_async("a.xlsx", b"data", {"111"}, set())
    )
    assert res is sentinel
    (thread, args, _), = calls
    assert thread != loop_thread
    assert args == ("a.xlsx", b"data", {"111"}, set())


def test_hc_zis_parse_async_offloads(monkeypatch):
    calls, sentinel = _spy(monkeypatch, hc_parse, "parse_hc_zis_file")
    loop_thread, res = _run_in_loop(lambda: hc_parse.parse_hc_zis_file_async("hc.xls", b"d"))
    assert res is sentinel
    (thread, args, _), = calls
    assert thread != loop_thread
    assert args == ("hc.xls", b"d")


def test_zis_multi_bank_parse_async_offloads(monkeypatch):
    calls, sentinel = _spy(monkeypatch, zmb_parse, "parse_excel_bytes")
    loop_thread, res = _run_in_loop(lambda: zmb_parse.parse_excel_bytes_async(
        "m.xlsx", b"d", known_accounts={"1"}, existing_keys=set(), donor_map={}, default_donor_id=7,
    ))
    assert res is sentinel
    (thread, args, kwargs), = calls
    assert thread != loop_thread
    assert args == ("m.xlsx", b"d")
    assert kwargs == {"known_accounts": {"1"}, "existing_keys": set(), "donor_map": {}, "default_donor_id": 7}


def test_zis_multi_bank_async_same_result_as_sync():
    wb = load_workbook(io.BytesIO(build_template()))
    wb["UploadMultiBank"].append([
        "1110001", "01/12/2026", "TRANSFER DARI BUDI SANTOSO", "REF-001", 500000,
        300000, 200000, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ])
    buf = io.BytesIO()
    wb.save(buf)
    kw = dict(known_accounts={"1110001"}, existing_keys=set(), donor_map={"BUDI SANTOSO": 101}, default_donor_id=1)

    sync_res = zmb_parse.parse_excel_bytes("x.xlsx", buf.getvalue(), **kw)
    async_res = asyncio.run(zmb_parse.parse_excel_bytes_async("x.xlsx", buf.getvalue(), **kw))
    assert async_res.model_dump() == sync_res.model_dump()
    assert async_res.summary.total_valid == 1
