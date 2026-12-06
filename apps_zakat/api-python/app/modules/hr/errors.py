"""Error bisnis domain HR → status & kode JSON standar (`{"error": {...}}`)."""

from __future__ import annotations

import re

from fastapi.responses import JSONResponse

from app.core.uploads import UploadError
from app.shared.response import err

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


class HrError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(message: str) -> HrError:
    return HrError(404, "NOT_FOUND", message)


def conflict(code: str, message: str) -> HrError:
    return HrError(409, code, message)


def invalid(message: str) -> HrError:
    return HrError(422, "VALIDATION_ERROR", message)


def error_response(e: HrError | UploadError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content=err(e.code, e.message))


def norm_id(value: str, label: str = "ID") -> str:
    """ID master (uppercase, A-Z0-9_-, maks 50)."""
    v = (value or "").strip().upper()
    if not ID_RE.fullmatch(v):
        raise invalid(f"{label} hanya boleh huruf, angka, '-' atau '_' (maks 50 karakter).")
    return v
