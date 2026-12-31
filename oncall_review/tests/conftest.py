"""Fixtures do módulo: build falso do front, SQLite em memória e cliente HTTP sem rede."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall_review.backend.main import create_app
from oncall_review.backend.settings import Settings


@pytest.fixture
def frontend_dir(tmp_path: Path) -> Path:
    """Build falso do front: os testes não dependem de `frontend/dist`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>front</body></html>")
    return dist


@pytest.fixture
def settings(frontend_dir: Path) -> Settings:
    """Configuração isolada com banco em memória e cenários reais."""
    return Settings(
        database_url="sqlite://",
        scenarios_dir=Path("oncall_review/scenarios"),
        frontend_dir=frontend_dir,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova do módulo."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
