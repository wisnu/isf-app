"""S11: /docs, /redoc, /openapi.json mati bila APP_ENV=production."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app, docs_kwargs


def test_docs_kwargs_production_disables_all():
    assert docs_kwargs("production") == {"docs_url": None, "redoc_url": None, "openapi_url": None}


def test_docs_kwargs_other_envs_keep_defaults():
    assert docs_kwargs("development") == {}
    assert docs_kwargs("test") == {}


def test_production_app_serves_no_docs_but_schema_still_generatable():
    prod = FastAPI(**docs_kwargs("production"))

    @prod.get("/x")
    def _x() -> dict:
        return {}

    c = TestClient(prod)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404
    assert "/x" in prod.openapi()["paths"]


def test_module_app_uses_docs_kwargs():
    # Default env test/dev → docs aktif.
    assert app.openapi_url == "/openapi.json"
