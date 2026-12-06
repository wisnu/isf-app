from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _strip_optional(value: object) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _strip_required(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


class RegionAreaBody(BaseModel):
    region_area_code: str = Field(min_length=1, max_length=10)
    region_area_name: str = Field(min_length=1, max_length=100)

    @field_validator("region_area_code", mode="before")
    @classmethod
    def _clean_code(cls, value: object) -> str:
        return _strip_required(value).upper()

    @field_validator("region_area_name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> str:
        return _strip_required(value)


class ExternalOrgBody(BaseModel):
    code: Optional[str] = Field(default=None, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    address: Optional[str] = Field(default=None, max_length=100)
    city: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=200)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> str:
        return _strip_required(value)

    @field_validator("code", "address", "city", "description", mode="before")
    @classmethod
    def _clean_optional(cls, value: object) -> Optional[str]:
        return _strip_optional(value)


class ContactBody(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    address_street: Optional[str] = Field(default=None, max_length=200)
    address_kecamatan: Optional[str] = Field(default=None, max_length=50)
    address_kelurahan: Optional[str] = Field(default=None, max_length=50)
    address_city: Optional[str] = Field(default=None, max_length=50)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    branch_code: Optional[str] = Field(default=None, max_length=5)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> str:
        return _strip_required(value)

    @field_validator(
        "address_street",
        "address_kecamatan",
        "address_kelurahan",
        "address_city",
        "phone_number",
        "branch_code",
        mode="before",
    )
    @classmethod
    def _clean_optional(cls, value: object) -> Optional[str]:
        return _strip_optional(value)


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class RegionAreaRow(BaseModel):
    region_area_id: int
    region_area_code: str
    region_area_name: str
    representative_count: int = 0


class RegionAreaListResponse(BaseModel):
    rows: list[RegionAreaRow]
    pagination: Pagination


class RepresentativeRow(BaseModel):
    region_representation_id: int
    individu_id: int
    name: str
    address_street: Optional[str] = None
    address_kecamatan: Optional[str] = None
    address_kelurahan: Optional[str] = None
    address_city: Optional[str] = None
    phone_number: Optional[str] = None


class RegionAreaDetail(BaseModel):
    region_area_id: int
    region_area_code: str
    region_area_name: str
    representatives: list[RepresentativeRow]


class RepresentativeListResponse(BaseModel):
    region: RegionAreaRow
    rows: list[RepresentativeRow]
    pagination: Pagination


class ExternalOrgRow(BaseModel):
    ext_org_id: int
    code: Optional[str] = None
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    description: Optional[str] = None
    contact_count: int = 0


class ExternalOrgListResponse(BaseModel):
    rows: list[ExternalOrgRow]
    pagination: Pagination


class ExternalContactRow(BaseModel):
    ext_contact_id: int
    individu_id: int
    name: str
    address_street: Optional[str] = None
    address_kecamatan: Optional[str] = None
    address_kelurahan: Optional[str] = None
    address_city: Optional[str] = None
    phone_number: Optional[str] = None


class ExternalOrgDetail(BaseModel):
    ext_org_id: int
    code: Optional[str] = None
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    description: Optional[str] = None
    contacts: list[ExternalContactRow]


class ExternalContactListResponse(BaseModel):
    organization: ExternalOrgRow
    rows: list[ExternalContactRow]
    pagination: Pagination
