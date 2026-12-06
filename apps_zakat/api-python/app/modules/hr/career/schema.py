from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class PlacementCreate(BaseModel):
    work_unit_id: str = Field(min_length=1, max_length=50)
    position_id: str = Field(min_length=1, max_length=50)
    effective_date: date
    updated_by: str = ""


class EffectiveDateBody(BaseModel):
    effective_date: date
    updated_by: str = ""


class GradeCreate(BaseModel):
    rank: int = Field(ge=0, le=99)
    effective_date: date
    updated_by: str = ""


class ContractCreate(BaseModel):
    contract_no: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    description: str | None = Field(default=None, max_length=100)
    updated_by: str = ""


