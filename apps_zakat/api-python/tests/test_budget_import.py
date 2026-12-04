"""Import anggaran dari Excel (branch `fix/budget-import`) — tanpa Postgres.

Alur: template → preview (parse + validasi per baris, tanpa tulis) → submit (validasi ulang,
submission otorisasi `budget_import`) → dispatcher `import_from_payload` → `import_budgets`
(all-or-nothing) setelah disetujui supervisor.
"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.modules.finance.budget import parse
from app.modules.finance.budget import router as budget_router
from app.modules.finance.budget import service as budget_svc
from app.modules.finance.budget.schema import BudgetImportRequest
from app.modules.finance.budget.template import build_template
from app.modules.finance.monitoring.authorization import service as auth_svc

HEADER = ["Kode Pemilik", "Kelompok Kegiatan", "Rincian Kebutuhan", "Kode Budget", "Nilai Anggaran"]


def _xlsx(rows: list[list[object]], header: list[object] | None = HEADER) -> bytes:
    wb = Workbook()
    ws = wb.active
    if header is not None:
        ws.append(header)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Parser ────────────────────────────────────────────────────────────────────


def test_parse_valid_rows():
    data = _xlsx([
        ["0101", "Operasional", "ATK", "ATK01", 1500000],
        [],  # baris kosong dilewati
        [201, " Program ", "Santunan", "SAN01", "2.500.000,50"],
    ])
    rows = parse.parse_workbook("a.xlsx", data)
    assert [r.row_number for r in rows] == [2, 4]
    assert rows[0].owner_code == "0101" and rows[0].amount == Decimal("1500000.00")
    assert rows[1].owner_code == "201"  # angka bulat → teks tanpa ".0"
    assert rows[1].item_group == "Program"
    assert rows[1].amount == Decimal("2500000.50")
    assert all(not r.errors for r in rows)


def test_parse_invalid_rows_reported_per_row():
    data = _xlsx([
        ["", "G", "N", "B1", 10],                       # owner kosong
        ["01", "G", "N", "B2", -5],                     # nilai ≤ 0
        ["01", "G", "N", "B3", "abc"],                  # bukan angka
        ["01", "G", "N" * 61, "B4", 10],                # rincian > 60
        ["01", "G", "N", "B12345678901", 10],           # kode budget > 10
        ["01", "G", "N", "B7", 1.234],                  # desimal > 2
        ["01", "G", "N", "B5", 10],
        ["01", "G", "N", "b5", 10],                     # duplikat dalam file (case-insensitive)
        ["02", "G", "N", "B5", 10],                     # pemilik lain → boleh
        ["01", "G", "N", "B6", None],                   # nilai kosong
    ])
    rows = {r.row_number: r.errors for r in parse.parse_workbook("a.xlsx", data)}
    assert rows[2] == ["Kode Pemilik wajib diisi"]
    assert rows[3] == ["Nilai Anggaran harus lebih dari 0"]
    assert rows[4] == ["Nilai Anggaran harus berupa angka"]
    assert rows[5] == ["Rincian Kebutuhan maksimal 60 karakter"]
    assert rows[6] == ["Kode Budget maksimal 10 karakter"]
    assert rows[7] == ["Nilai Anggaran maksimal 2 angka desimal"]
    assert rows[8] == []
    assert rows[9] == ["Kode Budget 'b5' duplikat dengan baris 8"]
    assert rows[10] == []
    assert rows[11] == ["Nilai Anggaran wajib diisi"]


def test_parse_header_any_order_and_case():
    data = _xlsx([[100, "B1", "01", "G", "N"]],
                 header=["nilai anggaran", "KODE BUDGET", "kode pemilik", "Kelompok Kegiatan", "Rincian Kebutuhan"])
    (row,) = parse.parse_workbook("a.xlsx", data)
    assert (row.owner_code, row.budget_code, row.amount) == ("01", "B1", Decimal("100.00"))


def test_parse_missing_column_is_file_error():
    data = _xlsx([["01", "G", "N", "B1"]], header=HEADER[:4])
    with pytest.raises(ValueError, match="Nilai Anggaran"):
        parse.parse_workbook("a.xlsx", data)


def test_parse_file_errors():
    with pytest.raises(ValueError, match="tidak dapat dibaca"):
        parse.parse_workbook("a.xlsx", b"bukan excel")
    with pytest.raises(ValueError, match="tidak didukung"):
        parse.parse_workbook("a.csv", b"a,b")
    with pytest.raises(ValueError, match="Tidak ada baris data"):
        parse.parse_workbook("a.xlsx", _xlsx([]))
    with pytest.raises(ValueError, match="kosong"):
        parse.parse_workbook("a.xlsx", _xlsx([], header=None))


def test_parse_max_rows(monkeypatch):
    monkeypatch.setattr(parse, "MAX_ROWS", 2)
    with pytest.raises(ValueError, match="Maksimal 2"):
        parse.parse_workbook("a.xlsx", _xlsx([["01", "G", "N", f"B{i}", 1] for i in range(3)]))


def test_template_roundtrip():
    content = build_template()
    wb = load_workbook(BytesIO(content))
    ws = wb.worksheets[0]
    assert [c.value for c in ws[1]] == HEADER
    # template kosong → belum ada data; setelah diisi → valid
    with pytest.raises(ValueError, match="Tidak ada baris data"):
        parse.parse_workbook("t.xlsx", content)
    ws.append(["0101", "G", "N", "B1", 10])
    buf = BytesIO()
    wb.save(buf)
    (row,) = parse.parse_workbook("t.xlsx", buf.getvalue())
    assert not row.errors


# ── Validasi DB (read-only) ───────────────────────────────────────────────────


class FakeDB:
    """fetch_one/fetch_all palsu; `execute` atau INSERT/UPDATE/DELETE = gagal test."""

    def __init__(self, owners=None, existing=None, period=None):
        self.owners = owners if owners is not None else {"0101": 1, "0201": 2}
        self.existing = existing or set()
        self.period = period if period is not None else {"periodvalue": 2026, "isopen": "T"}
        self.queries: list[str] = []

    def _guard(self, q):
        self.queries.append(q)
        assert not q.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")), q

    async def fetch_one(self, q, *args, **kw):
        self._guard(q)
        if "budgetperiod" in q:
            return self.period or None
        raise AssertionError(q)

    async def fetch_all(self, q, *args, **kw):
        self._guard(q)
        if "budgetowner" in q:
            return [{"ownercode": c, "ownerid": i} for c, i in self.owners.items() if c in args[0]]
        if "transaction.budget" in q:
            return [{"ownerid": o, "code": c} for o, c in self.existing
                    if o in args[2] and c in args[3]]
        raise AssertionError(q)


def _install(monkeypatch, db: FakeDB):
    monkeypatch.setattr(budget_svc, "fetch_one", db.fetch_one)
    monkeypatch.setattr(budget_svc, "fetch_all", db.fetch_all)

    async def no_execute(*a, **k):
        raise AssertionError("tidak boleh menulis")

    monkeypatch.setattr(budget_svc, "execute", no_execute)
    return db


@pytest.mark.asyncio
async def test_preview_marks_db_errors_without_writing(monkeypatch):
    _install(monkeypatch, FakeDB(existing={(1, "atk01")}))
    data = _xlsx([
        ["0101", "G", "N", "ATK01", 10],   # sudah ada di DB
        ["9999", "G", "N", "X1", 10],      # pemilik tidak ada / bukan detail
        ["0201", "G", "N", "ATK01", 25],   # kode sama, pemilik lain → valid
    ])
    res = await budget_svc.preview_import("a.xlsx", data, 170, "001")
    errs = {r["row_number"]: r["errors"] for r in res["rows"]}
    assert errs[2] == ["Kode Budget 'ATK01' sudah ada di tahun anggaran ini"]
    assert "tidak ditemukan" in errs[3][0]
    assert errs[4] == []
    assert (res["total_rows"], res["valid_rows"], res["error_rows"]) == (3, 1, 2)
    assert res["total_amount"] == "25.00"
    assert res["period_value"] == 2026


@pytest.mark.asyncio
async def test_preview_rejects_closed_or_unknown_period(monkeypatch):
    _install(monkeypatch, FakeDB(period={"periodvalue": 2020, "isopen": "F"}))
    with pytest.raises(ValueError, match="ditutup"):
        await budget_svc.preview_import("a.xlsx", _xlsx([["0101", "G", "N", "B", 1]]), 92, "001")
    _install(monkeypatch, FakeDB(period={}))
    with pytest.raises(ValueError, match="tidak ditemukan"):
        await budget_svc.preview_import("a.xlsx", _xlsx([["0101", "G", "N", "B", 1]]), 1, "001")


# ── Submit → submission otorisasi ─────────────────────────────────────────────


def _req(*rows):
    return BudgetImportRequest.model_validate({
        "period_id": 170,
        "rows": [
            {"row_number": i + 2, "owner_code": o, "item_group": "G", "item_name": "N",
             "budget_code": b, "amount": a}
            for i, (o, b, a) in enumerate(rows)
        ],
    })


@pytest.fixture
def submitted(monkeypatch):
    calls: list[dict] = []

    async def fake_save_and_submit(**kw):
        calls.append(kw)
        return {"submission_id": 77, "status": "PENDING", "transaction_id": None, "bypassed_auth": False}

    monkeypatch.setattr(auth_svc, "save_and_submit", fake_save_and_submit)
    return calls


@pytest.mark.asyncio
async def test_submit_valid_creates_budget_import_submission(monkeypatch, submitted):
    _install(monkeypatch, FakeDB())
    res = await budget_svc.submit_import(_req(("0101", "B1", "10.50"), ("0201", "B1", 20)), "001", "MAKER")
    assert res["status"] == "PENDING"
    (call,) = submitted
    assert call["entity_type"] == "budget_import"
    assert (call["user_id"], call["branch_code"]) == ("MAKER", "001")
    p = call["payload"]
    assert p["period_id"] == 170 and p["period_value"] == 2026 and p["total_rows"] == 2
    assert [r["amount"] for r in p["rows"]] == ["10.50", "20"]
    assert auth_svc.compute_total_amount("budget_import", p) == pytest.approx(30.5)


@pytest.mark.asyncio
async def test_submit_revalidates_and_rejects_all(monkeypatch, submitted):
    """Client mengirim baris yang lolos preview palsu: duplikat file, pemilik tak dikenal,
    duplikat DB → 422, TIDAK ada submission (all-or-nothing)."""
    _install(monkeypatch, FakeDB(existing={(2, "dup")}))
    with pytest.raises(budget_svc.ImportValidationError) as ei:
        await budget_svc.submit_import(
            _req(("0101", "B1", 1), ("0101", "b1", 1), ("XX", "B2", 1), ("0201", "DUP", 1)),
            "001", "MAKER",
        )
    assert [e["row"] for e in ei.value.errors] == [3, 4, 5]
    assert submitted == []


@pytest.mark.asyncio
async def test_submit_zero_amount_and_empty(monkeypatch, submitted):
    _install(monkeypatch, FakeDB())
    with pytest.raises(budget_svc.ImportValidationError):
        await budget_svc.submit_import(_req(("0101", "B1", 0)), "001", "MAKER")
    with pytest.raises(ValueError, match="Tidak ada baris"):
        await budget_svc.submit_import(BudgetImportRequest(period_id=170, rows=[]), "001", "MAKER")
    assert submitted == []


# ── Dispatcher ────────────────────────────────────────────────────────────────


def test_dispatcher_and_extractor_registered():
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS["budget_import"] is budget_svc.import_from_payload
    assert "budget_import" in auth_svc.ENTITY_AMOUNT_EXTRACTOR
    # Tanpa kode transaksi limit → tidak pernah bypass maker-checker.
    assert "budget_import" not in auth_svc.ENTITY_TRANSACTION_CODE
    assert auth_svc.compute_total_amount("budget_import", {"rows": [{"amount": "-1"}]}) is None


@pytest.mark.asyncio
async def test_dispatcher_runs_import_budgets(monkeypatch):
    seen = []

    async def fake_import(req, branch_code, user_id):
        seen.append((req, branch_code, user_id))
        return {"imported_count": len(req.rows), "errors": [], "rolled_back": False}

    monkeypatch.setattr(budget_svc, "import_budgets", fake_import)
    payload = {"period_id": 170, "period_value": 2026, "total_amount": "999",
               "rows": [{"row_number": 2, "owner_code": "0101", "item_group": "G",
                         "item_name": "N", "budget_code": "B1", "amount": "10.50"}]}
    assert await budget_svc.import_from_payload(payload=payload, user_id="MAKER", branch_code="002") is None
    ((req, branch, user),) = seen
    assert (req.period_id, branch, user) == (170, "002", "MAKER")
    assert req.rows[0].amount == Decimal("10.50")


@pytest.mark.asyncio
async def test_dispatcher_raises_when_rolled_back(monkeypatch):
    async def fake_import(req, branch_code, user_id):
        return {"imported_count": 0, "errors": [{"row": 2, "error": "Budget code 'B1' already exists"}],
                "rolled_back": True}

    monkeypatch.setattr(budget_svc, "import_budgets", fake_import)
    payload = {"period_id": 170, "rows": [{"row_number": 2, "owner_code": "0101", "item_group": "G",
                                           "item_name": "N", "budget_code": "B1", "amount": "1"}]}
    with pytest.raises(ValueError, match="baris 2: Budget code 'B1' already exists"):
        await budget_svc.import_from_payload(payload=payload, user_id="U", branch_code="001")


# ── Router ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client(monkeypatch):
    async def fake_ping():
        return True

    monkeypatch.setattr(budget_router, "ping", fake_ping)
    app = FastAPI()
    app.include_router(budget_router.router, prefix="/api")
    return TestClient(app)


def test_router_template(client):
    r = client.get("/api/finance/budget/import/template")
    assert r.status_code == 200
    assert "template-import-anggaran.xlsx" in r.headers["content-disposition"]
    assert load_workbook(BytesIO(r.content)).worksheets[0]["A1"].value == "Kode Pemilik"


def test_router_preview(monkeypatch, client):
    _install(monkeypatch, FakeDB())
    files = {"file": ("a.xlsx", _xlsx([["0101", "G", "N", "B1", 5]]), "application/octet-stream")}
    r = client.post("/api/finance/budget/import/preview", params={"period_id": 170, "branch_code": "001"},
                    files=files)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["rows"][0]["errors"] == []

    files = {"file": ("a.xlsx", _xlsx([["0101"]], header=["Kode Pemilik"]), "application/octet-stream")}
    r = client.post("/api/finance/budget/import/preview", params={"period_id": 170, "branch_code": "001"},
                    files=files)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_router_submit(monkeypatch, client, submitted):
    _install(monkeypatch, FakeDB())
    body = {"period_id": 170, "rows": [{"row_number": 2, "owner_code": "0101", "item_group": "G",
                                         "item_name": "N", "budget_code": "B1", "amount": 5}]}
    r = client.post("/api/finance/budget/import/submit", params={"branch_code": "001", "user_id": "M"}, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["entity_type"] == "budget_import"

    body["rows"][0]["owner_code"] = "XX"
    r = client.post("/api/finance/budget/import/submit", params={"branch_code": "001", "user_id": "M"}, json=body)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["row"] == 2
    assert len(submitted) == 1


def test_no_direct_import_route():
    """Tulis langsung tanpa maker-checker dihapus (dulu POST /finance/budget/import)."""
    paths = {(m, r.path) for r in budget_router.router.routes for m in getattr(r, "methods", ())}
    assert ("POST", "/finance/budget/import") not in paths
