from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


class SubmissionIn(BaseModel):
    entity_type: str
    module: str
    payload: dict[str, Any]


class UpdatePayloadIn(BaseModel):
    payload: dict[str, Any]


class ApproveIn(BaseModel):
    notes: str | None = Field(default=None, max_length=500)


class RejectIn(BaseModel):
    notes: str = Field(min_length=1, max_length=500)


class BulkApproveIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=500)


class BulkRejectIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    notes: str = Field(min_length=1, max_length=500)


class SaveAndSubmitIn(BaseModel):
    entity_type: str
    module: str
    payload: dict[str, Any]


class UpdateAndSubmitIn(BaseModel):
    payload: dict[str, Any]
