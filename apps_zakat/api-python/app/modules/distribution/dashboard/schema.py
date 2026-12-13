from __future__ import annotations

from pydantic import BaseModel


class MemoPipelineCard(BaseModel):
    memo_id: int
    memo_number: str | None = None
    memo_subject: str | None = None
    memo_date: str | None = None
    memo_type: str | None = None
    branch_code: str | None = None
    memo_amount: float = 0
    realized_amount: float = 0
    realization_count: int = 0
    age_days: int = 0
    has_return: bool = False


class MemoPipelineStage(BaseModel):
    stage: str
    label: str
    count: int = 0
    total_amount: float = 0
    items: list[MemoPipelineCard] = []


class MemoPipelineResponse(BaseModel):
    date_from: str
    date_to: str
    item_limit: int
    stages: list[MemoPipelineStage]
