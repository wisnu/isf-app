"""Model respons Tutup Buku & BackDate (dokumentasi kontrak; router mengembalikan dict via ok())."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class CloseRunProgress(BaseModel):
    id: int
    status: str
    last_done_date: Optional[str] = None
    chunks_done: int = 0
    chunks_total: Optional[int] = None


class ClosingPending(BaseModel):
    submission_id: int
    entity_type: str
    status: str
    process_date: Optional[str] = None
    expected_active_date: Optional[str] = None
    submitted_by: Optional[str] = None
    submitted_at: Optional[str] = None
    dispatch_error: Optional[str] = None
    run: Optional[CloseRunProgress] = None


class CloseRun(BaseModel):
    id: int
    action: str
    status: str
    from_date: str
    process_date: str
    last_done_date: Optional[str] = None
    chunks_done: int = 0
    chunks_total: Optional[int] = None
    inputer_id: str
    approver_id: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error: Optional[str] = None


class ClosingStatus(BaseModel):
    enabled: bool
    active_date: Optional[str] = None
    last_closed_date: Optional[str] = None
    last_dailybalance_date: Optional[str] = None
    today: str
    max_process_date: str
    next_year_exists: bool
    pending: list[ClosingPending]
    runs: list[CloseRun]


class PrecheckIssue(BaseModel):
    code: str
    severity: str  # error | info
    count: int
    message: str
    samples: list[dict[str, Any]] = []


class PrecheckResult(BaseModel):
    ok: bool
    from_date: str
    process_date: str
    day_count: int
    chunk_count: Optional[int] = None
    next_active_date: Optional[str] = None
    issues: list[PrecheckIssue]
