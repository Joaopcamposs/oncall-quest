"""Fixtures compartilhadas: cenário de teste e banco em memória, sem rede."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall.main import create_app
from oncall.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Configuração de teste: cenário `mini`, banco em memória e dist falso."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>front</body></html>")
    return Settings(database_url="sqlite://", scenarios_dir=FIXTURES, frontend_dir=dist)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
