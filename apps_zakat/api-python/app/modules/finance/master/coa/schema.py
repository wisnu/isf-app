from pydantic import BaseModel


# Type code → label (legacy `fAccount_New.dfr`: A Harta, L Hutang, E Modal, I Pendapatan, X Biaya;
# E ditampilkan "Saldo Dana" sesuai istilah laporan dana ZIS — keputusan owner 2026-12-18)
TYPE_LABELS = {
    "A": "Harta",
    "L": "Hutang",
    "E": "Saldo Dana",
    "I": "Pendapatan",
    "X": "Biaya",
}


class CoaRow(BaseModel):
    code: str
    name: str | None
    type_code: str | None
    type_label: str
    level: int | None
    is_detail: bool
    is_system: bool
    parent: str | None
    balance: float


class CoaStats(BaseModel):
    total: int
    by_type: dict[str, int]


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class CoaList(BaseModel):
    rows: list[CoaRow]
    stats: CoaStats
    pagination: Pagination
