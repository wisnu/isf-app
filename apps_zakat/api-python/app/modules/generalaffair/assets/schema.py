"""Pydantic schemas and domain constants for GA Fixed Assets & Depreciation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEFAULT_GLI_MEMBERS: list[tuple[str, str]] = [
    ('ASSET_T', 'GL ASSET TETAP'),
    ('DEPR_T', 'GL AKUMULASI PENYUSUTAN ASSET TETAP'),
    ('COST_T', 'GL BIAYA PENYUSUTAN ASSET TETAP'),
    ('ASSET_K', 'GL ASSET KELOLAAN'),
    ('DEPR_K', 'GL AKUMULASI PENYUSUTAN ASSET KELOLAAN'),
    ('COST_K_ZA', 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (ZAKAT)'),
    ('COST_K_IFT', 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (INFAQ TERIKAT)'),
    ('COST_K_IFTT', 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (INFAQ TIDAK TERIKAT)'),
    ('COST_K_WA', 'GL BIAYA PENYUSUTAN ASSET KELOLAAN (WAKAF)'),
]
VALID_GLI_CODES: frozenset[str] = frozenset(code for code, _ in DEFAULT_GLI_MEMBERS)
GLI_DESCRIPTION_BY_CODE: dict[str, str] = dict(DEFAULT_GLI_MEMBERS)

COST_K_BY_FUND: dict[int, str] = {
    1: 'COST_K_ZA',
    2: 'COST_K_IFT',
    3: 'COST_K_IFTT',
    4: 'COST_K_WA',
}

VALID_FUND_ENTITIES: frozenset[int] = frozenset({1, 2, 3, 4})
VALID_CATEGORIES: frozenset[str] = frozenset({'T', 'K'})
VALID_STATUSES: frozenset[str] = frozenset({'1', '2'})
VALID_RETIRE_REASONS: frozenset[str] = frozenset({'1', '2', '3', '4'})

FUND_ENTITY_LABELS: dict[int, str] = {
    1: 'Zakat',
    2: 'Infaq Terikat',
    3: 'Infaq Tidak Terikat',
    4: 'Wakaf',
}


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


class GLInterfaceItemIn(BaseModel):
    model_config = ConfigDict(extra='ignore')

    code: str = Field(min_length=1, max_length=20)
    description: str | None = Field(default=None, max_length=100)
    account_code: str | None = Field(default=None, max_length=20)
    account_name: str | None = Field(default=None, max_length=100)

    @field_validator('code')
    @classmethod
    def _validate_code(cls, v: str) -> str:
        c = v.strip().upper()
        if c not in VALID_GLI_CODES:
            raise ValueError(f"Kode GL Interface tidak dikenal: '{v}'")
        return c

    @field_validator('account_code', 'account_name', 'description', mode='before')
    @classmethod
    def _strip_opt(cls, v: Any) -> str | None:
        return _clean_str(v)


class AssetTypeBody(BaseModel):
    model_config = ConfigDict(extra='ignore')

    name: str = Field(min_length=1, max_length=100)
    code: str | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None, max_length=100)
    parent_type_id: int = Field(gt=0)
    depreciation_months: int = Field(default=0, ge=0, le=1200)
    is_depreciable: str | None = None
    gl_interfaces: list[GLInterfaceItemIn] = Field(default_factory=list)

    @field_validator('name')
    @classmethod
    def _norm_name(cls, v: str) -> str:
        s = v.strip().upper()
        if not s:
            raise ValueError('Nama jenis aset wajib diisi')
        return s

    @field_validator('code', 'description', mode='before')
    @classmethod
    def _strip_opt(cls, v: Any) -> str | None:
        return _clean_str(v)

    @model_validator(mode='after')
    def _validate_depreciable(self) -> AssetTypeBody:
        if self.code:
            self.code = self.code.upper()
        if self.is_depreciable is None:
            self.is_depreciable = 'T' if self.depreciation_months > 0 else 'F'
        else:
            flag = str(self.is_depreciable).strip().upper()
            if flag not in ('T', 'F'):
                raise ValueError("is_depreciable harus 'T' atau 'F'")
            self.is_depreciable = flag
        if self.is_depreciable == 'T' and self.depreciation_months <= 0:
            raise ValueError('Masa manfaat (bulan) harus > 0 untuk jenis aset yang disusutkan')
        return self


class FixedAssetCreate(BaseModel):
    model_config = ConfigDict(extra='ignore')

    register_number: str = Field(min_length=1, max_length=20)
    asset_type_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    category: str = Field(default='T')
    fund_entity: int | None = None
    description: str | None = Field(default=None, max_length=300)
    register_date: date
    init_value: Decimal
    is_insured: str | bool = 'F'
    insurance_due_date: date | None = None
    stnk_due_date: date | None = None
    branch_code: str | None = Field(default=None, max_length=10)
    user_id: str | None = None

    @field_validator('register_number', 'name')
    @classmethod
    def _norm_required_upper(cls, v: str) -> str:
        s = v.strip().upper()
        if not s:
            raise ValueError('Field wajib tidak boleh kosong')
        return s

    @field_validator('model', mode='before')
    @classmethod
    def _norm_model(cls, v: Any) -> str | None:
        s = _clean_str(v)
        return s.upper() if s else None

    @field_validator('description', 'branch_code', 'user_id', mode='before')
    @classmethod
    def _strip_opt(cls, v: Any) -> str | None:
        return _clean_str(v)

    @field_validator('init_value')
    @classmethod
    def _validate_init_value(cls, v: Decimal) -> Decimal:
        if v.is_nan() or v.is_infinite():
            raise ValueError('Nilai perolehan tidak valid')
        if v <= 0:
            raise ValueError('Nilai perolehan harus lebih besar dari 0')
        return v

    @model_validator(mode='after')
    def _validate_domain_rules(self) -> FixedAssetCreate:
        cat = str(self.category or 'T').strip().upper()
        if cat not in VALID_CATEGORIES:
            raise ValueError("Kategori aset harus 'T' (Aset Tetap) atau 'K' (Aset Kelolaan)")
        self.category = cat

        if cat == 'K':
            if self.fund_entity not in VALID_FUND_ENTITIES:
                raise ValueError('Jenis dana wajib dipilih (1-4) untuk Aset Kelolaan')
        else:
            self.fund_entity = None

        if isinstance(self.is_insured, bool):
            ins = 'T' if self.is_insured else 'F'
        else:
            ins = str(self.is_insured or 'F').strip().upper()
            if ins not in ('T', 'F'):
                raise ValueError("Status asuransi harus 'T' atau 'F'")
        self.is_insured = ins

        if ins == 'T':
            if self.insurance_due_date is None:
                raise ValueError('Tanggal jatuh tempo asuransi wajib diisi jika berasuransi')
        else:
            self.insurance_due_date = None

        if self.branch_code:
            self.branch_code = self.branch_code.upper()
        return self


class FixedAssetUpdate(FixedAssetCreate):
    status: str = Field(default='1')
    retire_date: date | None = None
    retire_reason: str | None = None
    retire_description: str | None = Field(default=None, max_length=200)

    @field_validator('retire_description', 'retire_reason', mode='before')
    @classmethod
    def _strip_retire(cls, v: Any) -> str | None:
        return _clean_str(v)

    @model_validator(mode='after')
    def _validate_status_rules(self) -> FixedAssetUpdate:
        st = str(self.status or '1').strip()
        if st not in VALID_STATUSES:
            raise ValueError("Status aset harus '1' (Tersedia) atau '2' (Dihapuskan)")
        self.status = st

        if st == '2':
            if self.retire_date is None:
                raise ValueError('Tanggal penghapusan wajib diisi saat aset dihapuskan')
            if self.retire_reason not in VALID_RETIRE_REASONS:
                raise ValueError("Alasan penghapusan harus '1', '2', '3', atau '4'")
        else:
            self.retire_date = None
            self.retire_reason = None
            self.retire_description = None
        return self


class DepreciationSubmitBody(BaseModel):
    # B12: abaikan rows/nominal kiriman client — server selalu menghitung ulang.
    model_config = ConfigDict(extra='ignore')

    year: int = Field(ge=2000, le=2100)
    branch_code: str | None = Field(default=None, max_length=10)
    user_id: str | None = None

    @field_validator('branch_code', 'user_id', mode='before')
    @classmethod
    def _strip_opt(cls, v: Any) -> str | None:
        return _clean_str(v)
