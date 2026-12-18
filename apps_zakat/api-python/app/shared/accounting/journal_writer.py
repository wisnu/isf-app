"""Penulis jurnal bersama untuk semua jalur posting api-python (Tutup Buku P1).

Satu-satunya tempat `INSERT INTO transaction.journalitem` untuk jalur keuangan: setiap baris
memuat `fl_account` = kode GL, `subaccountcode` = nomor rekening, `accountinstance_id`,
`nilai_kurs`, `kode_kurs='BOOKING'`, `journalitemtype='V'` (format data legacy 2026).
Header `transaction.journal` diisi `periode_code / fl_accountingperiode / fl_accountingyear`
dari tanggal transaksi (hasil `assert_posting_date_open`).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from app.shared.accounting.account_instance import (
    BALANCE_TOLERANCE, JournalLine, ResolvedLine, assert_balanced, resolve_lines,
)
from app.shared.accounting.period_guard import posting_datetime

_BALANCE_TOLERANCE = BALANCE_TOLERANCE


def journal_state(lines: list[JournalLine]) -> str:
    """'C' bila seimbang per (cabang, valuta) — termasuk ekuivalen — selain itu 'I' (CheckBalance)."""
    sums: dict[tuple, list[Decimal]] = defaultdict(lambda: [Decimal(0)] * 4)
    for ln in lines:
        kurs = getattr(ln, 'nilai_kurs', None) or Decimal(1)
        s = sums[(ln.branch_code, ln.currency_code)]
        s[0] += Decimal(ln.debit)
        s[1] += Decimal(ln.credit)
        s[2] += Decimal(ln.debit) * Decimal(kurs)
        s[3] += Decimal(ln.credit) * Decimal(kurs)
    for d, c, de, ce in sums.values():
        if abs(d - c) >= _BALANCE_TOLERANCE or abs(de - ce) >= _BALANCE_TOLERANCE:
            return 'I'
    return 'C'


async def insert_journal_items(
    conn: Any,
    *,
    journal_no: str,
    block_id: int | None,
    lines: list[ResolvedLine],
    userid: str,
    start_no: int = 0,
    now: datetime | None = None,
) -> int:
    """INSERT baris journalitem yang sudah di-resolve. Return nomor item terakhir."""
    ts = now or datetime.now(timezone.utc).replace(tzinfo=None)
    no = start_no
    for ln in lines:
        no += 1
        await conn.execute(
            """INSERT INTO transaction.journalitem
               (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
                description, branch_code, valuta_code, journalitemtype, journalitemstatus,
                kode_kurs, nilai_kurs, accountinstance_id, subaccountcode, subaccountname,
                additionaldescription, userid_create, userid_posting, datecreate, dateposting,
                id_journalblock, source_class_id, source_key_id)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,'P',$10,$11,$12,$13,$14,$15,$16,$16,$17,$17,
                       $18,$19,$20)""",
            journal_no, no, ln.gl_account_code, ln.debit, ln.credit,
            (ln.description or '')[:200], ln.branch_code, ln.currency_code, ln.journalitemtype,
            ln.kode_kurs, ln.nilai_kurs, ln.accountinstance_id,
            (ln.subaccount_no or None) and str(ln.subaccount_no)[:30],
            (ln.subaccount_name or None) and str(ln.subaccount_name)[:100],
            (ln.additional_description or None) and str(ln.additional_description)[:200],
            (userid or '')[:20], ts,
            block_id, ln.source_class_id, ln.source_key_id,
        )
    return no


async def write_journal(
    conn: Any,
    *,
    journal_no: str,
    journal_type: str,
    tx_date: date,
    period: dict,
    description: str,
    userid: str,
    branch_code: str,
    source_app_ref: str,
    block_id: int | None,
    lines: list[JournalLine],
    userid_posting: str | None = None,
    source_app: str = 'CORE',
    source_app_class: str = 'Transaction',
    now: datetime | None = None,
) -> list[ResolvedLine]:
    """Resolve accountinstance, lalu INSERT header journal + seluruh journalitem.

    `tx_date` wajib sudah lolos `assert_posting_date_open` (`period` = nilai kembaliannya).
    Jurnal tidak seimbang ditolak (`PostingConfigError`) sebelum ada INSERT.
    """
    resolved = await resolve_lines(conn, lines, default_branch=branch_code)
    assert_balanced(resolved)
    jdate = posting_datetime(tx_date)
    await conn.execute(
        """INSERT INTO transaction.journal
           (journal_no, journal_type, journal_date, journal_date_posting,
            transaction_date, description, userid_create, userid_posting,
            is_posted, status, journal_state, branch_code,
            source_app, source_app_class, source_app_ref, lastitemno,
            periode_code, fl_accountingperiode, fl_accountingyear)
           VALUES ($1,$2,$3,$3,$3,$4,$5,$6,'T','C',$7,$8,$9,$10,$11,$12,$13,$14,$15)""",
        journal_no, journal_type, jdate, (description or '')[:200],
        (userid or '')[:20], (userid_posting or userid or '')[:20],
        journal_state(resolved), branch_code,
        source_app, source_app_class, str(source_app_ref), len(resolved),
        period.get('periode_code'), period.get('fl_accountingperiode'), period.get('fl_accountingyear'),
    )
    await insert_journal_items(
        conn, journal_no=journal_no, block_id=block_id, lines=resolved, userid=userid, now=now,
    )
    return resolved
