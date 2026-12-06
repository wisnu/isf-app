"""Bentuk respons lookup HR (dokumentasi kontrak; respons dikembalikan sebagai dict)."""

from __future__ import annotations

from pydantic import BaseModel


class WorkUnitOption(BaseModel):
    work_unit_id: str
    work_unit_name: str | None = None
    status: str | None = None


class WorkUnitPositionOption(BaseModel):
    work_unit_id: str
    work_unit_name: str | None = None
    position_id: str
    position_name: str | None = None


class SupervisorOption(BaseModel):
    employee_id: str
    full_name: str | None = None
    work_unit_name: str | None = None
    position_name: str | None = None
