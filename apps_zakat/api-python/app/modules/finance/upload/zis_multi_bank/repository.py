from __future__ import annotations

from app.shared.db import fetch_all, fetch_one
from app.shared.scope import add_branch_filter


async def get_known_bank_accounts() -> set[str]:
    """Ambil daftar bankaccountno yang terdaftar di transaction.cashaccount."""
    rows = await fetch_all(
        """SELECT bankaccountno
           FROM transaction.cashaccount
           WHERE bankaccountno IS NOT NULL AND bankaccountno <> ''"""
    )
    return {str(r['bankaccountno']).strip() for r in rows if r['bankaccountno']}


async def get_existing_batch_item_keys() -> set[tuple[str, str, float, str]]:
    """Ambil kunci duplikat (tanggal, keterangan, nominal, no_ref) dari batchuploaditem."""
    rows = await fetch_all(
        """SELECT CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS tdate,
                  COALESCE(description, '') AS description,
                  COALESCE(amount, 0) AS amount,
                  COALESCE(referenceno, '') AS referenceno
           FROM transaction.batchuploaditem"""
    )
    return {
        (
            r['tdate'] or '',
            str(r['description'] or '').strip(),
            round(float(r['amount'] or 0), 2),
            str(r['referenceno'] or '').strip(),
        )
        for r in rows
    }


async def get_individual_donor_map() -> dict[str, int]:
    """Ambil peta {UPPER(donorname): donorid} untuk donatur individu aktif."""
    rows = await fetch_all(
        """SELECT d.donorid, d.donorname
           FROM fund.donor d
           JOIN fund.individualdonor di ON di.donorid = d.donorid
           WHERE COALESCE(d.status, 'A') <> 'N'
             AND d.donorname IS NOT NULL
           ORDER BY d.donorid"""
    )
    result: dict[str, int] = {}
    for r in rows:
        name = str(r['donorname'] or '').replace('"', '').strip().upper()
        if name and name not in result:
            result[name] = int(r['donorid'])
    return result


async def get_default_donor_id() -> int:
    """Ambil DEF_DONOR dari transaction.parameterglobal (fallback 1)."""
    row = await fetch_one(
        """SELECT nilai_parameter
           FROM transaction.parameterglobal
           WHERE kode_parameter = 'DEF_DONOR'"""
    )
    if row and row['nilai_parameter'] is not None:
        return int(row['nilai_parameter'])
    return 1


async def list_batches(
    *,
    page: int,
    limit: int,
    begin: str | None,
    end: str | None,
    search: str,
    branch_code: str,
) -> tuple[list[dict], int]:
    """Daftar batch Upload ZIS Multi Bank (hardcoded batchuploadtype='M')."""
    conds = ["b.batchuploadtype = 'M'"]
    params: list[object] = []

    if begin:
        params.append(begin)
        conds.append(f"CAST(b.uploaddate AS DATE) >= CAST(${len(params)} AS DATE)")
    if end:
        params.append(end)
        conds.append(f"CAST(b.uploaddate AS DATE) <= CAST(${len(params)} AS DATE)")
    if branch_code:
        params.append(branch_code)
        conds.append(f"COALESCE(b.branchcode, '') = ${len(params)}")
    if search.strip():
        params.append(f"%{search.strip()}%")
        idx = len(params)
        conds.append(
            f"(COALESCE(b.filename, '') ILIKE ${idx} OR COALESCE(b.description, '') ILIKE ${idx})"
        )

    where = 'WHERE ' + ' AND '.join(conds)
    total_row = await fetch_one(
        f"SELECT COUNT(*) AS cnt FROM transaction.batchupload b {where}",
        *params,
    )
    total = int(total_row['cnt']) if total_row else 0

    offset = (page - 1) * limit
    params_paged = [*params, limit, offset]
    rows = await fetch_all(
        f"""SELECT b.batchid,
                   COALESCE(b.filename, '') AS filename,
                   COALESCE(b.description, '') AS description,
                   CAST(CAST(b.uploaddate AS DATE) AS VARCHAR) AS uploaddate,
                   COALESCE(b.uploaduser, '') AS uploaduser,
                   COALESCE(b.branchcode, '') AS branchcode,
                   COALESCE(b.totalrecord, 0) AS totalrecord,
                   COALESCE(b.totalamount, 0) AS totalamount,
                   COALESCE(b.authstatus, 'P') AS authstatus,
                   b.authorizeduser
            FROM transaction.batchupload b
            {where}
            ORDER BY b.uploaddate DESC, b.batchid DESC
            LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}""",
        *params_paged,
    )
    return rows, total


async def get_batch_by_id(batch_id: int, scope_branch: str | None = None) -> dict | None:
    """Ambil header batch Upload ZIS Multi Bank (batchuploadtype='M').

    `scope_branch` terisi → batch cabang lain = None.
    """
    sql, params = add_branch_filter(
        """SELECT b.batchid,
                  COALESCE(b.filename, '') AS filename,
                  COALESCE(b.description, '') AS description,
                  CAST(CAST(b.uploaddate AS DATE) AS VARCHAR) AS uploaddate,
                  COALESCE(b.uploaduser, '') AS uploaduser,
                  COALESCE(b.branchcode, '') AS branchcode,
                  COALESCE(b.totalrecord, 0) AS totalrecord,
                  COALESCE(b.totalamount, 0) AS totalamount,
                  COALESCE(b.authstatus, 'P') AS authstatus,
                  b.authorizeduser
           FROM transaction.batchupload b
           WHERE b.batchid = $1
             AND b.batchuploadtype = 'M'""",
        [batch_id],
        'b.branchcode',
        scope_branch,
    )
    return await fetch_one(sql, *params)


async def get_batch_items(batch_id: int) -> list[dict]:
    """Ambil semua item batch Upload ZIS Multi Bank beserta transactionno."""
    return await fetch_all(
        """SELECT bi.batchitemid,
                  COALESCE(bi.bankaccountno, '') AS bankaccountno,
                  CAST(CAST(bi.transactiondate AS DATE) AS VARCHAR) AS transactiondate,
                  COALESCE(bi.description, '') AS description,
                  COALESCE(bi.referenceno, '') AS referenceno,
                  COALESCE(bi.amount, 0) AS amount,
                  bi.donorid,
                  COALESCE(bi.donornamefromdesc, '') AS donornamefromdesc,
                  COALESCE(bi.iscreatenewdonor, 'F') AS iscreatenewdonor,
                  t.transactionno AS tx_no,
                  COALESCE(bi.amountzakatprofesi, 0) AS amountzakatprofesi,
                  COALESCE(bi.amountzakatmaal, 0) AS amountzakatmaal,
                  COALESCE(bi.amountzakatfitrah, 0) AS amountzakatfitrah,
                  COALESCE(bi.amountzakatperusahaan, 0) AS amountzakatperusahaan,
                  COALESCE(bi.amountinfaq, 0) AS amountinfaq,
                  COALESCE(bi.amountinfaqterikat, 0) AS amountinfaqterikat,
                  COALESCE(bi.amountdpu, 0) AS amountdpu,
                  COALESCE(bi.amountanakyatim, 0) AS amountanakyatim,
                  COALESCE(bi.amountanakasuh, 0) AS amountanakasuh,
                  COALESCE(bi.amounttitipanwakaf, 0) AS amounttitipanwakaf,
                  COALESCE(bi.amounttitipanqurban, 0) AS amounttitipanqurban,
                  COALESCE(bi.amountqurban, 0) AS amountqurban,
                  COALESCE(bi.amountnonhalal, 0) AS amountnonhalal,
                  COALESCE(bi.amountfidyah, 0) AS amountfidyah
           FROM transaction.batchuploaditem bi
           LEFT JOIN transaction.transaction t ON t.transactionid = bi.transactionid
           WHERE bi.batchid = $1
           ORDER BY bi.batchitemid""",
        batch_id,
    )


async def has_pending_delete_submission(batch_id: int) -> bool:
    """Cek apakah batch sedang memiliki pengajuan hapus PENDING/PROCESSING."""
    row = await fetch_one(
        """SELECT id
           FROM otorisasi.submission
           WHERE entity_type = 'zis_multi_bank_delete'
             AND status IN ('PENDING', 'PROCESSING')
             AND CAST(payload->>'batch_id' AS INTEGER) = $1
           LIMIT 1""",
        batch_id,
    )
    return row is not None
