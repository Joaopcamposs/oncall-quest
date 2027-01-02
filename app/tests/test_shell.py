"""Site inteiro montado: home, saúde, fronts, e os endereços publicados antes da separação."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.registry import MODULES
from app.tests.repo import Repo

HTML = {"Accept": "text/html"}
SLUGS = [name.removeprefix("oncall_") for name in MODULES]


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    """Site com todos os módulos do registro, com banco em memória."""
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(Repo.ROOT)
        patch.setenv("DATABASE_URL", "sqlite://")
        Repo.fake_builds(Repo.ROOT)
        yield TestClient(create_app(), follow_redirects=False)


def test_registry_lists_every_module_folder():
    assert sorted(MODULES) == Repo.modules()


def test_home_links_to_every_module(client):
    home = client.get("/", headers=HTML)
    assert home.status_code == 200
    for slug in SLUGS:
        assert f'href="/{slug}/"' in home.text
    assert client.get("/brand/tokens.css").status_code == 200
    assert client.get("/static/shell.css").status_code == 200


def test_home_screen_icon_and_manifest(client):
    """Sem ícone na raiz, o iPhone desenha só a primeira letra do título."""
    icon = client.get("/apple-touch-icon.png")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/png"
    assert 'rel="manifest" href="/static/manifest.webmanifest"' in client.get("/").text
    manifest = client.get("/static/manifest.webmanifest").json()
    for declared in manifest["icons"]:
        assert client.get(declared["src"]).headers["content-type"] == "image/png"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("slug", SLUGS)
def test_module_front_and_api_prefix(client, slug):
    bare = client.get(f"/{slug}")
    assert bare.status_code == 307 and bare.headers["location"] == f"/{slug}/"
    for path in (f"/{slug}/", f"/{slug}/qualquer/rota"):
        page = client.get(path, headers=HTML)
        assert page.status_code == 200 and "<html" in page.text
        assert page.headers["cache-control"] == "no-cache"
    asset = client.get(f"/{slug}/assets/nao-existe.js", headers=HTML)
    assert asset.status_code == 404 and asset.headers["cache-control"] == "no-store"
    missing = client.get(f"/{slug}/api/nao-existe", headers=HTML)
    assert missing.status_code == 404
    assert missing.json() == {"error": "Recurso não encontrado."}
    assert client.get(f"/{slug}/docs").status_code == 200


def test_unknown_address_is_404_as_page_or_json(client):
    page = client.get("/nao-existe", headers=HTML)
    assert page.status_code == 404 and 'href="/"' in page.text
    assert client.get("/nao-existe").json() == {"error": "Recurso não encontrado."}
