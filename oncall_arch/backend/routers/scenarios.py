"""Rotas de listagem de cenários do OnCall Arch."""

from fastapi import APIRouter

from oncall_arch.backend.deps import GameServiceDep
from oncall_arch.backend.schemas import ErrorResponse, ScenarioSummaryResponse

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get(
    "",
    summary="Listar cenários",
    description="Devolve os cenários disponíveis com dificuldade, duração e resumo público.",
    responses={500: {"model": ErrorResponse, "description": "Erro interno."}},
)
def list_scenarios(game: GameServiceDep) -> list[ScenarioSummaryResponse]:
    """Lista pública de cenários para a tela inicial."""
    return game.list_scenarios()
