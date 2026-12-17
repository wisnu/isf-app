"""Query Upload ZIS Non Rutin. Discriminator hardcoded: batchuploadtype='B', transactioncode='SDULBA'.

Fungsi yang menerima `conn` dipakai juga di dalam transaksi dispatcher (commit.py).
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.shared.accounting import PeriodClosedError, assert_posting_date_open, to_posting_date
from app.shared.db import fetch_all, fetch_one, transaction
from app.shared.scope import add_branch_filter

# reuse: zis_multi_bank — DEF_DONOR (parameterglobal)
from app.modules.finance.upload.zis_multi_bank.repository import get_default_donor_id  # noqa: F401

from .parse import dup_key
from .schema import ENTITY_DELETE


class DefaultProductError(ValueError):
    """Produk default bank / rekening produk cabang belum ada (router → 422 VALIDATION_ERROR)."""


_BANK_SELECT = """
    SELECT c.accountno,
           COALESCE(c.bankaccountno, '') AS bank_account_no,
           COALESCE(fa.accountname, '') AS account_name,
           COALESCE(c.bankcode, '') AS bank_code,
           COALESCE(NULLIF(TRIM(bk.bankname), ''), c.bankname, '') AS bank_name,
           c.productid,
           COALESCE(fa.branchcode, '') AS branch_code
    FROM transaction.cashaccount c
    JOIN transaction.financialaccount fa ON fa.accountno = c.accountno
    LEFT JOIN transaction.bank bk ON bk.bankcode = c.bankcode
    WHERE c.cashaccounttype = 'A'
      AND COALESCE(c.bankcode, '') <> ''
      AND COALESCE(fa.status, 'A') = 'A'"""


async def list_bank_options(scope_branch: str | None = None) -> list[dict]:
    """Rekening bank (cashaccount tipe 'A') untuk dropdown; scope cabang via financialaccount.branchcode."""
    sql, params = add_branch_filter(_BANK_SELECT, [], 'fa.branchcode', scope_branch)
    return await fetch_all(f'{sql} ORDER BY c.bankcode, c.accountno', *params)


async def get_bank_account(account_no: str, scope_branch: str | None = None, conn=None) -> dict | None:
    sql, params = add_branch_filter(
        f'{_BANK_SELECT} AND c.accountno = $1', [account_no], 'fa.branchcode', scope_branch,
    )
    return await fetch_one(sql, *params, conn=conn)


async def get_default_product(bank: dict, branch_code: str, conn=None) -> dict:
    """Produk default rekening (`cashaccount.productid`) + rekening produk cabang inputer.

    TANPA fallback ke cabang '001' (A1, parity legacy GetDefaultProductAccount).
    """
    product_id = bank.get('productid')
    if product_id is None:
        raise DefaultProductError('Bank yang dipilih belum memiliki produk default')
    product = await fetch_one(
        """SELECT p.productid,
                  COALESCE(p.productname, '') AS productname,
                  COALESCE(NULLIF(TRIM(p.fundcategory), ''), 'I') AS fundcategory,
                  COALESCE(p.percentageofamilfunds, 0) AS percentageofamilfunds
           FROM transaction.product p
           WHERE p.productid = $1""",
        int(product_id), conn=conn,
    )
    if not product:
        raise DefaultProductError('Bank yang dipilih belum memiliki produk default')
    branch = (branch_code or '').strip()
    acct = await fetch_one(
        """SELECT pa.accountno
           FROM transaction.productaccount pa
           JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
           WHERE pa.productid = $1
             AND fa.branchcode = $2
             AND fa.financialaccounttype = 'P'
             AND COALESCE(fa.status, 'A') = 'A'
           ORDER BY pa.accountno
           LIMIT 1""",
        int(product_id), branch, conn=conn,
    )
    if not acct:
        raise DefaultProductError(f'Rekening produk untuk cabang {branch or "-"} belum tersedia')
    return {**product, 'product_accountno': acct['accountno']}


async def get_existing_keys(
    account_no: str, bank_account_no: str, date_min: date, date_max: date, conn=None,
) -> set[tuple[str, str, Decimal]]:
    """Kunci duplikat yang sudah tersimpan untuk rekening ini (K3) dalam rentang tanggal file.

    - batch 'B' dengan `batchupload.accountno` = rekening terpilih;
    - item batch 'M' (Multi Bank) untuk rekening yang sama (`accountno` / `bankaccountno`) — A5.
    """
    rows = await fetch_all(
        """SELECT CAST(CAST(i.transactiondate AS DATE) AS VARCHAR) AS tdate,
                  COALESCE(i.description, '') AS description,
                  COALESCE(i.amount, 0) AS amount
           FROM transaction.batchuploaditem i
           JOIN transaction.batchupload b ON b.batchid = i.batchid
           WHERE i.transactiondate >= CAST($3 AS DATE)
             AND i.transactiondate < CAST($4 AS DATE)
             AND (
                   (b.batchuploadtype = 'B' AND b.accountno = $1)
                OR (b.batchuploadtype = 'M'
                    AND (i.accountno = $1 OR ($2 <> '' AND i.bankaccountno = $2)))
             )""",
        account_no, bank_account_no or '', date_min, date_max + timedelta(days=1), conn=conn,
    )
    return {dup_key(r['tdate'] or '', r['description'], r['amount']) for r in rows}


async def find_individual_donors_by_names(names: set[str], conn=None) -> dict[str, int]:
    """{NAMA_UPPER: donorid} donatur individu aktif — normalisasi sama dengan
    zis_multi_bank.repository.get_individual_donor_map (UPPER, tanda kutip dibuang), tapi hanya
    untuk nama yang dicari (tidak memuat seluruh tabel donor)."""
    wanted = sorted({n for n in names if n})
    if not wanted:
        return {}
    rows = await fetch_all(
        """SELECT d.donorid,
                  UPPER(TRIM(REPLACE(d.donorname, '"', ''))) AS norm_name
           FROM fund.donor d
           JOIN fund.individualdonor di ON di.donorid = d.donorid
           WHERE COALESCE(d.status, 'A') <> 'N'
             AND d.donorname IS NOT NULL
             AND UPPER(TRIM(REPLACE(d.donorname, '"', ''))) = ANY(CAST($1 AS TEXT[]))
           ORDER BY d.donorid""",
        wanted, conn=conn,
    )
    result: dict[str, int] = {}
    for r in rows:
        name = str(r['norm_name'] or '')
        if name and name not in result:
            result[name] = int(r['donorid'])
    return result


async def get_donor_name(donor_id: int) -> str:
    row = await fetch_one('SELECT donorname FROM fund.donor WHERE donorid = $1', donor_id)
    return str(row['donorname'] or '') if row else ''


async def check_dates_open(dates: set[str]) -> dict[str, str]:
    """{tanggal ISO: pesan} untuk tanggal yang periodenya tertutup / tak tersedia.

    Memakai `assert_posting_date_open` (sumber kebenaran yang sama dengan dispatcher) di dalam
    transaksi baca (advisory lock shared wajib di dalam transaksi).
    """
    errors: dict[str, str] = {}
    if not dates:
        return errors
    async with transaction() as conn:
        for d in sorted(dates):
            try:
                await assert_posting_date_open(conn, to_posting_date(d))
            except PeriodClosedError as exc:
                errors[d] = str(exc)
    return errors


_BATCH_SELECT = """
    SELECT b.batchid,
           COALESCE(b.filename, '') AS filename,
           COALESCE(b.description, '') AS description,
           CAST(CAST(b.uploaddate AS DATE) AS VARCHAR) AS uploaddate,
           COALESCE(b.uploaduser, '') AS uploaduser,
           COALESCE(b.branchcode, '') AS branchcode,
           COALESCE(b.accountno, '') AS accountno,
           COALESCE(c.bankaccountno, '') AS bank_account_no,
           COALESCE(fa.accountname, '') AS account_name,
           COALESCE(NULLIF(TRIM(bk.bankname), ''), c.bankname, '') AS bank_name,
           COALESCE(b.totalrecord, 0) AS totalrecord,
           COALESCE(b.totalamount, 0) AS totalamount,
           COALESCE(b.authstatus, 'P') AS authstatus,
           b.authorizeduser
    FROM transaction.batchupload b
    LEFT JOIN transaction.cashaccount c ON c.accountno = b.accountno
    LEFT JOIN transaction.financialaccount fa ON fa.accountno = b.accountno
    LEFT JOIN transaction.bank bk ON bk.bankcode = c.bankcode"""


async def list_batches(
    *,
    page: int,
    limit: int,
    begin: str | None,
    end: str | None,
    search: str,
    scope_branch: str | None,
) -> tuple[list[dict], int]:
    """Daftar batch Non Rutin (hardcoded batchuploadtype='B', termasuk batch legacy)."""
    conds = ["b.batchuploadtype = 'B'"]
    params: list[object] = []
    if begin:
        params.append(begin)
        conds.append(f'CAST(b.uploaddate AS DATE) >= CAST(${len(params)} AS DATE)')
    if end:
        params.append(end)
        conds.append(f'CAST(b.uploaddate AS DATE) <= CAST(${len(params)} AS DATE)')
    if (search or '').strip():
        params.append(f'%{search.strip()}%')
        idx = len(params)
        conds.append(
            f"(COALESCE(b.filename, '') ILIKE ${idx} OR COALESCE(b.description, '') ILIKE ${idx})"
        )
    where, params = add_branch_filter('WHERE ' + ' AND '.join(conds), params, 'b.branchcode', scope_branch)

    total_row = await fetch_one(f'SELECT COUNT(*) AS cnt FROM transaction.batchupload b {where}', *params)
    total = int(total_row['cnt']) if total_row else 0
    offset = (page - 1) * limit
    rows = await fetch_all(
        f"""{_BATCH_SELECT}
            {where}
            ORDER BY b.uploaddate DESC, b.batchid DESC
            LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}""",
        *params, limit, offset,
    )
    return rows, total


async def get_batch_by_id(batch_id: int, scope_branch: str | None = None) -> dict | None:
    """Header batch 'B'; batch 'M' / cabang lain (scope) → None (404)."""
    sql, params = add_branch_filter(
        f"""{_BATCH_SELECT}
            WHERE b.batchid = $1
              AND b.batchuploadtype = 'B'""",
        [batch_id], 'b.branchcode', scope_branch,
    )
    return await fetch_one(sql, *params)


async def get_batch_items(batch_id: int) -> list[dict]:
    return await fetch_all(
        """SELECT bi.batchitemid,
                  CAST(CAST(bi.transactiondate AS DATE) AS VARCHAR) AS transactiondate,
                  COALESCE(bi.description, '') AS description,
                  COALESCE(bi.amount, 0) AS amount,
                  bi.donorid,
                  COALESCE(bi.donornamefromdesc, '') AS donornamefromdesc,
                  COALESCE(bi.iscreatenewdonor, 'F') AS iscreatenewdonor,
                  COALESCE(t.transactionno, bi.transactionno) AS tx_no
           FROM transaction.batchuploaditem bi
           LEFT JOIN transaction.transaction t ON t.transactionid = bi.transactionid
           WHERE bi.batchid = $1
           ORDER BY bi.batchitemid""",
        batch_id,
    )


async def get_batch_transaction_dates(batch_id: int, conn=None) -> list[date]:
    """Semua tanggal yang tersentuh hapus batch: tanggal jurnal, actualdate transaksi, dan
    tanggal item (K2 — periode SEMUA tanggal harus terbuka)."""
    rows = await fetch_all(
        """SELECT DISTINCT d FROM (
               SELECT CAST(h.transactiondate AS DATE) AS d
               FROM transaction.batchuploaditem h
               WHERE h.batchid = $1
               UNION
               SELECT CAST(t.actualdate AS DATE) AS d
               FROM transaction.batchuploaditem h
               JOIN transaction.transaction t ON t.transactionid = h.transactionid
               WHERE h.batchid = $1
               UNION
               SELECT CAST(j.journal_date AS DATE) AS d
               FROM transaction.batchuploaditem h
               JOIN transaction.transaction t ON t.transactionid = h.transactionid
               JOIN transaction.journal j ON j.journal_no = t.journalno
               WHERE h.batchid = $1
           ) x
           WHERE d IS NOT NULL
           ORDER BY d""",
        batch_id, conn=conn,
    )
    return [to_posting_date(r['d']) for r in rows]


async def get_batch_integrity(batch_id: int, conn=None) -> dict | None:
    """totalrecord header, jumlah item, dan jumlah transaksi SDULBA tertaut (guard anomali m7)."""
    return await fetch_one(
        """SELECT COALESCE(b.totalrecord, 0) AS totalrecord,
                  (SELECT COUNT(*) FROM transaction.batchuploaditem i
                    WHERE i.batchid = b.batchid) AS item_count,
                  (SELECT COUNT(DISTINCT t.transactionid)
                     FROM transaction.batchuploaditem i
                     JOIN transaction.transaction t ON t.transactionid = i.transactionid
                    WHERE i.batchid = b.batchid AND t.transactioncode = 'SDULBA') AS tx_count
           FROM transaction.batchupload b
           WHERE b.batchid = $1 AND b.batchuploadtype = 'B'""",
        batch_id, conn=conn,
    )


async def has_pending_delete_submission(batch_id: int) -> bool:
    row = await fetch_one(
        f"""SELECT id
            FROM otorisasi.submission
            WHERE entity_type = '{ENTITY_DELETE}'
              AND status IN ('PENDING', 'PROCESSING')
              AND CAST(payload->>'batch_id' AS INTEGER) = $1
            LIMIT 1""",
        batch_id,
    )
    return row is not None
