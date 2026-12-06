"""Unit test visibilitas role aktif di appadmin (O4 = A, tanpa Postgres)."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest

from app.modules.appadmin import service
from app.modules.appadmin.service import ValidationError

SVC = "app.modules.appadmin.service"

_ACTIVE_ROLES = [
    {"role_id": "ADM", "role_name": "ADMINISTRATOR", "user_count": 23},
    {"role_id": "SPVGA", "role_name": "SUPERVISOR GA", "user_count": 9},
    {"role_id": "DIR", "role_name": "DIREKTUR", "user_count": 0},
    {"role_id": "GM", "role_name": "GENERAL MANAGER", "user_count": 0},
    {"role_id": "MGR", "role_name": "MANAGER", "user_count": 0},
    {"role_id": "STAFF", "role_name": "STAFF / KARYAWAN", "user_count": 0},
]

_MENUS = [
    {
        "menu_key": "hr.approval.employee",
        "label": "Otorisasi Data Karyawan",
        "group_label": "HR & Kepegawaian / Otorisasi",
        "sort_order": 510,
    },
    {
        "menu_key": "generalaffair.approval.asset",
        "label": "Otorisasi Aset Tetap",
        "group_label": "Administrasi & Umum / Otorisasi",
        "sort_order": 1090,
    },
]


@pytest.mark.asyncio
async def test_list_role_menu_includes_active_roles_with_zero_users():
    fetch_ent = AsyncMock(return_value=_ACTIVE_ROLES)
    fetch_auth = AsyncMock(side_effect=[_MENUS, []])
    with patch(f"{SVC}.fetch_all", fetch_ent), patch(f"{SVC}.fetch_all_isf_auth", fetch_auth):
        snap = await service.list_role_menu()

    role_ids = [r.role_id for r in snap.roles]
    assert {"ADM", "SPVGA", "MGR", "GM", "DIR", "STAFF"}.issubset(set(role_ids))
    zero_roles = {r.role_id: r.user_count for r in snap.roles if r.user_count == 0}
    assert zero_roles == {"DIR": 0, "GM": 0, "MGR": 0, "STAFF": 0}

    sql = fetch_ent.await_args.args[0]
    assert "status_peran = 'A'" in sql
    assert "EXISTS" not in sql.upper()
    assert "listperanuser" in sql


@pytest.mark.asyncio
async def test_list_role_menu_permission_includes_active_roles_with_zero_users():
    fetch_ent = AsyncMock(side_effect=[[{"id_peran": "MGR"}], _ACTIVE_ROLES])
    fetch_auth = AsyncMock(side_effect=[_MENUS, []])
    with patch(f"{SVC}.fetch_all", fetch_ent), patch(f"{SVC}.fetch_all_isf_auth", fetch_auth):
        snap = await service.list_role_menu_permission("MGR")

    role_ids = [r.role_id for r in snap.roles]
    assert {"MGR", "GM", "DIR", "STAFF"}.issubset(set(role_ids))
    assert [p.menu_key for p in snap.permissions] == [
        "hr.approval.employee",
        "generalaffair.approval.asset",
    ]
    assert all(p.actions == [] for p in snap.permissions)

    role_list_sql = fetch_ent.await_args_list[1].args[0]
    assert "status_peran = 'A'" in role_list_sql
    assert "EXISTS" not in role_list_sql.upper()


@pytest.mark.asyncio
async def test_list_role_menu_permission_rejects_inactive_or_unknown_role():
    fetch_ent = AsyncMock(return_value=[])
    with patch(f"{SVC}.fetch_all", fetch_ent):
        with pytest.raises(ValidationError) as exc_info:
            await service.list_role_menu_permission("UNKNOWN")
    assert exc_info.value.code == "INVALID_ROLE"


@pytest.mark.asyncio
async def test_export_role_menu_permission_excel_includes_zero_user_roles_and_hr_domain():
    roles_for_export = [
        {"role_id": "MGR", "role_name": "MANAGER"},
        {"role_id": "SPVGA", "role_name": "SUPERVISOR GA"},
    ]
    perms = [
        {"role_id": "SPVGA", "menu_key": "hr.approval.employee", "action": "view"},
        {"role_id": "SPVGA", "menu_key": "hr.approval.employee", "action": "edit"},
    ]
    fetch_ent = AsyncMock(return_value=roles_for_export)
    fetch_auth = AsyncMock(side_effect=[_MENUS, perms])
    with patch(f"{SVC}.fetch_all", fetch_ent), patch(f"{SVC}.fetch_all_isf_auth", fetch_auth):
        xlsx_bytes = await service.export_role_menu_permission_excel()

    sql = fetch_ent.await_args.args[0]
    assert "status_peran = 'A'" in sql
    assert "EXISTS" not in sql.upper()

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb["Permission Matrix"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    assert headers == ["Menu & Hak Akses", "MANAGER", "SUPERVISOR GA"]

    col_a = [ws.cell(row=r, column=1).value for r in range(1, ws.max_row + 1)]
    assert "HR & KEPEGAWAIAN" in col_a
    assert "ADMINISTRASI & UMUM" in col_a
