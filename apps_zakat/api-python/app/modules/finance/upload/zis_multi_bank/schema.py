from __future__ import annotations

from pydantic import BaseModel, Field


PRODUCT_ID_MAP: dict[str, int] = {
    'ZakatProfesi':    518,
    'ZakatMaal':       5,
    'ZakatFitrah':     141,
    'ZakatPerusahaan': 575,
    'Infaq':           95,
    'InfaqTerikat':    572,
    'DPU':             145,
    'AnakYatim':       143,
    'AnakAsuh':        142,
    'TitipanWakaf':    12,
    'TitipanQurban':   574,
    'Qurban':          144,
    'NonHalal':        516,
    'Fidyah':          569,
}

# (product_key, json_field, db_column) — urutan mengikuti kolom Excel 6..19
PRODUCT_COLUMN_MAP: list[tuple[str, str, str]] = [
    ('ZakatProfesi',    'zakat_profesi',    'amountzakatprofesi'),
    ('ZakatMaal',       'zakat_maal',       'amountzakatmaal'),
    ('ZakatFitrah',     'zakat_fitrah',     'amountzakatfitrah'),
    ('ZakatPerusahaan', 'zakat_perusahaan', 'amountzakatperusahaan'),
    ('Infaq',           'infaq',            'amountinfaq'),
    ('InfaqTerikat',    'infaq_terikat',    'amountinfaqterikat'),
    ('DPU',             'dpu',              'amountdpu'),
    ('AnakYatim',       'anak_yatim',       'amountanakyatim'),
    ('AnakAsuh',        'anak_asuh',        'amountanakasuh'),
    ('TitipanWakaf',    'titipan_wakaf',    'amounttitipanwakaf'),
    ('TitipanQurban',   'titipan_qurban',   'amounttitipanqurban'),
    ('Qurban',          'qurban',           'amountqurban'),
    ('NonHalal',        'non_halal',        'amountnonhalal'),
    ('Fidyah',          'fidyah',           'amountfidyah'),
]

FUND_ENTITY_MAP: dict[str, int] = {
    'Z': 1,
    'T': 2,
    'I': 2,
    'W': 3,
    'A': 4,
    'N': 5,
}


class ParsedRow(BaseModel):
    row_no: int
    bank_account_no: str
    transaction_date: str  # ISO YYYY-MM-DD or "" if invalid
    description: str
    reference_no: str
    amount: float
    donor_id: int
    donor_name_from_desc: str = ''
    is_donor_registered: str = 'F'  # 'T' | 'F'
    zakat_profesi: float = 0.0
    zakat_maal: float = 0.0
    zakat_fitrah: float = 0.0
    zakat_perusahaan: float = 0.0
    infaq: float = 0.0
    infaq_terikat: float = 0.0
    dpu: float = 0.0
    anak_yatim: float = 0.0
    anak_asuh: float = 0.0
    titipan_wakaf: float = 0.0
    titipan_qurban: float = 0.0
    qurban: float = 0.0
    non_halal: float = 0.0
    fidyah: float = 0.0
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
    summary: ParseSummary
    rows: list[ParsedRow]
    invalid_rows: list[InvalidRow]


class SubmitRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=400)
    description: str = Field(min_length=1, max_length=200)
    rows: list[ParsedRow] = Field(min_length=1)


class BatchSummary(BaseModel):
    batch_id: int
    filename: str
    description: str
    upload_date: str
    upload_user: str
    branch_code: str
    total_record: int
    total_amount: float
    auth_status: str
    authorized_user: str | None = None


class BatchItemDetail(BaseModel):
    batch_item_id: int
    row_no: int
    bank_account_no: str
    transaction_date: str
    description: str
    reference_no: str
    amount: float
    transaction_no: str | None = None
    donor_name_from_desc: str = ''
    donor_status: str = '0'  # '0'=Default, '1'=Terdaftar, '2'=Baru
    zakat_profesi: float = 0.0
    zakat_maal: float = 0.0
    zakat_fitrah: float = 0.0
    zakat_perusahaan: float = 0.0
    infaq: float = 0.0
    infaq_terikat: float = 0.0
    dpu: float = 0.0
    anak_yatim: float = 0.0
    anak_asuh: float = 0.0
    titipan_wakaf: float = 0.0
    titipan_qurban: float = 0.0
    qurban: float = 0.0
    non_halal: float = 0.0
    fidyah: float = 0.0


class BatchDetail(BatchSummary):
    items: list[BatchItemDetail]
