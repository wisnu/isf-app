"""Paritas path BFF wakaf → report-api wakaf.

Setiap path yang dipanggil BFF wakaf lewat `get_report_api` / `stream_report_api` /
`stream_report_export` (modul yang di-mount di `apps_wakaf/bff-api/app/main.py`) harus
merupakan route GET yang di-mount report-api wakaf (`app.openapi()`). Sebelumnya BFF
memanggil `/api/report/*` & `/api/dashboard/*` sementara report-api melayani
`/api/finance/report/*` & `/api/finance/dashboard/*` → seluruh laporan/dashboard 404.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPORT_API_DIR = Path(__file__).resolve().parents[1]
BFF_DIR = REPORT_API_DIR.parent / "bff-api" / "app"
# Modul BFF yang di-mount di bff-api/app/main.py dan memanggil report-api.
BFF_MODULES = [
    BFF_DIR / "modules" / "finance" / "reports.py",
    BFF_DIR / "modules" / "finance" / "dashboard.py",
]
PROXY_FUNCS = {"get_report_api", "stream_report_api", "stream_report_export"}
# Helper proxy di modul BFF: nama → (indeks argumen path, prefix yang ditambahkan helper).
# Pemanggilan proxy non-literal DI DALAM helper ini sah (path diverifikasi di pemanggil helper).
WRAPPERS: dict[str, tuple[int, str]] = {
    "_proxy_report": (0, ""),
    "_branch_proxy": (1, "/api/finance/dashboard"),
    "_consolidated_proxy": (1, "/api/finance/dashboard"),
}


def _bff_report_calls(path: Path) -> list[tuple[int, str | None]]:
    """(lineno, path literal) untuk setiap pemanggilan proxy report-api; None = bukan literal."""
    tree = ast.parse(path.read_text(), filename=str(path))
    inside_wrapper: set[int] = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name in WRAPPERS:
            inside_wrapper.update(id(n) for n in ast.walk(fn))
    calls: list[tuple[int, str | None]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if name in WRAPPERS:
            idx, prefix = WRAPPERS[name]
        elif name in PROXY_FUNCS:
            idx, prefix = 0, ""
        else:
            continue
        if len(node.args) <= idx:
            continue
        arg = node.args[idx]
        lit = arg.value if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else None
        if lit is None and id(node) in inside_wrapper:
            continue
        calls.append((node.lineno, prefix + lit if lit is not None else None))
    return calls


def _report_api_get_paths() -> set[str]:
    from app.main import app

    spec = app.openapi()
    return {p for p, ops in spec["paths"].items() if "get" in ops}


@pytest.mark.skipif(not BFF_DIR.is_dir(), reason="bff-api wakaf tidak tersedia di mount ini")
def test_every_bff_report_call_targets_mounted_report_api_route():
    mounted = _report_api_get_paths()
    assert mounted, "report-api tidak me-mount route apa pun"

    called: list[str] = []
    problems: list[str] = []
    for mod in BFF_MODULES:
        calls = _bff_report_calls(mod)
        assert calls, f"{mod.name}: tidak ada pemanggilan report-api — daftar BFF_MODULES usang?"
        for lineno, lit in calls:
            where = f"{mod.relative_to(BFF_DIR.parent)}:{lineno}"
            if lit is None:
                problems.append(f"{where}: path bukan string literal (tidak bisa diverifikasi)")
            elif lit not in mounted:
                problems.append(f"{where}: {lit} tidak ada di report-api")
            else:
                called.append(lit)

    assert not problems, "Path BFF→report-api tidak cocok:\n" + "\n".join(problems)
    # Sanity: laporan + export + dashboard benar-benar tercakup.
    assert "/api/finance/report/journal-daily/export.xlsx" in called
    assert "/api/finance/dashboard/summary" in called
    assert "/api/finance/dashboard/finance/kpis" in called  # via _branch_proxy
    assert "/api/finance/dashboard/consolidated/by-branch" in called  # via _consolidated_proxy
    assert "/api/finance/dashboard/branches" in called
