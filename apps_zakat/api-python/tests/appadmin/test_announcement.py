"""Unit test pengumuman: state turunan, urutan prioritas, validasi skema."""
from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app.modules.appadmin.announcement.schema import AnnouncementCreate
from app.modules.appadmin.announcement.service import (
    _valid_days,
    compute_password_expiry,
    derive_state,
    priority_key,
)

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


# ── Pengingat rotasi password ────────────────────────────────────────────────
# Diubah 2026-10-01 10:00 WIB (03:00 UTC) + 90 hari → kedaluwarsa 2026-12-30.
CHANGED = datetime(2026, 10, 1, 3, 0, tzinfo=timezone.utc)


def _pwd(today: date, exp=90, warn=10, changed=CHANGED):
    return compute_password_expiry(changed, today, exp, warn)


def test_pwd_outside_window_none():
    assert _pwd(date(2026, 12, 19)) is None  # sisa 11 > 10


def test_pwd_exactly_warn_days_is_warning():
    r = _pwd(date(2026, 12, 20))  # sisa tepat 10
    assert r is not None and r.days_left == 10 and r.level == "warning"
    assert r.kind == "password_expiry" and r.id is None
    assert r.expires_at == date(2026, 12, 30)
    assert "30-12-2026" in r.body and "10 hari" in r.body


def test_pwd_zero_days_critical_today():
    r = _pwd(date(2026, 12, 30))
    assert r is not None and r.days_left == 0 and r.level == "critical"
    assert "hari ini" in r.body


def test_pwd_negative_critical_expired():
    r = _pwd(date(2027, 1, 2))
    assert r is not None and r.days_left == -3 and r.level == "critical"
    assert "30-12-2026" in r.body and "3 hari yang lalu" in r.body


def test_pwd_uses_wib_date_boundary():
    # 2026-10-01 20:00 UTC = 2026-10-02 03:00 WIB → kedaluwarsa 2026-12-31 (bukan 30)
    r = _pwd(date(2026, 12, 31), changed=datetime(2026, 10, 1, 20, 0, tzinfo=timezone.utc))
    assert r is not None and r.days_left == 0


def test_pwd_missing_changed_at_none():
    assert compute_password_expiry(None, date(2026, 12, 30), 90, 10) is None


def test_pwd_naive_datetime_treated_as_utc():
    r = compute_password_expiry(datetime(2026, 10, 1, 3, 0), date(2026, 12, 30), 90, 10)
    assert r is not None and r.days_left == 0


def test_valid_days_fallback_on_missing_or_invalid():
    assert _valid_days(None, 90, allow_zero=False) == 90
    assert _valid_days(float("nan"), 90, allow_zero=False) == 90
    assert _valid_days(-5, 90, allow_zero=False) == 90
    assert _valid_days(0, 90, allow_zero=False) == 90
    assert _valid_days(0, 10, allow_zero=True) == 0
    assert _valid_days(45.0, 90, allow_zero=False) == 45
