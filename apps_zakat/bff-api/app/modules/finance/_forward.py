"""Forward request by-id finance ke api-python dengan scope branch (S1).

Route by-id (GET/PUT/PATCH/DELETE `/{id}` dan POST `.../{id}/...`) WAJIB
meneruskan `branch_scope(request)` sebagai query param: user single-branch →
`scope_branch=<primary_branch>` (api-python memfilter; cabang lain = 404),
all-access → tanpa filter. Helper ini dipakai untuk method dengan body karena
`proxy.post_api_python` belum menerima `params`.
"""

from __future__ import annotations

from typing import Any

import httpx
from app.services.proxy import internal_client  # S7: header X-Internal-Token
from fastapi import Request
from fastapi.responses import JSONResponse

from app.services.session_ctx import branch_scope
from app.shared.config import settings
from app.shared.request_id import forward_headers


def scoped_params(request: Request, **params: Any) -> dict:
    """`branch_scope(request)` + params lain (nilai None dibuang)."""
    return {**branch_scope(request), **{k: v for k, v in params.items() if v is not None}}


async def forward_scoped(
    request: Request,
    method: str,
    path: str,
    *,
    json: Any = None,
    params: dict | None = None,
    timeout: float = 30.0,
) -> JSONResponse:
    """Kirim `method path` ke api-python dengan scope branch + `params`, teruskan respons apa adanya."""
    query = scoped_params(request, **(params or {}))
    async with internal_client(timeout=timeout) as client:
        resp = await client.request(
            method, f"{settings.api_python_base_url}{path}", json=json, params=query,
            headers=forward_headers(),
        )
    return JSONResponse(status_code=resp.status_code, content=resp.json())
