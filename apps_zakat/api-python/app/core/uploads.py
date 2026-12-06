"""Helper upload/download file ke disk (reusable: Job Desk Grup 4, dokumen HR Grup 6/8).

Prinsip keamanan (K8, checklist A8/A9/A12):
- ekstensi whitelist + magic bytes (isi file harus cocok dengan ekstensi);
- ukuran dibatasi (stream per-chunk, ditolak begitu melebihi batas);
- nama file di disk DIBANGKITKAN server (uuid) — nama dari client tidak pernah dipakai;
- path download di-`resolve()` lalu wajib `is_relative_to(base)` (anti path traversal/symlink);
- `Content-Disposition` aman (nama download dibangkitkan server, ASCII-only).
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Protocol

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_CHUNK = 64 * 1024

JOBDESK_EXT: frozenset[str] = frozenset({"doc", "docx", "pdf"})

_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "docx": (b"PK\x03\x04",),
    "pdf": (b"%PDF-",),
}
_MEDIA_TYPES = {
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
# Nama file server-generated: 32 hex + ekstensi whitelist.
STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(doc|docx|pdf)$")
_SAFE_DOWNLOAD_RE = re.compile(r"[^A-Za-z0-9._-]+")


class UploadError(Exception):
    """Error upload/download yang pesannya aman dikirim ke client."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class _Readable(Protocol):
    filename: str | None

    async def read(self, size: int = -1) -> bytes: ...


def file_ext(filename: str | None) -> str:
    name = (filename or "").strip()
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


async def read_upload(
    file: _Readable,
    *,
    allowed_ext: frozenset[str] | set[str] = JOBDESK_EXT,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> tuple[bytes, str]:
    """Baca upload (stream) → `(isi, ekstensi)`. Gagal → `UploadError`."""
    ext = file_ext(file.filename)
    if ext not in allowed_ext:
        daftar = ", ".join(f".{e}" for e in sorted(allowed_ext))
        raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", f"Format file tidak didukung. Hanya {daftar} yang diterima.")
    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise UploadError(
                413, "PAYLOAD_TOO_LARGE", f"Ukuran file melebihi batas {max_bytes // (1024 * 1024) or 1} MB."
            )
    if not buf:
        raise UploadError(422, "VALIDATION_ERROR", "File kosong.")
    signatures = _SIGNATURES.get(ext, ())
    if not signatures or not any(bytes(buf[: len(s)]) == s for s in signatures):
        raise UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Isi file tidak sesuai dengan ekstensinya.")
    return bytes(buf), ext


def _base(base_dir: str | Path) -> Path:
    if not str(base_dir).strip():
        raise UploadError(503, "STORAGE_UNAVAILABLE", "Penyimpanan file belum dikonfigurasi.")
    return Path(base_dir).resolve()


def save_file(base_dir: str | Path, data: bytes, ext: str) -> str:
    """Tulis `data` ke `base_dir` dengan nama uuid; return nama file tersimpan."""
    base = _base(base_dir)
    name = f"{uuid.uuid4().hex}.{ext}"
    if not STORED_NAME_RE.fullmatch(name):
        raise UploadError(422, "VALIDATION_ERROR", "Ekstensi file tidak valid.")
    try:
        base.mkdir(parents=True, exist_ok=True)
        target = (base / name).resolve()
        if not target.is_relative_to(base):
            raise UploadError(422, "VALIDATION_ERROR", "Path file tidak valid.")
        target.write_bytes(data)
    except OSError:
        raise UploadError(503, "STORAGE_UNAVAILABLE", "Penyimpanan file tidak tersedia.") from None
    return name


def resolve_stored(base_dir: str | Path, stored_name: str | None) -> Path:
    """Path file tersimpan yang AMAN dibaca; jika tidak sah/tak ada → 404."""
    not_found = UploadError(404, "NOT_FOUND", "File tidak ditemukan.")
    name = (stored_name or "").strip()
    if not STORED_NAME_RE.fullmatch(name):
        raise not_found
    base = _base(base_dir)
    target = (base / name).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        raise not_found
    return target


def delete_stored(base_dir: str | Path, stored_name: str | None) -> None:
    """Hapus file tersimpan (best-effort, tidak pernah keluar dari base_dir)."""
    try:
        path = resolve_stored(base_dir, stored_name)
        path.unlink(missing_ok=True)
    except (UploadError, OSError):
        pass


def media_type_for(stored_name: str) -> str:
    return _MEDIA_TYPES.get(file_ext(stored_name), "application/octet-stream")


def download_headers(download_stem: str, stored_name: str) -> dict[str, str]:
    """Header download aman: nama dibangkitkan dari `download_stem` (disanitasi)."""
    stem = _SAFE_DOWNLOAD_RE.sub("_", download_stem).strip("._") or "jobdesk"
    filename = f"{stem[:80]}.{file_ext(stored_name)}"
    return {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
    }
