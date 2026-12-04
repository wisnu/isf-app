"""Scoping branch untuk route by-id BFF domain distribution/fundraising/generalaffair (S1).

`branch_scope(request)` (services/session_ctx) → `{"scope_branch": primary}` untuk user
single-branch, `{}` untuk all-access. api-python memfilter dan mengembalikan 404 untuk
data cabang lain.

- GET   : `get_api_python(path, params=branch_scope(request))`
- tulis : `post_api_python(scoped_path(request, path), ...)` — `post_api_python` belum
          menerima `params=`, jadi query di-encode di sini (urlencode, bukan string manual).
"""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import Request

from app.services.session_ctx import branch_scope


def scoped_path(request: Request, path: str) -> str:
    """`path` + `?scope_branch=...` bila user single-branch; `path` apa adanya bila all-access."""
    params = branch_scope(request)
    if not params:
        return path
    sep = '&' if '?' in path else '?'
    return f'{path}{sep}{urlencode(params)}'
