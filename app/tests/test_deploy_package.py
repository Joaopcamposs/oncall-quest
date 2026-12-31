"""Pacote do FastAPI Cloud: a app sobe só com os arquivos que a CLI envia de verdade.

A CLI descarta alguns nomes por conta própria (`.env.*`, por exemplo) e o `.fastapicloudignore`
não os traz de volta. Um arquivo desses exigido na subida derrubaria a produção inteira.
"""

import os
import shutil
import subprocess
import sys

from fastapi_cloud_cli.commands.deploy.archive import _rignore_walk

from app.tests.repo import Repo

# Roda num processo novo, dentro da cópia, para não enxergar os arquivos do repo.
PROBE = """
import sys
from fastapi.testclient import TestClient
from app.asgi import app

client = TestClient(app)
assert client.get("/health").json() == {"status": "ok"}
for name in sys.argv[1:]:
    slug = name.removeprefix("oncall_")
    assert client.get(f"/{slug}/", headers={"Accept": "text/html"}).status_code == 200
"""


def test_app_starts_from_the_files_the_cli_uploads(tmp_path):
    sent = [path.relative_to(Repo.ROOT) for path in _rignore_walk(Repo.ROOT) if path.is_file()]
    for path in sent:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Repo.ROOT / path, tmp_path / path)
    assert not [path for path in sent if "node_modules" in path.parts or path.suffix == ".db"]
    Repo.fake_builds(tmp_path)

    # Isolado de `.pth`: a instalação editável apontaria para o repo de verdade.
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "DATABASE_URL": "sqlite://"}
    result = subprocess.run(
        [sys.executable, "-c", PROBE, *Repo.modules()],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr[-2000:]
