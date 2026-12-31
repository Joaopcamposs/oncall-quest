"""Fixtures compartilhadas: cenário de teste e banco em memória, sem rede."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall_quest.backend.main import create_app
from oncall_quest.backend.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def frontend_dir(tmp_path: Path) -> Path:
    """Build falso do front: os testes não dependem de `frontend/dist`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>front</body></html>")
    (dist / "assets" / "app-abc123.js").write_text("console.log('front');")
    return dist


@pytest.fixture
def settings(frontend_dir: Path) -> Settings:
    """Configuração de teste: cenário `mini`, banco em memória e build falso do front."""
    return Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=frontend_dir)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
