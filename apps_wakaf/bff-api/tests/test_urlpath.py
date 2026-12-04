import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.shared.urlpath import seg


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("ABC-01", "ABC-01"),
        ("a/b", "a%2Fb"),
        ("..", "%2E%2E"),
        (".", "%2E"),
        ("../x", "..%2Fx"),
        ("x?y#z", "x%3Fy%23z"),
        ("a b", "a%20b"),
        ("é中", "%C3%A9%E4%B8%AD"),
        (123, "123"),
    ],
)
def test_seg_encodes_unsafe_chars(raw, expected):
    assert seg(raw) == expected


def test_seg_never_emits_separators():
    for raw in ("a/b", "..", "x?y#z", "%2e%2e", "a\\b"):
        out = seg(raw)
        assert "/" not in out and "?" not in out and "#" not in out
        assert out not in ("..", ".")


def test_branch_code_pattern_rejects_unsafe():
    from app.modules.appadmin import admin

    app = FastAPI()
    app.include_router(admin.router)
    # Netralkan dependency auth (require_menu) agar yang diuji hanya validasi path param.
    for route in admin.router.routes:
        for dep in route.dependant.dependencies:
            app.dependency_overrides[dep.call] = lambda: "TESTER"
    client = TestClient(app)
    for bad in ("AB%3Fx", "AB%23x", "A" * 11, "a%20b"):
        assert client.get(f"/api/appadmin/branches/{bad}").status_code == 422
