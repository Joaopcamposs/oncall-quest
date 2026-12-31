"""Testes de gravação de partidas, modo treino de uma rodada e playtest/explore."""

import json
import shutil
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlmodel import select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, RecordedStep, TurnLog
from oncall_quest.backend.main import create_app
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.settings import Settings
from oncall_quest.playtest.explore import PlaytestExplorer

FIXTURES = Path(__file__).parent / "fixtures"


def _collect_keys(payload: object) -> set[str]:
    """Extrai recursivamente todas as chaves de objetos JSON."""
    if isinstance(payload, dict):
        keys = set(payload.keys())
        for value in payload.values():
            keys |= _collect_keys(value)
        return keys
    if isinstance(payload, list):
        keys: set[str] = set()
        for item in payload:
            keys |= _collect_keys(item)
        return keys
    return set()


def test_recording_captures_choice_probe_opened_and_closing(client: TestClient) -> None:
    """Grava fielmente abertura, escolha, abertura de tela, probe e desfecho."""
    created = client.post("/api/sessions", json={"scenario_id": "graph"})
    assert created.status_code == 201
    sid = created.json()["session_id"]

    # Passo 0: escolha (choice) antes de abrir qualquer artefato.
    t0 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-wait"},
    )
    assert t0.status_code == 200

    # Passo 1: volta à análise.
    t1 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-back-wait"},
    )
    assert t1.status_code == 200

    # Passo 2: investiga Sentry (revela g-stack e g-code) e abre g-stack.
    t2 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-sentry"},
    )
    assert t2.status_code == 200
    assert client.post(f"/api/sessions/{sid}/artifacts/g-stack/open").status_code == 204

    # Passo 3: responde mencionando pool sem dizer esgotado -> vai para n-call.
    t3 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Problema no pool."},
    )
    assert t3.status_code == 200

    # Passo 4: responde plano que vai para n-end-good e dispara probes (c-pool, c-action).
    t4 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-plan", "text": "Vou olhar isso melhor."},
    )
    assert t4.status_code == 200
    assert t4.json()["probe"] is not None
    assert t4.json()["result"] is None

    # Passo 5: responde o primeiro probe (c-pool).
    probe1_q = t4.json()["probe"]["question"]
    t5 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "O pool está esgotado."},
    )
    assert t5.status_code == 200
    assert t5.json()["probe"] is not None

    # Passo 6: responde o segundo probe (c-action) e fecha a rodada.
    t6 = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "Vamos reverter a feature."},
    )
    assert t6.status_code == 200
    assert t6.json()["result"] is not None

    rec = client.get(f"/api/sessions/{sid}/recording")
    assert rec.status_code == 200
    data = rec.json()
    assert data["session_id"] == sid
    assert data["scenario_id"] == "graph"
    assert data["practice_round_id"] is None
    assert len(data["rounds"]) == 1

    r01 = data["rounds"][0]
    assert r01["exact"] is True
    assert r01["result"] is not None
    assert [m["text"] for m in r01["closing"]] == ["Perfeito, seguimos com o plano."]

    steps = r01["steps"]
    assert len(steps) == 7
    assert [m["text"] for m in steps[0]["shown"]] == ["5xx na API", "O que está acontecendo?"]
    assert steps[0]["answer"] == "Me dá 2 minutos."
    assert steps[3]["opened"] == [{"id": "g-stack", "title": "Sentry"}]
    assert steps[5]["prompt"] == probe1_q
    assert steps[5]["answer"] == "O pool está esgotado."
    assert all(step["seconds"] >= 0 for step in steps)


def test_recording_does_not_leak_internal_fields(client: TestClient) -> None:
    """Nenhuma chave nem valor interno (nós, decided_by, rubrica aberta) vaza no JSON."""
    created = client.post("/api/sessions", json={"scenario_id": "graph"})
    sid = created.json()["session_id"]
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})

    rec = client.get(f"/api/sessions/{sid}/recording")
    assert rec.status_code == 200
    body = rec.json()
    keys = _collect_keys(body)
    assert keys.isdisjoint({"node_id", "node_from", "node_to", "decided_by", "rubric", "routes"})
    raw = rec.text
    for secret in ("n-start", "n-wait", "n-cobra", "n-call", "n-end-good", "n-maxconn"):
        assert secret not in raw
    assert "decided_by" not in raw
    assert body["rounds"][0]["result"] is None
    assert body["rounds"][0]["closing"] == []


def test_recording_404_for_missing_session(client: TestClient) -> None:
    """Partida inexistente devolve 404 em JSON."""
    rec = client.get("/api/sessions/nao-existe/recording")
    assert rec.status_code == 404
    assert "error" in rec.json()


def test_recording_preserves_original_text_after_script_change(
    tmp_path: Path, frontend_dir: Path
) -> None:
    """Mudar o texto do roteiro depois não altera uma gravação já salva."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(FIXTURES / "graph", scenarios_copy / "graph")
    db_path = tmp_path / "rec.db"
    db_url = f"sqlite:///{db_path}"

    settings_v1 = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings_v1)) as c1:
        sid = c1.post("/api/sessions", json={"scenario_id": "graph"}).json()["session_id"]
        c1.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})

    # Altera a mensagem inicial e a fala da escolha no YAML.
    r01_path = scenarios_copy / "graph" / "rounds" / "r01.yaml"
    original_yaml = r01_path.read_text(encoding="utf-8")
    r01_path.write_text(
        original_yaml.replace("O que está acontecendo?", "PERGUNTA ALTERADA").replace(
            'say: "Me dá 2 minutos."', 'say: "FALA ALTERADA."'
        ),
        encoding="utf-8",
    )

    settings_v2 = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings_v2)) as c2:
        rec = c2.get(f"/api/sessions/{sid}/recording")
        assert rec.status_code == 200
        r01 = rec.json()["rounds"][0]
        assert r01["exact"] is True
        assert any(m["text"] == "O que está acontecendo?" for m in r01["steps"][0]["shown"])
        assert r01["steps"][0]["answer"] == "Me dá 2 minutos."
        assert "PERGUNTA ALTERADA" not in rec.text
        assert "FALA ALTERADA." not in rec.text


def test_legacy_session_without_recorded_step_and_broken_script(
    tmp_path: Path, frontend_dir: Path
) -> None:
    """Partida antiga remonta com `exact: false`; se o roteiro quebrou, omite falas."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(FIXTURES / "graph", scenarios_copy / "graph")
    db_path = tmp_path / "legacy.db"
    db_url = f"sqlite:///{db_path}"

    settings_v1 = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings_v1)) as c1:
        sid = c1.post("/api/sessions", json={"scenario_id": "graph"}).json()["session_id"]
        c1.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})

    # Remove RecordedStep para simular uma partida anterior à feature.
    db = Database(db_url)
    with db.session() as session:
        for row in session.exec(select(RecordedStep)).all():
            session.delete(row)
        session.commit()

    with TestClient(create_app(settings_v1)) as c2:
        rec = c2.get(f"/api/sessions/{sid}/recording")
        assert rec.status_code == 200
        r01 = rec.json()["rounds"][0]
        assert r01["exact"] is False
        assert [m["text"] for m in r01["steps"][0]["shown"]] == [
            "5xx na API",
            "O que está acontecendo?",
        ]

    # Troca o nó de origem no banco para simular roteiro incompatível.
    with db.session() as session:
        log = session.exec(select(TurnLog)).first()
        assert log is not None
        log.node_from = "n-removido"
        session.add(log)
        session.commit()

    with TestClient(create_app(settings_v1)) as c3:
        rec = c3.get(f"/api/sessions/{sid}/recording")
        assert rec.status_code == 200
        r01 = rec.json()["rounds"][0]
        assert r01["exact"] is False
        assert r01["steps"][0]["shown"] == []


def test_practice_session_middle_round_end_to_end(client: TestClient) -> None:
    """Treino só da r02 começa nela, omite next_narrative e fecha resumo/relatório."""
    created = client.post("/api/sessions", json={"scenario_id": "graph", "round_id": "r02"})
    assert created.status_code == 201
    sid = created.json()["session_id"]
    assert created.json()["current_round_id"] == "r02"

    state = client.get(f"/api/sessions/{sid}").json()
    assert state["practice_round_id"] == "r02"
    assert state["current_round_id"] == "r02"
    assert state["total_max"] == 2

    # r01 não faz parte do treino.
    assert client.get(f"/api/sessions/{sid}/rounds/r01").status_code == 404

    turn = client.post(
        f"/api/sessions/{sid}/rounds/r02/turns",
        json={"action_id": "a-flag", "text": "Desligar a flag"},
    )
    assert turn.status_code == 200
    result = turn.json()["result"]
    assert result is not None
    assert result["next_round_id"] is None
    assert result["next_narrative"] is None

    summary = client.get(f"/api/sessions/{sid}/summary").json()
    assert [r["round_id"] for r in summary["rounds"]] == ["r02"]
    assert summary["report"] is not None

    rec = client.get(f"/api/sessions/{sid}/recording").json()
    assert rec["practice_round_id"] == "r02"
    assert [r["round_id"] for r in rec["rounds"]] == ["r02"]


def test_practice_session_invalid_round_422_no_echo(client: TestClient) -> None:
    """round_id inexistente retorna 422 em body.round_id sem ecoar o valor enviado."""
    secret = "rodada-secreta-xyz"
    r = client.post("/api/sessions", json={"scenario_id": "graph", "round_id": secret})
    assert r.status_code == 422
    assert r.json()["details"][0]["field"] == "body.round_id"
    assert secret not in r.text


def test_create_tables_on_legacy_sqlite_database(tmp_path: Path) -> None:
    """create_all num banco com só as tabelas antigas cria as novas sem perder dados."""
    db_path = tmp_path / "old.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE gamesession (
            id TEXT PRIMARY KEY,
            scenario_id TEXT NOT NULL,
            stack TEXT NOT NULL DEFAULT 'python',
            created_at TEXT NOT NULL
        );
        CREATE TABLE openedartifact (
            session_id TEXT NOT NULL,
            artifact_id TEXT NOT NULL,
            opened_at TEXT NOT NULL,
            PRIMARY KEY (session_id, artifact_id)
        );
        CREATE TABLE storedroundresult (
            session_id TEXT NOT NULL,
            round_id TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            submitted_at TEXT NOT NULL,
            PRIMARY KEY (session_id, round_id)
        );
        CREATE TABLE turnlog (
            session_id TEXT NOT NULL,
            round_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            node_from TEXT NOT NULL,
            action_id TEXT NOT NULL,
            text TEXT,
            node_to TEXT NOT NULL,
            decided_by TEXT NOT NULL DEFAULT 'regex',
            probe_ids TEXT,
            created_at TEXT NOT NULL,
            PRIMARY KEY (session_id, round_id, seq)
        );
        INSERT INTO gamesession (id, scenario_id, stack, created_at)
        VALUES ('old1', 'graph', 'python', '2026-12-27T10:00:00');
        """
    )
    conn.close()

    database = Database(f"sqlite:///{db_path}")
    database.create_tables()
    tables = set(inspect(database.engine).get_table_names())
    assert "recordedstep" in tables
    assert "practicesession" in tables
    with database.session() as db:
        assert db.get(GameSession, "old1") is not None


def test_explore_report_export_and_replay_divergence(tmp_path: Path, frontend_dir: Path) -> None:
    """report, export e replay funcionam e acusam divergência quando o roteiro muda."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(FIXTURES / "graph", scenarios_copy / "graph")
    db_path = tmp_path / "playtest.db"
    db_url = f"sqlite:///{db_path}"
    export_dir = tmp_path / "exported"

    settings = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings)) as c:
        sid = c.post("/api/sessions", json={"scenario_id": "graph"}).json()["session_id"]
        c.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "nao sei ainda"},
        )
        c.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-back-cobra"},
        )

    # Ajusta timestamps para testar tempo mediano > 0.
    database = Database(db_url)
    with database.session() as db:
        logs = db.exec(select(TurnLog)).all()
        base = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
        for idx, log in enumerate(logs):
            log.created_at = base + timedelta(seconds=15 * (idx + 1))
            db.add(log)
        db.commit()

    scenarios = ScenarioLoader(scenarios_copy).load_all()
    explorer = PlaytestExplorer(database, scenarios)
    report_md = explorer.build_report()
    assert "## Rodada `r01`" in report_md
    assert "% não reconhecida ou vaga" in report_md
    assert "nao sei ainda" in report_md

    exported_count = explorer.export_all(export_dir)
    assert exported_count == 1
    exported_file = export_dir / f"{sid}.json"
    exported_json = json.loads(exported_file.read_text(encoding="utf-8"))
    assert exported_json["rounds"][0]["steps"][0]["debug"]["decided_by"] == "default"

    # Muda a rota para divergir o caminho no replay, mantendo n-cobra alcançável.
    r01_path = scenarios_copy / "graph" / "rounds" / "r01.yaml"
    r01_text = r01_path.read_text(encoding="utf-8")
    r01_path.write_text(
        r01_text.replace(
            "          - goto: n-cobra",
            '          - match: [["nao sei"]]\n            goto: n-wait\n          - goto: n-cobra',
        ),
        encoding="utf-8",
    )
    changed_scenarios = ScenarioLoader(scenarios_copy).load_all()
    replay_explorer = PlaytestExplorer(database, changed_scenarios)
    replay_md = replay_explorer.replay_json(exported_file)
    assert "Primeira divergência" in replay_md
    assert '"nao sei ainda"' in replay_md
    assert "n-cobra" in replay_md
    assert "n-wait" in replay_md

    replay_all_md = replay_explorer.replay_all()
    assert "| Partida | Rodada | Nota antes | Nota depois |" in replay_all_md
    assert f"| `{sid}` | `r01` |" in replay_all_md


def test_partial_recorded_steps_mixes_snapshot_and_rebuild(
    tmp_path: Path, frontend_dir: Path
) -> None:
    """Rodada com só parte dos passos gravados usa snapshot onde existe e remonta os demais."""
    scenarios_copy = tmp_path / "scenarios"
    shutil.copytree(FIXTURES / "graph", scenarios_copy / "graph")
    db_path = tmp_path / "partial.db"
    db_url = f"sqlite:///{db_path}"

    settings_v1 = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings_v1)) as c1:
        sid = c1.post("/api/sessions", json={"scenario_id": "graph"}).json()["session_id"]
        c1.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})
        c1.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-back-wait"})

    # Apaga só o RecordedStep do passo 0; o passo 1 mantém o snapshot gravado.
    db = Database(db_url)
    with db.session() as session:
        first_step = session.get(RecordedStep, (sid, "r01", 0))
        assert first_step is not None
        session.delete(first_step)
        session.commit()

    # Altera as falas dos dois nós no roteiro atual.
    r01_path = scenarios_copy / "graph" / "rounds" / "r01.yaml"
    original_yaml = r01_path.read_text(encoding="utf-8")
    r01_path.write_text(
        original_yaml.replace("O que está acontecendo?", "INICIO ALTERADO").replace(
            "Ok, estou aguardando.", "WAIT ALTERADO"
        ),
        encoding="utf-8",
    )

    settings_v2 = Settings(
        database_url=db_url, scenarios_dir=scenarios_copy, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings_v2)) as c2:
        rec = c2.get(f"/api/sessions/{sid}/recording")
        assert rec.status_code == 200
        r01 = rec.json()["rounds"][0]
        assert r01["exact"] is False
        # Passo 0 foi remontado do roteiro atual; passo 1 manteve o snapshot original.
        assert any(m["text"] == "INICIO ALTERADO" for m in r01["steps"][0]["shown"])
        assert any(m["text"] == "Ok, estou aguardando." for m in r01["steps"][1]["shown"])
        assert "WAIT ALTERADO" not in json.dumps(r01["steps"][1]["shown"])
