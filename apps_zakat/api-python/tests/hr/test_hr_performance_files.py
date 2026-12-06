"""Upload/download dokumen kinerja: ext+magic+size+traversal, Office zip-bomb/macro, parse xlsx aman,
tier akses (STAFF/MGR/full), IDOR 404, branch scope, tanpa last_salary, safe_cell pada template."""

from __future__ import annotations

import io
import zipfile
from datetime import date

import pytest

from app.core import uploads
from app.core.uploads import UploadError
from app.modules.hr import access, common as hr_common
from app.modules.hr.development.plans import service as plans
from app.modules.hr.errors import HrError
from app.modules.hr.performance import _common as pcommon
from app.modules.hr.performance.targets import service as targets
from app.shared.config import settings
from tests.hr.test_career import FakeDB, run

OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64


class FakeFile:
    def __init__(self, name, data):
        self.filename = name
        self._buf = io.BytesIO(data)

    async def read(self, size=-1):
        return self._buf.read(size)


def make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for n, d in entries.items():
            zf.writestr(n, d)
    return buf.getvalue()


def xlsx_bytes(cells=None) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for i, v in enumerate(cells or ["a", "b"], 1):
        ws.cell(row=i, column=1, value=v)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def docx_bytes() -> bytes:
    return make_zip({"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w/>"})


# ── read_upload: ext / magic / size / traversal ───────────────────────────────

def test_extensions_and_sets():
    assert uploads.HR_DOC_EXT == {"doc", "docx", "xls", "xlsx"}
    assert uploads.PDF_EXT == {"pdf"} and uploads.EDP_EXT == {"xls", "xlsx"}
    assert uploads.STORED_NAME_RE.fullmatch("a" * 32 + ".xlsx") and uploads.STORED_NAME_RE.fullmatch("0" * 32 + ".xls")
    assert uploads.media_type_for("x.xlsx").endswith("spreadsheetml.sheet")
    assert uploads.media_type_for("x.xls") == "application/vnd.ms-excel"


def test_jobdesk_doc_docx_pdf_still_pass():
    for name, data in (("a.doc", OLE2), ("a.docx", b"PK\x03\x04rest"), ("a.pdf", b"%PDF-1.4 x")):
        got, ext = run(uploads.read_upload(FakeFile(name, data)))
        assert ext == name.rsplit(".", 1)[1] and got == data
    with pytest.raises(UploadError) as e:  # xls tidak diizinkan di Job Desk (default JOBDESK_EXT)
        run(uploads.read_upload(FakeFile("a.xls", OLE2)))
    assert e.value.status == 415


def test_new_ext_with_allowed_sets():
    got, ext = run(uploads.read_upload(FakeFile("t.XLS", OLE2), allowed_ext=uploads.EDP_EXT))
    assert ext == "xls"
    with pytest.raises(UploadError):
        run(uploads.read_upload(FakeFile("t.doc", OLE2), allowed_ext=uploads.EDP_EXT))
    with pytest.raises(UploadError):
        run(uploads.read_upload(FakeFile("t.xlsx", b"%PDF-1.4"), allowed_ext=uploads.HR_DOC_EXT))  # magic salah


def test_upload_rejects_bad_ext_magic_size_traversal():
    for name in ("a.exe", "a.php", "a", "../../etc/passwd", "a.xlsx/../../x.sh", "a.pdf.php"):
        with pytest.raises(UploadError) as e:
            run(uploads.read_upload(FakeFile(name, b"PK\x03\x04"), allowed_ext=uploads.HR_DOC_EXT | uploads.PDF_EXT))
        assert e.value.status == 415
    with pytest.raises(UploadError) as e:
        run(uploads.read_upload(FakeFile("a.pdf", b"%PDF-" + b"x" * 200), allowed_ext=uploads.PDF_EXT, max_bytes=100))
    assert e.value.status == 413
    with pytest.raises(UploadError) as e:
        run(uploads.read_upload(FakeFile("a.pdf", b""), allowed_ext=uploads.PDF_EXT))
    assert e.value.status == 422


def test_stored_name_traversal_404(tmp_path):
    base = tmp_path / "performance"
    base.mkdir()
    (tmp_path / "secret.xlsx").write_bytes(b"x")
    for bad in ("../secret.xlsx", "/etc/passwd", "a" * 32 + ".exe", "23021975_target_2013.doc", None, ""):
        with pytest.raises(UploadError) as e:
            uploads.resolve_stored(base, bad)
        assert e.value.status == 404
    name = uploads.save_file(base, b"PK\x03\x04", "xlsx")
    assert uploads.resolve_stored(base, name).parent == base.resolve()


def test_subdir_is_fixed_and_validated(tmp_path):
    assert uploads.subdir(tmp_path, "performance") == tmp_path.resolve() / "performance"
    with pytest.raises(UploadError):
        uploads.subdir(tmp_path, "../x")
    with pytest.raises(UploadError):
        uploads.subdir("", "performance")


# ── validasi isi Office ───────────────────────────────────────────────────────

def test_valid_office_content_passes():
    uploads.validate_office_content(xlsx_bytes(), "xlsx")
    uploads.validate_office_content(docx_bytes(), "docx")
    uploads.validate_office_content(OLE2, "xls")  # OLE2/pdf: hanya magic


def test_zip_bomb_rejected():
    bomb = make_zip({"[Content_Types].xml": b"<T/>", "xl/workbook.xml": b"<w/>", "xl/big.xml": b"\x00" * (5 * 1024 * 1024)})
    with pytest.raises(UploadError):
        uploads.validate_office_content(bomb, "xlsx")


def test_too_many_entries_rejected():
    entries = {f"xl/s{i}.xml": b"a" for i in range(uploads.ZIP_MAX_ENTRIES + 1)}
    entries["[Content_Types].xml"] = b"<T/>"
    with pytest.raises(UploadError):
        uploads.validate_office_content(make_zip(entries), "xlsx")


def test_macro_and_bad_structure_rejected():
    base = {"[Content_Types].xml": b"<T/>", "xl/workbook.xml": b"<w/>"}
    with pytest.raises(UploadError):
        uploads.validate_office_content(make_zip({**base, "xl/vbaProject.bin": b"x"}), "xlsx")
    with pytest.raises(UploadError):
        uploads.validate_office_content(
            make_zip({**base, "[Content_Types].xml": b'<T ContentType="application/vnd.ms-excel.sheet.macroEnabled.main+xml"/>'}),
            "xlsx")
    with pytest.raises(UploadError):
        uploads.validate_office_content(make_zip({"[Content_Types].xml": b"<T/>", "word/document.xml": b"x"}), "xlsx")
    with pytest.raises(UploadError):
        uploads.validate_office_content(make_zip({"xl/workbook.xml": b"<w/>"}), "xlsx")  # tanpa content types
    with pytest.raises(UploadError):
        uploads.validate_office_content(make_zip({**base, "../evil.xml": b"x"}), "xlsx")
    with pytest.raises(UploadError):
        uploads.validate_office_content(b"PK\x03\x04 not a zip", "xlsx")


def test_read_slot_upload_applies_content_validation():
    data, ext = run(pcommon.read_slot_upload(FakeFile("t.xlsx", xlsx_bytes()), "edp"))
    assert ext == "xlsx"
    macro = make_zip({"[Content_Types].xml": b"<T/>", "xl/workbook.xml": b"<w/>", "xl/vbaProject.bin": b"x"})
    with pytest.raises(UploadError):
        run(pcommon.read_slot_upload(FakeFile("t.xlsx", macro), "doc"))
    with pytest.raises(UploadError):  # PDF slot menolak xlsx
        run(pcommon.read_slot_upload(FakeFile("t.xlsx", xlsx_bytes()), "pdf"))
    with pytest.raises(UploadError):  # EDP menolak doc
        run(pcommon.read_slot_upload(FakeFile("t.doc", OLE2), "edp"))


def test_parse_xlsx_does_not_execute_formulas(monkeypatch):
    import openpyxl

    calls = {}
    real = openpyxl.load_workbook

    def spy(*a, **kw):
        calls.update(kw)
        return real(*a, **kw)

    monkeypatch.setattr(openpyxl, "load_workbook", spy)
    summary = uploads.parse_xlsx_safely(xlsx_bytes(["=1+1", "=cmd|' /C calc'!A0", "x"]))
    assert calls["read_only"] is True and calls["data_only"] is True
    assert summary == {"sheet_count": 1, "row_count": 3}
    # data_only: formula tanpa cached value → None (tidak dievaluasi)
    wb = real(io.BytesIO(xlsx_bytes(["=1+1"])), read_only=True, data_only=True)
    assert next(wb.active.iter_rows(values_only=True))[0] is None
    wb.close()


def test_parse_xlsx_garbage_unreadable():
    with pytest.raises(UploadError) as e:
        uploads.parse_xlsx_safely(b"PK\x03\x04garbage")
    assert e.value.status == 422


# ── akses: tier, branch, IDOR, last_salary ────────────────────────────────────

def target_row(**kw):
    r = {"target_id": 5, "employee_id": "E9", "full_name": "Budi", "period_year": "2026"}
    r.update(kw)
    return r


def handler_factory(*, viewer="E1", emp_branch_ok=True, emp_supervisor="BOSS", target=None, cur=None, snap=None,
                    rows=None):
    snap = snap or {"employee_id": "E1", "is_active": "T", "work_unit_id": "WU", "position_id": "P", "rank": 2,
                    "supervisor_id": "BOSS", "full_name": "Ani", "work_unit_name": "Unit", "position_name": "Jab"}

    def handler(sql, args):
        if "FROM personalia.logincorporate" in sql:
            return {"employee_id": viewer} if viewer else None
        if "LEFT JOIN personalia.workunit" in sql:
            return snap
        if "SELECT e.employeeid AS employee_id, e.supervisorid" in sql:
            if not emp_branch_ok:
                return None
            return {"employee_id": args[0], "supervisor_id": emp_supervisor}
        if "SELECT COUNT(*) AS cnt" in sql:
            return {"cnt": len(rows or [])}
        if "FROM personalia.targetachievement t WHERE t.targetachievementid" in sql:
            return target
        if "t.targetachievementid = $1" in sql:
            return target
        if "SELECT targetachievementid AS target_id" in sql or "SELECT edpid AS edp_id" in sql:
            return cur
        if sql.startswith("SELECT t.targetachievementid") or sql.startswith("SELECT d.edpid"):
            return rows or []
        return None

    return handler


def mk(monkeypatch, handler, tmp_path):
    db = FakeDB(handler)
    db.install(monkeypatch, targets, plans, pcommon, access, hr_common)
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    return db


def sqls(db):
    return [w[0] for w in db.writes]


def list_args(**kw):
    d = dict(period_year=None, employee_id=None, work_unit_id=None, search=None, page=1, page_size=25,
             scope_branch=None, pii_tier="full", viewer_user_id="u")
    d.update(kw)
    return d


def capture_list(monkeypatch, tmp_path, **kw):
    seen = []

    def spy(sql, args):
        seen.append((sql, args))
        return handler_factory()(sql, args)

    mk(monkeypatch, spy, tmp_path)
    run(targets.list_targets(**list_args(**kw)))
    return [s for s in seen if s[0].startswith("SELECT t.targetachievementid")][0]


def test_list_has_no_last_salary_and_branch_scope(monkeypatch, tmp_path):
    sql, args = capture_list(monkeypatch, tmp_path, scope_branch="001")
    assert "lastsalary" not in sql.lower() and "last_salary" not in sql.lower()
    assert "i.branchcode = $1" in sql and args[0] == "001"
    assert "e.employeeid = $" not in sql  # full: tanpa pembatas diri


def test_list_tier_staff_self_and_mgr_subordinates(monkeypatch, tmp_path):
    sql, args = capture_list(monkeypatch, tmp_path, pii_tier="self", viewer_user_id="staff1")
    assert "e.employeeid = $1" in sql and "supervisorid" not in sql and "E1" in args
    sql, args = capture_list(monkeypatch, tmp_path, pii_tier="supervisor", viewer_user_id="mgr1")
    assert "e.employeeid = $1 OR e.supervisorid = $1" in sql and "E1" in args


def test_list_without_login_mapping_sees_nothing(monkeypatch, tmp_path):
    seen = []

    def h(sql, args):
        seen.append(sql)
        return None if "logincorporate" in sql else handler_factory()(sql, args)

    mk(monkeypatch, h, tmp_path)
    run(targets.list_targets(**list_args(pii_tier="self")))
    assert any("AND FALSE" in s for s in seen)


def test_get_target_idor_404(monkeypatch, tmp_path):
    # STAFF (E1) membuka target milik E9 → 404, bukan 403
    mk(monkeypatch, handler_factory(target=target_row()), tmp_path)
    for tier in ("self", "supervisor"):
        with pytest.raises(HrError) as e:
            run(targets.get_target(5, scope_branch=None, pii_tier=tier, viewer_user_id="u"))
        assert e.value.status == 404
    # MGR melihat bawahan langsung → ok; respons tanpa last_salary
    mk(monkeypatch, handler_factory(target=target_row(), emp_supervisor="E1"), tmp_path)
    got = run(targets.get_target(5, scope_branch=None, pii_tier="supervisor", viewer_user_id="u"))
    assert "last_salary" not in got and "lastsalary" not in got
    # cabang lain → 404 walau tier full
    mk(monkeypatch, handler_factory(target=target_row(), emp_branch_ok=False), tmp_path)
    with pytest.raises(HrError) as e:
        run(targets.get_target(5, scope_branch="002", pii_tier="full", viewer_user_id="u"))
    assert e.value.status == 404
    mk(monkeypatch, handler_factory(target=None), tmp_path)
    with pytest.raises(HrError) as e:
        run(targets.get_target(99, scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert e.value.status == 404


def test_upload_target_creates_record_and_updates_employee(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(viewer="E1"), tmp_path)
    res = run(targets.set_file("E1", "2026", "target", b"PK\x03\x04x", "xlsx", date(2026, 1, 5), actor="STAFF1",
                               scope_branch="001", pii_tier="self", viewer_user_id="staff1"))
    assert res["target_id"] == 900 and res["slot"] == "target"
    ins = db.wrote("INSERT INTO personalia.targetachievement")[0]
    assert "lastsalary" not in ins[0].lower()
    stored = ins[1][9]
    assert uploads.STORED_NAME_RE.fullmatch(stored) and (tmp_path / "performance" / stored).is_file()
    assert db.wrote("UPDATE personalia.employee SET targetachievementid")[0][1] == (900, "E1")


def test_staff_cannot_upload_for_others_no_file_left(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(viewer="E1"), tmp_path)
    with pytest.raises(HrError) as e:  # STAFF E1 → karyawan E9
        run(targets.set_file("E9", "2026", "target", b"PK\x03\x04x", "xlsx", date(2026, 1, 5), actor="STAFF1",
                             scope_branch="001", pii_tier="self", viewer_user_id="staff1"))
    assert e.value.status == 404
    assert not db.writes and list((tmp_path / "performance").glob("*")) == []


def test_mgr_can_upload_for_direct_report_only(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(viewer="MGR1", emp_supervisor="MGR1"), tmp_path)
    run(targets.set_file("E9", "2026", "target", b"PK\x03\x04x", "xlsx", date(2026, 1, 5), actor="M",
                         scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr"))
    assert db.wrote("INSERT INTO personalia.targetachievement")
    mk(monkeypatch, handler_factory(viewer="MGR1", emp_supervisor="OTHER"), tmp_path)
    with pytest.raises(HrError) as e:
        run(targets.set_file("E9", "2026", "target", b"PK\x03\x04x", "xlsx", date(2026, 1, 5), actor="M",
                             scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr"))
    assert e.value.status == 404


def test_achievement_requires_existing_target(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(cur=None), tmp_path)
    with pytest.raises(HrError) as e:
        run(targets.set_file("E1", "2026", "achievement", b"PK\x03\x04x", "xlsx", date(2026, 12, 1), actor="U",
                             scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert e.value.status == 409 and e.value.code == "TARGET_REQUIRED"
    assert not db.writes and list((tmp_path / "performance").glob("*")) == []


def test_replace_deletes_old_file_after_update(monkeypatch, tmp_path):
    base = tmp_path / "performance"
    old = uploads.save_file(base, b"PK\x03\x04old", "xlsx")
    db = mk(monkeypatch, handler_factory(cur={"target_id": 7, "stored": old}), tmp_path)
    res = run(targets.set_file("E1", "2026", "achievement", b"PK\x03\x04new", "xlsx", date(2026, 12, 1), actor="U",
                               scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert res["target_id"] == 7
    upd = db.wrote("UPDATE personalia.targetachievement")[0]
    assert "achievementfile = $1" in upd[0] and "achievementdate = $2" in upd[0]
    files = {p.name for p in base.glob("*")}
    assert old not in files and upd[1][0] in files and len(files) == 1


def test_unknown_slot_and_year_rejected(monkeypatch, tmp_path):
    mk(monkeypatch, handler_factory(), tmp_path)
    for slot in ("../x", "targetfile", "lastsalary", ""):
        with pytest.raises(HrError) as e:
            run(targets.set_file("E1", "2026", slot, b"x", "xlsx", date(2026, 1, 1), actor="U",
                                 scope_branch=None, pii_tier="full", viewer_user_id="u"))
        assert e.value.status == 422
    for year in ("26", "2026'; --", "abcd"):
        with pytest.raises(HrError):
            pcommon.norm_year(year)


def test_download_legacy_or_traversal_filename_404(monkeypatch, tmp_path):
    for stored in ("23021975_target_2013.doc", "../../etc/passwd", None):
        mk(monkeypatch, handler_factory(target={"employee_id": "E1", "period_year": "2026", "stored": stored}), tmp_path)
        with pytest.raises(UploadError) as e:
            run(targets.get_file_path(5, "target", scope_branch=None, pii_tier="full", viewer_user_id="u"))
        assert e.value.status == 404


def test_download_ok_checks_visibility(monkeypatch, tmp_path):
    name = uploads.save_file(tmp_path / "performance", b"PK\x03\x04x", "xlsx")
    row = {"employee_id": "E9", "period_year": "2026", "stored": name}
    mk(monkeypatch, handler_factory(target=row), tmp_path)
    path, stored, _ = run(targets.get_file_path(5, "target", scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert path.name == name == stored
    with pytest.raises(HrError) as e:  # STAFF lain → 404
        run(targets.get_file_path(5, "target", scope_branch=None, pii_tier="self", viewer_user_id="u"))
    assert e.value.status == 404


# ── PPK ───────────────────────────────────────────────────────────────────────

def test_plans_upload_updates_employee_edpid_and_blocks_doc_slot(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(), tmp_path)
    res = run(plans.set_file("E1", "2026", "edp", OLE2, "xls", date(2026, 2, 1), actor="U",
                             scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert res["edp_id"] == 900
    assert db.wrote("UPDATE personalia.employee SET edpid")[0][1] == (900, "E1")
    with pytest.raises(HrError):
        run(plans.set_file("E1", "2026", "target", OLE2, "xls", date(2026, 2, 1), actor="U",
                           scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert pcommon.slot_spec(pcommon.EDP_SLOTS, "edp")[2] == "edp"  # hanya xls/xlsx


def test_plans_list_tier_staff_self(monkeypatch, tmp_path):
    seen = []

    def spy(sql, args):
        seen.append((sql, args))
        return handler_factory()(sql, args)

    mk(monkeypatch, spy, tmp_path)
    run(plans.list_plans(period_year="2026", employee_id=None, search=None, page=1, page_size=25,
                         scope_branch="001", pii_tier="self", viewer_user_id="s"))
    sql, args = [s for s in seen if s[0].startswith("SELECT d.edpid")][0]
    assert "i.branchcode = $1" in sql and "e.employeeid = $2" in sql and "d.periodyear = $3" in sql
    assert args[:3] == ("001", "E1", "2026")


# ── template xlsx: safe_cell ──────────────────────────────────────────────────

def test_template_cells_pass_safe_cell(monkeypatch, tmp_path):
    from openpyxl import load_workbook

    evil = "=cmd|' /C calc'!A0"
    snap = {"employee_id": "E1", "is_active": "T", "work_unit_id": "WU", "position_id": "P", "rank": 2,
            "supervisor_id": "B", "full_name": evil, "work_unit_name": "+SUM(1)", "position_name": "@x"}
    mk(monkeypatch, handler_factory(snap=snap), tmp_path)
    for svc in (targets, plans):
        data = run(svc.build_template("E1", "2026", scope_branch=None, pii_tier="full", viewer_user_id="u"))
        ws = load_workbook(io.BytesIO(data)).active
        cells = [c for row in ws.iter_rows() for c in row if c.value is not None]
        assert not any(c.data_type == "f" for c in cells)
        assert any(c.value == "'" + evil for c in cells)
        assert not any(isinstance(c.value, str) and c.value.startswith(("=", "+", "@", "-")) for c in cells)
        assert "last" not in " ".join(str(c.value).lower() for c in cells if "salary" in str(c.value).lower())


def test_template_idor_404(monkeypatch, tmp_path):
    mk(monkeypatch, handler_factory(viewer="E1"), tmp_path)
    with pytest.raises(HrError) as e:
        run(targets.build_template("E9", "2026", scope_branch=None, pii_tier="self", viewer_user_id="u"))
    assert e.value.status == 404


def test_ids_g8_aliases_have_unique_locks():
    from app.modules.hr import ids

    keys = {ids._lock_key(a) for a in ids._ID_SOURCES}
    assert len(keys) == len(ids._ID_SOURCES)
    for a in ("performanceappraisal", "performanceitem", "targetachievement", "employeedevelopmentprogram"):
        assert ids._lock_key(a) >= 8_008_000 and ids._ID_SOURCES[a][2] == f"personalia.seq_{a}"


# ── Slot legal hanya HR (keputusan user 2026-12-06) ───────────────────────────

@pytest.mark.parametrize("tier,viewer,sup", [("self", "E1", None), ("supervisor", "MGR1", "MGR1")])
@pytest.mark.parametrize("svc,slot", [
    (targets, "target_legal"), (targets, "achievement_legal"), (plans, "edp_legal"),
])
def test_legal_slot_upload_hr_only(monkeypatch, tmp_path, tier, viewer, sup, svc, slot):
    db = mk(monkeypatch, handler_factory(viewer=viewer, emp_supervisor=sup), tmp_path)
    with pytest.raises(HrError) as e:
        run(svc.set_file("E1", "2026", slot, b"%PDF-1.4 x", "pdf", date(2026, 1, 5), actor="U",
                         scope_branch="001", pii_tier=tier, viewer_user_id="u"))
    assert e.value.status == 403 and e.value.code == "FORBIDDEN"
    # ditolak sebelum menyentuh DB maupun disk
    assert not db.writes and list((tmp_path / "performance").glob("*")) == []


def test_legal_slot_upload_allowed_for_hr(monkeypatch, tmp_path):
    db = mk(monkeypatch, handler_factory(), tmp_path)
    res = run(targets.set_file("E1", "2026", "target_legal", b"%PDF-1.4 x", "pdf", date(2026, 1, 5), actor="HR",
                               scope_branch=None, pii_tier="full", viewer_user_id="u"))
    assert res["slot"] == "target_legal" and db.writes


def test_owner_still_uploads_work_document_slots(monkeypatch, tmp_path):
    for slot in ("target",):
        db = mk(monkeypatch, handler_factory(viewer="E1"), tmp_path)
        run(targets.set_file("E1", "2026", slot, b"PK\x03\x04x", "xlsx", date(2026, 1, 5), actor="STAFF1",
                             scope_branch="001", pii_tier="self", viewer_user_id="staff1"))
        assert db.writes
