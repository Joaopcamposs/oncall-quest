"""Fixtures compartilhadas: cenário de teste e banco em memória, sem rede."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall.main import create_app
from oncall.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings() -> Settings:
    """Configuração de teste: cenário `mini` e SQLite em memória."""
    return Settings(database_url="sqlite://", scenarios_dir=FIXTURES)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
