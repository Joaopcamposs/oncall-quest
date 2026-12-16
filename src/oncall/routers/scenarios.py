"""Rotas de cenários: catálogo para a tela de seleção e detalhe com glossário."""

from fastapi import APIRouter

from oncall.deps import GameDep
from oncall.schemas import ScenarioDetail, ScenarioSummary, error_responses

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get(
    "",
    summary="Listar cenários",
    description="Cenários disponíveis, com o que a tela de seleção precisa.",
)
def list_scenarios(game: GameDep) -> list[ScenarioSummary]:
    """Resumo de cada cenário carregado."""
    return [ScenarioSummary.from_scenario(s) for s in game.list_scenarios()]


@router.get(
    "/{scenario_id}",
    summary="Detalhe de um cenário",
    description="Metadados, personagens, glossário e a lista de rodadas (sem o conteúdo delas).",
    responses=error_responses([404]),
)
def get_scenario(scenario_id: str, game: GameDep) -> ScenarioDetail:
    """Detalhe de um cenário; 404 se não existir."""
    return ScenarioDetail.from_scenario(game.get_scenario(scenario_id))
