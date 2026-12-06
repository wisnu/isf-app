from __future__ import annotations

from pydantic import BaseModel, Field


class UnitWeightCreate(BaseModel):
    work_unit_id: str = Field(min_length=1, max_length=50)
    parameter_id: str = Field(min_length=1, max_length=20)
    weight_percentage: int = Field(ge=1, le=100)
    updated_by: str = ""


class UnitWeightUpdate(BaseModel):
    weight_percentage: int = Field(ge=1, le=100)
    updated_by: str = ""
