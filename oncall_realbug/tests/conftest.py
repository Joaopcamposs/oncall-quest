"""Fixtures do módulo: build falso do front e cliente HTTP, sem rede."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall_realbug.backend.main import create_app
from oncall_realbug.backend.settings import Settings


@pytest.fixture
def frontend_dir(tmp_path: Path) -> Path:
    """Build falso do front: os testes não dependem de `frontend/dist`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>front</body></html>")
    return dist


@pytest.fixture
def client(frontend_dir: Path) -> Iterator[TestClient]:
    """Cliente HTTP sobre uma aplicação nova do módulo."""
    with TestClient(create_app(Settings(frontend_dir=frontend_dir))) as test_client:
        yield test_client
