from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class _TrainingBase(BaseModel):
    start_date: date
    end_date: date
    location: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=100)
    cost_amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    certificate: str | None = Field(default=None, max_length=30)
    institution: str = Field(min_length=1, max_length=100)
    updated_by: str = ""


class TrainingCreate(_TrainingBase):
    employee_id: str = Field(min_length=1, max_length=20)


class TrainingUpdate(_TrainingBase):
    pass
