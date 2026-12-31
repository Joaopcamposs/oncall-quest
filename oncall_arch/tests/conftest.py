"""Fixtures do módulo: build falso do front e cliente HTTP com SQLite em memória."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall_arch.backend.main import create_app
from oncall_arch.backend.settings import Settings


@pytest.fixture
def frontend_dir(tmp_path: Path) -> Path:
    """Build falso do front: os testes não dependem de `frontend/dist`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>front</body></html>")
    return dist


@pytest.fixture
def client(frontend_dir: Path) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova do módulo com banco isolado em memória."""
    settings = Settings(
        frontend_dir=frontend_dir,
        database_url="sqlite://",
        scenarios_dir=Path("oncall_arch/scenarios"),
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client
