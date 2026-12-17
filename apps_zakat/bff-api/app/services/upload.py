"""Helper baca file upload dengan batas ukuran + validasi tipe (S5).

Pemakaian di route:

    data = await read_upload(file, allowed_ext=EXCEL_EXT)

Gagal → raise `AppHTTPError` (envelope `{"error": ...}`) yang ditangani handler global:
- 413 `PAYLOAD_TOO_LARGE`   — ukuran melebihi `settings.upload_max_bytes` (env `UPLOAD_MAX_BYTES`)
- 415 `UNSUPPORTED_MEDIA_TYPE` — ekstensi / MIME / signature file tidak sesuai
- 422 `VALIDATION_ERROR`    — file kosong

File dibaca bertahap (chunk) sehingga file raksasa tidak dimuat penuh ke memori sebelum ditolak.
"""
from __future__ import annotations

from fastapi import UploadFile

from app.services.auth import AppHTTPError
from app.shared.config import settings
from app.shared.response import err

_CHUNK = 64 * 1024

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
XLS_MIME = "application/vnd.ms-excel"

# Ekstensi Excel yang diterima endpoint upload keuangan.
EXCEL_EXT: frozenset[str] = frozenset({"xlsx", "xls"})

# Ekstensi Job Desk HR (Grup 4, K8) — batas ukuran 10 MB (`JOBDESK_MAX_BYTES`).
JOBDESK_EXT: frozenset[str] = frozenset({"doc", "docx", "pdf"})
JOBDESK_MAX_BYTES = 10 * 1024 * 1024

# Dokumen kinerja HR (Grup 8): target/pencapaian (doc/docx/xls/xlsx), legal (pdf), EDP (xls/xlsx).
HR_DOC_EXT: frozenset[str] = frozenset({"doc", "docx", "xls", "xlsx"})
PDF_EXT: frozenset[str] = frozenset({"pdf"})
EDP_EXT: frozenset[str] = frozenset({"xls", "xlsx"})

# Foto karyawan HR (profil/tanda tangan/paraf) — JPEG/PNG, maks 2 MB.
PHOTO_EXT: frozenset[str] = frozenset({"jpg", "jpeg", "png"})
PHOTO_MAX_BYTES = 2 * 1024 * 1024

# MIME yang dianggap sah per ekstensi. Browser/OS sering mengirim octet-stream atau
# kosong untuk file Excel, jadi itu diterima — signature file tetap dicek.
_GENERIC_MIME = {"", "application/octet-stream", "binary/octet-stream"}
_MIME_BY_EXT: dict[str, set[str]] = {
    "xlsx": {XLSX_MIME, "application/zip", "application/x-zip-compressed"} | _GENERIC_MIME,
    "xls": {XLS_MIME, "application/msexcel", "application/x-msexcel", "application/x-excel",
            "application/x-ms-excel"} | _GENERIC_MIME,
    "doc": {"application/msword", "application/x-msword"} | _GENERIC_MIME,
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             "application/zip", "application/x-zip-compressed"} | _GENERIC_MIME,
    "pdf": {"application/pdf", "application/x-pdf"} | _GENERIC_MIME,
    "jpg": {"image/jpeg", "image/pjpeg"} | _GENERIC_MIME,
    "jpeg": {"image/jpeg", "image/pjpeg"} | _GENERIC_MIME,
    "png": {"image/png"} | _GENERIC_MIME,
    "csv": {"text/csv", "text/plain", "application/csv", "application/vnd.ms-excel"} | _GENERIC_MIME,
}

# Magic bytes: xlsx = ZIP (PK\x03\x04), xls = OLE2 compound file.
_EXCEL_SIGNATURES: tuple[bytes, ...] = (b"PK\x03\x04", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
_SIGNATURE_BY_EXT: dict[str, tuple[bytes, ...]] = {
    "xlsx": (b"PK\x03\x04",),
    "xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "docx": (b"PK\x03\x04",),
    "pdf": (b"%PDF-",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
}


def _ext(filename: str | None) -> str:
    name = (filename or "").strip()
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _unsupported(allowed_ext: frozenset[str] | set[str]) -> AppHTTPError:
    daftar = ", ".join(f".{e}" for e in sorted(allowed_ext))
    return AppHTTPError(
        status_code=415,
        content=err("UNSUPPORTED_MEDIA_TYPE", f"Format file tidak didukung. Hanya {daftar} yang diterima."),
    )


async def read_upload(
    file: UploadFile,
    *,
    allowed_ext: frozenset[str] | set[str] = EXCEL_EXT,
    max_bytes: int | None = None,
    excel_any_format: bool = False,
) -> bytes:
    """Baca isi `file` dengan batas `max_bytes` (default `settings.upload_max_bytes`).

    `excel_any_format=True`: file .xls/.xlsx boleh berisi format Excel yang mana pun
    (ekspor bank/HC sering salah ekstensi). HANYA untuk endpoint yang sekadar mem-parse
    isi (api-python memilih parser dari magic bytes) — jangan untuk upload yang disimpan,
    karena pemeriksaan isi OOXML (macro/zip-bomb) di hilir bergantung pada ekstensi.
    """
    limit = settings.upload_max_bytes if max_bytes is None else max_bytes

    ext = _ext(file.filename)
    if ext not in allowed_ext:
        raise _unsupported(allowed_ext)
    mime = (file.content_type or "").split(";", 1)[0].strip().lower()
    if mime not in _MIME_BY_EXT.get(ext, _GENERIC_MIME | {mime}):
        raise _unsupported(allowed_ext)

    too_large = AppHTTPError(
        status_code=413,
        content=err(
            "PAYLOAD_TOO_LARGE",
            f"Ukuran file melebihi batas {limit // (1024 * 1024) or 1} MB.",
            details={"max_bytes": limit},
        ),
    )
    # Starlette mengisi `size` saat parsing multipart — tolak cepat bila sudah diketahui.
    if file.size is not None and file.size > limit:
        raise too_large

    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > limit:
            raise too_large

    if not buf:
        raise AppHTTPError(status_code=422, content=err("VALIDATION_ERROR", "File kosong."))

    signatures = _SIGNATURE_BY_EXT.get(ext)
    if excel_any_format and ext in ("xls", "xlsx"):
        signatures = _EXCEL_SIGNATURES
    if signatures and not any(bytes(buf[: len(s)]) == s for s in signatures):
        raise _unsupported(allowed_ext)
    return bytes(buf)
