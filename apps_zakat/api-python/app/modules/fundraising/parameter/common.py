"""Helper bersama master parameter fundraising (Kantor Wilayah & Bidang Pekerjaan).

Kedua tabel (`fund.workarea`, `fund.fieldofwork`) tidak punya DEFAULT/IDENTITY pada PK
dan sequence-nya tidak sinkron dengan data → ID baru = `MAX+1` di bawah advisory lock
transaksi (keputusan SUMMARY D1, tanpa migrasi).
"""
from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

from app.shared.response import err

# Konstanta advisory lock per tabel (unik, jangan dipakai modul lain).
LOCK_WORK_AREA = 7_001_001
LOCK_FIELD_OF_WORK = 7_001_002


class ParameterError(Exception):
    """Error bisnis master parameter; `code` & `status` dipetakan ke respons."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(message: str) -> ParameterError:
    return ParameterError(404, 'NOT_FOUND', message)


def duplicate(message: str) -> ParameterError:
    return ParameterError(409, 'DUPLICATE_NAME', message)


def in_use(message: str) -> ParameterError:
    return ParameterError(409, 'IN_USE', message)


def error_response(e: ParameterError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content=err(e.code, e.message))


def escape_like(value: str) -> str:
    """Escape `\\`, `%`, `_` agar input user diperlakukan literal di LIKE ... ESCAPE '\\'."""
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def total_pages(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size if total else 0


async def next_id(conn: Any, *, lock_key: int, table: str, id_column: str) -> int:
    """ID berikutnya = MAX+1, serial lewat advisory lock transaksi.

    `table`/`id_column` konstanta internal (bukan input user).
    """
    await conn.execute('SELECT pg_advisory_xact_lock($1)', lock_key)
    value = await conn.fetchval(f'SELECT COALESCE(MAX({id_column}), 0) + 1 FROM {table}')
    return int(value)
