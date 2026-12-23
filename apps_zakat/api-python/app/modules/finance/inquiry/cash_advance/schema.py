from __future__ import annotations
from pydantic import BaseModel


class AccountOption(BaseModel):
    account_no: str
    account_name: str
    branch_code: str


class HistoryRow(BaseModel):
    transaction_item_id: int
    actual_date: str
    transaction_code: str | None
    mutation_type: str
    amount: float
    debet: float
    kredit: float
    running_balance: float
    reference_no: str | None
    description: str | None
    transaction_no: str | None
    inputer: str | None
    auth_status: str
    settlement_transaction_no: str | None = None
    settlement_date: str | None = None
    settlement_amount: float | None = None
    source_transaction_no: str | None = None
    source_date: str | None = None
    pending_settlement_status: str | None = None  # PENDING | PROCESSING
    pending_settlement_submitted_at: str | None = None
    pending_settlement_submitted_by: str | None = None


class HistoryResult(BaseModel):
    account_no: str
    account_name: str
    branch_code: str
    beginning_balance: float
    total_debet: float
    total_kredit: float
    ending_balance: float
    rows: list[HistoryRow]
