from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client():
    app = create_app(scenarios_dir=FIXTURES, database_url="sqlite://")
    with TestClient(app) as c:
        yield c
