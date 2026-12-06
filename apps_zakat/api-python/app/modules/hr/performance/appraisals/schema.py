from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class AppraisalItemIn(BaseModel):
    parameter_id: str = Field(min_length=1, max_length=50)
    value: Decimal = Field(ge=0, le=5, max_digits=6, decimal_places=4)


class AppraisalCreate(BaseModel):
    """Body create PA. TANPA last_salary (O8). `updated_by` diisi BFF dari session."""

    employee_id: str = Field(min_length=1, max_length=20)
    initial_period: date
    ending_period: date
    appraisal_date: date
    appraisal_annotation: str | None = Field(default=None, max_length=500)
    items: list[AppraisalItemIn] = Field(min_length=1, max_length=200)
    updated_by: str = ""


class AppraisalReview(BaseModel):
    employee_opinion: Literal["ST", "SC", "TS"]
    opinion_annotation: str | None = Field(default=None, max_length=500)
    updated_by: str = ""
