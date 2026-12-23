from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.modules.distribution.realization_memo.schema import Pagination

PipelineMode = Literal["open", "range"]
PipelineStage = Literal["memo", "partial", "awaiting_lpj", "done"]
StageSort = Literal["oldest", "newest", "amount"]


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
    remaining_amount: float = 0
    realized_pct: float = 0
    over_realized: bool = False
    lpj_pending_days: int | None = None


class MemoPipelineStage(BaseModel):
    stage: str
    label: str
    count: int = 0
    total_amount: float = 0
    remaining_amount: float = 0
    aged_count: int = 0
    default_sort: StageSort = "oldest"
    items: list[MemoPipelineCard] = []


class MemoPipelineSummary(BaseModel):
    open_count: int = 0
    open_remaining_amount: float = 0
    aged_count: int = 0
    awaiting_lpj_count: int = 0
    over_realized_count: int = 0


class MemoPipelineResponse(BaseModel):
    mode: PipelineMode
    open_since: str | None = None
    summary: MemoPipelineSummary
    date_from: str
    date_to: str
    item_limit: int
    stages: list[MemoPipelineStage]


class MemoPipelineStageList(BaseModel):
    rows: list[MemoPipelineCard]
    pagination: Pagination


class MemoPipelineDetailLine(BaseModel):
    memo_detail_id: int
    mustahiq_name: str | None = None
    product_name: str | None = None
    program_detail_name: str | None = None
    amount: float = 0


class MemoPipelineRealization(BaseModel):
    realization_id: int
    realization_date: str | None = None
    realization_description: str | None = None
    realization_location: str | None = None
    realization_amount: float = 0
    status_receivables: str | None = None
    status_reclpj: str | None = None
    return_amount: float = 0
    return_count: int = 0


class MemoPipelineDetail(BaseModel):
    memo_id: int
    memo_number: str | None = None
    memo_subject: str | None = None
    memo_date: str | None = None
    memo_type: str | None = None
    memo_from: str | None = None
    memo_to: str | None = None
    branch_code: str | None = None
    user_input: str | None = None
    memo_amount: float = 0
    realized_amount: float = 0
    return_amount: float = 0
    age_days: int = 0
    stage: str
    stage_label: str
    details: list[MemoPipelineDetailLine] = []
    realizations: list[MemoPipelineRealization] = []
