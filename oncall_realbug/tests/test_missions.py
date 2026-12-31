"""Conteúdo das missões e API do site: nada da solução vaza antes da hora."""

import hashlib
import io
import tarfile
from pathlib import Path

import pytest
import yaml

from oncall_realbug.backend.services.missions import ContentError, MissionCatalog

SCENARIOS = Path("oncall_realbug/scenarios")
MISSIONS = sorted(path.parent.name for path in SCENARIOS.glob("*/mission.yaml"))
# Arquivos que o uso local cria dentro de `missao/` e não fazem parte do conteúdo.
LOCAL_ONLY = {"__pycache__", ".env"}


def debrief_of(mission_id: str) -> dict[str, object]:
    """O gabarito lido direto do arquivo."""
    return yaml.safe_load((SCENARIOS / mission_id / "gabarito" / "gabarito.yaml").read_text())


def test_there_are_two_missions_of_different_difficulty(client):
    missions = client.get("/api/missions").json()
    assert [m["id"] for m in missions] == ["sexta-no-almoco", "noite-de-repasse"]
    assert [m["difficulty"] for m in missions] == ["media", "dificil"]


@pytest.mark.parametrize("mission_id", MISSIONS)
def test_public_routes_do_not_leak_the_solution(client, mission_id):
    public = client.get("/api/missions").text + client.get(f"/api/missions/{mission_id}").text
    debrief = debrief_of(mission_id)
    assert debrief["code"] not in public
    for line in str(debrief["explanation"]).splitlines():
        if len(line) > 30:
            assert line not in public


@pytest.mark.parametrize("mission_id", MISSIONS)
def test_download_has_the_mission_and_nothing_from_the_answer_key(client, mission_id):
    response = client.get(f"/api/missions/{mission_id}/download")
    assert response.status_code == 200
    assert f"oncall-{mission_id}.tar.gz" in response.headers["content-disposition"]
    with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz") as archive:
        names = archive.getnames()
        files = [archive.extractfile(name) for name in names]
        contents = b"".join(file.read() for file in files if file is not None)
    prefix = f"oncall-{mission_id}/"
    assert all(name.startswith(prefix) and ".." not in name for name in names)
    assert not [name for name in names if "gabarito" in name or name.endswith(".patch")]
    assert f"{prefix}docker-compose.yml" in names
    # O código não está escrito em lugar nenhum do pacote.
    assert str(debrief_of(mission_id)["code"]).encode() not in contents


@pytest.mark.parametrize("mission_id", MISSIONS)
def test_allow_list_covers_every_file_of_the_mission(mission_id):
    root = SCENARIOS / mission_id / "missao"
    listed = set(yaml.safe_load((root.parent / "mission.yaml").read_text())["files"])
    present = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not LOCAL_ONLY & set(path.relative_to(root).parts)
    }
    assert present == listed


@pytest.mark.parametrize("mission_id", MISSIONS)
def test_verifier_prints_the_code_the_site_expects(mission_id):
    code = str(debrief_of(mission_id)["code"])
    digest = hashlib.sha256(f"oncall-realbug:{mission_id}:encerrado".encode()).hexdigest()
    assert code.endswith(digest[:8].upper())
    source = (SCENARIOS / mission_id / "missao" / "verificador" / "main.py").read_text()
    assert f'b"oncall-realbug:{mission_id}:encerrado"' in source
    assert f'"{code[:3]}-{{digest[:8].upper()}}"' in source


@pytest.mark.parametrize("mission_id", MISSIONS)
def test_debrief_opens_with_the_code_or_by_giving_up(client, mission_id):
    url = f"/api/missions/{mission_id}/debrief"
    code = str(debrief_of(mission_id)["code"])
    solved = client.post(url, json={"code": f" {code.lower()} "})
    assert solved.status_code == 200
    assert solved.json()["solved"] is True
    assert "code" not in solved.json()
    given_up = client.post(url, json={"give_up": True})
    assert given_up.status_code == 200
    assert given_up.json()["solved"] is False


@pytest.mark.parametrize(
    "body",
    [{"code": "ENT-00000000"}, {}, {"give_up": False}, {"code": "x-segredo", "give_up": True}],
)
def test_debrief_stays_closed_without_the_right_code(client, body):
    response = client.post("/api/missions/sexta-no-almoco/debrief", json=body)
    assert response.status_code == 422
    assert set(response.json()) == {"error", "details"}
    assert "x-segredo" not in response.text
    assert "00000000" not in response.text


def test_code_of_one_mission_does_not_open_another(client):
    other = str(debrief_of("noite-de-repasse")["code"])
    response = client.post("/api/missions/sexta-no-almoco/debrief", json={"code": other})
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["", "/download"])
def test_unknown_mission_is_json_404(client, path):
    response = client.get(f"/api/missions/nao-existe{path}")
    assert response.status_code == 404
    assert response.json() == {"error": "Missão não encontrada."}


@pytest.mark.parametrize(
    "bad", ["../gabarito/gabarito.yaml", "nao-existe.py", "atalho", ".env.example"]
)
def test_invalid_allow_list_stops_the_app(tmp_path, bad):
    folder = tmp_path / "m"
    (folder / "missao").mkdir(parents=True)
    (folder / "gabarito").mkdir()
    source = SCENARIOS / "sexta-no-almoco"
    (folder / "gabarito" / "gabarito.yaml").write_text(
        (source / "gabarito" / "gabarito.yaml").read_text()
    )
    mission = yaml.safe_load((source / "mission.yaml").read_text())
    mission["id"] = "m"
    mission["files"] = ["README.md", "docker-compose.yml", bad]
    (folder / "mission.yaml").write_text(yaml.safe_dump(mission))
    (folder / "missao" / "README.md").write_text("x")
    (folder / "missao" / "docker-compose.yml").write_text("x")
    (folder / "missao" / ".env.example").write_text("x")
    (folder / "missao" / "atalho").symlink_to(folder / "gabarito" / "gabarito.yaml")
    with pytest.raises(ContentError):
        MissionCatalog(tmp_path)


@pytest.mark.parametrize(
    ("mission_id", "folder", "constant"),
    [
        ("sexta-no-almoco", "externo", "PROVIDER_DIGEST"),
        ("noite-de-repasse", "banco", "BANK_DIGEST"),
    ],
)
def test_verifier_knows_the_third_party_code_it_ships_with(mission_id, folder, constant):
    """Mexeu no código de terceiro e não atualizou o verificador: toda partida reprovaria."""
    root = SCENARIOS / mission_id / "missao"
    total = hashlib.sha256()
    for path in sorted((root / folder).rglob("*.py")):
        total.update(path.relative_to(root / folder).as_posix().encode() + b"\0")
        total.update(path.read_bytes().replace(b"\r\n", b"\n"))
    source = (root / "verificador" / "main.py").read_text()
    assert f'{constant} = "{total.hexdigest()}"' in source
