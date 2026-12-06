"""Penilaian Kinerja (PA): skor murni, O1 penilai, O2 tanggapan 1x, O8 tanpa last_salary, tier/IDOR, export, legal file."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.core import uploads
from app.modules.hr import access, ids
from app.modules.hr.errors import HrError
from app.modules.hr.performance import scoring
from app.modules.hr.performance.appraisals import service as svc
from app.modules.hr.performance.appraisals.schema import AppraisalCreate, AppraisalItemIn, AppraisalReview
from app.shared.config import settings
from tests.hr._fakes import FakeDB

PDF = b"%PDF-1.4\n%fake\n"


# ── Skor murni ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("v,scale", [
    ("2.49", "KR"), ("2.50", "CK"), ("3.49", "CK"), ("3.50", "BA"), ("4.49", "BA"), ("4.50", "BS"), ("5", "BS"), ("0", "KR"),
])
def test_scale_boundaries(v, scale):
    assert scoring.value_scale(Decimal(v)) == scale


PARENTS = {"L1": "G1", "L2": "G1", "L3": "G2", "G1": "A", "G2": "A", "A": None}


def test_tree_average_then_weighted():
    s = scoring.compute_scores({"L1": 4, "L2": 4, "L3": 5}, PARENTS, {"G1": 60, "G2": 40, "A": 100})
    by = {i.parameter_id: i for i in s.items}
    assert by["G1"].value == Decimal("4.00") and by["G1"].subtotal == Decimal("2.40")
    assert by["G2"].value == Decimal("5.00") and by["G2"].subtotal == Decimal("2.00")
    assert by["A"].value == Decimal("4.40")  # anak berbobot -> jumlah subtotal
    assert s.total == Decimal("4.40") and s.scale == "BA"
    assert by["L1"].weight is None and by["L1"].subtotal == Decimal("4.00")
    # urutan insert: daun dulu, akar terakhir
    assert [i.parameter_id for i in s.items][-1] == "A"


def test_different_unit_weights_do_not_mix():
    """Regresi CekAnak: bobot unit kerja lain tidak boleh memengaruhi skor."""
    leaves = {"L1": 4, "L2": 4, "L3": 5}
    a = scoring.compute_scores(leaves, PARENTS, {"G1": 60, "G2": 40, "A": 100})
    b = scoring.compute_scores(leaves, PARENTS, {"G1": 10, "G2": 10, "A": 100})
    assert a.total == Decimal("4.40") and b.total != a.total


def test_scoring_rejects_out_of_range_and_cycle():
    with pytest.raises(scoring.ScoringError):
        scoring.compute_scores({"L1": 5.01}, {"L1": "G"}, {})
    with pytest.raises(scoring.ScoringError):
        scoring.compute_scores({"L1": 3}, {"L1": "G1", "G1": "G2", "G2": "G1"}, {})


# ── Fake DB domain ────────────────────────────────────────────────────────────

LOGINS = {"BOSS": "S1", "GRAND": "S2", "OTHER": "X", "E1U": "E1", "HRU": "HR1", "HRSELF": "E1"}
SUP = {"E1": "S1", "S1": "S2", "S2": None, "X": None, "HR1": None}
UNIT = {"E1": "U1"}
WEIGHTS = {"U1": {"G1": 60, "G2": 40, "A": 100}, "U2": {"G1": 10, "G2": 10, "A": 5}}
LEAVES = [
    {"parameter_id": "L1", "parameter_name": "n1", "description": "Indikator 1", "parent_id": "G1", "group_name": "G1"},
    {"parameter_id": "L2", "parameter_name": "n2", "description": "Indikator 2", "parent_id": "G1", "group_name": "G1"},
    {"parameter_id": "L3", "parameter_name": "n3", "description": "Indikator 3", "parent_id": "G2", "group_name": "G2"},
]


def chain_has(target, actor, depth=10):
    cur, d = SUP.get(target), 1
    while cur and d <= depth:
        if cur == actor:
            return True
        cur, d = SUP.get(cur), d + 1
    return False


class World:
    def __init__(self, **flags):
        self.flags = flags
        self.pa = flags.get("pa", {
            "appraisal_id": 7, "employee_id": "E1", "full_name": "Budi", "work_unit_id": "U1", "work_unit_name": "IT",
            "position_id": "P", "position_name": "Staf", "rank": 3, "initial_period": "2026-01-01",
            "ending_period": "2026-12-31", "year_period": "2026", "appraisal_date": "2026-12-31", "total_value": 4.4,
            "general_value_scale": "BA", "appraisal_annotation": "baik", "evaluator_employee_id": "S1",
            "employee_opinion": None, "opinion_annotation": None, "opinion_at": None, "has_legal_file": False,
            "_legal_name": None, "legal_uploaded_at": None,
        })
        self.reviewed = self.pa.get("employee_opinion") is not None
        self.weight_args: list = []
        self.branch_ok = flags.get("branch_ok", True)

    def handler(self, sql, args):
        if "COUNT(*) AS cnt" in sql:
            return {"cnt": 0}
        if "logincorporate" in sql:
            e = LOGINS.get(args[0])
            return {"employee_id": e} if e else None
        if "rh.rankeffectivedate" in sql:
            emp = args[0]
            if emp not in SUP or not self.branch_ok:
                return None
            return {
                "employee_id": emp, "supervisor_id": SUP[emp], "work_unit_id": UNIT.get(emp), "position_id": "P",
                "rank": 3, "is_active": self.flags.get("is_active", "T"), "full_name": "Budi",
                "rank_effective_date": None, "position_effective_date": None,
            }
        if "WITH RECURSIVE chain" in sql:
            return {"ok": 1} if chain_has(args[0], args[1], args[2]) else None
        if "FROM personalia.performanceappraisal WHERE employeeid" in sql:
            return {"ok": 1} if self.flags.get("dup") else None
        if "FROM personalia.performanceparameter p" in sql and "LEFT JOIN personalia.performanceparameter g" in sql:
            return LEAVES if args[0] == "U1" else []
        if "WITH RECURSIVE anc" in sql:
            return [{"parameterid": k, "parentid": v} for k, v in PARENTS.items()]
        if "performanceworkunitparameter WHERE workunitid" in sql:
            self.weight_args.append(args)
            w = WEIGHTS.get(args[0], {})
            return [{"parameterid": k, "weightpercentage": v} for k, v in w.items()]
        if "WHERE pa.performanceappraisalid = $1" in sql:
            if not self.branch_ok or self.flags.get("no_pa"):
                return None
            return dict(self.pa)
        if "FROM personalia.performanceitem pi" in sql:
            return [
                {"item_id": 1, "parent_item_id": 3, "parameter_id": "L1", "parameter_name": "n1", "description": "Indikator 1",
                 "level": 2, "value": 4.0, "weight": None, "subtotal": 4.0, "scale": "BA"},
                {"item_id": 3, "parent_item_id": None, "parameter_id": "G1", "parameter_name": "=cmd", "description": None,
                 "level": 1, "value": 4.0, "weight": 60, "subtotal": 2.4, "scale": "BA"},
            ]
        if "SET employeeopinion" in sql:
            if self.reviewed:
                return None
            self.reviewed = True
            self.upd_args = args
            return {"performanceappraisalid": args[0]}
        return []


def install(monkeypatch, **flags):
    w = World(**flags)
    db = FakeDB(w.handler)
    db.install(monkeypatch, svc, access, ids)
    return w, db


def body(**over):
    p = {
        "employee_id": "E1", "initial_period": date(2026, 1, 1), "ending_period": date(2026, 12, 31),
        "appraisal_date": date(2026, 12, 31), "appraisal_annotation": "ok", "updated_by": "boss",
        "items": [AppraisalItemIn(parameter_id="L1", value=Decimal("4")), AppraisalItemIn(parameter_id="L2", value=Decimal("4")),
                  AppraisalItemIn(parameter_id="L3", value=Decimal("5"))],
    }
    p.update(over)
    return AppraisalCreate(**p)


async def create(monkeypatch, *, user="BOSS", tier="supervisor", b=None, **flags):
    w, db = install(monkeypatch, **flags)
    res = await svc.create_appraisal(b or body(), actor_user=user, scope_branch="001", pii_tier=tier, viewer_user_id=user)
    return res, w, db


async def expect(coro, status, code):
    with pytest.raises(HrError) as ei:
        await coro
    assert ei.value.status == status and ei.value.code == code, (ei.value.status, ei.value.code)


# ── Create ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_computes_in_one_transaction_and_filters_unit_weights(monkeypatch):
    res, w, db = await create(monkeypatch)
    assert res["total_value"] == 4.4 and res["general_value_scale"] == "BA" and res["year_period"] == "2026"
    # bobot WAJIB difilter unit kerja karyawan (regresi CekAnak)
    assert w.weight_args and all(a[0] == "U1" for a in w.weight_args)
    header = db.wrote("INSERT INTO personalia.performanceappraisal")
    assert len(header) == 1
    # kolom lastsalary tidak ditulis (O8)
    assert "lastsalary" not in header[0][0].lower()
    assert len(db.wrote("INSERT INTO personalia.performanceitem")) == 3 + 2 + 1  # 3 daun, 2 grup, 1 akar
    upd = db.wrote("UPDATE personalia.employee SET performanceappraisalid")
    assert upd and upd[0][1][1] == "E1"
    assert db.ids.count("performanceitem") == 6 and db.ids.count("performanceappraisal") == 1


@pytest.mark.asyncio
async def test_hr_cannot_self_appraise_and_supervisor_cannot(monkeypatch):
    await expect(create(monkeypatch, user="HRSELF", tier="full"), 403, "SELF_APPRAISAL_FORBIDDEN")
    await expect(create(monkeypatch, user="E1U", tier="supervisor"), 403, "SELF_APPRAISAL_FORBIDDEN")


@pytest.mark.asyncio
async def test_non_supervisor_rejected_and_grand_supervisor_ok(monkeypatch):
    await expect(create(monkeypatch, user="OTHER", tier="supervisor"), 403, "APPRAISER_FORBIDDEN")
    res, _, _ = await create(monkeypatch, user="GRAND", tier="supervisor")  # S2 atasan dari S1 -> E1
    assert res["appraisal_id"]
    res, _, _ = await create(monkeypatch, user="HRU", tier="full")
    assert res["appraisal_id"]


@pytest.mark.asyncio
async def test_staff_tier_cannot_create_and_branch_scope_404(monkeypatch):
    await expect(create(monkeypatch, user="E1U", tier="self"), 403, "APPRAISER_FORBIDDEN")
    await expect(create(monkeypatch, user="HRU", tier="full", branch_ok=False), 404, "NOT_FOUND")


@pytest.mark.asyncio
async def test_create_validations(monkeypatch):
    await expect(create(monkeypatch, dup=True), 409, "DUPLICATE_APPRAISAL")
    await expect(create(monkeypatch, b=body(ending_period=date(2027, 1, 2))), 422, "VALIDATION_ERROR")
    # indikator kurang
    await expect(create(monkeypatch, b=body(items=[AppraisalItemIn(parameter_id="L1", value=Decimal("3"))])), 422, "VALIDATION_ERROR")
    # indikator asing
    items = [AppraisalItemIn(parameter_id=p, value=Decimal("3")) for p in ("L1", "L2", "L3", "ZZ")]
    await expect(create(monkeypatch, b=body(items=items)), 422, "VALIDATION_ERROR")
    await expect(create(monkeypatch, is_active="F"), 409, "EMPLOYEE_INACTIVE")


def test_schema_value_range_and_no_last_salary():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        AppraisalItemIn(parameter_id="L1", value=Decimal("5.01"))
    with pytest.raises(ValidationError):
        AppraisalItemIn(parameter_id="L1", value=Decimal("-0.1"))
    assert "last_salary" not in AppraisalCreate.model_fields


@pytest.mark.asyncio
async def test_form_items_authorization(monkeypatch):
    install(monkeypatch)
    r = await svc.form_items("E1", scope_branch="001", pii_tier="supervisor", viewer_user_id="BOSS")
    assert [i["parameter_id"] for i in r["items"]] == ["L1", "L2", "L3"]
    assert "last_salary" not in str(r) and "basic_salary" not in str(r)
    await expect(svc.form_items("E1", scope_branch="001", pii_tier="supervisor", viewer_user_id="OTHER"), 403, "APPRAISER_FORBIDDEN")
    await expect(svc.form_items("E1", scope_branch="001", pii_tier="self", viewer_user_id="E1U"), 403, "APPRAISER_FORBIDDEN")


# ── Detail / list / tier / IDOR ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_detail_visibility_by_tier(monkeypatch):
    install(monkeypatch)
    d = await svc.get_appraisal(7, scope_branch="001", pii_tier="self", viewer_user_id="E1U")  # dinilai
    assert d["viewer_role"] == "owner" and "last_salary" not in d and "lastsalary" not in str(d).lower()
    assert "_legal_name" not in d and d["items"][0]["children"][0]["parameter_id"] == "L1"
    for tier, user in (("supervisor", "BOSS"), ("supervisor", "GRAND"), ("full", "HRU")):
        assert (await svc.get_appraisal(7, scope_branch="001", pii_tier=tier, viewer_user_id=user))["appraisal_id"] == 7
    # IDOR: staf lain, atasan lain, tanpa mapping, tier self bukan pemilik
    for tier, user in (("self", "OTHER"), ("supervisor", "OTHER"), ("self", "NOBODY"), ("supervisor", "NOBODY")):
        await expect(svc.get_appraisal(7, scope_branch="001", pii_tier=tier, viewer_user_id=user), 404, "NOT_FOUND")


@pytest.mark.asyncio
async def test_detail_branch_scope_404(monkeypatch):
    install(monkeypatch, branch_ok=False)
    await expect(svc.get_appraisal(7, scope_branch="002", pii_tier="full", viewer_user_id="HRU"), 404, "NOT_FOUND")


@pytest.mark.asyncio
async def test_list_tier_clauses_and_no_last_salary(monkeypatch):
    w, db = install(monkeypatch)
    out = await svc.list_appraisals(employee_id=None, year_period="2026", search="bu_d", page=1, page_size=25,
                                    scope_branch="001", pii_tier="full", viewer_user_id="HRU")
    assert out["pagination"]["page"] == 1
    sql = " ".join(s for s, _ in db.reads).lower()
    assert "lastsalary" not in sql and "i.branchcode = $1" in sql and "recursive sub" not in sql
    db.reads.clear()
    await svc.list_appraisals(employee_id=None, year_period=None, search=None, page=1, page_size=25,
                              scope_branch="001", pii_tier="supervisor", viewer_user_id="BOSS")
    sql = " ".join(s for s, _ in db.reads)
    assert "WITH RECURSIVE sub" in sql
    db.reads.clear()
    await svc.list_appraisals(employee_id=None, year_period=None, search=None, page=1, page_size=25,
                              scope_branch=None, pii_tier="self", viewer_user_id="E1U")
    assert "e.employeeid = $1" in " ".join(s for s, _ in db.reads)
    db.reads.clear()
    await svc.list_appraisals(employee_id=None, year_period=None, search=None, page=1, page_size=25,
                              scope_branch=None, pii_tier="self", viewer_user_id="NOBODY")
    assert "AND FALSE" in " ".join(s for s, _ in db.reads)


# ── Review (O2) ───────────────────────────────────────────────────────────────

def rv(op="ST", note=None):
    return AppraisalReview(employee_opinion=op, opinion_annotation=note, updated_by="e1u")


async def review(monkeypatch, user, tier, b=None, **flags):
    w, db = install(monkeypatch, **flags)
    return await svc.review_appraisal(7, b or rv(), actor_user=user, scope_branch="001", pii_tier=tier, viewer_user_id=user)


@pytest.mark.asyncio
async def test_review_only_by_appraised_employee(monkeypatch):
    res = await review(monkeypatch, "E1U", "self")
    assert res["employee_opinion"] == "ST"
    for user, tier in (("HRU", "full"), ("BOSS", "supervisor"), ("GRAND", "supervisor")):
        await expect(review(monkeypatch, user, tier), 403, "REVIEW_FORBIDDEN")
    await expect(review(monkeypatch, "OTHER", "self"), 404, "NOT_FOUND")  # tak terlihat -> 404


@pytest.mark.asyncio
async def test_review_hr_employee_may_review_own_pa(monkeypatch):
    res = await review(monkeypatch, "HRSELF", "full")  # HR yang dinilai
    assert res["employee_opinion"] == "ST"


@pytest.mark.asyncio
async def test_review_final_once_and_note_required(monkeypatch):
    w, db = install(monkeypatch)
    await svc.review_appraisal(7, rv("SC", "catatan"), actor_user="E1U", scope_branch="001", pii_tier="self", viewer_user_id="E1U")
    assert w.upd_args[2] == "catatan" and w.upd_args[3] == "E1U"
    await expect(svc.review_appraisal(7, rv("TS", "x"), actor_user="E1U", scope_branch="001", pii_tier="self", viewer_user_id="E1U"),
                 409, "ALREADY_REVIEWED")
    for op in ("SC", "TS"):
        await expect(review(monkeypatch, "E1U", "self", b=rv(op, "  ")), 422, "VALIDATION_ERROR")
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        AppraisalReview(employee_opinion="XX", updated_by="a")


@pytest.mark.asyncio
async def test_review_sql_is_atomic_guarded(monkeypatch):
    w, db = install(monkeypatch)
    await svc.review_appraisal(7, rv(), actor_user="E1U", scope_branch="001", pii_tier="self", viewer_user_id="E1U")
    sql = next(s for s, _ in db.reads if "SET employeeopinion" in s)
    assert "employeeopinion IS NULL" in sql and "RETURNING" in sql and "FOR UPDATE OF pa" in " ".join(s for s, _ in db.reads)


# ── Export ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_export_xlsx_safe_cell_and_no_salary(monkeypatch):
    install(monkeypatch, pa={
        "appraisal_id": 7, "employee_id": "E1", "full_name": "=HYPERLINK(\"x\")", "work_unit_id": "U1", "work_unit_name": "IT",
        "position_id": "P", "position_name": "Staf", "rank": 3, "initial_period": "2026-01-01", "ending_period": "2026-12-31",
        "year_period": "2026", "appraisal_date": "2026-12-31", "total_value": 4.4, "general_value_scale": "BA",
        "appraisal_annotation": "@evil", "evaluator_employee_id": "S1", "employee_opinion": None, "opinion_annotation": "+x",
        "opinion_at": None, "has_legal_file": False, "_legal_name": None, "legal_uploaded_at": None,
    })
    data = await svc.export_appraisal(7, scope_branch="001", pii_tier="full", viewer_user_id="HRU")
    ws = load_workbook(io.BytesIO(data)).active
    cells = [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
    assert not any(v.startswith(("=", "+", "@")) for v in cells)
    assert "'=cmd" in cells
    assert "Gaji" not in " ".join(cells) and "last" not in " ".join(cells).lower()
    assert any("'=HYPERLINK" in v for v in cells)


def test_build_xlsx_neutralizes_item_name():
    d = {"employee_id": "E1", "full_name": "A", "initial_period": "a", "ending_period": "b", "appraisal_date": "c",
         "items": [{"parameter_id": "G", "parameter_name": "=cmd", "description": None, "children": [], "value": 1,
                    "weight": None, "subtotal": 1, "scale": "-x"}]}
    ws = load_workbook(io.BytesIO(svc.build_xlsx(d))).active
    vals = [str(c.value) for r in ws.iter_rows() for c in r if c.value is not None]
    assert "'=cmd" in vals and "'-x" in vals


# ── Legal file ────────────────────────────────────────────────────────────────

class _Up:
    def __init__(self, name, data):
        self.filename, self._b = name, io.BytesIO(data)

    async def read(self, size=-1):
        return self._b.read(size)


@pytest.mark.asyncio
@pytest.mark.parametrize("name,data,status", [
    ("a.docx", b"PK\x03\x04xx", 415), ("a.pdf", b"MZ-not-pdf", 415), ("../a.pdf", b"", 422), ("a.exe", PDF, 415),
])
async def test_legal_upload_rejects_bad_files(name, data, status):
    with pytest.raises(uploads.UploadError) as ei:
        await uploads.read_upload(_Up(name, data), allowed_ext=svc.LEGAL_EXT)
    assert ei.value.status == status


@pytest.mark.asyncio
async def test_legal_upload_hr_only_stores_uuid_in_performance_subdir(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    data, ext = await uploads.read_upload(_Up("x.PDF", PDF), allowed_ext=svc.LEGAL_EXT)
    w, db = install(monkeypatch)
    out = await svc.set_legal_file(7, data, ext, actor_user="hru", scope_branch="001", pii_tier="full", viewer_user_id="HRU")
    assert out["has_legal_file"] is True
    stored = db.wrote("UPDATE personalia.performanceappraisal SET filelegalpa")[0][1][1]
    assert (tmp_path / "performance" / stored).is_file() and stored.endswith(".pdf") and len(stored) == 36
    # atasan & karyawan tidak boleh upload
    for tier, user in (("supervisor", "BOSS"), ("self", "E1U")):
        await expect(svc.set_legal_file(7, data, ext, actor_user=user, scope_branch="001", pii_tier=tier, viewer_user_id=user),
                     403, "LEGAL_UPLOAD_FORBIDDEN")
    # staf lain -> 404
    await expect(svc.set_legal_file(7, data, ext, actor_user="x", scope_branch="001", pii_tier="self", viewer_user_id="OTHER"),
                 404, "NOT_FOUND")


@pytest.mark.asyncio
async def test_legal_download_access_and_traversal(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    (tmp_path / "performance").mkdir()
    name = "a" * 32 + ".pdf"
    (tmp_path / "performance" / name).write_bytes(PDF)
    pa = {"appraisal_id": 7, "employee_id": "E1", "_legal_name": name, "has_legal_file": True}
    install(monkeypatch, pa=pa)
    for tier, user in (("self", "E1U"), ("supervisor", "BOSS"), ("full", "HRU")):
        path, stored = await svc.get_legal_path(7, scope_branch="001", pii_tier=tier, viewer_user_id=user)
        assert path.name == name
    await expect(svc.get_legal_path(7, scope_branch="001", pii_tier="self", viewer_user_id="OTHER"), 404, "NOT_FOUND")
    # nama tersimpan berbahaya / tak ada -> 404 UploadError
    for bad in ("../../etc/passwd", None, "b" * 32 + ".pdf"):
        install(monkeypatch, pa={**pa, "_legal_name": bad})
        with pytest.raises(uploads.UploadError) as ei:
            await svc.get_legal_path(7, scope_branch="001", pii_tier="full", viewer_user_id="HRU")
        assert ei.value.status == 404
