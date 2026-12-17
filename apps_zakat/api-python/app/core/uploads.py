"""Helper upload/download file ke disk (reusable: Job Desk Grup 4, dokumen HR Grup 6/8).

Prinsip keamanan (K8, checklist A8/A9/A12):
- ekstensi whitelist + magic bytes (isi file harus cocok dengan ekstensi);
- ukuran dibatasi (stream per-chunk, ditolak begitu melebihi batas);
- nama file di disk DIBANGKITKAN server (uuid) — nama dari client tidak pernah dipakai;
- path download di-`resolve()` lalu wajib `is_relative_to(base)` (anti path traversal/symlink);
- `Content-Disposition` aman (nama download dibangkitkan server, ASCII-only).
"""

from __future__ import annotations

import io
import re
import uuid
import zipfile
from pathlib import Path
from typing import Protocol

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_CHUNK = 64 * 1024

JOBDESK_EXT: frozenset[str] = frozenset({"doc", "docx", "pdf"})
# Grup 8 (Kinerja & Pengembangan): dokumen sasaran/pencapaian, PPK, arsip legal.
HR_DOC_EXT: frozenset[str] = frozenset({"doc", "docx", "xls", "xlsx"})
PDF_EXT: frozenset[str] = frozenset({"pdf"})
EDP_EXT: frozenset[str] = frozenset({"xls", "xlsx"})

_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "doc": (_OLE2,),
    "docx": (b"PK\x03\x04",),
    "xls": (_OLE2,),
    "xlsx": (b"PK\x03\x04",),
    "pdf": (b"%PDF-",),
}
_MEDIA_TYPES = {
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
# Nama file server-generated: 32 hex + ekstensi whitelist.
STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(doc|docx|xls|xlsx|pdf)$")

# Batas anti zip-bomb untuk isi Office OOXML.
ZIP_MAX_ENTRIES = 2000
ZIP_MAX_UNCOMPRESSED = 100 * 1024 * 1024
ZIP_MAX_RATIO = 200  # rasio kompresi per entry (entry >1 MB)
XLSX_PARSE_MAX_ROWS = 5000
XLSX_PARSE_MAX_SHEETS = 20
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
    validate_content: bool = False,
) -> tuple[bytes, str]:
    """Baca upload (stream) → `(isi, ekstensi)`. Gagal → `UploadError`.

    `validate_content=True` menambah validasi struktur Office (zip-bomb/macro) untuk docx/xlsx.
    Default False agar perilaku Job Desk Grup 4 tidak berubah.
    """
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
    if validate_content:
        validate_office_content(bytes(buf), ext)
    return bytes(buf), ext


def detect_excel_format(filename: str | None, data: bytes) -> str:
    """Format Excel sebenarnya dari isi file: 'xlsx' (ZIP/OOXML) atau 'xls' (OLE2/BIFF).

    Ekstensi sering tidak sesuai isi (mis. ekspor bank/HC `.xls` yang sebenarnya xlsx,
    atau sebaliknya) — magic bytes yang menentukan parser. Nama harus tetap .xls/.xlsx.
    """
    ext = file_ext(filename)
    if ext not in ("xls", "xlsx"):
        raise ValueError(f"Format file tidak didukung: .{ext or '?'}. Gunakan .xls atau .xlsx")
    if data.startswith(b"PK\x03\x04"):
        return "xlsx"
    if data.startswith(_OLE2):
        return "xls"
    raise ValueError(
        "Isi file bukan Excel .xls/.xlsx yang valid. Buka di Excel lalu simpan ulang "
        "sebagai Excel Workbook (.xlsx) atau Excel 97-2003 (.xls)."
    )


def validate_office_content(data: bytes, ext: str) -> None:
    """Validasi isi OOXML (xlsx/docx): zip sehat, bukan zip-bomb, tanpa macro, struktur wajib.

    doc/xls (OLE2) dan pdf hanya diperiksa lewat magic bytes (tidak ada parsing di sini).
    """
    if ext not in ("xlsx", "docx"):
        return
    bad = UploadError(415, "UNSUPPORTED_MEDIA_TYPE", "Isi file Office tidak valid atau tidak aman.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError, ValueError):
        raise bad from None
    with zf:
        infos = zf.infolist()
        if not infos or len(infos) > ZIP_MAX_ENTRIES:
            raise bad
        total = 0
        names: list[str] = []
        for info in infos:
            name = info.filename.replace("\\", "/")
            low = name.lower()
            if name.startswith("/") or ".." in name.split("/") or (info.flag_bits & 0x1):
                raise bad
            if "vbaproject" in low or "macrosheets/" in low or low.endswith((".exe", ".dll", ".bat", ".js", ".vbs")):
                raise bad
            total += info.file_size
            if total > ZIP_MAX_UNCOMPRESSED:
                raise bad
            if info.file_size > 1024 * 1024 and info.file_size > ZIP_MAX_RATIO * max(info.compress_size, 1):
                raise bad
            names.append(low)
        if "[content_types].xml" not in names:
            raise bad
        required = "xl/" if ext == "xlsx" else "word/"
        if not any(n.startswith(required) for n in names):
            raise bad
        try:
            ctypes = zf.read("[Content_Types].xml")
        except (KeyError, zipfile.BadZipFile, RuntimeError):
            raise bad from None
        if b"macroenabled" in ctypes.lower() or b"vbaproject" in ctypes.lower():
            raise bad


def parse_xlsx_safely(data: bytes) -> dict[str, int]:
    """Pastikan xlsx bisa dibaca (read_only, data_only: formula TIDAK dieksekusi/dievaluasi).

    Return ringkasan `{sheet_count, row_count}` (nilai sel tidak dikembalikan).
    """
    try:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
    except Exception:  # noqa: BLE001 — pesan internal tidak dibocorkan
        raise UploadError(422, "VALIDATION_ERROR", "File Excel tidak dapat dibaca.") from None
    rows = 0
    try:
        sheets = wb.worksheets[:XLSX_PARSE_MAX_SHEETS]
        for ws in sheets:
            for i, _row in enumerate(ws.iter_rows(values_only=True)):
                if i >= XLSX_PARSE_MAX_ROWS:
                    break
                rows += 1
        return {"sheet_count": len(sheets), "row_count": rows}
    except Exception:  # noqa: BLE001
        raise UploadError(422, "VALIDATION_ERROR", "File Excel tidak dapat dibaca.") from None
    finally:
        wb.close()


def subdir(base_dir: str | Path, name: str) -> Path:
    """Subfolder tetap di bawah base dir (mis. `performance`); `name` = konstanta kode."""
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", name):
        raise UploadError(422, "VALIDATION_ERROR", "Nama subfolder tidak valid.")
    return _base(base_dir) / name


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
