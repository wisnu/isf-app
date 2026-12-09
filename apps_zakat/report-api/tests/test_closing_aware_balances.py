"""P3 Tutup Buku — saldo laporan sadar-penutupan (tanpa hitung ganda).

dailybalance hanya dibaca s.d. L (last_closed_date); jurnal hanya untuk > L.
"""
from __future__ import annotations

import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

from app.modules.finance.reports import service as svc

_SVC = "app.modules.finance.reports.service"
L = date(2025, 12, 31)


# ── _split_range (fungsi murni) ──────────────────────────────────────────────
def test_split_range_seluruhnya_sebelum_L():
    sp = svc._split_range(date(2025, 12, 1), date(2025, 12, 31), L)
    assert sp.open_db_at == date(2025, 11, 30)
    assert sp.open_journal is None
    assert sp.db_mut == (date(2025, 12, 1), date(2025, 12, 31))
    assert sp.journal_mut is None
    assert sp.close_db_at == date(2025, 12, 31)
    assert sp.close_journal is None


def test_split_range_melintasi_L():
    sp = svc._split_range(date(2025, 12, 15), date(2026, 1, 15), L)
    assert sp.open_db_at == date(2025, 12, 14)
    assert sp.open_journal is None
    assert sp.db_mut == (date(2025, 12, 15), L)
    assert sp.journal_mut == (date(2026, 1, 1), date(2026, 1, 15))
    assert sp.close_db_at == L
    assert sp.close_journal == (date(2026, 1, 1), date(2026, 1, 15))


def test_split_range_seluruhnya_sesudah_L_opening_dari_jurnal():
    sp = svc._split_range(date(2026, 2, 1), date(2026, 2, 28), L)
    assert sp.open_db_at == L  # min(begin-1, L)
    assert sp.open_journal == (date(2026, 1, 1), date(2026, 1, 31))
    assert sp.db_mut is None
    assert sp.journal_mut == (date(2026, 2, 1), date(2026, 2, 28))
    assert sp.close_db_at == L
    assert sp.close_journal == (date(2026, 1, 1), date(2026, 2, 28))


def test_split_range_begin_tepat_setelah_L():
    sp = svc._split_range(date(2026, 1, 1), date(2026, 1, 31), L)
    assert sp.open_db_at == L
    assert sp.open_journal is None  # begin-1 == L
    assert sp.db_mut is None
    assert sp.journal_mut == (date(2026, 1, 1), date(2026, 1, 31))


def test_split_range_end_sama_dengan_L_tanpa_jurnal():
    sp = svc._split_range(date(2025, 12, 31), L, L)
    assert sp.journal_mut is None and sp.close_journal is None
    assert sp.db_mut == (L, L)


def test_split_range_tanpa_last_closed_semua_dari_jurnal():
    sp = svc._split_range(date(2026, 1, 1), date(2026, 1, 31), None)
    assert sp.db_mut is None
    assert sp.close_journal is not None and sp.journal_mut == (date(2026, 1, 1), date(2026, 1, 31))
    assert sp.open_db_at < date(2000, 1, 1)


# ── _last_closed_date ────────────────────────────────────────────────────────
def test_last_closed_date_dari_hari_aktif_minus_satu():
    async def _run():
        one = AsyncMock(return_value={"active_day": date(2026, 1, 1)})
        with patch(f"{_SVC}.fetch_one_dwh", new=one):
            assert await svc._last_closed_date() == date(2025, 12, 31)
        assert one.await_count == 1
        assert "periode_status = 'A'" in one.call_args.args[0]

    asyncio.run(_run())


def test_last_closed_date_fallback_max_dailybalance():
    async def _run():
        one = AsyncMock(side_effect=[{"active_day": None}, {"last_day": date(2025, 12, 31)}])
        with patch(f"{_SVC}.fetch_one_dwh", new=one):
            assert await svc._last_closed_date() == date(2025, 12, 31)
        assert "dailybalance" in one.call_args.args[0]

    asyncio.run(_run())


def test_last_closed_date_none_bila_kosong():
    async def _run():
        one = AsyncMock(side_effect=[None, None])
        with patch(f"{_SVC}.fetch_one_dwh", new=one):
            assert await svc._last_closed_date() is None

    asyncio.run(_run())


# ── Batas tanggal yang dikirim ke SQL ────────────────────────────────────────
def _patch_db(rows=None, last_closed=L):
    many = AsyncMock(return_value=rows or [])
    return many, [
        patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)),
        patch(f"{_SVC}._last_closed_date", new=AsyncMock(return_value=last_closed)),
        patch(f"{_SVC}.fetch_all_dwh", new=many),
    ]


def _run_with(patches, coro_fn):
    async def _run():
        for p in patches:
            p.start()
        try:
            return await coro_fn()
        finally:
            for p in patches:
                p.stop()

    return asyncio.run(_run())


def test_trial_balance_melintasi_L_param_dan_jurnal_dari_L():
    many, ps = _patch_db()
    res = _run_with(ps, lambda: svc.trial_balance(None, "2025-12-15", "2026-01-15", date(2026, 12, 9)))
    sql, *args = many.call_args.args
    assert args == [date(2025, 12, 14), L, date(2025, 12, 15), L, date(2026, 1, 15)]
    assert "journ AS" in sql and "journal_date >= ($4::date + INTERVAL '1 day')" in sql
    assert res["with_journal"] is True and res["last_closed_date"] == "2025-12-31"


def test_trial_balance_sebelum_L_tanpa_jurnal():
    many, ps = _patch_db()
    res = _run_with(ps, lambda: svc.trial_balance("001", "2025-12-01", "2025-12-31", date(2026, 12, 9)))
    sql, *args = many.call_args.args
    assert "journ AS" not in sql and "journalitem" not in sql
    assert args == [date(2025, 11, 30), L, date(2025, 12, 1), "001"]
    assert "ai.branch_code = $4" in sql
    assert res["with_journal"] is False


def test_trial_balance_sesudah_L_opening_dailybalance_dibatasi_L():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc.trial_balance("001", "2026-02-01", "2026-02-28", date(2026, 12, 9)))
    sql, *args = many.call_args.args
    # opening cum dibatasi L; mutasi dailybalance range kosong (begin > L)
    assert args == [L, L, date(2026, 2, 1), L, date(2026, 2, 28), "001"]
    assert "SUM(CASE WHEN journal_date < $3::date THEN bal ELSE 0 END) AS open_balance" in sql
    assert "ai.branch_code = $6" in sql


def test_trial_balance_menjumlah_opening_jurnal_dan_tanpa_ganda():
    row = {
        "account_code": "1", "account_name": "Kas", "account_type": "A", "branch_code": "001",
        "opening_balance": 100.0, "closing_balance": 100.0, "debit": 0.0, "credit": 0.0,
        "j_debit": 5.0, "j_credit": 2.0, "j_open": 10.0, "j_balance": 13.0,
    }
    many, ps = _patch_db([row])
    res = _run_with(ps, lambda: svc.trial_balance(None, "2026-02-01", "2026-02-28", date(2026, 12, 9)))
    r = res["groups"][0]["rows"][0]
    assert (r["opening_balance"], r["debit"], r["credit"], r["closing_balance"]) == (110.0, 5.0, 2.0, 113.0)


def test_balance_sheet_param_tanggal_dan_L():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc.balance_sheet(None, "2026-01-31", "B", 99, date(2026, 12, 9)))
    sql, *args = many.call_args.args
    # $1=min(t,L) $2=min(prev,L) $3=maxlevel $4=L $5=t $6=prev
    assert args == [L, L, 99, L, date(2026, 1, 31), date(2025, 12, 31)]
    assert "jd_now" in sql and "jd_prev" in sql


def test_balance_sheet_branch_param_terakhir():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc.balance_sheet("001", "2025-12-31", "T", 99, date(2026, 12, 9)))
    sql, *args = many.call_args.args
    assert args[-1] == "001" and len(args) == 7
    assert "ai.branch_code = $7" in sql


def test_balancesum_balance_batas_dan_ekuiv():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc._balancesum_balance("001", date(2026, 1, 31), "AK_BAL", L))
    sql, *args = many.call_args.args
    assert args == [L, "AK_BAL", L, date(2026, 1, 31), "001"]
    assert "ji.nilai_kurs" in sql and "fl_cpa_accountinstance" in sql
    assert "ai.branch_code = $5" in sql


def test_balancesum_balance_sebelum_L_tanpa_jurnal_efektif():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc._balancesum_balance(None, date(2025, 11, 30), "PD_BAL", L))
    _, *args = many.call_args.args
    assert args == [date(2025, 11, 30), "PD_BAL", L, date(2025, 11, 30)]  # jurnal (L, at] kosong


def test_gl_opening_jurnal_dari_L_sampai_begin_minus_1():
    many, ps = _patch_db()
    _run_with(ps, lambda: svc._gl_opening("001", date(2026, 2, 1), "5100", L))
    sql, *args = many.call_args.args
    assert args == [L, L, date(2026, 1, 31), "001", "5100"]
    assert "ai.branch_code = $4" in sql and "ai.account_code = $5" in sql


