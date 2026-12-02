"""Pydantic schemas for Piutang (Pinjam/Bayar)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class _ReceivablePayloadBase(BaseModel):
    """Shared request payload for creating/updating Receivable (EAR/PEAR)."""

    debtor_id: int
    debtor_type: Optional[str] = None
    actual_date: str  # ISO YYYY-MM-DD
    transaction_type: str  # 'P' = Pinjam (EAR), 'B' = Bayar (PEAR)
    channel_type: str  # 'C' = Kas/Bank, 'G' = GL Account
    cash_account_no: Optional[str] = None
    gl_account_code: Optional[str] = None
    amount: Decimal = Field(gt=0)
    reference_no: Optional[str] = None
    description: Optional[str] = None
    casher: Optional[str] = None
    inputer_id: str = ''
    branch_code: str = ''
    fund_entity: Optional[int] = 4

    @field_validator('actual_date')
    @classmethod
    def _validate_actual_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v

    @field_validator('transaction_type')
    @classmethod
    def _validate_transaction_type(cls, v: str) -> str:
        val = v.strip().upper()
        if val not in ('P', 'B'):
            raise ValueError("transaction_type harus 'P' (Pinjam) atau 'B' (Bayar)")
        return val

    @field_validator('channel_type')
    @classmethod
    def _validate_channel_type(cls, v: str) -> str:
        val = v.strip().upper()
        if val not in ('C', 'G'):
            raise ValueError("channel_type harus 'C' (Kas/Bank) atau 'G' (Rekening Ledger)")
        return val

    @field_validator('debtor_type')
    @classmethod
    def _validate_debtor_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == '':
            return None
        val = v.strip().upper()
        if val not in ('E', 'X'):
            raise ValueError("debtor_type harus 'E' atau 'X'")
        return val

    @field_validator('fund_entity')
    @classmethod
    def _validate_fund_entity(cls, v: Optional[int]) -> int:
        if v is not None and v != 4:
            raise ValueError('fund_entity harus 4 (Dana Amil)')
        return 4

    @model_validator(mode='after')
    def _validate_channel_fields(self) -> '_ReceivablePayloadBase':
        if self.channel_type == 'C' and not (self.cash_account_no or '').strip():
            raise ValueError("cash_account_no wajib diisi untuk channel_type 'C'")
        if self.channel_type == 'G' and not (self.gl_account_code or '').strip():
            raise ValueError("gl_account_code wajib diisi untuk channel_type 'G'")
        return self


class ReceivableCreate(_ReceivablePayloadBase):
    """Request to create Receivable (EAR=Pinjam or PEAR=Bayar) transaction."""


class ReceivableUpdate(_ReceivablePayloadBase):
    """Request to update Receivable transaction (cancel old + create new)."""


class ReceivableListItem(BaseModel):
    """Single row in Receivable list."""

    id: int
    transaction_no: str
    transaction_code: str  # 'EAR' or 'PEAR'
    transaction_type: str  # 'P' or 'B'
    actual_date: str  # ISO YYYY-MM-DD
    branch_code: str
    inputer: str
    debtor_name: str
    debtor_type: str  # 'E' or 'X'
    account_name: str
    amount: Decimal
    currency_code: str  # 'IDR'
    status: str  # AUTHORIZED, CANCELLED, PENDING
    reference_no: Optional[str]
    description: Optional[str]


class ReceivableListResponse(BaseModel):
    """Paginated list response for Receivable."""

    rows: list[ReceivableListItem]
    pagination: dict


class DebtorRow(BaseModel):
    """Debtor lookup row (from DEBTOR_ALL view)."""

    debtor_id: int
    debtor_code: str
    debtor_name: str
    debtor_type: str  # 'E' or 'X'
    branch_code: str


class ExternalDebtorRow(BaseModel):
    """External Debtor list row."""

    debtor_id: int
    debtor_code: str
    debtor_name: str
    debtor_phone: Optional[str]
    debtor_address: Optional[str]
    description: Optional[str]
