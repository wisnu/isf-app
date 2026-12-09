"""BFF gate otorisasi HR/GA & perluasan my-submissions (Grup 9, O1–O3, O5 — tanpa api-python)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from app.modules.finance import monitoring as mon_mod
from tests.test_security_hardening import CSRF_HEADERS, _SINGLE, _FakeDB, _full_client

_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_EMPTY_LIST = httpx.Response(
    200,
    json={"data": [], "pagination": {"page": 1, "limit": 25, "total": 0, "total_pages": 0}},
)

BASE = "/api/finance/monitoring/authorization"
MON = "finance.monitoring.authorization"
IND = "fundraising.donor.individual"
COR = "fundraising.donor.corporate"
TARGET_APPROVER = "fundraising.approval.target"

HR_EMP_APPROVER = "hr.approval.employee"
HR_PAY_APPROVER = "hr.approval.payroll_param"
HR_SLIP_APPROVER = "hr.approval.salary_slip"
GA_ASSET_APPROVER = "generalaffair.approval.asset"

_HR_GA_ENTITIES = {
    "ga_asset_depreciation": GA_ASSET_APPROVER,
    "ga_asset_mutation": GA_ASSET_APPROVER,
    "hr_employee": HR_EMP_APPROVER,
    "hr_salary_param": HR_PAY_APPROVER,
    "hr_payroll_param": HR_PAY_APPROVER,
    "hr_salary_slip": HR_SLIP_APPROVER,
}
_FUND_ENTITIES = [
    "donor_individual",
    "donor_corporate",
    "zisam_internal",
    "zisam_external",
    "collection_target",
]
_DECISIONS = [
    ("/submission/1/approve", {}),
    ("/submission/1/reject", {"notes": "uji"}),
    ("/bulk/approve", {"ids": [1]}),
    ("/bulk/reject", {"ids": [1], "notes": "uji"}),
]


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _post(c, path, body=None):
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = c.post(f"{BASE}{path}", json=body or {})
    return r, p


# ── Konstanta & batas O5 = A ──────────────────────────────────────────────────


def test_hr_ga_approver_constants_and_o5_boundary():
    assert mon_mod._APPROVER_MENU_HR_EMPLOYEE == HR_EMP_APPROVER
    assert mon_mod._APPROVER_MENU_HR_PAYROLL == HR_PAY_APPROVER
    assert mon_mod._APPROVER_MENU_GA_ASSET == GA_ASSET_APPROVER
    # Grup 1 sudah terintegrasi ke _ENTITY_MENU & _ENTITY_APPROVER_MENU; entity hr_* menunggu Gelombang 3/4
    assert mon_mod._ENTITY_MENU["ga_asset_depreciation"] == "generalaffair.asset.depreciation"
    assert mon_mod._ENTITY_MENU["ga_asset_mutation"] == "generalaffair.asset.list"
    assert mon_mod._ENTITY_APPROVER_MENU["ga_asset_depreciation"] == GA_ASSET_APPROVER
    assert mon_mod._ENTITY_APPROVER_MENU["ga_asset_mutation"] == GA_ASSET_APPROVER
    # Grup 5: hr_employee terdaftar; entity payroll (hr_salary_param) menunggu Gelombang berikutnya
    assert mon_mod._ENTITY_MENU["hr_employee"] == "hr.employees"
    assert mon_mod._ENTITY_APPROVER_MENU["hr_employee"] == HR_EMP_APPROVER
    # Grup 7: hr_payroll_param & hr_salary_slip terdaftar (maker + approver SPVGA)
    assert mon_mod._ENTITY_MENU["hr_payroll_param"] == "hr.payroll.parameters"
    assert mon_mod._ENTITY_MENU["hr_salary_slip"] == "hr.payroll.slips"
    assert mon_mod._ENTITY_APPROVER_MENU["hr_payroll_param"] == HR_PAY_APPROVER
    assert mon_mod._ENTITY_APPROVER_MENU["hr_salary_slip"] == "hr.approval.salary_slip"
    assert [k for k in mon_mod._ENTITY_MENU if k.startswith("hr_")] == [
        "hr_employee", "hr_payroll_param", "hr_salary_slip"]
    assert [k for k in mon_mod._ENTITY_APPROVER_MENU if k.startswith("hr_")] == [
        "hr_employee", "hr_payroll_param", "hr_salary_slip"]


# ── Perluasan my-submissions (O3 = A) ─────────────────────────────────────────


def test_my_submissions_requires_login():
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.shared.config import Settings

    c = TestClient(
        create_app(Settings(app_env="test", session_secret="test-secret-12345")),
        headers=CSRF_HEADERS,
    )
    c.app.state.auth_db = _FakeDB([])
    assert c.get(f"{BASE}/my-submissions/").status_code == 401


def test_my_submissions_rejects_user_without_monitoring_or_entity_view():
    mock = AsyncMock(return_value=_EMPTY_LIST)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        # Tidak punya menu apa pun
        r1 = _full_client(_menus(), _SINGLE).get(f"{BASE}/my-submissions/")
        assert r1.status_code == 403
        assert r1.json()["error"]["code"] == "MENU_DENIED"
        # Punya aksi tambah tanpa view di _ENTITY_MENU -> tetap ditolak
        r2 = _full_client(_menus(**{IND: ("tambah",)}), _SINGLE).get(f"{BASE}/my-submissions/")
        assert r2.status_code == 403
    mock.assert_not_called()


def test_my_submissions_allows_entity_menu_holder_with_strict_include_filter(monkeypatch):
    monkeypatch.setitem(mon_mod._ENTITY_MENU, "ga_asset_demo", "generalaffair.asset.demo")
    mock = AsyncMock(return_value=_EMPTY_LIST)

    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        # Maker GA tanpa MON:view -> hanya melihat entity miliknya
        c_ga = _full_client(_menus(**{"generalaffair.asset.demo": ("view", "tambah")}), _SINGLE)
        r = c_ga.get(f"{BASE}/my-submissions/")
        assert r.status_code == 200
        params = mock.await_args.kwargs["params"]
        assert params["submitted_by"] == "U1"
        assert params["include_entity_type"] == ["ga_asset_demo"]
        assert "exclude_entity_type" not in params

        # Request eksplisit ke entity finance di luar hak GA -> 403
        mock.reset_mock()
        r_forbid = c_ga.get(f"{BASE}/my-submissions/?entity_type=penghimpunan")
        assert r_forbid.status_code == 403
        mock.assert_not_called()

        # Maker PHP dengan 2 menu entity -> include_entity_type berisi tepat kedua entity itu
        c_php = _full_client(_menus(**{IND: ("view",), COR: ("view",)}), _SINGLE)
        r_php = c_php.get(f"{BASE}/my-submissions/")
        assert r_php.status_code == 200
        assert mock.await_args.kwargs["params"]["include_entity_type"] == [
            "donor_individual",
            "donor_corporate",
        ]


def test_my_submissions_explicit_entity_type_checks_entity_menu():
    mock = AsyncMock(return_value=_EMPTY_LIST)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        c = _full_client(_menus(**{IND: ("view",)}), _SINGLE)
        assert c.get(f"{BASE}/my-submissions/?entity_type=donor_individual").status_code == 200
        assert mock.await_args.kwargs["params"]["entity_type"] == "donor_individual"

        mock.reset_mock()
        assert c.get(f"{BASE}/my-submissions/?entity_type=donor_corporate").status_code == 403
        assert c.get(f"{BASE}/my-submissions/?entity_type=unknown_entity").status_code == 403
        mock.assert_not_called()


def test_my_submissions_with_monitoring_view_hides_ungated_pii_entities():
    mock = AsyncMock(return_value=_EMPTY_LIST)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        c = _full_client(_menus(**{MON: ("view",)}), _SINGLE)
        r = c.get(f"{BASE}/my-submissions/")
        assert r.status_code == 200
        params = mock.await_args.kwargs["params"]
        assert params["submitted_by"] == "U1"
        assert params["exclude_entity_type"] == [
            *_FUND_ENTITIES,
            "ga_asset_depreciation",
            "ga_asset_mutation",
            "hr_employee",
            "hr_payroll_param",
            "hr_salary_slip",
            "accounting_year_create",
            "accounting_day_update",
            "accounting_close_day",
            "accounting_backdate",
        ]
        assert "include_entity_type" not in params


# ── Gate approver per-entity HR/GA (O1/O2/O5) ────────────────────────────────


def _patch_hr_ga_entities(monkeypatch):
    for et, menu_key in _HR_GA_ENTITIES.items():
        monkeypatch.setitem(mon_mod._ENTITY_APPROVER_MENU, et, menu_key)


def test_spvga_gets_allow_list_only_for_hr_ga_entities(monkeypatch):
    _patch_hr_ga_entities(monkeypatch)
    spvga_menus = _menus(**{
        MON: ("view",),
        HR_EMP_APPROVER: ("view", "edit", "detail"),
        HR_PAY_APPROVER: ("view", "edit", "detail"),
        HR_SLIP_APPROVER: ("view", "edit", "detail"),
        GA_ASSET_APPROVER: ("view", "edit", "detail"),
    })
    c = _full_client(spvga_menus, _SINGLE)
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        params = p.call_args.kwargs["params"]
        assert set(params["allow_entity_type"]) == set(_HR_GA_ENTITIES.keys()), path
        assert "deny_entity_type" not in params, path


def test_spvga_pending_and_detail_isolation(monkeypatch):
    _patch_hr_ga_entities(monkeypatch)
    spvga_menus = _menus(**{
        MON: ("view",),
        HR_EMP_APPROVER: ("view", "edit", "detail"),
        HR_PAY_APPROVER: ("view", "edit", "detail"),
        HR_SLIP_APPROVER: ("view", "edit", "detail"),
        GA_ASSET_APPROVER: ("view", "edit", "detail"),
    })
    c = _full_client(spvga_menus, _SINGLE)

    mock_list = AsyncMock(return_value=_EMPTY_LIST)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock_list):
        r = c.get(f"{BASE}/pending/")
        assert r.status_code == 200
        params = mock_list.await_args.kwargs["params"]
        assert set(params["include_entity_type"]) == set(_HR_GA_ENTITIES.keys())
        assert "exclude_entity_type" not in params

    for entity, expected in (
        ("hr_employee", 200),
        ("ga_asset_depreciation", 200),
        ("penghimpunan", 403),
        ("donor_individual", 403),
    ):
        row = httpx.Response(200, json={"data": {"id": 10, "entity_type": entity, "payload": {}}, "meta": {}})
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
            assert c.get(f"{BASE}/submission/10").status_code == expected, entity


def test_finance_supervisor_blocked_from_hr_ga_entities(monkeypatch):
    _patch_hr_ga_entities(monkeypatch)
    c = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)  # SPVACC / SPVKEU

    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        deny = p.call_args.kwargs["params"]["deny_entity_type"]
        for et in _HR_GA_ENTITIES:
            assert et in deny, (path, et)

    mock_list = AsyncMock(return_value=_EMPTY_LIST)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock_list):
        assert c.get(f"{BASE}/pending/").status_code == 200
        exclude = mock_list.await_args.kwargs["params"]["exclude_entity_type"]
        for et in _HR_GA_ENTITIES:
            assert et in exclude

    hr_row = httpx.Response(
        200, json={"data": {"id": 11, "entity_type": "hr_employee", "payload": {"full_name": "Rahasia"}}, "meta": {}}
    )
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=hr_row)):
        r = c.get(f"{BASE}/submission/11")
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "MENU_DENIED"


def test_spvadm_cannot_decide_or_view_hr_ga_entities(monkeypatch):
    """O2 = A: SPVADM hanya punya fundraising.approval.target, tidak diberi hr.approval.*."""
    _patch_hr_ga_entities(monkeypatch)
    c = _full_client(_menus(**{MON: ("view",), TARGET_APPROVER: ("view", "edit")}), _SINGLE)
    r, p = _post(c, "/submission/1/approve")
    assert r.status_code == 200
    assert p.call_args.kwargs["params"]["allow_entity_type"] == ["collection_target"]

    hr_row = httpx.Response(200, json={"data": {"id": 12, "entity_type": "hr_employee", "payload": {}}, "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=hr_row)):
        assert c.get(f"{BASE}/submission/12").status_code == 403


def test_hr_approver_view_only_cannot_decide(monkeypatch):
    _patch_hr_ga_entities(monkeypatch)
    c = _full_client(_menus(**{MON: ("view",), HR_EMP_APPROVER: ("view",)}), _SINGLE)
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 403, path
        p.assert_not_called()
