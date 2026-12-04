"""Schema modul Notifikasi (template SMS/Email + SMS Log read-only) — Opsi A, tanpa pengiriman."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TemplateUpdateBody(BaseModel):
    # Batas panjang akhir ditegakkan service sesuai lebar kolom legacy (tanpa ALTER);
    # batas kasar di sini hanya melindungi dari payload raksasa.
    body: str = Field(..., max_length=5000)
    subject: str | None = Field(default=None, max_length=500)
    # Diisi BFF dari session (tidak pernah dari client).
    inputer_id: str | None = None
