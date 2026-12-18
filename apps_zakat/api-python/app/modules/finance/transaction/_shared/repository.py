from __future__ import annotations
from datetime import date
from app.shared.db import fetch_all, fetch_one, get_pool
from app.shared.scope import add_branch_filter


async def get_bank_accounts() -> set[str]:
    """Return set of known bankaccountno from transaction.cashaccount."""
    rows = await fetch_all(
        "SELECT bankaccountno FROM transaction.cashaccount WHERE bankaccountno IS NOT NULL"
    )
    return {r['bankaccountno'] for r in rows if r['bankaccountno']}


async def get_existing_refs() -> set[tuple]:
    """Return set of (referenceno, transactiondate::date::text, amount) already in batchuploaditem."""
    rows = await fetch_all(
        """SELECT referenceno, to_char(transactiondate, 'YYYY-MM-DD') AS tdate, amount
           FROM transaction.batchuploaditem
           WHERE referenceno IS NOT NULL"""
    )
    return {(r['referenceno'], r['tdate'] or '', float(r['amount'] or 0)) for r in rows}


async def insert_batch(
    *,
    filename: str,
    branch_code: str,
    upload_user: str,
    total_record: int,
    total_amount: float,
) -> int:
    """Insert into transaction.batchupload, return batchid."""
    from datetime import datetime, timezone
    pool = get_pool()
    async with pool.acquire() as conn:
        batch_id = await conn.fetchval(
            "SELECT nextval('transaction.seq_batchupload')"
        )
        await conn.execute(
            """INSERT INTO transaction.batchupload
               (batchid, filename, branchcode, uploaduser, uploaddate,
                totalrecord, totalamount, batchuploadtype, authstatus)
               VALUES ($1,$2,$3,$4,$5,$6,$7,'M','P')""",
            batch_id, filename, branch_code, upload_user,
            datetime.now(timezone.utc), total_record, total_amount,
        )
    return batch_id


async def insert_batch_items(batch_id: int, rows: list[dict]) -> None:
    """Bulk insert batchuploaditem rows."""
    pool = get_pool()
    async with pool.acquire() as conn:
        for row in rows:
            item_id = await conn.fetchval(
                "SELECT nextval('transaction.seq_batchuploaditem')"
            )
            await conn.execute(
                """INSERT INTO transaction.batchuploaditem
                   (batchitemid, batchid, transactiondate, amount, description,
                    referenceno, bankaccountno, validationstatus,
                    amountzakatprofesi, amountzakatmaal, amountzakatfitrah,
                    amountzakatperusahaan, amountinfaq, amountinfaqterikat,
                    amountdpu, amountanakyatim, amountanakasuh,
                    amounttitipanwakaf, amounttitipanqurban,
                    amountqurban, amountnonhalal, amountfidyah)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,
                           $9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22)""",
                item_id, batch_id,
                row['tanggal'], row['total_kredit'], row['keterangan'],
                row['no_ref'], row['no_rekening'],
                'T' if row['status'] == 'valid' else 'F',
                row['zakat_profesi'], row['zakat_maal'], row['zakat_fitrah'],
                row['zakat_perusahaan'], row['infaq'], row['infaq_terikat'],
                row['dpu'], row['anak_yatim'], row['anak_asuh'],
                row['titipan_wakaf'], row['titipan_qurban'],
                row['qurban'], row['non_halal'], row['fidyah'],
            )


async def list_batches(
    begin: date | None,
    end: date | None,
    status: str | None,
    scope_branch: str | None = None,
) -> list[dict]:
    conds = ["batchuploadtype = 'M'"]
    params: list = []
    if begin:
        params.append(begin)
        conds.append(f"CAST(uploaddate AS DATE) >= ${len(params)}")
    if end:
        params.append(end)
        conds.append(f"CAST(uploaddate AS DATE) <= ${len(params)}")
    if status and status.upper() in ('P', 'A'):
        params.append(status.upper())
        conds.append(f"COALESCE(authstatus,'P') = ${len(params)}")
    # M3: user single-branch hanya melihat batch cabangnya (scope_branch dari BFF).
    sql, params = add_branch_filter(
        """SELECT batchid, filename, uploaddate, uploaduser, branchcode,
                  COALESCE(totalrecord,0) AS totalrecord,
                  COALESCE(totalamount,0) AS totalamount,
                  COALESCE(authstatus,'P') AS authstatus
           FROM transaction.batchupload
           WHERE """ + ' AND '.join(conds),
        params,
        'branchcode',
        scope_branch,
    )
    rows = await fetch_all(sql + " ORDER BY uploaddate DESC LIMIT 500", *params)
    return rows


async def get_batch(batch_id: int, scope_branch: str | None = None) -> dict | None:
    """Header batch; `scope_branch` terisi → batch cabang lain = None."""
    sql, params = add_branch_filter(
        """SELECT batchid, filename, uploaddate, uploaduser, branchcode,
                  COALESCE(totalrecord,0) AS totalrecord,
                  COALESCE(totalamount,0) AS totalamount,
                  COALESCE(authstatus,'P') AS authstatus,
                  authorizeduser
           FROM transaction.batchupload
           WHERE batchid = $1""",
        [batch_id],
        'branchcode',
        scope_branch,
    )
    return await fetch_one(sql, *params)


async def get_batch_header(batch_id: int, scope_branch: str | None = None) -> dict | None:
    """Ambil header batch untuk validasi cepat sebelum approve.

    `scope_branch` terisi → batch cabang lain = None (404 di router).
    """
    sql, params = add_branch_filter(
        "SELECT batchid, authstatus, uploaduser FROM transaction.batchupload WHERE batchid = $1",
        [batch_id],
        'branchcode',
        scope_branch,
    )
    return await fetch_one(sql, *params)


async def claim_batch_processing(batch_id: int) -> bool:
    """Klaim atomik authstatus P/NULL/F → 'Q' (processing) sebelum background task.

    Satu statement UPDATE bersyarat + RETURNING, jadi dua approve bersamaan hanya
    satu yang mendapat baris. 'F' (gagal) boleh diulang: item yang sudah 'A' dilewati
    oleh approve_batch. Returns False jika batch sudah 'A'/'Q' (atau tidak ada).

    Dalam transaksi yang sama dicatat `otorisasi.batch_processing` (started_at /
    heartbeat_at) agar sweeper S15 tahu kapan batch mulai diproses.
    """
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """UPDATE transaction.batchupload SET authstatus = 'Q'
                   WHERE batchid = $1 AND COALESCE(authstatus, 'P') IN ('P', 'F')
                   RETURNING batchid""",
                batch_id,
            )
            if row is None:
                return False
            await conn.execute(
                """INSERT INTO otorisasi.batch_processing (batchid, started_at, heartbeat_at, error)
                   VALUES ($1, NOW(), NOW(), NULL)
                   ON CONFLICT (batchid) DO UPDATE
                   SET started_at = NOW(), heartbeat_at = NOW(), error = NULL""",
                batch_id,
            )
            return True


async def set_batch_failed(batch_id: int, error: str | None = None) -> None:
    """Set authstatus='F' (failed) jika background task gagal (+ simpan pesan)."""
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "UPDATE transaction.batchupload SET authstatus = 'F' WHERE batchid = $1",
                batch_id,
            )
            await conn.execute(
                """INSERT INTO otorisasi.batch_processing (batchid, error)
                   VALUES ($1, $2)
                   ON CONFLICT (batchid) DO UPDATE SET error = EXCLUDED.error""",
                batch_id, (error or 'Proses otorisasi batch gagal')[:500],
            )


async def lock_batch_for_item(conn, batch_id: int) -> bool:
    """Dipanggil di dalam transaksi per item: kunci header batch, pastikan masih 'Q'
    (belum ditandai 'F' oleh sweeper), lalu perbarui heartbeat. False → hentikan."""
    row = await conn.fetchrow(
        """SELECT authstatus FROM transaction.batchupload
           WHERE batchid = $1 FOR UPDATE""",
        batch_id,
    )
    if row is None or row['authstatus'] != 'Q':
        return False
    await conn.execute(
        """INSERT INTO otorisasi.batch_processing (batchid) VALUES ($1)
           ON CONFLICT (batchid) DO UPDATE SET heartbeat_at = NOW()""",
        batch_id,
    )
    return True


async def sweep_stale_batches(older_than_minutes: int, error_msg: str) -> list[int]:
    """S15: batch 'Q' tanpa heartbeat > N menit → 'F' + pesan.

    Batch 'Q' yang belum punya baris pelacak (diklaim sebelum migrasi 006) diberi
    baris baru dengan heartbeat = NOW(), sehingga baru ditandai gagal N menit kemudian.
    Batch yang masih berjalan memperbarui heartbeat tiap item, jadi tidak tersentuh.
    """
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """INSERT INTO otorisasi.batch_processing (batchid)
                   SELECT b.batchid FROM transaction.batchupload b
                   WHERE b.authstatus = 'Q'
                   ON CONFLICT (batchid) DO NOTHING""",
            )
            rows = await conn.fetch(
                """UPDATE transaction.batchupload b
                   SET authstatus = 'F'
                   FROM otorisasi.batch_processing bp
                   WHERE bp.batchid = b.batchid
                     AND b.authstatus = 'Q'
                     AND bp.heartbeat_at < NOW() - make_interval(mins => $1)
                   RETURNING b.batchid""",
                older_than_minutes,
            )
            ids = [int(r['batchid']) for r in rows]
            if ids:
                await conn.execute(
                    """UPDATE otorisasi.batch_processing SET error = $2
                       WHERE batchid = ANY(CAST($1 AS INTEGER[]))""",
                    ids, error_msg[:500],
                )
    return ids


async def get_batch_items(batch_id: int) -> list[dict]:
    return await fetch_all(
        """SELECT batchitemid, transactiondate, amount, description, referenceno,
                  bankaccountno, validationstatus,
                  amountzakatprofesi, amountzakatmaal, amountzakatfitrah,
                  amountzakatperusahaan, amountinfaq, amountinfaqterikat,
                  amountdpu, amountanakyatim, amountanakasuh,
                  amounttitipanwakaf, amounttitipanqurban,
                  amountqurban, amountnonhalal, amountfidyah,
                  transactionno
           FROM transaction.batchuploaditem
           WHERE batchid = $1
           ORDER BY batchitemid""",
        batch_id,
    )
