"""Cuti kerja (K8/O8): 2-tahap review→aktivasi, maker≠reviewer≠activator, FOR UPDATE/race, plafond tak negatif,
tolak='T' (bukan hard-delete), year-rollover ber-WHERE/idempoten/ter-scope, IDOR cabang, tier akses."""

from __future__ import annotations

import asyncio
import inspect
import re
from datetime import date

import pytest
from pydantic import ValidationError

from app.modules.hr.leave import repo as leave_repo
from app.modules.hr.errors import HrError
from app.modules.hr.leave import service as svc
from app.modules.hr.leave.schema import ActivateBody, QuotaCreate, QuotaUpdate, RegularPart, RequestCreate, ReviewBody
from app.modules.hr.leave.service import (
    is_cuti_besar_year,
    needs_deduction,
    require_hr,
    split_deduction,
    workdays,
    years_of_service,
)
from tests.hr._leave_fakes import LeaveStore, install

YEAR = str(date.today().year)
MON = date(2026, 12, 14)   # Senin
FRI = date(2026, 12, 18)   # Jumat (5 hari kerja)
TODAY = date(2026, 12, 6)


def run(coro):
    return asyncio.run(coro)


def world(monkeypatch) -> LeaveStore:
    st = LeaveStore()
    st.add_employee("E_STAFF", branch="001", supervisor="E_MGR", login="STAFFU", entry=date(2020, 3, 1))
    st.add_employee("E_MGR", branch="001", login="MGRU", entry=date(2015, 1, 1))
    st.add_employee("E_OTHER", branch="001", supervisor="E_MGR2", entry=date(2019, 1, 1))
    st.add_employee("E_BRANCH2", branch="002", entry=date(2019, 1, 1))
    st.add_employee("E_SPV", branch="001", login="SPVGA1", entry=date(2012, 1, 1))
    st.add_employee("E_GA", branch="001", login="GA2", entry=date(2012, 1, 1))
    st.add_quota("E_STAFF", year=YEAR, prev=3, cur=10)
    st.add_quota("E_OTHER", year=YEAR, prev=0, cur=12)
    st.add_quota("E_BRANCH2", year=YEAR, prev=0, cur=12)
    install(monkeypatch, st, service_mod=svc)
    return st


def leave_body(actor="STAFFU", emp=None, begin=MON, end=FRI, lt="R", **kw) -> RequestCreate:
    data = dict(actor_user_id=actor, employee_id=emp, application_date=date(2026, 12, 1),
                offwork_address="Jl. Contoh 1", leave_type=lt)
    if lt == "R":
        data["regular"] = RegularPart(offwork_begin=begin, offwork_end=end, offwork_year=YEAR)
    data.update(kw)
    return RequestCreate(**data)


def add_pending(st: LeaveStore, oid: int, emp: str = "E_STAFF", **kw) -> None:
    kw.setdefault("sub", {"offwork_year": YEAR, "is_allowance_taken": "F", "note": None})
    kw.setdefault("requested_by", "STAFFU")
    st.add_request(oid, emp=emp, begin=MON, end=FRI, days=5, **kw)


# ── Aturan murni ─────────────────────────────────────────────────────────────

def test_workdays_skip_weekend_and_count_five_for_mon_fri():
    days = workdays(MON, FRI)
    assert len(days) == 5 and all(d.weekday() < 5 for d in days)
    assert workdays(date(2026, 12, 19), date(2026, 12, 20)) == []  # Sabtu–Minggu


def test_needs_deduction_rules():
    assert needs_deduction("R", None) is True
    assert needs_deduction("M", None) is False          # cuti bersalin tidak memotong plafond
    assert needs_deduction("P", 0) is True
    assert needs_deduction("P", 7) is False             # Ibadah Umroh tidak memotong plafond


def test_split_deduction_prefers_matching_year_and_never_negative():
    assert split_deduction(5, "2026", "2026", previous=3, current=10) == (0, 5)
    assert split_deduction(5, "2025", "2026", previous=3, current=10) == (3, 2)
    with pytest.raises(HrError) as e:
        split_deduction(5, "2026", "2026", previous=3, current=1)  # 3+1 < 5
    assert e.value.status == 409 and e.value.code == "INSUFFICIENT_QUOTA"


def test_cuti_besar_every_five_years_and_years_of_service():
    assert years_of_service(date(2015, 12, 7), TODAY) == 10
    assert years_of_service(date(2016, 12, 7), date(2026, 12, 6)) == 9
    assert is_cuti_besar_year(5) and is_cuti_besar_year(10) and not is_cuti_besar_year(4)
    assert not is_cuti_besar_year(0)


def test_require_hr_rejects_self_and_supervisor_tiers():
    for tier in ("self", "supervisor"):
        with pytest.raises(HrError) as e:
            require_hr(tier)
        assert e.value.status == 403
    require_hr("full")


def test_schema_rejects_reviewer_day_override_and_missing_reason():
    with pytest.raises(ValidationError):
        ReviewBody(actor_user_id="SPVGA1", decision="S", interval_day=99)  # extra=forbid
    with pytest.raises(ValidationError):
        ReviewBody(actor_user_id="SPVGA1", decision="T", rejection_reason="  ")
    with pytest.raises(ValidationError):
        RequestCreate(actor_user_id="A", application_date=MON, offwork_address="x", leave_type="R")  # tanpa bagian R
    with pytest.raises(ValidationError):  # selesai < mulai
        RequestCreate(actor_user_id="A", application_date=MON, offwork_address="x", leave_type="R",
                      regular=RegularPart(offwork_begin=FRI, offwork_end=MON, offwork_year=YEAR))


# ── Pengajuan & IDOR ─────────────────────────────────────────────────────────

def test_staff_submission_is_forced_to_own_employee(monkeypatch):
    st = world(monkeypatch)
    out = run(svc.create_request(leave_body(emp="E_OTHER"), scope_branch=None, pii_tier="self"))
    assert out["application_status"] == "B" and out["interval_day"] == 5
    assert st.offwork[out["offwork_id"]]["employee_id"] == "E_STAFF"


def test_hr_submission_requires_employee_id(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.create_request(leave_body(actor="GA2", emp=None), scope_branch=None, pii_tier="full"))
    assert e.value.status == 422


def test_unknown_login_cannot_submit(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.create_request(leave_body(actor="NOBODY"), scope_branch=None, pii_tier="self"))
    assert e.value.status == 404


def test_insufficient_quota_rejected_at_submission_and_nothing_written(monkeypatch):
    st = world(monkeypatch)
    st.quotas["E_STAFF"].update(prev=1, cur=2)  # saldo 3 < 5 hari
    before = len(st.offwork)
    with pytest.raises(HrError) as e:
        run(svc.create_request(leave_body(), scope_branch=None, pii_tier="self"))
    assert e.value.status == 409 and e.value.code == "INSUFFICIENT_QUOTA"
    assert len(st.offwork) == before


def test_overlapping_pending_request_rejected(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 900)  # B/B pada tanggal yang sama
    with pytest.raises(HrError) as e:
        run(svc.create_request(leave_body(), scope_branch=None, pii_tier="self"))
    assert e.value.status == 409 and e.value.code == "OVERLAP"


def test_maternity_request_has_no_quota_check(monkeypatch):
    st = world(monkeypatch)
    st.quotas["E_STAFF"].update(prev=0, cur=0)
    body = RequestCreate(actor_user_id="STAFFU", application_date=date(2026, 12, 1), offwork_address="x",
                         leave_type="M", maternity={"offwork_begin": MON, "offwork_end": FRI, "maternity_type": "M"})
    out = run(svc.create_request(body, scope_branch=None, pii_tier="self"))
    assert st.offwork[out["offwork_id"]]["offworktype"] == "M"


def test_get_request_idor_other_branch_and_non_owner_return_404(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 901, emp="E_BRANCH2", requested_by="X")
    add_pending(st, 902, emp="E_OTHER", requested_by="X")
    with pytest.raises(HrError) as e:
        run(svc.get_request(901, scope_branch="001", pii_tier="full", viewer_user_id="GA2"))
    assert e.value.status == 404
    with pytest.raises(HrError) as e:  # STAFF bukan pemilik
        run(svc.get_request(902, scope_branch=None, pii_tier="self", viewer_user_id="STAFFU"))
    assert e.value.status == 404


def test_supervisor_sees_subordinate_only(monkeypatch):
    st = world(monkeypatch)
    st.employees["E_STAFF"]["supervisor"] = "E_MGR"
    add_pending(st, 903, emp="E_STAFF")
    add_pending(st, 904, emp="E_OTHER")  # atasannya E_MGR2
    out = run(svc.get_request(903, scope_branch=None, pii_tier="supervisor", viewer_user_id="MGRU"))
    assert out["employee_id"] == "E_STAFF" and out["balance"]["total"] == 13
    with pytest.raises(HrError) as e:
        run(svc.get_request(904, scope_branch=None, pii_tier="supervisor", viewer_user_id="MGRU"))
    assert e.value.status == 404


def test_list_requests_staff_sees_only_own(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 905, emp="E_STAFF")
    add_pending(st, 906, emp="E_OTHER")
    out = run(svc.list_requests(stage="pending_review", search=None, leave_type=None, scope_branch=None,
                                pii_tier="self", viewer_user_id="STAFFU", page=1, page_size=25))
    assert {r["offwork_id"] for r in out["rows"]} == {905}
    assert out["pagination"]["total"] == 1


def test_list_requests_rejects_unknown_stage(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.list_requests(stage="drop", search=None, leave_type=None, scope_branch=None,
                              pii_tier="full", viewer_user_id="GA2", page=1, page_size=25))
    assert e.value.status == 422


# ── Tahap 1: Review ──────────────────────────────────────────────────────────

def test_review_maker_cannot_approve_own_request(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 910, emp="E_STAFF", requested_by="SPVGA1")  # maker = SPVGA1
    with pytest.raises(HrError) as e:
        run(svc.review_request(910, ReviewBody(actor_user_id="SPVGA1", decision="S"),
                               scope_branch=None, pii_tier="full"))
    assert e.value.status == 403 and e.value.code == "SELF_APPROVAL_NOT_ALLOWED"


def test_review_employee_cannot_approve_own_leave_even_with_other_login(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 911, emp="E_MGR", requested_by="ANYONE")
    with pytest.raises(HrError) as e:
        run(svc.review_request(911, ReviewBody(actor_user_id="MGRU", decision="S"),
                               scope_branch=None, pii_tier="supervisor"))
    assert e.value.status == 403 and e.value.code == "SELF_APPROVAL_NOT_ALLOWED"


def test_review_by_non_direct_supervisor_is_404_and_self_tier_403(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 912, emp="E_OTHER", requested_by="ANYONE")  # atasan = E_MGR2, bukan MGRU
    with pytest.raises(HrError) as e:
        run(svc.review_request(912, ReviewBody(actor_user_id="MGRU", decision="S"),
                               scope_branch=None, pii_tier="supervisor"))
    assert e.value.status == 404
    with pytest.raises(HrError) as e:
        run(svc.review_request(912, ReviewBody(actor_user_id="STAFFU", decision="S"),
                               scope_branch=None, pii_tier="self"))
    assert e.value.status == 403


def test_reject_sets_T_keeps_row_with_reason_and_blocks_activation(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 913, emp="E_STAFF")
    out = run(svc.review_request(913, ReviewBody(actor_user_id="SPVGA1", decision="T",
                                                 rejection_reason="Dokumen kurang"),
                                 scope_branch=None, pii_tier="full"))
    assert out["application_status"] == "T"
    row = st.offwork[913]  # tidak hard-delete
    assert row["applicationstatus"] == "T" and row["rejection_reason"] == "Dokumen kurang"
    assert row["reviewed_by"] == "SPVGA1"
    with pytest.raises(HrError) as e:
        run(svc.activate_request(913, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409


def test_double_review_is_409_already_processed(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 914, emp="E_STAFF")
    run(svc.review_request(914, ReviewBody(actor_user_id="SPVGA1", decision="S"), scope_branch=None, pii_tier="full"))
    with pytest.raises(HrError) as e:
        run(svc.review_request(914, ReviewBody(actor_user_id="GA2", decision="S"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409 and e.value.code == "ALREADY_PROCESSED"


def test_review_out_of_branch_is_404(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 915, emp="E_BRANCH2", requested_by="ANYONE")
    with pytest.raises(HrError) as e:
        run(svc.review_request(915, ReviewBody(actor_user_id="SPVGA1", decision="S"),
                               scope_branch="001", pii_tier="full"))
    assert e.value.status == 404


# ── Tahap 2: Aktivasi ────────────────────────────────────────────────────────

def test_activation_requires_prior_review(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 920, emp="E_STAFF")  # belum direview (B/B)
    with pytest.raises(HrError) as e:
        run(svc.activate_request(920, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409 and e.value.code == "NOT_ACTIVATABLE"


def test_activator_must_differ_from_reviewer_maker_and_employee(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 921, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[921]["applicationstatus"] = "S"
    for actor in ("SPVGA1", "STAFFU"):  # reviewer & pemohon
        with pytest.raises(HrError) as e:
            run(svc.activate_request(921, ActivateBody(actor_user_id=actor), scope_branch=None, pii_tier="full"))
        assert e.value.status == 403 and e.value.code == "SELF_APPROVAL_NOT_ALLOWED"
    st.logins["STAFFU2"] = "E_STAFF"  # login lain yang terhubung ke pemohon yang sama
    with pytest.raises(HrError) as e:
        run(svc.activate_request(921, ActivateBody(actor_user_id="STAFFU2"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 403


def test_activation_deducts_once_and_generates_attendance(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 922, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[922]["applicationstatus"] = "S"
    out = run(svc.activate_request(922, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert out["activated"] is True and out["attendance_days_created"] == 5 and out["attendance_conflict_dates"] == []
    q = st.quotas["E_STAFF"]
    assert (q["prev"], q["cur"]) == (3, 5)  # tahun cuti = tahun berjalan → bucket tahun ini dulu
    assert st.offwork[922]["offworkstatus"] == "A"
    assert sum(1 for k in st.attendance if k[0] == "E_STAFF") == 5
    assert {v["status"] for v in st.attendance.values()} == {"C"}


def test_double_activation_is_409_and_plafond_deducted_once(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 923, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[923]["applicationstatus"] = "S"
    run(svc.activate_request(923, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    with pytest.raises(HrError) as e:
        run(svc.activate_request(923, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409
    assert (st.quotas["E_STAFF"]["prev"], st.quotas["E_STAFF"]["cur"]) == (3, 5)
    assert sum(1 for k in st.attendance if k[0] == "E_STAFF") == 5


def test_concurrent_activation_race_exactly_one_wins(monkeypatch):
    async def scenario():
        st = world(monkeypatch)
        add_pending(st, 924, emp="E_STAFF", reviewed_by="SPVGA1")
        st.offwork[924]["applicationstatus"] = "S"
        tasks = [svc.activate_request(924, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full")
                 for _ in range(5)]
        return st, await asyncio.gather(*tasks, return_exceptions=True)

    st, results = asyncio.run(scenario())
    wins = [r for r in results if isinstance(r, dict)]
    losses = [r for r in results if isinstance(r, HrError)]
    assert len(wins) == 1 and len(losses) == 4
    assert all(e.status == 409 for e in losses)
    assert (st.quotas["E_STAFF"]["prev"], st.quotas["E_STAFF"]["cur"]) == (3, 5)  # saldo sekali potong
    assert sum(1 for k in st.attendance if k[0] == "E_STAFF") == 5


def test_plafond_never_negative_at_activation_and_state_rolled_back(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 925, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[925]["applicationstatus"] = "S"
    st.quotas["E_STAFF"].update(prev=1, cur=2)  # saldo turun setelah pengajuan (5 hari dibutuhkan)
    with pytest.raises(HrError) as e:
        run(svc.activate_request(925, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409 and e.value.code == "INSUFFICIENT_QUOTA"
    assert (st.quotas["E_STAFF"]["prev"], st.quotas["E_STAFF"]["cur"]) == (1, 2)
    assert st.offwork[925]["offworkstatus"] == "B"  # ROLLBACK klaim
    assert not any(k[0] == "E_STAFF" for k in st.attendance)


def test_activation_does_not_overwrite_existing_attendance(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 926, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[926]["applicationstatus"] = "S"
    st.attendance[("E_STAFF", date(2026, 12, 16))] = {"attendance_id": 1, "status": "H", "description": "asli"}
    out = run(svc.activate_request(926, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert out["attendance_conflict_dates"] == ["2026-12-16"]
    assert out["attendance_days_created"] == 4
    assert st.attendance[("E_STAFF", date(2026, 12, 16))]["status"] == "H"


def test_permit_umroh_and_maternity_do_not_deduct_but_permit_writes_I(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 927, emp="E_STAFF", lt="P", reviewed_by="SPVGA1",
                sub={"permit_description": 7, "description": None})
    st.offwork[927]["applicationstatus"] = "S"
    run(svc.activate_request(927, ActivateBody(actor_user_id="GA2"), scope_branch=None, pii_tier="full"))
    assert (st.quotas["E_STAFF"]["prev"], st.quotas["E_STAFF"]["cur"]) == (3, 10)
    assert {v["status"] for k, v in st.attendance.items() if k[0] == "E_STAFF"} == {"I"}


def test_allowance_date_only_for_regular_leave(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 928, emp="E_STAFF", lt="M", reviewed_by="SPVGA1",
                sub={"maternity_type": "M", "children": 0, "estimate_date": None})
    st.offwork[928]["applicationstatus"] = "S"
    with pytest.raises(HrError) as e:
        run(svc.activate_request(928, ActivateBody(actor_user_id="GA2", allowance_taken_date=MON),
                                 scope_branch=None, pii_tier="full"))
    assert e.value.status == 422


def test_activation_by_supervisor_tier_is_forbidden(monkeypatch):
    st = world(monkeypatch)
    add_pending(st, 929, emp="E_STAFF", reviewed_by="SPVGA1")
    st.offwork[929]["applicationstatus"] = "S"
    with pytest.raises(HrError) as e:
        run(svc.activate_request(929, ActivateBody(actor_user_id="MGRU"), scope_branch=None, pii_tier="supervisor"))
    assert e.value.status == 403


# ── Plafond manual ───────────────────────────────────────────────────────────

def test_quota_create_duplicate_is_409_and_branch_scope_applied(monkeypatch):
    st = world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.create_quota(QuotaCreate(actor_user_id="GA2", employee_id="E_STAFF", current_year=YEAR,
                                         current_year_plafond=12), scope_branch=None, pii_tier="full"))
    assert e.value.status == 409 and e.value.code == "QUOTA_EXISTS"
    with pytest.raises(HrError) as e:
        run(svc.update_quota("E_BRANCH2", QuotaUpdate(actor_user_id="GA2", previous_year_plafond=0,
                                                       current_year_plafond=5), scope_branch="001", pii_tier="full"))
    assert e.value.status == 404  # IDOR cabang


def test_quota_update_rejects_negative_plafond():
    with pytest.raises(ValidationError):
        QuotaUpdate(actor_user_id="GA2", previous_year_plafond=-1, current_year_plafond=5)


def test_quota_endpoints_forbidden_for_non_hr(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.list_quotas(year=None, search=None, allowance_taken=None, scope_branch=None,
                            pii_tier="supervisor", page=1, page_size=25))
    assert e.value.status == 403


def test_sync_missing_creates_for_one_year_staff_with_cuti_besar_rule(monkeypatch):
    st = world(monkeypatch)
    st.add_employee("E_NEW", branch="001", entry=date(2025, 6, 1))           # ≥1 tahun, belum ada plafond
    st.add_employee("E_BIG", branch="001", entry=date(2021, 1, 1))           # 5 tahun → cuti besar
    st.add_employee("E_FRESH", branch="001", entry=date(2026, 9, 1))         # <1 tahun → dilewati
    out = run(svc.sync_missing_quotas(actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    # kandidat: E_MGR, E_SPV, E_GA (tanpa plafond, masa kerja >1 th), E_NEW, E_BIG
    assert out["created"] == 5 and "E_FRESH" not in st.quotas
    assert st.quotas["E_NEW"]["cur"] == 12 and st.quotas["E_NEW"]["cb"] == "T"
    assert st.quotas["E_BIG"]["cur"] == 25 and st.quotas["E_BIG"]["cb"] == "B"


# ── Year-rollover O8 ─────────────────────────────────────────────────────────

def test_rollover_updates_each_employee_with_where_and_cuti_besar(monkeypatch):
    st = world(monkeypatch)
    st.add_employee("E_BIG", branch="001", entry=date(2021, 1, 1))
    st.add_quota("E_BIG", year=YEAR, prev=0, cur=4)
    st.quotas["E_STAFF"].update(cur=7)
    out = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert out["rolled"] == 4 and out["already_done"] is False and out["new_year"] == str(int(YEAR) + 1)
    # sisa tahun berjalan pindah ke tahun sebelumnya, plafond baru 12 (cuti tahunan)
    assert (st.quotas["E_STAFF"]["prev"], st.quotas["E_STAFF"]["cur"]) == (7, 12)
    assert st.quotas["E_STAFF"]["current_year"] == str(int(YEAR) + 1)
    # kelipatan 5 tahun masa kerja → cuti besar 25 (WHERE per karyawan)
    assert (st.quotas["E_BIG"]["prev"], st.quotas["E_BIG"]["cur"], st.quotas["E_BIG"]["cb"]) == (4, 25, "B")


def test_rollover_is_idempotent_per_year_and_scope(monkeypatch):
    st = world(monkeypatch)
    run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    snap = {k: dict(v) for k, v in st.quotas.items()}
    again = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert again["already_done"] is True and again["rolled"] == 0
    assert {k: dict(v) for k, v in st.quotas.items()} == snap


def test_rollover_is_scoped_to_branch_and_ignores_other_years(monkeypatch):
    st = world(monkeypatch)
    out = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch="001", pii_tier="full", today=TODAY))
    assert out["rolled"] == 2
    assert st.quotas["E_BRANCH2"]["current_year"] == YEAR  # cabang 002 tidak tersentuh
    assert st.quotas["E_BRANCH2"]["cur"] == 12


def test_rollover_rows_with_other_year_are_skipped(monkeypatch):
    st = world(monkeypatch)
    st.quotas["E_OTHER"]["current_year"] = str(int(YEAR) - 1)  # sudah dirollover sebelumnya
    out = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert out["rolled"] == 2
    assert st.quotas["E_OTHER"]["current_year"] == str(int(YEAR) - 1) and st.quotas["E_OTHER"]["cur"] == 12


def test_rollover_source_every_offworkplafond_update_has_where():
    src = inspect.getsource(leave_repo)
    for m in re.finditer(r"UPDATE personalia\.offworkplafond", src):
        window = src[m.start(): m.start() + 500]
        assert "WHERE" in window, window[:120]


def test_rollover_is_rejected_for_non_hr(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.year_rollover(year=YEAR, actor="STAFFU", scope_branch=None, pii_tier="self", today=TODAY))
    assert e.value.status == 403


def test_my_quota_requires_mapping(monkeypatch):
    world(monkeypatch)
    with pytest.raises(HrError) as e:
        run(svc.my_quota(viewer_user_id="NOBODY"))
    assert e.value.status == 404
    out = run(svc.my_quota(viewer_user_id="STAFFU"))
    assert out["balance"] == 13 and out["employee_id"] == "E_STAFF"


# ── SQL hygiene (statis) ─────────────────────────────────────────────────────

def test_repo_sql_has_no_double_colon_cast_and_no_select_star():
    src = inspect.getsource(leave_repo)
    assert "::" not in src
    assert "SELECT *" not in src


def test_claim_queries_are_atomic_and_locked():
    src = inspect.getsource(leave_repo)
    assert "applicationstatus = 'B' AND offworkstatus = 'B' RETURNING" in src
    assert "applicationstatus = 'S' AND offworkstatus = 'B'" in src
    assert "FOR UPDATE OF ow" in src and "FOR UPDATE OF op" in src
    assert "ON CONFLICT (employeeid, (CAST(attendancedate AS DATE))) DO NOTHING" in src


def test_search_is_parameterized_not_interpolated(monkeypatch):
    captured: list[tuple[str, tuple]] = []

    async def fake_one(sql, *args, conn=None):
        captured.append((sql, args))
        return {"cnt": 0}

    async def fake_all(sql, *args, conn=None):
        captured.append((sql, args))
        return []

    monkeypatch.setattr(leave_repo, "fetch_one", fake_one)
    monkeypatch.setattr(leave_repo, "fetch_all", fake_all)
    payload = "x' OR 1=1 --"
    run(leave_repo.list_requests(stage="pending_review", search=payload, leave_type=None, mode="all",
                                 viewer_emp=None, scope_branch="001", page=1, page_size=25))
    for sql, args in captured:
        assert payload not in sql and "OR 1=1" not in sql
    assert any(any(isinstance(a, str) and "x' OR 1=1 --" in a for a in args) for _, args in captured)


def test_rollover_without_rows_does_not_burn_claim(monkeypatch):
    st = world(monkeypatch)
    prev = str(int(YEAR) - 1)
    for q in st.quotas.values():
        q["current_year"] = prev  # tidak ada baris tahun YEAR dalam scope
    out = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert out["rolled"] == 0 and out["already_done"] is False
    assert (YEAR, "*") not in st.rollover_log  # klaim di-ROLLBACK, tidak terbakar
    # setelah ada baris tahun YEAR, rollover masih bisa dijalankan
    st.quotas["E_STAFF"]["current_year"] = YEAR
    out = run(svc.year_rollover(year=YEAR, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert out["rolled"] == 1 and out["already_done"] is False
    assert (YEAR, "*") in st.rollover_log


@pytest.mark.parametrize("offset", [1, -2])
def test_rollover_rejects_year_outside_current_or_previous(monkeypatch, offset):
    st = world(monkeypatch)
    bad = str(int(YEAR) + offset)
    with pytest.raises(HrError) as e:
        run(svc.year_rollover(year=bad, actor="GA2", scope_branch=None, pii_tier="full", today=TODAY))
    assert e.value.status == 422
    assert not st.rollover_log
    assert all(q["current_year"] == YEAR for q in st.quotas.values())
