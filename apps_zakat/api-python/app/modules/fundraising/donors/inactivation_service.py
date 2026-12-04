"""Non Aktivasi Donatur ("Muzakki Autodebet") — preview kandidat + aksi massal (Opsi A).

Parity `fDonorInactivated_data.py` (GetData/ProcessNonaktifasi), diperketat:
- `cutoff_date ≤ hari ini` divalidasi di SERVER (legacy hanya klien, handler-nya bug);
- proses menghitung ulang kandidat dan wajib cocok dengan `expected_count` (409 bila beda);
- semua tulis (uploadbatch + tmp_donorinactivated + UPDATE donor) dalam SATU transaksi;
- user single-branch hanya menyentuh donatur cabangnya.
Semantik kandidat TIDAK diubah (D4: tanpa filter "autodebet" — label menyesatkan, lihat specs).
"""

from __future__ import annotations

import io
from datetime import date, datetime

from app.modules.fundraising.donors.extras_common import ServiceError
from app.shared.actor import require_actor
from app.shared.db import fetch_all, fetch_one, get_pool
from app.shared.xlsx import safe_cell

MAX_EXPORT_ROWS = 50000

_CANDIDATE_CTE = """
    SELECT di.donorid AS donor_id, d.donorno AS donor_no, d.donorname AS donor_name,
           MAX(t.actualdate) AS last_transaction_date
    FROM transaction.transaction t
    JOIN transaction.transactionitem ti ON t.transactionid = ti.transactionid
    JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
    JOIN fund.individualdonor di ON di.donorid = ati.donorid
    JOIN fund.donor d ON d.donorid = di.donorid AND COALESCE(d.status, 'A') = 'A'
    WHERE ati.donorid IS NOT NULL
      AND COALESCE(di.isinternalemployee, 'F') = 'F'
      AND ti.mutationtype = 'C'
      AND ati.donorid <> 1
      {branch}
    GROUP BY di.donorid, d.donorno, d.donorname
    HAVING CAST(MAX(t.actualdate) AS date) <= $1
"""


def parse_cutoff(cutoff_date: str, today: date | None = None) -> date:
    try:
        cutoff = date.fromisoformat(cutoff_date)
    except (TypeError, ValueError):
        raise ServiceError(422, "VALIDATION_ERROR", "Format tanggal harus YYYY-MM-DD")
    if cutoff > (today or date.today()):
        raise ServiceError(422, "VALIDATION_ERROR", "Tanggal Batas tidak bisa lebih dari tanggal hari ini")
    return cutoff


def _candidate_sql(scope_branch: str | None) -> tuple[str, list]:
    """(CTE kandidat, params awal). `$1` = cutoff, `$2` = scope_branch bila ada."""
    if scope_branch:
        return _CANDIDATE_CTE.format(branch="AND TRIM(d.branchcode) = $2"), [scope_branch]
    return _CANDIDATE_CTE.format(branch=""), []


async def list_candidates(cutoff_date: str, page: int, page_size: int, scope_branch: str | None) -> dict:
    cutoff = parse_cutoff(cutoff_date)
    page = max(1, page)
    page_size = max(1, min(200, page_size))
    cte, extra = _candidate_sql(scope_branch)
    params = [cutoff, *extra]
    # Satu evaluasi kandidat (query berat ~3 dtk di dev): total lewat window COUNT.
    rows = await fetch_all(
        f"""SELECT donor_id, donor_no, donor_name,
                   to_char(last_transaction_date, 'YYYY-MM-DD') AS last_transaction_date,
                   CAST(COUNT(*) OVER () AS integer) AS total_count
            FROM ({cte}) x ORDER BY x.last_transaction_date, donor_id
            LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}""",
        *params, page_size, (page - 1) * page_size,
    )
    total = int(rows[0]["total_count"]) if rows else 0
    if not rows and page > 1:
        total = int((await fetch_one(f"SELECT CAST(COUNT(*) AS INTEGER) AS c FROM ({cte}) x", *params) or {}).get("c", 0))
    return {
        "rows": [{k: v for k, v in dict(r).items() if k != "total_count"} for r in rows],
        "pagination": {
            "page": page, "limit": page_size, "total": total,
            "total_pages": (total + page_size - 1) // page_size if total else 0,
        },
        "total_count": total,
    }


async def export_candidates(cutoff_date: str, scope_branch: str | None) -> list[dict]:
    cutoff = parse_cutoff(cutoff_date)
    cte, extra = _candidate_sql(scope_branch)
    rows = await fetch_all(
        f"""SELECT donor_id, donor_no, donor_name,
                   to_char(last_transaction_date, 'DD-MM-YYYY') AS last_transaction_date
            FROM ({cte}) x ORDER BY x.last_transaction_date, donor_id LIMIT {MAX_EXPORT_ROWS}""",
        cutoff, *extra,
    )
    return [dict(r) for r in rows]


def build_xlsx(cutoff_date: str, rows: list[dict]) -> bytes:
    import openpyxl
    from openpyxl.styles import Font

    cutoff = date.fromisoformat(cutoff_date)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Non Aktivasi Donatur"
    ws["A3"] = f"Tanggal Batas Donasi Akhir {cutoff.strftime('%d-%m-%Y')}"
    ws["A3"].font = Font(bold=True)
    for col, h in enumerate(["No", "Tgl Transaksi Terakhir", "ID Donatur", "Nama Donatur"], 1):
        ws.cell(row=5, column=col, value=h).font = Font(bold=True)
    for n, r in enumerate(rows, 1):
        ws.cell(row=5 + n, column=1, value=n)
        ws.cell(row=5 + n, column=2, value=safe_cell(r["last_transaction_date"]))
        ws.cell(row=5 + n, column=3, value=safe_cell(r["donor_no"] or ""))
        ws.cell(row=5 + n, column=4, value=safe_cell(r["donor_name"] or ""))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _affected(status: str) -> int:
    """asyncpg `execute` → 'INSERT 0 n' / 'UPDATE n'."""
    try:
        return int(str(status).split()[-1])
    except (ValueError, IndexError):
        return -1


async def process_inactivation(
    cutoff_date: str, expected_count: int, scope_branch: str | None, actor_id: str | None,
) -> dict:
    actor = require_actor(actor_id, "user_id")
    cutoff = parse_cutoff(cutoff_date)
    cte, extra = _candidate_sql(scope_branch)
    params = [cutoff, *extra]
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            batch_id = int(await conn.fetchval("SELECT nextval('migration.seq_uploadbatch')"))
            await conn.execute(
                "INSERT INTO migration.uploadbatch (id_batch, upload_date, user_input) VALUES ($1, $2, $3)",
                batch_id, datetime.now(), actor.upper()[:20],
            )
            # Kandidat dihitung ulang di server (daftar klien diabaikan) dan dievaluasi SEKALI.
            n_ins = _affected(await conn.execute(
                f"""INSERT INTO migration.tmp_donorinactivated (id_batch, donorid, donorname, lasttrxdate)
                    SELECT CAST(${len(params) + 1} AS integer), donor_id, donor_name, last_transaction_date
                    FROM ({cte}) c""",
                *params, batch_id,
            ))
            if n_ins == 0:
                raise ServiceError(422, "VALIDATION_ERROR", "Tidak ada donatur yang memenuhi kriteria non aktivasi")
            if n_ins != int(expected_count):
                # Rollback penuh: tidak ada batch / donor yang tersentuh.
                raise ServiceError(
                    409, "COUNT_MISMATCH",
                    f"Jumlah kandidat berubah sejak preview (preview {expected_count}, sekarang {n_ins}). "
                    "Tampilkan ulang daftar sebelum memproses",
                )
            n_upd = _affected(await conn.execute(
                """UPDATE fund.donor d SET status = 'N', nonactivedate = $1, nonactiveuser = $2
                   WHERE COALESCE(d.status, 'A') = 'A' AND EXISTS (
                       SELECT 1 FROM migration.tmp_donorinactivated x
                       WHERE x.id_batch = $3 AND x.donorid = d.donorid)""",
                datetime.now(), actor.upper()[:30], batch_id,
            ))
            if n_upd != n_ins:
                raise ServiceError(409, "COUNT_MISMATCH", "Data berubah saat diproses, silakan ulangi")
    return {"batch_id": batch_id, "affected": n_upd}
