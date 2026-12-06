"""Generator ID domain HR (K9): `nextval('personalia.seq_*')` + sinkron `MAX(pk)` di bawah advisory lock.

`personalia.id_gen` TIDAK dipakai (tertinggal dari data nyata). Wajib dipanggil di dalam
`async with transaction() as conn` agar advisory lock (xact-level) menutup race antar-request.
"""

from __future__ import annotations

from typing import Any

from app.modules.hr.errors import HrError

# alias → (tabel, kolom PK, sequence). Whitelist konstan: BUKAN input user.
_ID_SOURCES: dict[str, tuple[str, str, str]] = {
    "individu": ("personalia.individu", "individuid", "personalia.seq_individu"),
    "careerhistory": ("personalia.careerhistory", "careerhistoryid", "personalia.seq_careerhistory"),
    "rankhistory": ("personalia.rankhistory", "rankhistoryid", "personalia.seq_rankhistory"),
    "employeeactivehistory": ("personalia.employeeactivehistory", "historyid", "personalia.seq_employeeactivehistory"),
    "family": ("personalia.family", "familyid", "personalia.seq_family"),
    "education": ("personalia.education", "educationid", "personalia.seq_education"),
    "workexperience": ("personalia.workexperience", "workexperienceid", "personalia.seq_workexperience"),
    "organizationexperience": (
        "personalia.organizationexperience", "organizationexperienceid", "personalia.seq_organizationexperience",
    ),
    "training": ("personalia.training", "trainingid", "personalia.seq_training"),
    "achievement": ("personalia.achievement", "achievementid", "personalia.seq_achievement"),
    # Grup 8 (Kinerja & Pengembangan)
    "performanceappraisal": (
        "personalia.performanceappraisal", "performanceappraisalid", "personalia.seq_performanceappraisal",
    ),
    "performanceitem": ("personalia.performanceitem", "performanceitemid", "personalia.seq_performanceitem"),
    "targetachievement": ("personalia.targetachievement", "targetachievementid", "personalia.seq_targetachievement"),
    "employeedevelopmentprogram": (
        "personalia.employeedevelopmentprogram", "edpid", "personalia.seq_employeedevelopmentprogram",
    ),
}

_LOCK_BASE = 8_005_000  # + indeks alias → kunci advisory unik per tabel (Grup 5: indeks 0-9)
_LOCK_BASE_G8 = 8_007_000  # Grup 8: kunci terpisah agar tidak bentrok dgn Grup 5 / grup paralel
_G8_ALIASES = ("performanceappraisal", "performanceitem", "targetachievement", "employeedevelopmentprogram")
_ALIASES = list(_ID_SOURCES)


def _lock_key(alias: str) -> int:
    if alias in _G8_ALIASES:
        return _LOCK_BASE_G8 + _G8_ALIASES.index(alias)
    return _LOCK_BASE + _ALIASES.index(alias)


async def next_id(conn: Any, alias: str) -> int:
    """ID berikutnya = max(nextval, MAX(pk)+1); sequence disinkronkan bila tertinggal."""
    src = _ID_SOURCES.get(alias)
    if src is None:
        raise HrError(500, "INTERNAL_ERROR", "Sumber ID tidak dikenal.")
    table, pk, seq = src
    await conn.execute("SELECT pg_advisory_xact_lock($1)", _lock_key(alias))
    current_max = await conn.fetchval(f"SELECT COALESCE(MAX({pk}), 0) FROM {table}")  # noqa: S608 (konstan)
    val = await conn.fetchval("SELECT nextval($1)", seq)
    if val <= current_max:
        val = int(current_max) + 1
        await conn.execute("SELECT setval($1, $2, true)", seq, val)
    return int(val)
