"""Ensaio de remoção: apagar a pasta e a linha do registro basta para o site subir sem o módulo."""

import os
import shutil
import subprocess
import sys

import pytest

from app.tests.repo import Repo

# Roda num processo novo, dentro da cópia do repo, para não enxergar os módulos daqui.
PROBE = """
import sys
from fastapi.testclient import TestClient
from app.asgi import app

removed, *kept = [name.removeprefix("oncall_") for name in sys.argv[1:]]
client = TestClient(app)
home = client.get("/").text
assert client.get("/health").json() == {"status": "ok"}
assert f'href="/{removed}/"' not in home
assert client.get(f"/{removed}/").status_code == 404
for slug in kept:
    assert f'href="/{slug}/"' in home
    assert client.get(f"/{slug}/", headers={"Accept": "text/html"}).status_code == 200
"""


@pytest.mark.parametrize("module", Repo.modules())
def test_site_runs_without_the_module(module, tmp_path):
    skip = shutil.ignore_patterns("node_modules", "__pycache__", "tests", "docs", "src")
    kept = [name for name in Repo.modules() if name != module]
    for name in ("app", "brand", *kept):
        shutil.copytree(Repo.ROOT / name, tmp_path / name, ignore=skip)
    Repo.fake_builds(tmp_path)

    registry = tmp_path / "app" / "registry.py"
    lines = registry.read_text().splitlines(keepends=True)
    without = [line for line in lines if line.strip() != f'"{module}",']
    assert len(without) == len(lines) - 1, "o módulo ocupa exatamente uma linha do registro"
    registry.write_text("".join(without))

    # Isolado de `.pth`: a instalação editável apontaria para o repo de verdade.
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "DATABASE_URL": "sqlite://"}
    result = subprocess.run(
        [sys.executable, "-c", PROBE, module, *kept],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr[-2000:]
