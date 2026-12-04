from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class FieldOfWorkRow(BaseModel):
    field_of_work_id: int
    code: str | None = None
    name: str | None = None
    npwz_code: str | None = None


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class FieldOfWorkList(BaseModel):
    rows: list[FieldOfWorkRow]
    pagination: Pagination


class FieldOfWorkBody(BaseModel):
    """`npwz_code` opsional: tidak dikirim → nilai lama dipertahankan; '' / null → dikosongkan.

    Kode NPWZ (1–3 digit) dipakai pembentukan NPWZ donor (grup 010); legacy tidak bisa
    mengubahnya, tetapi 4 dari 11 bidang pekerjaan kosong sehingga NPWZ tidak bisa dibuat.
    """

    name: str = Field(min_length=1, max_length=60)
    npwz_code: str | None = Field(default=None, max_length=3, pattern=r'^[0-9]{0,3}$')

    @field_validator('name', 'npwz_code', mode='before')
    @classmethod
    def _trim(cls, v):
        if isinstance(v, str):
            v = v.strip()
        return v
