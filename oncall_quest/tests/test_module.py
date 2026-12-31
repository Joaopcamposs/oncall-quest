"""Registro na shell: o jogo em `/quest` e os endereços publicados na raiz continuam valendo."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from oncall_quest.backend import module
from oncall_quest.backend.main import create_app
from oncall_quest.backend.settings import Settings

HTML = {"Accept": "text/html"}


@pytest.fixture
def site(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Aplicação externa com o módulo registrado, como na shell."""
    monkeypatch.setattr(module, "create_app", lambda: create_app(settings))
    app = FastAPI(docs_url=None, openapi_url=None)
    module.register(app)
    yield TestClient(app, follow_redirects=False)


def test_published_api_answers_without_redirect(site):
    created = site.post("/api/sessions", json={"scenario_id": "mini"})
    assert created.status_code == 201
    sid = created.json()["session_id"]
    assert site.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204
    # Mesma partida pelos dois prefixos: é uma aplicação só.
    assert site.get(f"/quest/api/sessions/{sid}").json()["scenario_id"] == "mini"
    missing = site.get("/api/nope", headers=HTML)
    assert missing.status_code == 404 and missing.json() == {"error": "Recurso não encontrado."}


@pytest.mark.parametrize("path", ["/play", "/summary", "/docs", "/redoc", "/openapi.json"])
def test_old_pages_redirect_into_the_module(site, path):
    moved = site.get(f"{path}?a=1")
    assert moved.status_code == 307 and moved.headers["location"] == f"/quest{path}?a=1"
    assert site.get(f"/quest{path}", headers=HTML).status_code == 200


def test_cache_policy_discounts_the_mount_prefix(site):
    asset = site.get("/quest/assets/app-abc123.js")
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert site.get("/quest/play", headers=HTML).headers["cache-control"] == "no-cache"
    assert "cache-control" not in site.get("/quest/api/scenarios").headers
