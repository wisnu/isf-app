from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class WorkAreaRow(BaseModel):
    work_area_id: int
    code: str | None = None
    name: str | None = None


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class WorkAreaList(BaseModel):
    rows: list[WorkAreaRow]
    pagination: Pagination


class WorkAreaBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator('name', mode='before')
    @classmethod
    def _trim(cls, v):
        if isinstance(v, str):
            v = v.strip()
        return v
