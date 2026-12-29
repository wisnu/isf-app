from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class UserListItem(BaseModel):
    user_id: str
    display_name: str
    status: str          # 'active' | 'inactive'
    is_locked: bool
    primary_branch: str | None
    branch_access: str   # 'all' | 'single'
    role_ids: list[str]


class UserDetail(BaseModel):
    user_id: str
    display_name: str
    status: str
    is_locked: bool
    primary_branch: str | None
    branch_access: str
    roles: list[dict]
    allowed_branches: list[str]


class UserCreateRequest(BaseModel):
    user_id: str          # id_user (username) — uppercase
    display_name: str
    password_hash: str    # bcrypt hash — computed by BFF
    primary_branch: str
    branch_access: Literal["all", "single"] = "single"  # 'all'=S, 'single'=T
    roles: list[str] = []
    branches: list[str] = []
    created_by: str | None = None  # wajib — dicek require_actor di router


class UserUpdateRequest(BaseModel):
    display_name: str
    primary_branch: str
    branch_access: Literal["all", "single"] = "single"
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserPasswordRequest(BaseModel):
    password_hash: str    # bcrypt hash from BFF
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserProfileUpdateRequest(BaseModel):
    """Koreksi user dalam SATU transaksi: data user + role (ganti penuh).

    Cabang diizinkan tidak diganti; cabang utama hanya dipastikan ada di daftarnya."""
    display_name: str
    primary_branch: str
    branch_access: Literal["all", "single"] = "single"
    roles: list[str]
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserRolesRequest(BaseModel):
    roles: list[str]
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserBranchesRequest(BaseModel):
    branches: list[str]
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserStatusRequest(BaseModel):
    status: Literal["active", "inactive"]
    updated_by: str | None = None  # wajib — dicek require_actor di router


class UserLimitItem(BaseModel):
    jenis_limit: str     # 'O' = Limit Otorisasi Otomatis
    nilai_limit: float
    entity_labels: list[str] = []  # transaction codes that use this jenis_limit


class UserLimitInput(BaseModel):
    jenis_limit: Literal["O", "T"] = "O"
    nilai_limit: float = Field(0, ge=0)


class UserLimitsUpdateRequest(BaseModel):
    limits: list[UserLimitInput]
    updated_by: str | None = None  # wajib — dicek require_actor di router
