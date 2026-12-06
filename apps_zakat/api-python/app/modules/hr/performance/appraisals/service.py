"""Penilaian Kinerja / PA (`personalia.performanceappraisal` + `performanceitem`).

Keputusan terkunci (Grup 8): O1 penilai = HR (tier full) atau atasan langsung/berjenjang, self-appraisal ditolak
(termasuk HR); O2 tanggapan karyawan 1x final oleh yang dinilai saja; O8 `lastsalary` tidak dibaca/ditulis.
Skor dihitung SELURUHNYA di server dalam satu transaksi (lihat `performance/scoring.py`).
"""

from __future__ import annotations

import asyncio
import io
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app.core import uploads
from app.modules.hr import ids
from app.modules.hr.access import resolve_viewer_employee
from app.modules.hr.common import like_pattern, pagination, to_ts
from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.modules.hr.performance.appraisals.schema import AppraisalCreate, AppraisalReview
from app.modules.hr.performance.scoring import ScoringError, compute_scores, q2
from app.shared.config import settings
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.xlsx import safe_cell

MAX_CHAIN_DEPTH = 10
LEGAL_EXT = frozenset({"pdf"})

_EMP_404 = "Karyawan tidak ditemukan."
_PA_404 = "Penilaian tidak ditemukan."


def forbidden(code: str, message: str) -> HrError:
    return HrError(403, code, message)


# ── Akses (O1) ────────────────────────────────────────────────────────────────

async def _in_chain(conn: Any, target_emp: str, actor_emp: str) -> bool:
    """True bila `actor_emp` ada di rantai atasan (`supervisorid`) dari `target_emp` (batas kedalaman, anti siklus)."""
    row = await fetch_one(
        "WITH RECURSIVE chain(employeeid, supervisorid, depth) AS ("
        " SELECT employeeid, supervisorid, 1 FROM personalia.employee WHERE employeeid = $1"
        " UNION ALL"
        " SELECT e.employeeid, e.supervisorid, c.depth + 1 FROM personalia.employee e"
        " JOIN chain c ON e.employeeid = c.supervisorid WHERE c.depth < $3"
        ") SELECT 1 AS ok FROM chain WHERE supervisorid = $2 LIMIT 1",
        target_emp, actor_emp, MAX_CHAIN_DEPTH, conn=conn,
    )
    return row is not None


async def _authorize_appraiser(conn: Any, target_emp: str, actor_emp: str | None, pii_tier: str) -> None:
    if actor_emp and actor_emp == target_emp:
        raise forbidden("SELF_APPRAISAL_FORBIDDEN", "Tidak boleh menilai diri sendiri.")
    if pii_tier == "full":
        return
    if pii_tier != "supervisor" or not actor_emp:
        raise forbidden("APPRAISER_FORBIDDEN", "Anda tidak berwenang menilai karyawan ini.")
    if not await _in_chain(conn, target_emp, actor_emp):
        raise forbidden("APPRAISER_FORBIDDEN", "Hanya atasan langsung/berjenjang atau HR yang dapat menilai.")


async def _visibility_role(conn: Any, target_emp: str, pii_tier: str, viewer_emp: str | None) -> str:
    """Peran viewer terhadap PA karyawan `target_emp`: full | owner | supervisor; selain itu 404 (IDOR)."""
    if viewer_emp and target_emp == viewer_emp:
        return "owner"
    if pii_tier == "full":
        return "full"
    if not viewer_emp:
        raise not_found(_PA_404)
    if pii_tier == "supervisor" and await _in_chain(conn, target_emp, viewer_emp):
        return "supervisor"
    raise not_found(_PA_404)


def _visibility_clause(pii_tier: str, viewer_emp: str | None, params: list[Any], alias: str = "e") -> str:
    if pii_tier == "full":
        return ""
    if not viewer_emp:
        return " AND FALSE"
    params.append(viewer_emp)
    n = len(params)
    if pii_tier == "supervisor":
        params.append(MAX_CHAIN_DEPTH)
        d = len(params)
        return (
            f" AND ({alias}.employeeid = ${n} OR {alias}.employeeid IN ("
            f"WITH RECURSIVE sub(employeeid, depth) AS ("
            f" SELECT x.employeeid, 1 FROM personalia.employee x WHERE x.supervisorid = ${n}"
            f" UNION ALL SELECT y.employeeid, s.depth + 1 FROM personalia.employee y"
            f" JOIN sub s ON y.supervisorid = s.employeeid WHERE s.depth < ${d}"
            f") SELECT employeeid FROM sub))"
        )
    return f" AND {alias}.employeeid = ${n}"


# ── Pembacaan target & indikator ──────────────────────────────────────────────

async def _load_target(conn: Any, employee_id: str, scope_branch: str | None, *, for_update: bool) -> dict:
    sql = (
        "SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id, e.workunitid AS work_unit_id, "
        "e.positionid AS position_id, e.rank AS rank, e.isactive AS is_active, i.individuname AS full_name, "
        "rh.rankeffectivedate AS rank_effective_date, ch.effectivedate AS position_effective_date "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.rankhistory rh ON rh.rankhistoryid = e.rankhistoryid "
        "LEFT JOIN personalia.careerhistory ch ON ch.careerhistoryid = e.careerhistoryid "
        "WHERE e.employeeid = $1"
    )
    params: list[Any] = [(employee_id or "").strip()]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    if for_update:
        sql += " FOR UPDATE OF e"
    row = await fetch_one(sql, *params, conn=conn)
    if not row:
        raise not_found(_EMP_404)
    return row


async def _valid_leaves(conn: Any, work_unit_id: str | None) -> list[dict]:
    """Indikator aktif (`isdetaillevel='T'`) yang induknya terdaftar pada unit kerja karyawan."""
    if not work_unit_id:
        return []
    return await fetch_all(
        "SELECT p.parameterid AS parameter_id, p.parametername AS parameter_name, p.description AS description, "
        "p.parentid AS parent_id, g.parametername AS group_name "
        "FROM personalia.performanceparameter p "
        "LEFT JOIN personalia.performanceparameter g ON g.parameterid = p.parentid "
        "WHERE p.isactive = 'T' AND p.isdetaillevel = 'T' AND p.parentid IN ("
        " SELECT w.parameterid FROM personalia.performanceworkunitparameter w WHERE w.workunitid = $1) "
        "ORDER BY p.parentid, p.parameterid",
        work_unit_id, conn=conn,
    )


async def _tree_inputs(conn: Any, leaf_ids: list[str], work_unit_id: str) -> tuple[dict[str, str | None], dict[str, int | None]]:
    anc = await fetch_all(
        "WITH RECURSIVE anc(parameterid, parentid, depth) AS ("
        " SELECT parameterid, parentid, 0 FROM personalia.performanceparameter"
        " WHERE parameterid = ANY(CAST($1 AS VARCHAR[]))"
        " UNION ALL SELECT p.parameterid, p.parentid, a.depth + 1 FROM personalia.performanceparameter p"
        " JOIN anc a ON p.parameterid = a.parentid WHERE a.depth < $2"
        ") SELECT DISTINCT parameterid, parentid FROM anc",
        leaf_ids, MAX_CHAIN_DEPTH, conn=conn,
    )
    parents = {r["parameterid"]: r["parentid"] for r in anc}
    # Bobot HANYA untuk unit kerja karyawan (regresi bug legacy CekAnak: tanpa filter workunitid).
    wrows = await fetch_all(
        "SELECT parameterid, weightpercentage FROM personalia.performanceworkunitparameter "
        "WHERE workunitid = $1 AND parameterid = ANY(CAST($2 AS VARCHAR[]))",
        work_unit_id, list(parents), conn=conn,
    )
    return parents, {r["parameterid"]: r["weightpercentage"] for r in wrows}


def _leaf_label(r: dict) -> str:
    return r.get("description") or r.get("parameter_name") or r["parameter_id"]


async def form_items(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    if pii_tier not in ("full", "supervisor"):
        raise forbidden("APPRAISER_FORBIDDEN", "Anda tidak berwenang menilai karyawan.")
    async with transaction() as conn:
        target = await _load_target(conn, employee_id, scope_branch, for_update=False)
        actor = await resolve_viewer_employee(viewer_user_id, conn=conn)
        await _authorize_appraiser(conn, target["employee_id"], actor, pii_tier)
        leaves = await _valid_leaves(conn, target["work_unit_id"])
    return {
        "employee": {
            "employee_id": target["employee_id"], "full_name": target["full_name"],
            "work_unit_id": target["work_unit_id"], "position_id": target["position_id"], "rank": target["rank"],
            "supervisor_id": target["supervisor_id"],
        },
        "items": [
            {"parameter_id": r["parameter_id"], "name": _leaf_label(r), "parent_id": r["parent_id"],
             "group_name": r["group_name"]}
            for r in leaves
        ],
    }


# ── Create ────────────────────────────────────────────────────────────────────

async def create_appraisal(
    body: AppraisalCreate, *, actor_user: str, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    if body.initial_period.year != body.ending_period.year:
        raise invalid("Periode awal dan akhir harus dalam tahun yang sama.")
    if body.initial_period > body.ending_period:
        raise invalid("Periode awal tidak boleh setelah periode akhir.")
    if pii_tier not in ("full", "supervisor"):
        raise forbidden("APPRAISER_FORBIDDEN", "Anda tidak berwenang membuat penilaian.")
    submitted: dict[str, Any] = {}
    for it in body.items:
        pid = it.parameter_id.strip()
        if pid in submitted:
            raise invalid("Indikator duplikat dalam penilaian.")
        submitted[pid] = it.value
    year_period = str(body.ending_period.year)

    async with transaction() as conn:
        target = await _load_target(conn, body.employee_id, scope_branch, for_update=True)
        emp_id = target["employee_id"]
        actor_emp = await resolve_viewer_employee(viewer_user_id, conn=conn)
        await _authorize_appraiser(conn, emp_id, actor_emp, pii_tier)
        if target["is_active"] != "T":
            raise conflict("EMPLOYEE_INACTIVE", "Karyawan tidak aktif.")
        unit = target["work_unit_id"]
        if not unit:
            raise invalid("Karyawan belum memiliki unit kerja.")
        dup = await fetch_one(
            "SELECT 1 AS ok FROM personalia.performanceappraisal WHERE employeeid = $1 AND yearperiod = $2 LIMIT 1",
            emp_id, year_period, conn=conn,
        )
        if dup:
            raise conflict("DUPLICATE_APPRAISAL", f"Karyawan sudah dinilai untuk tahun {year_period}.")
        valid_ids = {r["parameter_id"] for r in await _valid_leaves(conn, unit)}
        if not valid_ids:
            raise invalid("Unit kerja karyawan belum memiliki indikator kinerja.")
        if set(submitted) != valid_ids:
            raise invalid("Seluruh indikator wajib diisi dan hanya indikator yang valid untuk unit kerja karyawan.")
        parents, weights = await _tree_inputs(conn, sorted(valid_ids), unit)
        try:
            score = compute_scores({k: submitted[k] for k in valid_ids}, parents, weights)
        except ScoringError as e:
            raise invalid(str(e)) from None

        pa_id = await ids.next_id(conn, "performanceappraisal")
        item_ids: dict[str, int] = {}
        for it in score.items:
            item_ids[it.parameter_id] = await ids.next_id(conn, "performanceitem")
        evaluator = actor_emp if (actor_emp and pii_tier == "supervisor") else target["supervisor_id"]
        await execute(
            "INSERT INTO personalia.performanceappraisal (performanceappraisalid, employeeid, workunit, position, "
            "rank, rankeffectivedate, positioneffectivedate, initialperiod, endingperiod, yearperiod, appraisaldate, "
            "appraisalannotation, evaluatoremployee, totalvalue, generalvaluescale, inputuser, inputdate) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16, CAST(NOW() AS TIMESTAMP))",
            pa_id, emp_id, unit, target["position_id"], target["rank"],
            target["rank_effective_date"], target["position_effective_date"],
            to_ts(body.initial_period), to_ts(body.ending_period), year_period, to_ts(body.appraisal_date),
            (body.appraisal_annotation or None), (evaluator or None),
            float(score.total), score.scale, actor_user[:20],
            conn=conn,
        )
        for it in score.items:
            await execute(
                "INSERT INTO personalia.performanceitem (performanceitemid, performanceappraisalid, parameterid, "
                "parentid, value, subtotalvalue, valueweightpercentage, performancevaluescale) "
                "VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
                item_ids[it.parameter_id], pa_id, it.parameter_id,
                item_ids.get(it.parent_parameter_id) if it.parent_parameter_id else None,
                float(it.value), float(it.subtotal), it.weight, it.scale,
                conn=conn,
            )
        await execute(
            "UPDATE personalia.employee SET performanceappraisalid = $1 WHERE employeeid = $2",
            pa_id, emp_id, conn=conn,
        )
    return {
        "appraisal_id": pa_id, "employee_id": emp_id, "year_period": year_period,
        "total_value": float(score.total), "general_value_scale": score.scale,
    }


# ── List & detail ─────────────────────────────────────────────────────────────

_LIST_FROM = (
    "FROM personalia.performanceappraisal pa "
    "JOIN personalia.employee e ON e.employeeid = pa.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)


async def list_appraisals(
    *, employee_id: str | None, year_period: str | None, search: str | None, page: int, page_size: int,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = " WHERE TRUE"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    viewer_emp = None if pii_tier == "full" else await resolve_viewer_employee(viewer_user_id)
    where += _visibility_clause(pii_tier, viewer_emp, params, "e")
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND pa.employeeid = ${len(params)}"
    if year_period and year_period.strip():
        params.append(year_period.strip())
        where += f" AND pa.yearperiod = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += f" AND (pa.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\')"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_LIST_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        "SELECT pa.performanceappraisalid AS appraisal_id, pa.employeeid AS employee_id, i.individuname AS full_name, "
        "pa.workunit AS work_unit_id, pa.yearperiod AS year_period, "
        "to_char(pa.appraisaldate, 'YYYY-MM-DD') AS appraisal_date, pa.totalvalue AS total_value, "
        "pa.generalvaluescale AS general_value_scale, pa.employeeopinion AS employee_opinion, "
        "(pa.filelegalpa IS NOT NULL AND pa.filelegalpa <> '') AS has_legal_file "
        f"{_LIST_FROM}{where} ORDER BY pa.appraisaldate DESC, pa.performanceappraisalid DESC "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


_DETAIL_SQL = (
    "SELECT pa.performanceappraisalid AS appraisal_id, pa.employeeid AS employee_id, i.individuname AS full_name, "
    "pa.workunit AS work_unit_id, wu.description AS work_unit_name, pa.position AS position_id, "
    "pos.description AS position_name, pa.rank AS rank, "
    "to_char(pa.initialperiod, 'YYYY-MM-DD') AS initial_period, to_char(pa.endingperiod, 'YYYY-MM-DD') AS ending_period, "
    "pa.yearperiod AS year_period, to_char(pa.appraisaldate, 'YYYY-MM-DD') AS appraisal_date, "
    "pa.totalvalue AS total_value, pa.generalvaluescale AS general_value_scale, "
    "pa.appraisalannotation AS appraisal_annotation, pa.evaluatoremployee AS evaluator_employee_id, "
    "pa.employeeopinion AS employee_opinion, pa.opinionannotation AS opinion_annotation, "
    "to_char(pa.opinion_at, 'YYYY-MM-DD HH24:MI') AS opinion_at, "
    "(pa.filelegalpa IS NOT NULL AND pa.filelegalpa <> '') AS has_legal_file, "
    "pa.filelegalpa AS _legal_name, "
    "to_char(pa.legal_uploaded_at, 'YYYY-MM-DD HH24:MI') AS legal_uploaded_at "
    "FROM personalia.performanceappraisal pa "
    "JOIN personalia.employee e ON e.employeeid = pa.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.workunit wu ON wu.workunitid = pa.workunit "
    "LEFT JOIN personalia.position pos ON pos.positionid = pa.position "
    "WHERE pa.performanceappraisalid = $1"
)


async def _load_visible(
    conn: Any, appraisal_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
    for_update: bool = False,
) -> tuple[dict, str, str | None]:
    sql = _DETAIL_SQL
    params: list[Any] = [appraisal_id]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    if for_update:
        sql += " FOR UPDATE OF pa"
    row = await fetch_one(sql, *params, conn=conn)
    if not row:
        raise not_found(_PA_404)
    viewer_emp = await resolve_viewer_employee(viewer_user_id, conn=conn)
    role = await _visibility_role(conn, row["employee_id"], pii_tier, viewer_emp)
    return row, role, viewer_emp


def _build_tree(rows: list[dict]) -> list[dict]:
    nodes = {r["item_id"]: {**r, "children": []} for r in rows}
    roots: list[dict] = []
    for r in rows:
        node = nodes[r["item_id"]]
        parent = nodes.get(r["parent_item_id"]) if r["parent_item_id"] is not None else None
        (parent["children"] if parent and parent is not node else roots).append(node)
    return roots


async def _items(conn: Any, appraisal_id: int) -> list[dict]:
    rows = await fetch_all(
        "SELECT pi.performanceitemid AS item_id, pi.parentid AS parent_item_id, pi.parameterid AS parameter_id, "
        "pp.parametername AS parameter_name, pp.description AS description, pp.level AS level, "
        "pi.value AS value, pi.valueweightpercentage AS weight, pi.subtotalvalue AS subtotal, "
        "pi.performancevaluescale AS scale "
        "FROM personalia.performanceitem pi "
        "LEFT JOIN personalia.performanceparameter pp ON pp.parameterid = pi.parameterid "
        "WHERE pi.performanceappraisalid = $1 ORDER BY pp.level, pi.performanceitemid",
        appraisal_id, conn=conn,
    )
    return rows


def _public(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


async def get_appraisal(
    appraisal_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    row, role, _ = await _load_visible(
        None, appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    items = await _items(None, appraisal_id)
    return {**_public(row), "items": _build_tree(items), "viewer_role": role}


# ── Review (O2/K5) ────────────────────────────────────────────────────────────

async def review_appraisal(
    appraisal_id: int, body: AppraisalReview, *, actor_user: str,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict:
    note = (body.opinion_annotation or "").strip()
    if body.employee_opinion in ("SC", "TS") and not note:
        raise invalid("Catatan wajib diisi untuk tanggapan 'Setuju dengan catatan' atau 'Tidak setuju'.")
    async with transaction() as conn:
        row, role, _ = await _load_visible(
            conn, appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
            for_update=True)
        if role != "owner":
            raise forbidden("REVIEW_FORBIDDEN", "Hanya karyawan yang dinilai yang dapat menanggapi penilaian.")
        upd = await fetch_one(
            "UPDATE personalia.performanceappraisal SET employeeopinion = $2, opinionannotation = $3, "
            "opinion_at = CAST(NOW() AS TIMESTAMP), opinion_by = $4 "
            "WHERE performanceappraisalid = $1 AND employeeopinion IS NULL RETURNING performanceappraisalid",
            appraisal_id, body.employee_opinion, (note or None), actor_user[:20], conn=conn,
        )
        if not upd:
            raise conflict("ALREADY_REVIEWED", "Penilaian sudah ditanggapi dan tidak dapat diubah.")
    return {
        "appraisal_id": appraisal_id, "employee_opinion": body.employee_opinion,
        "opinion_annotation": note or None,
    }


# ── Export xlsx ───────────────────────────────────────────────────────────────

def _flatten(nodes: list[dict], depth: int = 0) -> list[tuple[int, dict]]:
    out: list[tuple[int, dict]] = []
    for n in nodes:
        out.append((depth, n))
        out.extend(_flatten(n["children"], depth + 1))
    return out


def build_xlsx(detail: dict) -> bytes:
    """Workbook PA (tanpa last_salary). Semua sel teks lewat `safe_cell()`."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Penilaian Kinerja"
    head = [
        ("ID Karyawan", detail["employee_id"]),
        ("Nama", detail["full_name"]),
        ("Unit Kerja", detail.get("work_unit_name") or detail.get("work_unit_id")),
        ("Jabatan", detail.get("position_name") or detail.get("position_id")),
        ("Golongan", detail.get("rank")),
        ("Periode", f"{detail['initial_period']} s.d. {detail['ending_period']}"),
        ("Tanggal Penilaian", detail["appraisal_date"]),
        ("Catatan Penilai", detail.get("appraisal_annotation")),
        ("Total Nilai", detail.get("total_value")),
        ("Skala", detail.get("general_value_scale")),
        ("Tanggapan Karyawan", detail.get("employee_opinion")),
        ("Catatan Tanggapan", detail.get("opinion_annotation")),
    ]
    for k, v in head:
        ws.append([k, safe_cell(v)])
    ws.append([])
    ws.append(["Faktor Penilaian", "Nilai", "Bobot (%)", "Subtotal", "Skala"])
    for depth, n in _flatten(detail["items"]):
        name = n.get("description") if not n["children"] and n.get("description") else n.get("parameter_name")
        ws.append([
            safe_cell(("  " * depth) + str(name or n["parameter_id"])),
            n.get("value"), n.get("weight"), n.get("subtotal"), safe_cell(n.get("scale")),
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def export_appraisal(
    appraisal_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> bytes:
    detail = await get_appraisal(
        appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return await asyncio.to_thread(build_xlsx, detail)


# ── File legal (PDF) ──────────────────────────────────────────────────────────

def _legal_dir() -> Path:
    base = (settings.jobdesk_repo_dir or "").strip()
    return Path(base) / "performance"


async def set_legal_file(
    appraisal_id: int, data: bytes, ext: str, *, actor_user: str,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict:
    base = _legal_dir()
    new_name: str | None = None
    old_name: str | None = None
    try:
        async with transaction() as conn:
            row, role, _ = await _load_visible(
                conn, appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
                for_update=True)
            if pii_tier != "full":
                raise forbidden("LEGAL_UPLOAD_FORBIDDEN", "Hanya HR yang dapat mengunggah file legal penilaian.")
            old_name = row.get("_legal_name")
            new_name = uploads.save_file(base, data, ext)
            await execute(
                "UPDATE personalia.performanceappraisal SET filelegalpa = $2, "
                "legal_uploaded_at = CAST(NOW() AS TIMESTAMP), legal_uploaded_by = $3 "
                "WHERE performanceappraisalid = $1",
                appraisal_id, new_name, actor_user[:20], conn=conn,
            )
    except Exception:
        if new_name:
            uploads.delete_stored(base, new_name)
        raise
    if old_name:
        uploads.delete_stored(base, old_name)
    return {"appraisal_id": appraisal_id, "has_legal_file": True}


async def get_legal_path(
    appraisal_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> tuple[Path, str]:
    row, _role, _ = await _load_visible(
        None, appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    stored = row.get("_legal_name")
    return uploads.resolve_stored(_legal_dir(), stored), stored
