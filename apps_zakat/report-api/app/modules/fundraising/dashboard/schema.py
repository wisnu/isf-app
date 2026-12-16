"""Model respons dashboard penghimpunan (JSON English snake_case, nominal float 2 desimal)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class Realized(BaseModel):
    amount: float
    prev_amount: float
    delta_pct: Optional[float] = None


class Target(BaseModel):
    available: bool
    year_target: Optional[float] = None  # None bila cabang ter-scope (target global, D6)
    ytd_realized: float
    achievement_pct: Optional[float] = None


class Transactions(BaseModel):
    count: int
    unique_donors: int
    average_amount: float


class NewDonors(BaseModel):
    count: int


class KpisResponse(BaseModel):
    month: int
    year: int
    branch: Optional[str] = None
    realized: Realized
    target: Target
    transactions: Transactions
    new_donors: NewDonors
    data_as_of: Optional[str] = None  # ISO refreshed_at ringkasan harian; None = fallback live penuh


class TrendPoint(BaseModel):
    month: str  # "YYYY-MM"
    realized: float
    target: Optional[float] = None


class TrendResponse(BaseModel):
    branch: Optional[str] = None
    target_available: bool
    points: list[TrendPoint]
    data_as_of: Optional[str] = None


class CompositionItem(BaseModel):
    fund_entity: int
    label: str
    amount: float
    share_pct: float


class CompositionResponse(BaseModel):
    month: int
    year: int
    branch: Optional[str] = None
    total: float
    items: list[CompositionItem]
    data_as_of: Optional[str] = None


class TopDonorItem(BaseModel):
    rank: int
    donor_id: int
    donor_name: Optional[str] = None
    donor_type: Optional[str] = None
    amount: float
    transaction_count: int
    prev_amount: float
    trend: Literal["new", "up", "down", "same"]


class TopDonorsResponse(BaseModel):
    month: int
    year: int
    branch: Optional[str] = None
    items: list[TopDonorItem]


class QueueSubmissions(BaseModel):
    pending: Optional[int] = None
    processing: Optional[int] = None
    link_menu_key: str
    error: bool = False


class QueueBatches(BaseModel):
    pending: Optional[int] = None
    processing: Optional[int] = None
    failed: Optional[int] = None
    link_menu_key: str
    error: bool = False


class QueueDonationConfirm(BaseModel):
    unconfirmed: Optional[int] = None
    link_menu_key: str
    error: bool = False


class QueueResponse(BaseModel):
    branch: Optional[str] = None
    submissions: Optional[QueueSubmissions] = None
    batches: Optional[QueueBatches] = None
    donation_confirm: Optional[QueueDonationConfirm] = None


class HcDelta(BaseModel):
    employee_count: Optional[int] = None
    total_amount: Optional[float] = None


class HcMonth(BaseModel):
    period: str  # 'YYYY-MM'
    status: Literal["uploaded", "missing", "due", "upcoming"]
    batch_id: Optional[int] = None
    uploaded_at: Optional[str] = None  # ISO YYYY-MM-DD
    uploaded_by: Optional[str] = None  # null untuk non all-branch
    transaction_date: Optional[str] = None
    employee_count: Optional[int] = None
    new_employee_count: Optional[int] = None
    total_amount: Optional[float] = None  # null untuk non all-branch
    prev_delta: Optional[HcDelta] = None


class HcSummary(BaseModel):
    last_period: Optional[str] = None
    last_uploaded_at: Optional[str] = None
    uploaded_count: int
    missing_periods: list[str]
    current_status: Optional[str] = None  # status bulan berjalan; null bila tahun terpilih bukan tahun berjalan


class HcStatusResponse(BaseModel):
    year: int
    months: list[HcMonth]
    summary: HcSummary
