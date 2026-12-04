"""Identitas pelaku (user) untuk jalur TULIS (S7).

Dulu identitas kosong jatuh ke `'SYSTEM'`, sehingga request tanpa user tercatat
sebagai sistem. Sekarang identitas wajib: kosong → `MissingIdentityError`
(→ 400 `VALIDATION_ERROR` lewat handler di `app/main.py`).

Jalur sistem yang sah (sweeper/background) harus menulis `'SYSTEM'` secara
eksplisit, bukan lewat fallback.
"""

from __future__ import annotations


class MissingIdentityError(ValueError):
    """Identitas user (user_id / inputer_id / created_by / ...) tidak dikirim."""

    def __init__(self, field: str = "user_id") -> None:
        self.field = field
        super().__init__(f"Identitas pengguna ({field}) wajib diisi")


def require_actor(value: str | None, field: str = "user_id") -> str:
    """Kembalikan identitas yang sudah di-strip; kosong → MissingIdentityError."""
    actor = (value or "").strip()
    if not actor:
        raise MissingIdentityError(field)
    return actor
