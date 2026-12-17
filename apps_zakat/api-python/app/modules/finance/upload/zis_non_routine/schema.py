"""Pydantic model Upload ZIS Non Rutin (field JSON English snake_case — kontrak specs.md)."""
from __future__ import annotations

from pydantic import BaseModel, Field

# reuse: zis_multi_bank — peta product.fundcategory → fundentity (Z→1, T/I→2, W→3, A→4, N→5)
from app.modules.finance.upload.zis_multi_bank.schema import FUND_ENTITY_MAP  # noqa: F401

ENTITY_UPLOAD = 'zis_non_routine_upload'
ENTITY_DELETE = 'zis_non_routine_delete'


class BankOption(BaseModel):
    account_no: str
    bank_account_no: str
    account_name: str
    bank_code: str
    bank_name: str
    has_default_product: bool
    supported: bool
    accepted_extensions: list[str]


class BankDefaults(BaseModel):
    account_no: str
    bank_account_no: str
    bank_code: str
    bank_name: str
    supported: bool
    accepted_extensions: list[str]
    default_product_id: int
    default_product_name: str
    default_donor_id: int
    default_donor_name: str


class ParsedRow(BaseModel):
    row_no: int
    bank_account_no: str = ''
    transaction_date: str  # ISO YYYY-MM-DD, '' bila tidak terbaca
    description: str
    amount: float
    donor_id: int
    donor_name_from_desc: str = ''
    is_donor_registered: str = 'F'  # 'T' | 'F'
    is_valid: bool = True
    process_message: str = 'Valid'


class InvalidRow(BaseModel):
    row_no: int
    invalid_message: str


class ParseSummary(BaseModel):
    total_record: int
    total_valid: int
    total_invalid: int
    total_amount: float


class ParseResponse(BaseModel):
    filename: str
    bank_code: str
    bank_name: str
    summary: ParseSummary
    rows: list[ParsedRow]
    invalid_rows: list[InvalidRow]


class SubmitRow(BaseModel):
    """Baris dari client. Hanya row_no/transaction_date/description/amount/is_valid yang dipakai;
    donor_* dihitung ulang server dari keterangan (tidak dipercaya)."""
    row_no: int
    transaction_date: str = ''
    description: str = Field(default='', max_length=1000)
    amount: float
    donor_id: int | None = None
    donor_name_from_desc: str = ''
    is_donor_registered: str = 'F'
    is_valid: bool = True
    process_message: str = 'Valid'


class SubmitRequest(BaseModel):
    """Tanpa total_amount (dihitung server); field lain dari client diabaikan."""
    filename: str = Field(default='', max_length=400)
    description: str = Field(default='', max_length=1000)
    account_no: str = Field(min_length=1, max_length=30)
    rows: list[SubmitRow] = Field(default_factory=list)


class BatchSummary(BaseModel):
    batch_id: int
    upload_date: str
    upload_user: str
    filename: str
    bank_account_no: str = ''
    account_name: str = ''
    bank_name: str = ''
    description: str
    branch_code: str
    total_record: int
    total_amount: float
    auth_status: str
    authorized_user: str | None = None
    is_legacy: bool = False


class BatchItemDetail(BaseModel):
    batch_item_id: int
    row_no: int
    transaction_date: str
    description: str
    amount: float
    transaction_no: str | None = None
    donor_name_from_desc: str = ''
    donor_status: str = '0'  # '0'=Default, '1'=Terdaftar, '2'=Baru


class BatchDetail(BatchSummary):
    can_delete: bool = False
    delete_blocked_reason: str | None = None
    items: list[BatchItemDetail]
