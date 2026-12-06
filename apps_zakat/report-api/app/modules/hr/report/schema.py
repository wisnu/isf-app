"""Konstanta & nilai valid untuk laporan HR."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

PiiTier = Annotated[
    str,
    Query(pattern=r"^(full|supervisor|self)$", description="Diisi BFF dari role session (default fail-closed: self)"),
]
ViewerUserId = Annotated[str, Query(max_length=50, description="User login pemanggil (diisi BFF dari session)")]

EMPLOYMENT_STATUSES = frozenset({"T", "K", "M", "S"})
ACTIVE_FLAGS = frozenset({"T", "F"})
