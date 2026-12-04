"""Fund gateway SMS/Email (Opsi A): validasi template, versioning append-only, SMS Log read-only."""

from __future__ import annotations

import datetime
from contextlib import asynccontextmanager

import pytest

from app.modules.fundraising.notification import repo, service as svc
from app.shared.actor import MissingIdentityError

D = datetime.date


# ── Validasi panjang kolom legacy ────────────────────────────────────────────

def test_kinds_keep_legacy_discriminators():
    assert {k: v.jenisbody for k, v in svc.KINDS.items()} == {
        "sms-donation": "SMS",
        "sms-birthday": "SMSMILAD",
        "email-donation": "Email",
        "email-birthday": "EmailMilad",
    }


def test_sms_limit_160_and_subject_ignored():
    k = svc.KINDS["sms-donation"]
    assert svc.validate_template(k, "x" * 160, "diabaikan") == ("x" * 160, None)
    with pytest.raises(ValueError, match="160"):
        svc.validate_template(k, "x" * 161, None)


@pytest.mark.parametrize("body", [None, "", "   "])
def test_body_required(body):
    with pytest.raises(ValueError, match="Isi pesan wajib"):
        svc.validate_template(svc.KINDS["sms-birthday"], body, None)


def test_email_subject_required_and_max_30_body_max_2000():
    k = svc.KINDS["email-donation"]
    assert svc.validate_template(k, " isi ", " Subjek ") == ("isi", "Subjek")
    with pytest.raises(ValueError, match="Subjek wajib"):
        svc.validate_template(k, "isi", "  ")
    with pytest.raises(ValueError, match="30"):
        svc.validate_template(k, "isi", "s" * 31)
    assert svc.validate_template(k, "b" * 2000, "s" * 30)[1] == "s" * 30
    with pytest.raises(ValueError, match="2000"):
        svc.validate_template(k, "b" * 2001, "s")


# ── Versioning append-only ───────────────────────────────────────────────────

class FakeConn:
    def __init__(self):
        self.executed: list[str] = []

    async def execute(self, sql, *a):
        self.executed.append(sql)


def _install(monkeypatch, current):
    conn = FakeConn()
    calls: list[tuple] = []

    @asynccontextmanager
    async def fake_tx():
        yield conn

    state = {"row": current}

    async def get_active(jenis, *, conn=None, for_update=False):
        return state["row"]

    async def deactivate(jenis, actor, *, conn):
        calls.append(("deactivate", jenis, actor))

    async def next_id(conn):
        return 99

    async def insert(conn, **kw):
        calls.append(("insert", kw))
        state["row"] = {"id": kw["template_id"], "subject": kw["subject"], "body": kw["body"],
                        "updated_by": kw["actor"], "updated_at": "2026-12-04 10:00:00"}

    monkeypatch.setattr(svc, "transaction", fake_tx)
    monkeypatch.setattr(repo, "get_active_template", get_active)
    monkeypatch.setattr(repo, "deactivate_templates", deactivate)
    monkeypatch.setattr(repo, "next_template_id", next_id)
    monkeypatch.setattr(repo, "insert_template", insert)
    return conn, calls


@pytest.mark.asyncio
async def test_update_creates_new_version_and_deactivates_old(monkeypatch):
    old = {"id": 5, "subject": None, "body": "lama", "updated_by": "A", "updated_at": "x"}
    conn, calls = _install(monkeypatch, old)
    out = await svc.update_template(svc.KINDS["sms-donation"], body=" baru ", subject=None, inputer_id="ADM1")
    assert out["changed"] is True
    assert [c[0] for c in calls] == ["deactivate", "insert"]
    assert calls[0] == ("deactivate", "SMS", "ADM1")
    ins = calls[1][1]
    assert ins["jenisbody"] == "SMS" and ins["body"] == "baru" and ins["template_id"] == 99 and ins["actor"] == "ADM1"
    assert out["template"]["id"] == 99
    assert any("pg_advisory_xact_lock" in s for s in conn.executed)


@pytest.mark.asyncio
async def test_update_unchanged_creates_no_version(monkeypatch):
    cur = {"id": 5, "subject": "S", "body": "isi", "updated_by": "A", "updated_at": "x"}
    _, calls = _install(monkeypatch, cur)
    out = await svc.update_template(svc.KINDS["email-donation"], body="isi", subject="S", inputer_id="ADM1")
    assert out["changed"] is False and calls == []


@pytest.mark.asyncio
async def test_update_requires_actor_and_valid_before_db(monkeypatch):
    _, calls = _install(monkeypatch, None)
    with pytest.raises(MissingIdentityError):
        await svc.update_template(svc.KINDS["sms-donation"], body="x", subject=None, inputer_id=" ")
    with pytest.raises(ValueError):
        await svc.update_template(svc.KINDS["sms-donation"], body="x" * 161, subject=None, inputer_id="U")
    assert calls == []


@pytest.mark.asyncio
async def test_get_template_without_active_row(monkeypatch):
    async def none(*a, **k):
        return None
    monkeypatch.setattr(repo, "get_active_template", none)
    out = await svc.get_template(svc.KINDS["email-birthday"])
    assert out["template"] is None and out["max_subject_length"] == 30 and out["max_body_length"] == 2000


# ── Pengirim email: tanpa password ───────────────────────────────────────────

def test_sender_query_never_selects_password():
    sql = repo._SENDER_SQL.lower()
    assert "password" not in sql and "username" not in sql and "host" not in sql


@pytest.mark.asyncio
async def test_get_sender_returns_address_only(monkeypatch):
    async def row():
        return {"email_address": "noreply@example.org", "password": "SECRET", "host": "h"}
    monkeypatch.setattr(repo, "get_active_sender", row)
    out = await svc.get_sender()
    assert out == {"email_address": "noreply@example.org", "configured": True}


# ── SMS Log ──────────────────────────────────────────────────────────────────

def test_mask_phone():
    assert svc.mask_phone("081234567890") == "0812*****890"
    assert svc.mask_phone("1234") == "****"
    assert svc.mask_phone(None) == ""


def test_log_range_validation():
    svc.validate_log_range(D(2026, 1, 1), D(2026, 1, 1))
    with pytest.raises(ValueError, match="awal"):
        svc.validate_log_range(D(2026, 2, 1), D(2026, 1, 1))
    with pytest.raises(ValueError, match="maksimal"):
        svc.validate_log_range(D(2020, 1, 1), D(2026, 1, 1))


@pytest.mark.asyncio
async def test_list_logs_masks_phone_paginates_and_passes_scope(monkeypatch):
    seen = {}

    async def fake(**kw):
        seen.update(kw)
        return [{"log_id": 1, "phone_number": "081234567890", "message": "m"}], 51

    monkeypatch.setattr(repo, "list_sms_logs", fake)
    out = await svc.list_logs(deleted=False, date_from=D(2026, 1, 1), date_to=D(2026, 1, 2),
                              message_type=1, page=2, limit=25, scope_branch="001")
    assert out["rows"][0]["phone_number"] == "0812*****890"
    assert out["pagination"] == {"page": 2, "limit": 25, "total": 51, "total_pages": 3}
    assert seen["scope_branch"] == "001" and seen["deleted"] is False and seen["message_type"] == 1


@pytest.mark.asyncio
async def test_list_logs_rejects_bad_range_before_query(monkeypatch):
    async def boom(**kw):
        raise AssertionError("tidak boleh query")
    monkeypatch.setattr(repo, "list_sms_logs", boom)
    with pytest.raises(ValueError):
        await svc.list_logs(deleted=True, date_from=D(2026, 3, 1), date_to=D(2026, 1, 1),
                            message_type=None, page=1, limit=25, scope_branch=None)


@pytest.mark.asyncio
async def test_repo_log_sql_scope_and_tables(monkeypatch):
    captured = []

    async def one(sql, *a, **k):
        captured.append((sql, a))
        return {"n": 0}

    async def many(sql, *a, **k):
        captured.append((sql, a))
        return []

    monkeypatch.setattr(repo, "fetch_one", one)
    monkeypatch.setattr(repo, "fetch_all", many)
    await repo.list_sms_logs(deleted=True, date_from=D(2026, 1, 1), date_to=D(2026, 1, 2),
                             message_type=None, limit=25, page=1, scope_branch="002")
    count_sql, count_args = captured[0]
    assert "fund.smslogdeleted" in count_sql and "d.branchcode = $3" in count_sql
    assert count_args == (D(2026, 1, 1), D(2026, 1, 2), "002")
    await repo.list_sms_logs(deleted=False, date_from=D(2026, 1, 1), date_to=D(2026, 1, 2),
                             message_type=None, limit=25, page=1, scope_branch=None)
    assert "fund.smslog l" in captured[2][0] and "branchcode" not in captured[2][0]
