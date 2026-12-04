"""Schema ZIS Account Manager (fund.marketer + fund.marketertarget).

Field JSON English; kolom legacy di-alias di SELECT (lihat service.py). Payload di sini juga
bentuk `otorisasi.submission.payload` untuk entity `zisam_internal` / `zisam_external`.
Kolom pelaku/cabang (inputer, branch) TIDAK diterima dari body — diisi otorisasi.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

# Batas panjang (Q11): nama 40 (app.mdt), HP 14, alamat 200, CP 200/20.
MAX_NAME = 40
MAX_PHONE = 14
MAX_ADDRESS = 200
MAX_CP_NAME = 200
MAX_CP_PHONE = 20
MAX_EMPLOYEE_ID = 20


def format_validation_error(e: ValidationError) -> str:
    """Pesan 422 yang bisa dibaca (Indonesia) dari ValidationError pydantic."""
    errs = e.errors()
    if not errs:
        return 'Data tidak valid'
    first = errs[0]
    if first.get('type') == 'value_error':
        msg = str(first.get('ctx', {}).get('error') or first.get('msg', ''))
        return msg or 'Data tidak valid'
    loc = '.'.join(str(p) for p in first.get('loc', ()) if p != '__root__')
    return f"Field '{loc}' tidak valid" if loc else 'Data tidak valid'


class TargetItem(BaseModel):
    model_config = ConfigDict(extra='ignore')  # realization_amount dari klien diabaikan

    target_id: Optional[int] = None
    year: int
    target_amount: Decimal

    @field_validator('year')
    @classmethod
    def _year(cls, v: int) -> int:
        if not 1000 <= v <= 9999:
            raise ValueError('Tahun target harus 4 digit')
        return v

    @field_validator('target_amount')
    @classmethod
    def _amount(cls, v: Decimal) -> Decimal:
        if not v.is_finite() or v < 0:
            raise ValueError('Target tidak boleh negatif')
        return v


def _strip(v: Optional[str]) -> str:
    return (v or '').strip()


def _limit(v: str, maxlen: int, label: str) -> str:
    if len(v) > maxlen:
        raise ValueError(f'{label} maksimal {maxlen} karakter')
    return v


class _Base(BaseModel):
    model_config = ConfigDict(extra='ignore')

    action: Literal['create', 'edit'] = 'create'
    account_manager_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    join_date: Optional[date] = None
    targets: list[TargetItem] = []

    @model_validator(mode='after')
    def _common(self):
        if self.action == 'edit':
            if self.account_manager_id is None or self.account_manager_id <= 0:
                raise ValueError('account_manager_id wajib untuk action edit')
        elif not self.targets:
            raise ValueError('Minimal satu target wajib diisi')
        years = [t.year for t in self.targets]
        if len(years) != len(set(years)):
            raise ValueError('Tahun target tidak boleh duplikat')
        ids = [t.target_id for t in self.targets if t.target_id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError('target_id duplikat')
        return self


class InternalPayload(_Base):
    """Internal: body HANYA membawa employee_id; nama/alamat/HP selalu dari personalia."""

    employee_id: str

    @field_validator('employee_id')
    @classmethod
    def _employee(cls, v: str) -> str:
        v = _strip(v)
        if not v:
            raise ValueError('Silakan pilih karyawan terlebih dahulu')
        return _limit(v, MAX_EMPLOYEE_ID, 'ID karyawan')


class ExternalPayload(_Base):
    name: Optional[str] = None
    address: Optional[str] = None
    mobile_phone: Optional[str] = None
    marketer_kind: Literal['C', 'P'] = 'P'
    cp_name: Optional[str] = None
    cp_phone: Optional[str] = None

    @field_validator('name')
    @classmethod
    def _name(cls, v):
        return _limit(_strip(v), MAX_NAME, 'Nama')

    @field_validator('address')
    @classmethod
    def _address(cls, v):
        return _limit(_strip(v), MAX_ADDRESS, 'Alamat')

    @field_validator('mobile_phone')
    @classmethod
    def _phone(cls, v):
        return _limit(_strip(v), MAX_PHONE, 'No HP')

    @field_validator('cp_name')
    @classmethod
    def _cp_name(cls, v):
        return _limit(_strip(v), MAX_CP_NAME, 'Nama CP')

    @field_validator('cp_phone')
    @classmethod
    def _cp_phone(cls, v):
        return _limit(_strip(v), MAX_CP_PHONE, 'No telepon CP')

    @model_validator(mode='after')
    def _external(self):
        if not self.name:
            raise ValueError('Nama wajib diisi')
        if self.action == 'create':
            if not self.address:
                raise ValueError('Alamat wajib diisi')
            if not self.mobile_phone:
                raise ValueError('No HP/Telpn tidak boleh kosong')
        if self.marketer_kind == 'P':  # parity fEExtMarketer.authorize: Personal → CP dikosongkan
            self.cp_name = ''
            self.cp_phone = ''
        return self


class StatusBody(BaseModel):
    status: Literal['A', 'N']


# ── Response ──────────────────────────────────────────────────────────────────

class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class AccountManagerRow(BaseModel):
    account_manager_id: int
    account_manager_code: Optional[str] = None
    kind: Literal['internal', 'external']
    name: Optional[str] = None
    address: Optional[str] = None
    mobile_phone: Optional[str] = None
    employee_id: Optional[str] = None
    supervisor_id: Optional[int] = None
    supervisor_name: Optional[str] = None
    marketer_kind: Optional[str] = None
    cp_name: Optional[str] = None
    cp_phone: Optional[str] = None
    join_date: Optional[str] = None
    status: Optional[str] = None
    branch_code: Optional[str] = None


class TargetOut(BaseModel):
    target_id: int
    year: int
    target_amount: Decimal
    realization_amount: Decimal


class AccountManagerDetail(AccountManagerRow):
    targets: list[TargetOut] = []


class AccountManagerList(BaseModel):
    rows: list[AccountManagerRow]
    pagination: Pagination
