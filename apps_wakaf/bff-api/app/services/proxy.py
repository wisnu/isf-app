import httpx
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from app.shared.config import settings
from app.shared.request_id import forward_headers
from app.shared.response import err

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_EXPORT_TIMEOUT = 60.0


async def get_api_python(path: str, params: dict | None = None) -> httpx.Response:
    url = f"{settings.api_python_base_url}{path}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        return await client.get(url, params=params, headers=forward_headers())


async def get_report_api(path: str, params: dict | None = None) -> httpx.Response:
    """GET ke report-api (dashboard + report). Timeout sedikit lebih longgar
    karena query agregasi/reporting lebih berat dari CRUD."""
    url = f"{settings.report_api_base_url}{path}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        return await client.get(url, params=params, headers=forward_headers())


async def stream_report_api(path: str, params: dict | None = None) -> httpx.Response:
    """GET biner ke report-api (mis. export .xlsx). Timeout lebih longgar untuk
    generate file. Caller meneruskan content + headers (Content-Type/Disposition)."""
    url = f"{settings.report_api_base_url}{path}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        return await client.get(url, params=params, headers=forward_headers())


async def stream_report_export(
    path: str,
    params: dict | None = None,
    *,
    default_disposition: str = 'attachment; filename="export.xlsx"',
    media_type: str = XLSX_MIME,
) -> Response:
    """Proxy export biner (xlsx) dari report-api secara streaming.

    Body diteruskan chunk-per-chunk (`StreamingResponse`) tanpa dimuat penuh ke memori
    BFF. Status != 200 → body error JSON report-api diteruskan apa adanya (mis. 422
    REPORT_TOO_LARGE / 503); body non-JSON → envelope `UPSTREAM_ERROR`."""
    url = f"{settings.report_api_base_url}{path}"
    client = httpx.AsyncClient(timeout=_EXPORT_TIMEOUT)
    try:
        upstream = await client.send(client.build_request("GET", url, params=params, headers=forward_headers()), stream=True)
    except BaseException:
        await client.aclose()
        raise

    async def _close() -> None:
        await upstream.aclose()
        await client.aclose()

    if upstream.status_code != 200:
        try:
            await upstream.aread()
            try:
                content = upstream.json()
            except ValueError:
                content = err("UPSTREAM_ERROR", "Gagal membuat file export.")
        finally:
            await _close()
        return JSONResponse(status_code=upstream.status_code, content=content)

    async def _body():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await _close()

    return StreamingResponse(
        _body(),
        media_type=media_type,
        headers={"Content-Disposition": upstream.headers.get("content-disposition", default_disposition)},
        background=BackgroundTask(_close),
    )


async def post_api_python(
    path: str,
    *,
    json_body: dict,
    method: str = "POST",
    params: dict | None = None,
) -> httpx.Response:
    """HTTP request dengan body JSON ke api-python. Default POST,
    override method untuk PUT/PATCH.

    Query string (mis. `scope_branch`) lewat `params=` (di-encode httpx) —
    jangan disusun manual ke `path`."""
    url = f"{settings.api_python_base_url}{path}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        return await client.request(
            method, url, json=json_body, params=params, headers=forward_headers()
        )


async def stream_api_python(path: str, params: dict | None = None) -> httpx.Response:
    """GET biner ke api-python (mis. export .xlsx). Timeout lebih longgar untuk generate file."""
    url = f"{settings.api_python_base_url}{path}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        return await client.get(url, params=params, headers=forward_headers())


async def post_multipart_api_python(
    path: str,
    *,
    data: dict,
    file_content: bytes,
    file_field: str = 'file',
    filename: str = 'upload',
    content_type: str = 'application/octet-stream',
    params: dict | None = None,
) -> httpx.Response:
    """POST multipart/form-data ke api-python (untuk upload file).

    Query string WAJIB lewat `params=` (di-encode httpx) — jangan disusun manual
    ke `path`."""
    url = f"{settings.api_python_base_url}{path}"
    files = {file_field: (filename, file_content, content_type)}
    async with httpx.AsyncClient(timeout=30.0) as client:
        return await client.post(
            url, data=data, files=files, params=params, headers=forward_headers()
        )
