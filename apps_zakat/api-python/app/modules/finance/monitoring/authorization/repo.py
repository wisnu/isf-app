from __future__ import annotations
import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator
from app.shared.db import fetch_all, fetch_one, get_pool
from app.shared.scope import add_branch_filter
from .upload_summary import LIST_PAYLOAD_SQL


async def create_submission(
    entity_type: str, module: str, branch_code: str,
    payload: dict, submitted_by: str,
) -> int:
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """INSERT INTO otorisasi.submission
               (entity_type, module, branch_code, payload, submitted_by)
               VALUES ($1, $2, $3, CAST($4 AS jsonb), $5)
               RETURNING id""",
            entity_type, module, branch_code, json.dumps(payload), submitted_by,
        )
        if row is None:
            raise RuntimeError("INSERT into otorisasi.submission returned no row")
        return int(row['id'])


async def get_submission(
    submission_id: int, scope_branch: str | None = None, *, submitted_by: str | None = None,
) -> dict | None:
    """Detail submission; `scope_branch` terisi → submission cabang lain = None."""
    sql, params = add_branch_filter(
        """SELECT s.*, ec.label AS entity_label, ec.level_required, ec.menu_key
           FROM otorisasi.submission s
           LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
           WHERE s.id = $1""",
        [submission_id],
        "s.branch_code",
        scope_branch,
    )
    if submitted_by is not None:
        params.append(submitted_by)
        sql += f" AND s.submitted_by = ${len(params)}"
    row = await fetch_one(sql, *params)
    if row is None:
        return None
    r = dict(row)
    if isinstance(r.get('payload'), str):
        r['payload'] = json.loads(r['payload'])
    return r


async def submission_ids_in_scope(ids: list[int], scope_branch: str) -> set[int]:
    """Subset `ids` yang submission-nya milik `scope_branch` (untuk bulk approve/reject)."""
    if not ids:
        return set()
    rows = await fetch_all(
        """SELECT id FROM otorisasi.submission
           WHERE id = ANY(CAST($1 AS INTEGER[])) AND branch_code = $2""",
        [int(i) for i in ids],
        scope_branch,
    )
    return {int(r['id']) for r in rows}


async def get_approval_log(submission_id: int) -> list[dict]:
    return await fetch_all(
        """SELECT * FROM otorisasi.approval_log
           WHERE submission_id = $1 ORDER BY level, logged_at""",
        submission_id,
    )


async def submit_submission(submission_id: int, payload: dict | None = None) -> bool:
    """DRAFT/REJECTED → PENDING secara atomik; simpan ulang payload bila diperbarui guard. False bila status sudah berubah."""
    async with get_pool().acquire() as conn:
        if payload is None:
            row = await conn.fetchrow(
                """UPDATE otorisasi.submission
                   SET status = 'PENDING', level_current = 1,
                       submitted_at = NOW(), updated_at = NOW()
                   WHERE id = $1 AND status IN ('DRAFT', 'REJECTED')
                   RETURNING id""",
                submission_id,
            )
        else:
            row = await conn.fetchrow(
                """UPDATE otorisasi.submission
                   SET status = 'PENDING', level_current = 1,
                       payload = CAST($2 AS jsonb),
                       submitted_at = NOW(), updated_at = NOW()
                   WHERE id = $1 AND status IN ('DRAFT', 'REJECTED')
                   RETURNING id""",
                submission_id, json.dumps(payload),
            )
        return row is not None


async def update_payload(submission_id: int, payload: dict, submitted_by: str) -> bool:
    """Edit payload → DRAFT hanya bila masih DRAFT/REJECTED milik `submitted_by`."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET payload = CAST($1 AS jsonb), status = 'DRAFT', updated_at = NOW()
               WHERE id = $2 AND status IN ('DRAFT', 'REJECTED') AND submitted_by = $3
               RETURNING id""",
            json.dumps(payload), submission_id, submitted_by,
        )
        return row is not None


async def delete_submission(submission_id: int, submitted_by: str) -> bool:
    """Hapus hanya bila masih DRAFT/REJECTED milik `submitted_by`."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """DELETE FROM otorisasi.submission
               WHERE id = $1 AND status IN ('DRAFT', 'REJECTED') AND submitted_by = $2
               RETURNING id""",
            submission_id, submitted_by,
        )
        return row is not None


async def insert_approval_log(
    submission_id: int, level: int, authorizer_id: str,
    status: str, notes: str | None,
) -> int:
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """INSERT INTO otorisasi.approval_log
               (submission_id, level, authorizer_id, status, notes)
               VALUES ($1, $2, $3, $4, $5) RETURNING id""",
            submission_id, level, authorizer_id, status, notes,
        )
        if row is None:
            raise RuntimeError("INSERT into otorisasi.approval_log returned no row")
        return int(row['id'])


async def reject_submission_db(submission_id: int) -> None:
    async with get_pool().acquire() as conn:
        await conn.execute(
            """UPDATE otorisasi.submission
               SET status = 'REJECTED', updated_at = NOW() WHERE id = $1""",
            submission_id,
        )


async def list_submissions(
    module: str | None = None,
    entity_type: str | None = None,
    status: str | list[str] | None = None,
    submitted_by: str | None = None,
    branch: str | None = None,
    branch_access: str = 'single',
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    page_size: int = 25,
    exclude_entity_types: list[str] | None = None,
    include_entity_types: list[str] | None = None,
) -> tuple[list[dict], int]:
    # `exclude_entity_types`: entity yang tidak boleh dilihat pemanggil (gate per-entity BFF).
    # `status`: satu status atau daftar (mis. PENDING+PROCESSING). Nilai sudah divalidasi
    # allowlist di router; di SQL dipakai sebagai array (= ANY), NULL = tanpa filter.
    statuses = [status] if isinstance(status, str) else (list(status) if status else None)
    excluded = list(exclude_entity_types) if exclude_entity_types else None
    # include = allow-list ketat (hanya entity ini); None = tanpa batasan.
    included = list(include_entity_types) if include_entity_types is not None else None
    total_row = await fetch_one(
        """SELECT COUNT(*) AS n FROM otorisasi.submission s
           WHERE (CAST($1 AS text) IS NULL OR s.module = $1)
             AND (CAST($2 AS text) IS NULL OR s.entity_type = $2)
             AND (CAST($3 AS text[]) IS NULL OR s.status = ANY(CAST($3 AS text[])))
             AND (CAST($4 AS text) IS NULL OR s.submitted_by = $4)
             AND (CAST($5 AS text) IS NULL OR $6 = 'all' OR s.branch_code = $5)
             AND (CAST($7 AS text) IS NULL OR s.submitted_at >= CAST($7 AS date))
             AND (CAST($8 AS text) IS NULL OR s.submitted_at < CAST($8 AS date) + INTERVAL '1 day')
             AND (CAST($9 AS text[]) IS NULL OR NOT (s.entity_type = ANY(CAST($9 AS text[]))))
             AND (CAST($10 AS text[]) IS NULL OR s.entity_type = ANY(CAST($10 AS text[])))""",
        module, entity_type, statuses, submitted_by, branch, branch_access, date_from, date_to,
        excluded, included,
    )
    total = int(total_row['n']) if total_row else 0
    offset = (page - 1) * page_size
    rows = await fetch_all(
        f"""SELECT s.id, s.entity_type, s.module, s.branch_code,
                  {LIST_PAYLOAD_SQL} AS payload,
                  s.status, s.level_current, s.submitted_by, s.submitted_at,
                  s.result_entity_id, s.created_at, s.updated_at,
                  s.dispatch_error, s.dispatch_started_at, s.dispatched_at,
                  ec.label AS entity_label, ec.level_required
           FROM otorisasi.submission s
           LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
           WHERE (CAST($1 AS text) IS NULL OR s.module = $1)
             AND (CAST($2 AS text) IS NULL OR s.entity_type = $2)
             AND (CAST($3 AS text[]) IS NULL OR s.status = ANY(CAST($3 AS text[])))
             AND (CAST($4 AS text) IS NULL OR s.submitted_by = $4)
             AND (CAST($5 AS text) IS NULL OR $6 = 'all' OR s.branch_code = $5)
             AND (CAST($7 AS text) IS NULL OR s.submitted_at >= CAST($7 AS date))
             AND (CAST($8 AS text) IS NULL OR s.submitted_at < CAST($8 AS date) + INTERVAL '1 day')
             AND (CAST($11 AS text[]) IS NULL OR NOT (s.entity_type = ANY(CAST($11 AS text[]))))
             AND (CAST($12 AS text[]) IS NULL OR s.entity_type = ANY(CAST($12 AS text[])))
           ORDER BY s.created_at DESC
           LIMIT $9 OFFSET $10""",
        module, entity_type, statuses, submitted_by, branch, branch_access, date_from, date_to,
        page_size, offset, excluded, included,
    )
    return rows, total


async def get_entity_config(entity_type: str) -> dict | None:
    return await fetch_one(
        "SELECT * FROM otorisasi.entity_config WHERE entity_type = $1", entity_type,
    )


async def list_entity_configs(module: str | None = None) -> list[dict]:
    if module:
        return await fetch_all(
            "SELECT * FROM otorisasi.entity_config WHERE module = $1 ORDER BY entity_type",
            module,
        )
    return await fetch_all(
        "SELECT * FROM otorisasi.entity_config ORDER BY module, entity_type",
    )


async def get_user_limit(user_id: str, transaction_code: str) -> float:
    """Return nilai_limit user untuk transaction_code. 0.0 jika belum diset atau tidak ditemukan."""
    row = await fetch_one(
        """SELECT lt.nilai_limit
           FROM enterprise.limittransaksi lt
           JOIN transaction.transactiontype tt
             ON tt.jenis_limit = lt.jenis_limit
           WHERE lt.id_user = UPPER($1)
             AND tt.transactioncode = $2
           LIMIT 1""",
        user_id, transaction_code,
    )
    if not row or not row['nilai_limit']:
        return 0.0
    return float(row['nilai_limit'])


# ── Transactional state transitions (anti double-approve) ────────────────────
# Semua transisi status yang memicu dispatcher memakai UPDATE bersyarat
# (WHERE status = <expected>) + RETURNING, dan keputusan approve/reject dijalankan
# di dalam satu transaksi dengan SELECT ... FOR UPDATE. Dua request bersamaan untuk
# submission yang sama akan ter-serialisasi; yang kedua melihat status baru dan ditolak.


@asynccontextmanager
async def transaction() -> AsyncIterator[Any]:
    """Acquire connection + buka transaksi. Yield conn."""
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            yield conn


async def lock_submission(conn: Any, submission_id: int) -> dict | None:
    """SELECT ... FOR UPDATE pada baris submission (dalam transaksi caller)."""
    row = await conn.fetchrow(
        """SELECT s.*, ec.level_required
           FROM otorisasi.submission s
           LEFT JOIN otorisasi.entity_config ec ON ec.entity_type = s.entity_type
           WHERE s.id = $1
           FOR UPDATE OF s""",
        submission_id,
    )
    if row is None:
        return None
    r = dict(row)
    if isinstance(r.get('payload'), str):
        r['payload'] = json.loads(r['payload'])
    return r


async def insert_approval_log_tx(
    conn: Any, submission_id: int, level: int, authorizer_id: str,
    status: str, notes: str | None,
) -> int:
    row = await conn.fetchrow(
        """INSERT INTO otorisasi.approval_log
           (submission_id, level, authorizer_id, status, notes)
           VALUES ($1, $2, $3, $4, $5) RETURNING id""",
        submission_id, level, authorizer_id, status, notes,
    )
    if row is None:
        raise RuntimeError("INSERT into otorisasi.approval_log returned no row")
    return int(row['id'])


async def has_approved_in_current_round_tx(
    conn: Any, submission_id: int, authorizer_id: str, *, before_level: int,
) -> bool:
    """True jika `authorizer_id` sudah APPROVED pada LEVEL SEBELUMNYA (< before_level)
    di putaran submit yang sedang berjalan. Putaran = sejak `submitted_at` terakhir, sehingga
    approval sebelum submission ditolak & disubmit ulang tidak dihitung.

    Approval pada level yang sama tidak dihitung: bila dispatcher gagal, submission kembali
    PENDING di level yang sama dan approver level itu boleh mengotorisasi ulang (tanpa ini
    approver tunggal terkunci oleh approval-nya sendiri yang tidak pernah terposting).
    Dipanggil di dalam transaksi yang sama dengan lock_submission."""
    row = await conn.fetchrow(
        """SELECT 1
           FROM otorisasi.approval_log l
           JOIN otorisasi.submission s ON s.id = l.submission_id
           WHERE l.submission_id = $1
             AND l.status = 'APPROVED'
             AND UPPER(TRIM(l.authorizer_id)) = UPPER(TRIM($2))
             AND l.logged_at >= COALESCE(s.submitted_at, CAST('-infinity' AS timestamptz))
             AND l.level < $3
           LIMIT 1""",
        submission_id, authorizer_id, before_level,
    )
    return row is not None


async def transition_status(
    conn: Any, submission_id: int, from_status: str, to_status: str,
    *, clear_dispatch_error: bool = False,
) -> bool:
    """UPDATE status bersyarat. True jika baris benar-benar berpindah status."""
    row = await conn.fetchrow(
        """UPDATE otorisasi.submission
           SET status = $3, updated_at = NOW(),
               dispatch_error = CASE WHEN $4 THEN NULL ELSE dispatch_error END
           WHERE id = $1 AND status = $2
           RETURNING id""",
        submission_id, from_status, to_status, clear_dispatch_error,
    )
    return row is not None


async def advance_level_tx(conn: Any, submission_id: int, current_level: int) -> bool:
    """Naik level hanya jika masih PENDING di level yang sama."""
    row = await conn.fetchrow(
        """UPDATE otorisasi.submission
           SET level_current = $2 + 1, updated_at = NOW()
           WHERE id = $1 AND status = 'PENDING' AND level_current = $2
           RETURNING id""",
        submission_id, current_level,
    )
    return row is not None


async def authorize_tx(conn: Any, submission_id: int, from_status: str) -> bool:
    """Set AUTHORIZED (tanpa dispatcher) secara bersyarat."""
    row = await conn.fetchrow(
        """UPDATE otorisasi.submission
           SET status = 'AUTHORIZED', updated_at = NOW()
           WHERE id = $1 AND status = $2
           RETURNING id""",
        submission_id, from_status,
    )
    return row is not None


async def claim_for_bypass_dispatch(submission_id: int, from_status: str) -> bool:
    """Jalur bypass limit: klaim atomik from_status → PROCESSING sekaligus menandai
    dispatch_started_at (dispatcher dipanggil sinkron setelah ini). Ditolak bila
    submission sudah pernah didispatch."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET status = 'PROCESSING', dispatch_started_at = NOW(),
                   dispatch_error = NULL, updated_at = NOW()
               WHERE id = $1 AND status = $2 AND dispatched_at IS NULL
               RETURNING id""",
            submission_id, from_status,
        )
        return row is not None


async def claim_dispatch(submission_id: int) -> bool:
    """S14: klaim atomik hak menjalankan dispatcher (sekali seumur submission).
    Hanya lolos bila masih PROCESSING, belum pernah dimulai, dan belum didispatch."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET dispatch_started_at = NOW(), updated_at = NOW()
               WHERE id = $1 AND status = 'PROCESSING'
                 AND dispatch_started_at IS NULL AND dispatched_at IS NULL
               RETURNING id""",
            submission_id,
        )
        return row is not None


async def update_payload_if_status(
    submission_id: int, payload: dict, expected_status: str, submitted_by: str,
) -> bool:
    """Update payload → DRAFT hanya jika status & pemilik masih sesuai."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET payload = CAST($1 AS jsonb), status = 'DRAFT', updated_at = NOW()
               WHERE id = $2 AND status = $3 AND submitted_by = $4
               RETURNING id""",
            json.dumps(payload), submission_id, expected_status, submitted_by,
        )
        return row is not None


async def finalize_authorized(submission_id: int, result_entity_id: int | None) -> bool:
    """Dispatcher sukses → AUTHORIZED. Diterima dari PROCESSING maupun PENDING
    (PENDING bila sweeper sudah mereset saat dispatcher masih berjalan), agar hasil
    posting yang sudah terjadi tidak membuka approve ulang."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET status = 'AUTHORIZED',
                   result_entity_id = COALESCE($2, result_entity_id),
                   dispatched_at = COALESCE(dispatched_at, NOW()),
                   dispatch_error = NULL, updated_at = NOW()
               WHERE id = $1 AND status IN ('PROCESSING', 'PENDING')
               RETURNING id""",
            submission_id, result_entity_id,
        )
        return row is not None


async def mark_dispatched_unfinalized(
    submission_id: int, result_entity_id: int | None, error_msg: str,
) -> None:
    """Dispatcher sukses tapi finalisasi gagal: tetap PROCESSING (tidak dibuka
    untuk approve ulang), simpan result_entity_id + penanda di dispatch_error
    agar sweeper menyelesaikannya menjadi AUTHORIZED."""
    async with get_pool().acquire() as conn:
        await conn.execute(
            """UPDATE otorisasi.submission
               SET result_entity_id = COALESCE($2, result_entity_id),
                   dispatched_at = COALESCE(dispatched_at, NOW()),
                   dispatch_error = $3, updated_at = NOW()
               WHERE id = $1 AND status = 'PROCESSING'""",
            submission_id, result_entity_id, error_msg[:500],
        )


async def revert_processing(
    submission_id: int, to_status: str, error_msg: str | None,
) -> bool:
    """Dispatcher gagal (exception → transaksinya ter-rollback) → kembalikan PROCESSING
    ke to_status (PENDING/DRAFT) dan lepas klaim dispatch. Tidak berlaku bila
    submission sudah tercatat didispatch."""
    async with get_pool().acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE otorisasi.submission
               SET status = $2, dispatch_error = $3, dispatch_started_at = NULL,
                   updated_at = NOW()
               WHERE id = $1 AND status = 'PROCESSING' AND dispatched_at IS NULL
               RETURNING id""",
            submission_id, to_status, error_msg,
        )
        return row is not None


async def sweep_stale_processing(
    older_than_minutes: int, dispatched_marker: str, reset_error: str,
    manual_error: str,
) -> dict:
    """Bereskan submission PROCESSING yang macet lebih dari N menit.

    - Sudah terbukti didispatch (dispatched_at / result_entity_id terisi atau
      dispatch_error berawalan marker) → AUTHORIZED (cegah posting ganda).
    - Dispatcher belum pernah dimulai (dispatch_started_at & dispatched_at kosong)
      → PENDING + dispatch_error (aman di-approve ulang).
    - Dispatcher sudah dimulai tapi tak ada bukti selesai → hasil TIDAK DIKETAHUI:
      status dibiarkan PROCESSING, dispatch_error = manual_error (sekali), tidak
      pernah di-reset otomatis (S14).
    """
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            finalized = await conn.fetch(
                """UPDATE otorisasi.submission
                   SET status = 'AUTHORIZED', dispatch_error = NULL,
                       dispatched_at = COALESCE(dispatched_at, NOW()), updated_at = NOW()
                   WHERE status = 'PROCESSING'
                     AND updated_at < NOW() - make_interval(mins => $1)
                     AND (dispatched_at IS NOT NULL
                          OR result_entity_id IS NOT NULL
                          OR dispatch_error LIKE $2 || '%')
                   RETURNING id""",
                older_than_minutes, dispatched_marker,
            )
            reset = await conn.fetch(
                """UPDATE otorisasi.submission
                   SET status = 'PENDING', dispatch_error = $2, updated_at = NOW()
                   WHERE status = 'PROCESSING'
                     AND updated_at < NOW() - make_interval(mins => $1)
                     AND dispatch_started_at IS NULL
                     AND dispatched_at IS NULL
                   RETURNING id""",
                older_than_minutes, reset_error,
            )
            manual = await conn.fetch(
                """UPDATE otorisasi.submission
                   SET dispatch_error = $2
                   WHERE status = 'PROCESSING'
                     AND updated_at < NOW() - make_interval(mins => $1)
                     AND dispatch_started_at IS NOT NULL
                     AND dispatched_at IS NULL
                     AND dispatch_error IS DISTINCT FROM $2
                   RETURNING id""",
                older_than_minutes, manual_error,
            )
    return {
        'finalized': [int(r['id']) for r in finalized],
        'reset': [int(r['id']) for r in reset],
        'manual': [int(r['id']) for r in manual],
    }
