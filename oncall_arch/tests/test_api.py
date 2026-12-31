"""Contrato HTTP, isolamento de sessões, conflitos 409 e prevenção de vazamento."""

import uuid
from pathlib import Path

import yaml
from sqlalchemy import inspect

from oncall_arch.backend.db.database import Database
from oncall_arch.backend.db.tables import arch_metadata
from oncall_arch.backend.settings import DEFAULT_DATABASE_URL, DEFAULT_DB_SCHEMA, Settings


def test_unknown_api_route_is_json_404(client):
    missing = client.get("/api/nope", headers={"Accept": "text/html"})
    assert missing.status_code == 404
    assert missing.json() == {"error": "Recurso não encontrado."}


def test_list_scenarios_returns_two_difficulties(client):
    resp = client.get("/api/scenarios")
    assert resp.status_code == 200
    items = resp.json()
    ids = {item["id"] for item in items}
    assert ids == {"entregai", "bilheteria"}
    diffs = {item["difficulty"] for item in items}
    assert diffs == {"medium", "hard"}


def test_session_id_is_uuid7(client):
    resp = client.post("/api/sessions", json={"scenario_id": "entregai"})
    assert resp.status_code == 201
    sid = resp.json()["session_id"]
    assert len(sid) == 32
    assert uuid.UUID(sid).version == 7


def test_create_unknown_scenario_returns_404(client):
    resp = client.post("/api/sessions", json={"scenario_id": "inexistente"})
    assert resp.status_code == 404
    assert "error" in resp.json()


def test_session_never_leaks_future_rounds_or_gabarito(client):
    create = client.post("/api/sessions", json={"scenario_id": "entregai"})
    assert create.status_code == 201
    sid = create.json()["session_id"]

    state = client.get(f"/api/sessions/{sid}")
    assert state.status_code == 200
    raw = state.text
    body = state.json()

    # Garante que nenhuma rodada futura nem texto do gabarito vaze antes da hora.
    assert body["current_round"]["number"] == 1
    assert body["final_summary"] is None
    assert "r2_growth" not in raw
    assert "r3_portugal" not in raw
    assert "r4_cost_cut" not in raw
    assert "r5_outage" not in raw

    gabarito = yaml.safe_load(Path("oncall_arch/scenarios/entregai/gabarito.yaml").read_text())
    assert gabarito["example_paths"][0]["title"] not in raw
    assert gabarito["trap_note"][:30] not in raw


def test_quote_returns_stage_loads_but_never_latency_availability_or_score(client):
    sid = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    choices = client.get(f"/api/sessions/{sid}").json()["current_choices"]
    resp = client.post(f"/api/sessions/{sid}/quote", json={"choices": choices})
    assert resp.status_code == 200
    body = resp.json()
    for forbidden in (
        "latency",
        "availability",
        "error_rate",
        "score",
        "grade",
        "bottleneck",
        "weighted_latency_ms",
    ):
        assert forbidden not in body
    assert body["is_valid"] is True
    assert len(body["stage_loads"]) >= 1
    assert "load_in_rps" in body["stage_loads"][0]
    assert "utilization" in body["stage_loads"][0]
    assert "base_latency_ms" not in body["stage_loads"][0]
    assert "stage_availability" not in body["stage_loads"][0]
    assert len(body["missing_to_estimate"]) >= 1


def test_round_conflict_out_of_order_and_full_playthrough(client):
    gabarito = yaml.safe_load(Path("oncall_arch/scenarios/entregai/gabarito.yaml").read_text())
    path = gabarito["example_paths"][0]["choices_by_round"]
    sid = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]

    # Tentar pular para rodada 2 -> 409.
    skip = client.post(f"/api/sessions/{sid}/rounds/2", json={"choices": path[1]})
    assert skip.status_code == 409

    # Joga todas as 5 rodadas válidas.
    for idx, choices in enumerate(path, start=1):
        res = client.post(f"/api/sessions/{sid}/rounds/{idx}", json={"choices": choices})
        assert res.status_code == 200
        if idx == 1:
            # Repetir rodada já jogada -> 409.
            dup = client.post(f"/api/sessions/{sid}/rounds/1", json={"choices": choices})
            assert dup.status_code == 409

    final_state = client.get(f"/api/sessions/{sid}").json()
    assert final_state["finished"] is True
    assert final_state["final_summary"] is not None
    assert final_state["final_summary"]["grade"] in ("S", "A")
    assert len(final_state["final_summary"]["example_paths"]) >= 2
    for ex in final_state["final_summary"]["example_paths"]:
        assert "choices_by_round" not in ex
        assert "round_scores" not in ex

    # Partida encerrada recusa novo quote -> 409.
    closed_quote = client.post(f"/api/sessions/{sid}/quote", json={"choices": path[-1]})
    assert closed_quote.status_code == 409


def test_sessions_are_isolated_from_each_other(client):
    sid_a = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    sid_b = client.post("/api/sessions", json={"scenario_id": "bilheteria"}).json()["session_id"]
    gabarito = yaml.safe_load(Path("oncall_arch/scenarios/entregai/gabarito.yaml").read_text())
    client.post(
        f"/api/sessions/{sid_a}/rounds/1",
        json={"choices": gabarito["example_paths"][0]["choices_by_round"][0]},
    )

    state_a = client.get(f"/api/sessions/{sid_a}").json()
    state_b = client.get(f"/api/sessions/{sid_b}").json()
    assert state_a["current_round_number"] == 2
    assert len(state_a["history"]) == 1
    assert state_b["current_round_number"] == 1
    assert state_b["history"] == []


def test_invalid_proposal_rejected_with_400_and_malformed_with_422(client):
    sid = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    choices = client.get(f"/api/sessions/{sid}").json()["current_choices"]

    # Esforço acima do limite (5 na rodada 1): sharded (4) + pt_active (3) = 7.
    over = dict(choices)
    over["db_shape"] = "sharded"
    over["regions"] = "pt_active"
    bad = client.post(f"/api/sessions/{sid}/rounds/1", json={"choices": over})
    assert bad.status_code == 400
    assert "Esforço" in bad.json()["error"]

    # Opção desconhecida -> 422.
    typo = dict(choices)
    typo["cache"] = "nao_existe"
    invalid = client.post(f"/api/sessions/{sid}/quote", json={"choices": typo})
    assert invalid.status_code == 422

    # Decisão desconhecida -> 422 sem repetir o id enviado.
    unknown_key = dict(choices)
    unknown_key["chave_invalida_nao_ecoar"] = "qualquer"
    invalid_key = client.post(f"/api/sessions/{sid}/quote", json={"choices": unknown_key})
    assert invalid_key.status_code == 422
    assert "chave_invalida_nao_ecoar" not in invalid_key.text


def test_rehearsal_persists_once_and_invalid_does_not_spend(client):
    sid = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    state = client.get(f"/api/sessions/{sid}").json()
    choices = dict(state["current_choices"])

    # Proposta inválida (esforço acima do limite) -> 422 e NÃO gasta o ensaio.
    over = dict(choices)
    over["db_shape"] = "sharded"
    over["regions"] = "pt_active"
    bad = client.post(f"/api/sessions/{sid}/rounds/1/rehearsal", json={"choices": over})
    assert bad.status_code == 422

    # Proposta válida gasta o único ensaio da rodada e não devolve nota/veredito.
    choices["cache"] = "short"
    ok = client.post(f"/api/sessions/{sid}/rounds/1/rehearsal", json={"choices": choices})
    assert ok.status_code == 200
    body = ok.json()
    for forbidden in ("score", "raw_score", "grade", "requirements", "met", "bottleneck"):
        assert forbidden not in body
    assert "effective_availability" in body
    assert "active_tags" in body
    assert "flows" in body

    # Sobrevive ao recarregar.
    reloaded = client.get(f"/api/sessions/{sid}").json()
    assert reloaded["current_rehearsal"] is not None
    assert reloaded["current_rehearsal"]["choices"]["cache"] == "short"

    # Segunda chamada na mesma rodada -> 409.
    again = client.post(f"/api/sessions/{sid}/rounds/1/rehearsal", json={"choices": choices})
    assert again.status_code == 409


def test_settings_from_env_reads_dotenv_and_handles_empty_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite:///tmp/custom.db\nARCH_DB_SCHEMA=custom_arch\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("ARCH_DB_SCHEMA", raising=False)
    loaded = Settings.from_env()
    assert loaded.database_url == "sqlite:///tmp/custom.db"
    assert loaded.db_schema == "custom_arch"

    # Variáveis vazias caem para o padrão sem quebrar a subida.
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ARCH_DB_SCHEMA", "")
    fallback = Settings.from_env()
    assert fallback.database_url == DEFAULT_DATABASE_URL
    assert fallback.db_schema == DEFAULT_DB_SCHEMA


def test_database_uses_own_metadata_and_arch_prefix():
    table_names = set(arch_metadata.tables.keys())
    assert table_names == {"arch_sessions", "arch_round_results", "arch_round_rehearsals"}
    db = Database("sqlite://")
    db.create_tables()
    created = set(inspect(db.engine).get_table_names())
    assert created == {"arch_sessions", "arch_round_results", "arch_round_rehearsals"}
