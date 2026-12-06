"""Pydantic v2 request models — Inventaris ATK (generalaffair/stationery).

Identitas (`inputuser`/`edituser`/`user_id`) & `branch_code` di-inject BFF dari session;
service tetap memvalidasi lewat `require_actor()` (tanpa fallback 'SYSTEM').
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _clean(v: object) -> object:
    return v.strip() if isinstance(v, str) else v


class _ActorMixin(BaseModel):
    # Di-inject BFF dari session (create: inputuser, update: edituser).
    inputuser: str | None = Field(default=None, max_length=50)
    edituser: str | None = Field(default=None, max_length=50)
    user_id: str | None = Field(default=None, max_length=50)
    inputer_id: str | None = Field(default=None, max_length=50)
    branch_code: str | None = Field(default=None, max_length=10)

    @field_validator("inputuser", "edituser", "user_id", "inputer_id", "branch_code", mode="before")
    @classmethod
    def _strip_ids(cls, v: object) -> object:
        return _clean(v)

    def create_actor_raw(self) -> str | None:
        return self.inputuser or self.user_id or self.inputer_id

    def update_actor_raw(self) -> str | None:
        return self.edituser or self.user_id or self.inputer_id


# ── Satuan unit ──────────────────────────────────────────────────────────────


class UnitBody(_ActorMixin):
    inv_unit_code: str = Field(min_length=1, max_length=10)
    inv_unit_name: str = Field(min_length=1, max_length=30)

    @field_validator("inv_unit_code", "inv_unit_name", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _clean(v)


class UnitStatusBody(_ActorMixin):
    status: Literal["A", "N"]


# ── Master ATK ───────────────────────────────────────────────────────────────


class ItemBody(_ActorMixin):
    inv_code: str = Field(min_length=1, max_length=10)
    inv_name: str = Field(min_length=1, max_length=100)
    inv_unit_id: int = Field(gt=0)

    @field_validator("inv_code", "inv_name", mode="before")
    @classmethod
    def _strip_upper(cls, v: object) -> object:
        # Legacy: InvCode & InvName UpperCase.
        return v.strip().upper() if isinstance(v, str) else v


# ── Transaksi ────────────────────────────────────────────────────────────────

QtyDecimal = Decimal  # dibatasi di TxItem (finite, 2 desimal)


class TxItem(BaseModel):
    inv_id: int = Field(gt=0)
    # NaN/Inf ditolak di level skema; batas > 0 / >= 0 (opname) ditegakkan service per tipe.
    qty: Decimal = Field(allow_inf_nan=False, max_digits=14, decimal_places=2)
    description: str | None = Field(default=None, max_length=200)

    @field_validator("description", mode="before")
    @classmethod
    def _strip_desc(cls, v: object) -> object:
        v = _clean(v)
        return v or None


class TxBody(_ActorMixin):
    transaction_date: date
    description: str | None = Field(default=None, max_length=200)
    po_number: str | None = Field(default=None, max_length=50)  # receipts: "No. PO / Invoice"
    receive_by: str | None = Field(default=None, max_length=100)  # receipts: wajib
    items: list[TxItem] = Field(min_length=1, max_length=500)

    @field_validator("description", "po_number", "receive_by", mode="before")
    @classmethod
    def _strip_text(cls, v: object) -> object:
        v = _clean(v)
        return v or None

    @model_validator(mode="after")
    def _no_duplicate_items(self) -> "TxBody":
        ids = [it.inv_id for it in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Barang tidak boleh duplikat dalam satu transaksi")
        return self
