"""Konstanta, tipe query & model body untuk Penggajian (`hr/payroll`).

Payload otorisasi (`hr_payroll_param`, `hr_salary_slip`) dikanonikalisasi di `authorization.py`;
model di sini hanya untuk body/query endpoint BACA & preview. Nominal gaji TIDAK pernah masuk log.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, Field

from app.modules.hr.access import PiiTier, ViewerUserId  # noqa: F401  (re-export untuk router)

DIRECTIONS = ("M", "P", "M;P")           # Masukan / Potongan / keduanya
ITEM_TYPES = ("F", "P", "R")             # Fixed / Percentage / Formula
PERIODS = ("H", "B", "I")                # Harian / Bulanan / Insidental
ACTIVE_FLAGS = ("T", "F")
PARAM_KINDS = ("group", "item", "scheme", "variable")
PARAM_ACTIONS = ("create", "edit", "delete", "set_status")

MAX_SCHEME_ITEMS = 60
MAX_FORMULA_STORED = 200      # kolom DB `formula`/`formuladefault` dilebarkan ke VARCHAR(200) oleh migrasi 006
MAX_MONEY = 1_000_000_000_000  # batas wajar nominal per item (Rp 1 triliun)
MIN_YEAR = 2000

PageQuery = Annotated[int, Query(ge=1)]
PageSizeQuery = Annotated[int, Query(ge=1, le=200)]

PayrollTier = Literal["full", "self"]


class CalculatePreviewBody(BaseModel):
    employee_id: str = Field(min_length=1, max_length=20)
    salary_scheme_id: int = Field(ge=1, le=2_147_483_647)
    month_period: int = Field(ge=1, le=12)
    year_period: int = Field(ge=MIN_YEAR, le=2100)


def payroll_tier(pii_tier: str) -> PayrollTier:
    """Tier akses slip: hanya `full` yang melihat semua; selain itu → `self` (fail-closed)."""
    return "full" if pii_tier == "full" else "self"
