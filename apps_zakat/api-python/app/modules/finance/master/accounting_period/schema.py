"""Model respons Periode Akuntansi tahap 2 (next-year, pending)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class NextYearResponse(BaseModel):
    year: int
    max_year: int
    end_of_month: int
    end_of_year: int
    day_count: int
    budget_period_exists: bool
    pending_submission_id: Optional[int] = None


class PendingItem(BaseModel):
    submission_id: int
    entity_type: str
    status: str
    year: Optional[int] = None
    date: Optional[str] = None
    is_workday: Optional[bool] = None
    submitted_at: Optional[str] = None
