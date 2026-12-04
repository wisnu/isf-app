"""Paritas path BFF wakaf `modules/appadmin/admin.py` → api-python wakaf.

Setiap pemanggilan api-python dari BFF admin (`get_api_python`, `post_api_python`,
`stream_api_python`, `_proxy_and_revoke`) harus mengenai route + method yang di-mount
api-python wakaf (`app.openapi()`). Sebelumnya `/api/appadmin/{branches,users,roles}`
tidak ada di api-python wakaf → semua halaman admin wakaf 404.

Path f-string (`f"/api/appadmin/users/{target_user_id.upper()}"`) dinormalisasi menjadi
template dengan segmen `{*}` lalu dicocokkan dengan path OpenAPI (`{user_id}` → `{*}`).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
BFF_ADMIN = API_DIR.parent / "bff-api" / "app" / "modules" / "appadmin" / "admin.py"

# fungsi proxy → (index argumen path, method default, index argumen method posisional)
PROXY_FUNCS: dict[str, tuple[int, str, int | None]] = {
    "get_api_python": (0, "get", None),
    "stream_api_python": (0, "get", None),
    "post_api_python": (0, "post", None),
    "_proxy_and_revoke": (2, "put", 4),
}


def _template(node: ast.AST, consts: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
            else:
                parts.append("{*}")
        return "".join(parts)
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    return None


def _method(call: ast.Call, default: str, pos_idx: int | None) -> str | None:
    for kw in call.keywords:
        if kw.arg == "method":
            return kw.value.value.lower() if isinstance(kw.value, ast.Constant) else None
    if pos_idx is not None and len(call.args) > pos_idx:
        arg = call.args[pos_idx]
        return arg.value.lower() if isinstance(arg, ast.Constant) else None
    return default


def _bff_calls() -> list[tuple[int, str | None, str | None]]:
    """(lineno, method, path-template) untuk tiap pemanggilan proxy di admin.py."""
    tree = ast.parse(BFF_ADMIN.read_text(), filename=str(BFF_ADMIN))
    calls: list[tuple[int, str | None, str | None]] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.AsyncFunctionDef, ast.FunctionDef)) or fn.name == "_proxy_and_revoke":
            continue
        consts = {
            t.id: n.value.value
            for n in ast.walk(fn)
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
            for t in n.targets
            if isinstance(t, ast.Name)
        }
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name not in PROXY_FUNCS:
                continue
            path_idx, default, pos_method = PROXY_FUNCS[name]
            path = _template(node.args[path_idx], consts) if len(node.args) > path_idx else None
            calls.append((node.lineno, _method(node, default, pos_method), path))
    return calls


def _mounted() -> set[tuple[str, str]]:
    from app.main import app

    spec = app.openapi()
    return {
        (method, re.sub(r"\{[^}]+\}", "{*}", path))
        for path, ops in spec["paths"].items()
        for method in ops
    }


@pytest.mark.skipif(not BFF_ADMIN.is_file(), reason="bff-api wakaf tidak tersedia di mount ini")
def test_every_bff_appadmin_call_targets_mounted_api_python_route():
    mounted = _mounted()
    calls = _bff_calls()
    assert len(calls) >= 20, "pemanggilan api-python di admin.py terlalu sedikit — parser usang?"

    problems: list[str] = []
    hit: set[tuple[str, str]] = set()
    for lineno, method, path in calls:
        where = f"admin.py:{lineno}"
        if path is None or method is None:
            problems.append(f"{where}: path/method bukan literal (tidak bisa diverifikasi)")
        elif (method, path) not in mounted:
            problems.append(f"{where}: {method.upper()} {path} tidak ada di api-python wakaf")
        else:
            hit.add((method, path))

    assert not problems, "Path BFF→api-python appadmin tidak cocok:\n" + "\n".join(problems)
    # Sanity: ketiga modul hasil port benar-benar tercakup.
    for expected in [
        ("get", "/api/appadmin/branches"),
        ("patch", "/api/appadmin/branches/{*}/deactivate"),
        ("post", "/api/appadmin/users"),
        ("put", "/api/appadmin/users/{*}/password"),
        ("put", "/api/appadmin/users/{*}/limits"),
        ("patch", "/api/appadmin/roles/{*}/status"),
        ("get", "/api/appadmin/role-menu-permission/export"),
    ]:
        assert expected in hit, f"{expected} tidak dipanggil BFF — daftar sanity usang?"
