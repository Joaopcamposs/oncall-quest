"""Rotas HTTP da API do OnCall Review (só tradução HTTP; regras ficam nos serviços)."""

from fastapi import APIRouter, Response

from oncall_review.backend.deps import GameDep, RetentionDep
from oncall_review.backend.schemas import (
    CategoriesResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    ErrorResponse,
    ReviewResultResponse,
    ScenarioSummaryResponse,
    SessionDetailResponse,
    SubmitReviewRequest,
)

router = APIRouter(tags=["review"])


@router.get(
    "/scenarios",
    response_model=list[ScenarioSummaryResponse],
    summary="Listar PRs disponíveis",
    description="Devolve a lista pública dos pull requests para escolha na tela inicial.",
)
def list_scenarios(game: GameDep) -> list[ScenarioSummaryResponse]:
    """Lista os cenários disponíveis sem revelar informações do gabarito."""
    return game.list_scenarios()


@router.get(
    "/categories",
    response_model=CategoriesResponse,
    summary="Listar categorias e regras da nota",
    description="Devolve a lista fixa de categorias de revisão e os pesos/penalidades da nota.",
)
def get_categories(game: GameDep) -> CategoriesResponse:
    """Devolve categorias fixas e regras de pontuação."""
    return game.categories_payload()


@router.post(
    "/sessions",
    response_model=CreateSessionResponse,
    status_code=201,
    summary="Iniciar uma revisão",
    description="Cria uma nova partida para o pull request indicado.",
    responses={
        404: {"model": ErrorResponse, "description": "Pull request não encontrado."},
        422: {"model": ErrorResponse, "description": "Corpo da requisição inválido."},
    },
)
def create_session(payload: CreateSessionRequest, game: GameDep) -> CreateSessionResponse:
    """Abre uma nova partida e devolve o identificador."""
    session_id = game.create_session(payload.scenario_id)
    return CreateSessionResponse(session_id=session_id)


@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetailResponse,
    summary="Buscar estado da partida",
    description="Devolve contexto, arquivos, diff e, se já enviada, o resultado da revisão.",
    responses={
        404: {"model": ErrorResponse, "description": "Partida não encontrada."},
    },
)
def get_session(session_id: str, game: GameDep) -> SessionDetailResponse:
    """Retorna os dados da partida sem vazar o gabarito antes do envio."""
    return game.get_session(session_id)


@router.post(
    "/sessions/{session_id}/review",
    response_model=ReviewResultResponse,
    summary="Enviar revisão final",
    description="Corrige a revisão de forma determinística e encerra a partida (envio único).",
    responses={
        404: {"model": ErrorResponse, "description": "Partida não encontrada."},
        409: {"model": ErrorResponse, "description": "Revisão já enviada nesta partida."},
        422: {"model": ErrorResponse, "description": "Marcação inválida ou fora do diff."},
    },
)
def submit_review(
    session_id: str, payload: SubmitReviewRequest, game: GameDep
) -> ReviewResultResponse:
    """Envia veredito e marcações e devolve o resultado detalhado."""
    return game.submit_review(session_id, payload)


@router.delete(
    "/sessions/{session_id}",
    status_code=204,
    summary="Apagar uma partida",
    description="Remove a partida e os dados ligados a ela; devolve 404 se não existir.",
    responses={
        404: {"model": ErrorResponse, "description": "Partida não encontrada."},
    },
)
def delete_session(session_id: str, retention: RetentionDep) -> Response:
    """Exclui a partida indicada e devolve 204 sem corpo."""
    retention.delete(session_id)
    return Response(status_code=204)
