"""Pendukung fitur tambahan donatur (NPWZ, histori transaksi, non aktivasi) — grup 010.

Modul terpisah dari `service.py`/`router.py` agar tidak bentrok dengan perubahan
otorisasi donatur (grup 011)."""

from __future__ import annotations


class ServiceError(Exception):
    """Error domain → router memetakan ke `err(code, message)` dengan status HTTP."""

    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)
