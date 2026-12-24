"""Pydantic schemas for Uang Muka Pengembalian / LPJ (Cash Advance Return)."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Enum ashnaf legacy fCARProduct (BUKAN fund_distribution.ASHNAF_LIST — lihat specs §Out of scope #1).
# F Fakir, M Miskin, G Gharimin, H Hamba Sahaya, I Ibnu Sabil, U Mualaf, S Fisabilillah, L Lainnya.
SETTLEMENT_ASHNAF = ('F', 'M', 'G', 'H', 'I', 'U', 'S', 'L')
# Ashnaf yang boleh dipilih user (L otomatis bila fund_entity != 1).
SELECTABLE_ASHNAF = ('F', 'M', 'G', 'H', 'I', 'U', 'S')
MAX_ITEMS = 100


class SettlementItem(BaseModel):
    """Item rincian LPJ: 'D' = Penyaluran (produk), 'G' = Amil/GL."""
    model_config = ConfigDict(extra='ignore')

    item_type: Literal['D', 'G']
    amount: Decimal = Field(gt=0)
    description: str = Field(default='', max_length=100)
    product_account_no: Optional[str] = Field(default=None, max_length=50)
    ashnaf: Optional[str] = Field(default=None, max_length=1)
    fund_entity: Optional[int] = Field(default=None, ge=1, le=5)
    gl_code: Optional[str] = Field(default=None, max_length=50)

    @model_validator(mode='after')
    def _check_type_fields(self) -> 'SettlementItem':
        if self.item_type == 'D':
            if not (self.product_account_no or '').strip():
                raise ValueError('Produk penyaluran wajib diisi')
            if self.fund_entity is None:
                raise ValueError('Jenis dana wajib diisi')
            if self.fund_entity == 1 and (self.ashnaf or '').strip().upper() not in SELECTABLE_ASHNAF:
                raise ValueError('Ashnaf tidak valid')
        elif not (self.gl_code or '').strip():
            raise ValueError('Kode GL wajib diisi')
        return self


class CashAdvanceSettlementCreate(BaseModel):
    """Request submit LPJ Uang Muka via otorisasi.

    `ref_amount` / `amount` / `fund_entity` dari klien lama sengaja TIDAK dideklarasikan →
    dibuang (extra='ignore'); server menghitung ulang dari DB (specs D1)."""
    model_config = ConfigDict(extra='ignore')

    actual_date: str          # ISO YYYY-MM-DD
    ref_transaction_no: str = ''   # display saja; server memakai nomor dari DB
    ref_transaction_item_id: int   # transactionitemid item DEBIT uang muka (CA) asal
    employee_id: str          # personalia.employee.employeeid (varchar)
    employee_name: str = ''   # display saja (resolver otorisasi → nameMismatch)
    cash_account_no: str      # rekening kas/bank tujuan pengembalian
    fund_account_no: Optional[str] = None  # Sumber Dana — wajib bila ada item D
    # Batas = lebar kolom DB (referenceno 30, description 100, paidto 30)
    reference_no: str = Field(default='', max_length=30)
    description: str = Field(default='', max_length=100)
    paid_to: str = Field(default='', max_length=30)
    items: list[SettlementItem] = Field(default_factory=list, max_length=MAX_ITEMS)
