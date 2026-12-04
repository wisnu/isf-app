"""Service Notifikasi — Opsi A (K4): pengaturan template + SMS Log read-only.

TIDAK ada pengiriman SMS/email, generator, worker, provider, atau scheduler di modul ini.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass

from app.modules.fundraising.notification import repo
from app.shared.actor import require_actor
from app.shared.db import transaction

# Lebar kolom legacy (fund.emailbody) — TANPA ALTER, ditegakkan di service.
SUBJECT_MAX = 30
BODY_MAX = 2000
SMS_MAX = 160
MAX_LOG_RANGE_DAYS = 366
_TEMPLATE_LOCK_KEY = "fund.emailbody.template"


@dataclass(frozen=True)
class TemplateKind:
    key: str
    jenisbody: str  # discriminator fund.emailbody.jenisbody (JANGAN diubah)
    channel: str  # 'sms' | 'email'
    label: str
    placeholders: tuple[str, ...]  # informasi saja (render dilakukan generator legacy)

    @property
    def body_max(self) -> int:
        return SMS_MAX if self.channel == "sms" else BODY_MAX

    @property
    def subject_max(self) -> int:
        return SUBJECT_MAX if self.channel == "email" else 0


KINDS: dict[str, TemplateKind] = {
    "sms-donation": TemplateKind("sms-donation", "SMS", "sms", "Pesan SMS Notifikasi", ("[NOMINAL]", "[PERIODE]", "[NAMA]")),
    "sms-birthday": TemplateKind("sms-birthday", "SMSMILAD", "sms", "Pesan SMS Ulang Tahun", ("[NAMA]",)),
    "email-donation": TemplateKind("email-donation", "Email", "email", "Pesan Email Notifikasi", ("[NOMINAL]", "[PERIODE]")),
    "email-birthday": TemplateKind("email-birthday", "EmailMilad", "email", "Pesan Email Ulang Tahun", ()),
}


def get_kind(kind: str) -> TemplateKind | None:
    return KINDS.get(kind)


def validate_template(kind: TemplateKind, body: str | None, subject: str | None) -> tuple[str, str | None]:
    """Validasi + normalisasi (strip). `ValueError` (pesan Indonesia) bila tidak valid."""
    body_clean = (body or "").strip()
    if not body_clean:
        raise ValueError("Isi pesan wajib diisi")
    if len(body_clean) > kind.body_max:
        raise ValueError(f"Isi pesan tidak boleh lebih dari {kind.body_max} karakter")
    if kind.channel == "email":
        subject_clean = (subject or "").strip()
        if not subject_clean:
            raise ValueError("Subjek wajib diisi")
        if len(subject_clean) > SUBJECT_MAX:
            raise ValueError(f"Subjek tidak boleh lebih dari {SUBJECT_MAX} karakter")
        return body_clean, subject_clean
    return body_clean, None  # SMS tidak punya subjek


def _template_payload(kind: TemplateKind, row: dict | None) -> dict:
    return {
        "kind": kind.key,
        "label": kind.label,
        "channel": kind.channel,
        "max_body_length": kind.body_max,
        "max_subject_length": kind.subject_max,
        "placeholders": list(kind.placeholders),
        "template": (
            None
            if row is None
            else {
                "id": row["id"],
                "subject": row["subject"],
                "body": row["body"],
                "updated_by": row["updated_by"],
                "updated_at": row["updated_at"],
            }
        ),
    }


async def get_template(kind: TemplateKind) -> dict:
    return _template_payload(kind, await repo.get_active_template(kind.jenisbody))


async def update_template(
    kind: TemplateKind, *, body: str | None, subject: str | None, inputer_id: str | None
) -> dict:
    """Versioning append-only (legacy): nonaktifkan versi lama, INSERT versi baru aktif.

    Isi tidak berubah → tidak membuat versi baru (`changed=False`).
    """
    actor = require_actor(inputer_id, "inputer_id")
    body_clean, subject_clean = validate_template(kind, body, subject)

    async with transaction() as conn:
        # Satu lock untuk semua jenis: serialisasi penomoran ID emailbody (id_gen).
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", _TEMPLATE_LOCK_KEY)
        current = await repo.get_active_template(kind.jenisbody, conn=conn, for_update=True)
        if current and current["body"] == body_clean and (current["subject"] or None) == subject_clean:
            payload = _template_payload(kind, current)
            payload["changed"] = False
            return payload
        await repo.deactivate_templates(kind.jenisbody, actor, conn=conn)
        new_id = await repo.next_template_id(conn)
        await repo.insert_template(
            conn, template_id=new_id, jenisbody=kind.jenisbody, subject=subject_clean, body=body_clean, actor=actor
        )
        row = await repo.get_active_template(kind.jenisbody, conn=conn)
    payload = _template_payload(kind, row)
    payload["changed"] = True
    return payload


async def get_sender() -> dict:
    """Pengirim email: HANYA alamat pengirim. Password/host/username tidak pernah dibaca atau dikembalikan."""
    row = await repo.get_active_sender()
    return {"email_address": (row or {}).get("email_address") or None, "configured": bool(row and row.get("email_address"))}


def mask_phone(phone: str | None) -> str:
    """`081234567890` → `0812*****890` (PII): 4 digit awal + 3 akhir; nomor pendek ditutup penuh."""
    p = (phone or "").strip()
    if not p:
        return ""
    if len(p) < 8:
        return "*" * len(p)
    return f"{p[:4]}{'*' * (len(p) - 7)}{p[-3:]}"


def validate_log_range(date_from: datetime.date, date_to: datetime.date) -> None:
    if date_from > date_to:
        raise ValueError("Tanggal awal tidak boleh lebih besar dari tanggal akhir")
    if (date_to - date_from).days >= MAX_LOG_RANGE_DAYS:
        raise ValueError(f"Rentang tanggal maksimal {MAX_LOG_RANGE_DAYS} hari")


async def list_logs(
    *,
    deleted: bool,
    date_from: datetime.date,
    date_to: datetime.date,
    message_type: int | None,
    page: int,
    limit: int,
    scope_branch: str | None,
) -> dict:
    validate_log_range(date_from, date_to)
    rows, total = await repo.list_sms_logs(
        deleted=deleted,
        date_from=date_from,
        date_to=date_to,
        message_type=message_type,
        limit=limit,
        page=page,
        scope_branch=scope_branch,
    )
    for r in rows:
        r["phone_number"] = mask_phone(r.get("phone_number"))
    total_pages = max(1, -(-total // limit))
    return {
        "rows": rows,
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": total_pages},
    }
