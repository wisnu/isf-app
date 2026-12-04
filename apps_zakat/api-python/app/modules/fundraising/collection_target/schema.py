from __future__ import annotations

from pydantic import BaseModel


class PeriodRow(BaseModel):
    period_id: int
    period_year: int | None = None
    period_code: str | None = None
    total_target: float = 0.0


class TargetItem(BaseModel):
    product_id: int
    product_name: str | None = None
    target_amount: float = 0.0


class PeriodDetail(BaseModel):
    period_id: int
    period_year: int | None = None
    period_code: str | None = None
    total_target: float = 0.0
    items: list[TargetItem]
