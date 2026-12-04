"""Sanitasi sel xlsx terhadap formula injection (M5).

openpyxl menyimpan string berawalan ``=`` sebagai formula. Nilai dari DB / input user
(nama donatur, keterangan, dst.) yang ditulis ke sel harus lewat ``safe_cell``.
"""

from __future__ import annotations

from typing import Any

_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> Any:
    """String berawalan = + - @ TAB CR → diberi prefix ``'``; selain itu apa adanya."""
    if isinstance(value, str) and value.startswith(_DANGEROUS_PREFIXES):
        return "'" + value
    return value
