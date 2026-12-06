from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class _AchievementBase(BaseModel):
    achievement_name: str = Field(min_length=1, max_length=100)
    achievement_date: date
    institution: str = Field(min_length=1, max_length=100)
    updated_by: str = ""


class AchievementCreate(_AchievementBase):
    employee_id: str = Field(min_length=1, max_length=20)


class AchievementUpdate(_AchievementBase):
    pass
