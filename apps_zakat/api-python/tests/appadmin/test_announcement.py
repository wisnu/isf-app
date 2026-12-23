"""Unit test pengumuman: state turunan, urutan prioritas, validasi skema."""
from datetime import date

import pytest
from pydantic import ValidationError

from app.modules.appadmin.announcement.schema import AnnouncementCreate
from app.modules.appadmin.announcement.service import derive_state, priority_key

TODAY = date(2026, 12, 24)


def test_state_inactive_wins():
    assert derive_state(False, date(2026, 1, 1), None, TODAY) == "inactive"


def test_state_scheduled():
    assert derive_state(True, date(2026, 12, 25), None, TODAY) == "scheduled"


def test_state_expired_end_exclusive_after():
    assert derive_state(True, date(2026, 12, 1), date(2026, 12, 23), TODAY) == "expired"


def test_state_end_date_inclusive():
    assert derive_state(True, date(2026, 12, 1), TODAY, TODAY) == "live"


def test_state_live_open_ended():
    assert derive_state(True, TODAY, None, TODAY) == "live"


def test_priority_critical_first_then_newest():
    items = [
        ("info", date(2026, 12, 20), 3),
        ("critical", date(2026, 12, 1), 1),
        ("warning", date(2026, 12, 22), 2),
        ("info", date(2026, 12, 24), 4),
        ("info", date(2026, 12, 24), 5),
    ]
    ordered = sorted(items, key=lambda i: priority_key(*i))
    assert [i[2] for i in ordered] == [1, 2, 5, 4, 3]


def _make(**kw):
    base = dict(tenant_id="T1", created_by="ADM1", title="Judul", body="Isi")
    base.update(kw)
    return AnnouncementCreate(**base)


def test_valid_all_target():
    p = _make()
    assert p.target_type == "all" and p.role_ids == []


def test_roles_normalized_unique_upper():
    p = _make(target_type="roles", role_ids=[" keu ", "KEU", "acc"])
    assert p.role_ids == ["KEU", "ACC"]


def test_roles_target_requires_roles():
    with pytest.raises(ValidationError):
        _make(target_type="roles", role_ids=[])


def test_all_target_rejects_roles():
    with pytest.raises(ValidationError):
        _make(target_type="all", role_ids=["KEU"])


def test_end_before_start_rejected():
    with pytest.raises(ValidationError):
        _make(start_date=date(2026, 12, 10), end_date=date(2026, 12, 9))


def test_body_limit_2000():
    _make(body="x" * 2000)
    with pytest.raises(ValidationError):
        _make(body="x" * 2001)


def test_title_blank_and_too_long():
    with pytest.raises(ValidationError):
        _make(title="   ")
    with pytest.raises(ValidationError):
        _make(title="x" * 121)


def test_invalid_level():
    with pytest.raises(ValidationError):
        _make(level="urgent")


def test_too_many_roles():
    with pytest.raises(ValidationError):
        _make(target_type="roles", role_ids=[f"R{i}" for i in range(51)])
