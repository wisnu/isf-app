"""Paritas path BFF zakat (modul finance) → api-python zakat.

Setiap pemanggilan api-python dari `apps_zakat/bff-api/app/modules/finance/*.py`
(`get_api_python`, `post_api_python`, `forward_scoped`, `stream_api_python`,
`post_multipart_api_python`, atau `client.<method>(f"{settings.api_python_base_url}...")`)
harus menunjuk route yang di-mount api-python (`app.openapi()`) dengan method yang sama.

Path dibandingkan persis (termasuk garis miring penutup): FastAPI menjawab path yang
beda slash dengan redirect 307 yang tidak diikuti httpx → BFF meneruskan 307/404.
Sebelumnya banyak path usang sisa refactor penamaan (mis. `/api/transaction/amil-income`,
`/api/budget/parameter/...`, `/api/petty-cash/accounts`) → 404 di api-python.

Selain itu, setiap handler router `app/modules/finance/transaction/**` hanya boleh
memanggil fungsi `service.*` yang benar-benar ada (dulu fund-collection/fund-distribution
memanggil `service.get_fund_*` yang tidak ada → 500).
"""
from __future__ import annotations

import ast
import importlib
import re
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
BFF_FINANCE_DIR = API_DIR.parent / "bff-api" / "app" / "modules" / "finance"
TX_ROUTER_DIR = API_DIR / "app" / "modules" / "finance" / "transaction"

_HTTP = {"get", "post", "put", "patch", "delete"}
# Helper BFF bertanda tangan (request, METHOD, path, ...) — diperiksa di titik panggilnya.
_FORWARD_HELPERS = {"forward_scoped", "_forward_receivable_write"}
# Mismatch yang DIKETAHUI dan butuh keputusan/kerja di luar penyelarasan path. Bila sudah
# diperbaiki, hapus dari sini (test gagal bila entri tidak lagi dipanggil BFF).
KNOWN_MISMATCH: dict[tuple[str, str], str] = {
    ("POST", "/api/authorization/save-and-submit/"): (
        "budget.py import: BFF mengirim multipart Excel + entity_type `budget_import` yang tidak "
        "terdaftar; api-python hanya punya POST /api/finance/budget/import (JSON baris hasil "
        "parse) dan save-and-submit JSON. Parser Excel anggaran belum ada."
    ),
}
_PROXY_METHOD = {
    "get_api_python": "GET",
    "stream_api_python": "GET",
    "post_multipart_api_python": "POST",
}


def _render(node: ast.AST, consts: dict[str, str], local: dict[str, str]) -> str | None:
    """Path literal/f-string → template dengan placeholder `{}`; None = tidak bisa diverifikasi."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return local.get(node.id, consts.get(node.id))
    if isinstance(node, ast.JoinedStr):
        out = ""
        for part in node.values:
            if isinstance(part, ast.Constant):
                out += str(part.value)
                continue
            inner = part.value  # FormattedValue
            if isinstance(inner, ast.Attribute) and inner.attr == "api_python_base_url":
                continue
            if isinstance(inner, ast.Name) and (inner.id in consts or inner.id in local):
                out += local.get(inner.id, consts.get(inner.id))
            else:
                out += "{}"
        return out
    return None


def _is_api_python_url(node: ast.AST) -> bool:
    return isinstance(node, ast.JoinedStr) and any(
        isinstance(p, ast.FormattedValue)
        and isinstance(p.value, ast.Attribute)
        and p.value.attr == "api_python_base_url"
        for p in node.values
    )


def _is_param_path(node: ast.AST, fn_params: set[str]) -> bool:
    """`path` atau f"{settings.api_python_base_url}{path}" dengan `path` = parameter fungsi."""
    if isinstance(node, ast.Name):
        return node.id in fn_params
    if isinstance(node, ast.JoinedStr):
        rest = [p for p in node.values
                if not (isinstance(p, ast.FormattedValue) and isinstance(p.value, ast.Attribute)
                        and p.value.attr == "api_python_base_url")]
        return len(rest) == 1 and isinstance(rest[0], ast.FormattedValue) \
            and isinstance(rest[0].value, ast.Name) and rest[0].value.id in fn_params
    return False


def _calls_in(path: Path) -> list[tuple[int, str, str | None]]:
    """(lineno, METHOD, path template) untuk setiap panggilan api-python di modul BFF."""
    tree = ast.parse(path.read_text(), filename=str(path))
    # Konstanta modul dibaca di dalam fungsi SAAT RUNTIME → yang berlaku adalah assignment
    # terakhir di file (transaction.py menggabungkan beberapa router; dulu `_BASE`
    # amil-income tertimpa `_BASE` amil-expense). Jadi: nilai terakhir menang.
    consts: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Constant) \
                and isinstance(stmt.value.value, str):
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    consts[t.id] = stmt.value.value
    calls: list[tuple[int, str, str | None]] = []
    for stmt in tree.body:
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        local: dict[str, str] = {}
        fn_params = {a.arg for a in stmt.args.args + stmt.args.kwonlyargs}
        for node in ast.walk(stmt):
            if isinstance(node, ast.Assign) and _is_api_python_url(node.value):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        local[t.id] = _render(node.value, consts, {})
                        if _is_param_path(node.value, fn_params):
                            fn_params.add(t.id)  # url = f"{base}{path}" di helper generik
        for node in ast.walk(stmt):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            method: str | None = None
            target: ast.AST | None = None
            if name in _PROXY_METHOD and node.args:
                method, target = _PROXY_METHOD[name], node.args[0]
            elif name == "post_api_python" and node.args:
                kw = {k.arg: k.value for k in node.keywords}
                m = kw.get("method")
                method = m.value.upper() if isinstance(m, ast.Constant) else ("POST" if m is None else None)
                target = node.args[0]
            elif name in _FORWARD_HELPERS and len(node.args) >= 3:
                m = node.args[1]
                method = m.value.upper() if isinstance(m, ast.Constant) else None
                target = node.args[2]
            elif isinstance(node.func, ast.Attribute) and name in _HTTP and node.args:
                arg = node.args[0]
                if (isinstance(arg, ast.Name) and arg.id in local) or _is_api_python_url(arg):
                    method, target = name.upper(), arg
            elif isinstance(node.func, ast.Attribute) and name == "request" and len(node.args) >= 2:
                arg = node.args[1]
                if (isinstance(arg, ast.Name) and arg.id in local) or _is_api_python_url(arg):
                    m = node.args[0]
                    method = m.value.upper() if isinstance(m, ast.Constant) else None
                    target = arg
            if target is None:
                continue
            if _is_param_path(target, fn_params):
                continue  # helper generik (path = parameter); dicek di pemanggilnya
            rendered = _render(target, consts, local)
            calls.append((node.lineno, method or "?", rendered))
    return calls


def _norm(p: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", p)


def _mounted() -> set[tuple[str, str]]:
    from app.main import app

    spec = app.openapi()
    return {(m.upper(), _norm(p)) for p, ops in spec["paths"].items() for m in ops}


@pytest.mark.skipif(not BFF_FINANCE_DIR.is_dir(), reason="bff-api zakat tidak tersedia di mount ini")
def test_every_bff_finance_call_targets_mounted_api_python_route():
    mounted = _mounted()
    problems: list[str] = []
    known_seen: set[tuple[str, str]] = set()
    checked = 0
    for mod in sorted(BFF_FINANCE_DIR.glob("*.py")):
        for lineno, method, path in _calls_in(mod):
            where = f"bff-api/app/modules/finance/{mod.name}:{lineno}"
            if path is None or method == "?":
                problems.append(f"{where}: path/method bukan literal (tidak bisa diverifikasi)")
                continue
            checked += 1
            if (method, path) in KNOWN_MISMATCH:
                known_seen.add((method, path))
                continue
            if (method, _norm(path)) not in mounted:
                problems.append(f"{where}: {method} {path} tidak ada di api-python")
    assert not problems, "Path BFF finance → api-python tidak cocok:\n" + "\n".join(problems)
    stale = set(KNOWN_MISMATCH) - known_seen
    assert not stale, f"KNOWN_MISMATCH usang (tidak lagi dipanggil BFF), hapus: {stale}"
    # Sanity: ekstraktor benar-benar menemukan panggilan (bukan lulus karena kosong).
    assert checked > 100


def test_bff_finance_parity_extractor_sees_known_calls():
    """Ekstraktor mengenali semua pola panggilan (konstanta `_BASE`, url f-string, forward_scoped)."""
    if not BFF_FINANCE_DIR.is_dir():
        pytest.skip("bff-api zakat tidak tersedia di mount ini")
    calls = {(m, p) for mod in BFF_FINANCE_DIR.glob("*.py") for _, m, p in _calls_in(mod)}
    assert ("GET", "/api/finance/transaction/amil-income") in calls
    assert ("POST", "/api/finance/transaction/amil-expense/save-and-submit") in calls
    assert ("POST", "/api/transaction/cash-advance") in calls
    assert ("POST", "/api/finance/inquiry/transaction-history/transactions/{}/delete") in calls
    assert ("PUT", "/api/transaction/receivable/{}") in calls  # via _forward_receivable_write


def _service_refs(router: Path) -> list[tuple[int, str, str]]:
    """(lineno, alias modul service, atribut) untuk `service.<fn>` / `<alias>.<fn>` di router."""
    tree = ast.parse(router.read_text(), filename=str(router))
    aliases: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == "service" or a.name.endswith("service"):
                    mod = node.module or ""
                    if node.level:  # from . import service
                        pkg = ".".join(router.relative_to(API_DIR).with_suffix("").parts[:-1])
                        base = pkg if not mod else f"{pkg}.{mod}"
                        aliases[a.asname or a.name] = f"{base}.{a.name}"
                    else:
                        aliases[a.asname or a.name] = f"{mod}.{a.name}" if mod else a.name
    refs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id in aliases:
            refs.append((node.lineno, aliases[node.value.id], node.attr))
    return refs


def test_finance_transaction_routers_only_call_existing_service_functions():
    problems = []
    routers = sorted(TX_ROUTER_DIR.glob("*/router.py"))
    assert routers
    for router in routers:
        for lineno, modname, attr in _service_refs(router):
            mod = importlib.import_module(modname)
            if not hasattr(mod, attr):
                problems.append(f"{router.relative_to(API_DIR)}:{lineno}: {modname}.{attr} tidak ada")
    assert not problems, "Router memanggil fungsi service yang tidak ada (→ 500):\n" + "\n".join(problems)
