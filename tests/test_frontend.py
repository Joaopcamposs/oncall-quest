"""Serviço do frontend buildado pela API e política de cache HTTP."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall.main import create_app
from oncall.settings import Settings
from tests.conftest import FIXTURES

HTML = {"Accept": "text/html"}
IMMUTABLE = "public, max-age=31536000, immutable"


def _make_dist(root: Path) -> Path:
    """Cria um build falso mínimo em `root` com `index.html` e um asset com hash."""
    dist = root / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html><body>OnCall Quest</body></html>")
    (assets / "app-abc123.js").write_text("console.log('oncall-quest');")
    return dist


def test_spa_routes_return_index_with_no_cache(tmp_path):
    dist = _make_dist(tmp_path)
    app = create_app(Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=dist))
    with TestClient(app) as client:
        for path in ("/", "/index.html", "/play", "/summary"):
            res = client.get(path, headers=HTML)
            assert res.status_code == 200
            assert "OnCall Quest" in res.text
            assert res.headers.get("cache-control") == "no-cache"
            etag = res.headers.get("etag")
            if etag:
                not_modified = client.get(path, headers={**HTML, "If-None-Match": etag})
                assert not_modified.status_code == 304
                assert not_modified.headers.get("cache-control") == "no-cache"


def test_assets_return_immutable_cache_on_200_206_and_304(tmp_path):
    dist = _make_dist(tmp_path)
    app = create_app(Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=dist))
    with TestClient(app) as client:
        res = client.get("/assets/app-abc123.js")
        assert res.status_code == 200
        assert "oncall-quest" in res.text
        assert res.headers.get("cache-control") == IMMUTABLE

        partial = client.get("/assets/app-abc123.js", headers={"Range": "bytes=0-6"})
        assert partial.status_code == 206
        assert partial.headers.get("cache-control") == IMMUTABLE

        etag = res.headers["etag"]
        not_modified = client.get("/assets/app-abc123.js", headers={"If-None-Match": etag})
        assert not_modified.status_code == 304
        assert not_modified.headers.get("cache-control") == IMMUTABLE


def test_missing_asset_is_404_without_long_cache(tmp_path):
    dist = _make_dist(tmp_path)
    app = create_app(Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=dist))
    with TestClient(app) as client:
        res = client.get("/assets/missing-999.js")
        assert res.status_code == 404
        assert res.json() == {"error": "Recurso não encontrado."}
        assert "immutable" not in res.headers.get("cache-control", "")

        # Mesmo com Accept: text/html, um caminho em /assets nunca ganha cache longo.
        browser = client.get("/assets/missing-999.js", headers=HTML)
        assert "immutable" not in browser.headers.get("cache-control", "")


def test_api_health_and_docs_keep_default_cache(tmp_path):
    dist = _make_dist(tmp_path)
    app = create_app(Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=dist))
    with TestClient(app) as client:
        api_404 = client.get("/api/nope", headers=HTML)
        assert api_404.status_code == 404
        assert api_404.headers["content-type"].startswith("application/json")
        assert api_404.json() == {"error": "Recurso não encontrado."}
        assert "cache-control" not in api_404.headers

        health = client.get("/health")
        assert health.status_code == 200 and health.json() == {"status": "ok"}
        assert "cache-control" not in health.headers

        docs = client.get("/docs", headers=HTML)
        assert docs.status_code == 200
        assert "cache-control" not in docs.headers


def test_missing_frontend_dir_fails_in_prod_and_warns_in_dev(monkeypatch, tmp_path):
    missing = tmp_path / "does-not-exist"

    monkeypatch.delenv("FASTAPI_ENV", raising=False)
    with pytest.raises(RuntimeError):
        create_app(Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=missing))

    monkeypatch.setenv("FASTAPI_ENV", "development")
    with pytest.warns(UserWarning):
        app = create_app(
            Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=missing)
        )
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
