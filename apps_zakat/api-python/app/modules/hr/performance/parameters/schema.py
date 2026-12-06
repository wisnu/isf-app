from __future__ import annotations

from pydantic import BaseModel, Field


class _ParameterBase(BaseModel):
    parameter_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    parent_id: str | None = Field(default=None, max_length=20)
    is_active: str = Field(default="T", pattern=r"^[TF]$")
    is_detail_level: str = Field(default="F", pattern=r"^[TF]$")
    updated_by: str = ""


class ParameterCreate(_ParameterBase):
    parameter_id: str = Field(min_length=1, max_length=20)


class ParameterUpdate(_ParameterBase):
    pass


class ParameterStatus(BaseModel):
    is_active: str = Field(pattern=r"^[TF]$")
    updated_by: str = ""
