"""Schema pengumuman (announcement). Isi = plain text; tidak ada markdown/HTML."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Level = Literal["info", "warning", "critical"]
TargetType = Literal["all", "roles"]
State = Literal["live", "scheduled", "expired", "inactive"]

MAX_ROLE_IDS = 50


class AnnouncementIn(BaseModel):
    title: str = Field(..., max_length=120)
    body: str = Field(..., max_length=2000)
    level: Level = "info"
    target_type: TargetType = "all"
    role_ids: list[str] = Field(default_factory=list)
    start_date: date | None = None  # None → hari ini (WIB), diisi service
    end_date: date | None = None
    is_active: bool = True

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Judul wajib diisi")
        return v

    @field_validator("body")
    @classmethod
    def _body(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Isi pengumuman wajib diisi")
        return v

    @field_validator("role_ids")
    @classmethod
    def _role_ids(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for raw in v:
            rid = (raw or "").strip().upper()
            if not rid:
                raise ValueError("ID role tidak boleh kosong")
            if len(rid) > 50:
                raise ValueError("ID role terlalu panjang")
            if rid not in out:
                out.append(rid)
        if len(out) > MAX_ROLE_IDS:
            raise ValueError(f"Maksimal {MAX_ROLE_IDS} role")
        return out

    @model_validator(mode="after")
    def _consistency(self) -> "AnnouncementIn":
        if self.target_type == "roles" and not self.role_ids:
            raise ValueError("Pilih minimal satu role untuk target role tertentu")
        if self.target_type == "all" and self.role_ids:
            raise ValueError("role_ids harus kosong bila target 'all'")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Tanggal selesai tidak boleh sebelum tanggal mulai")
        return self


class AnnouncementCreate(AnnouncementIn):
    tenant_id: str = Field(..., min_length=1, max_length=40)  # disuntik BFF dari session
    created_by: str | None = None  # wajib — dicek require_actor di router


class AnnouncementUpdate(AnnouncementIn):
    tenant_id: str = Field(..., min_length=1, max_length=40)
    updated_by: str | None = None


class StatusIn(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=40)
    is_active: bool
    updated_by: str | None = None


class ReadIn(BaseModel):
    """Identitas dari session BFF — bukan input pengguna."""

    user_id: str | None = None
    tenant_id: str = Field(..., min_length=1, max_length=40)
    roles: list[str] = Field(default_factory=list)


class AnnouncementListItem(BaseModel):
    id: int
    title: str
    level: str
    target_type: str
    role_ids: list[str]
    start_date: date
    end_date: date | None
    is_active: bool
    state: State
    read_count: int
    created_by: str
    created_at: datetime
    updated_at: datetime


class AnnouncementDetail(AnnouncementListItem):
    body: str


class ActiveAnnouncementOut(BaseModel):
    """Item antrean modal post-login.

    `kind='announcement'`: pengumuman biasa (id terisi, bisa di-mark-read).
    `kind='password_expiry'`: item sistem pengingat rotasi password (id None, tidak disimpan,
    tidak bisa di-mark-read; days_left/expires_at terisi).
    """

    kind: Literal["announcement", "password_expiry"] = "announcement"
    id: int | None = None
    title: str
    body: str
    level: str
    start_date: date | None = None
    end_date: date | None = None
    days_left: int | None = None
    expires_at: date | None = None
