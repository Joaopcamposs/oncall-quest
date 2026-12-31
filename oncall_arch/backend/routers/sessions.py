"""Rotas de partida, orçamento e submissão de rodadas do OnCall Arch."""

from typing import Annotated

from fastapi import APIRouter, Path, status

from oncall_arch.backend.deps import GameServiceDep, RetentionServiceDep
from oncall_arch.backend.schemas import (
    ChoicesRequest,
    CreateSessionRequest,
    CreateSessionResponse,
    ErrorResponse,
    QuoteResponse,
    RehearsalResponse,
    SessionStateResponse,
    SubmitRoundResponse,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Criar partida",
    description="Abre uma nova partida para o cenário escolhido e devolve o session_id.",
    responses={
        404: {"model": ErrorResponse, "description": "Cenário não encontrado."},
        422: {"model": ErrorResponse, "description": "Corpo inválido."},
    },
)
def create_session(
    payload: CreateSessionRequest,
    game: GameServiceDep,
    retention: RetentionServiceDep,
) -> CreateSessionResponse:
    """Limpa partidas expiradas e inicia uma sessão nova no banco."""
    retention.purge_expired()
    session_id = game.create_session(payload.scenario_id)
    return CreateSessionResponse(session_id=session_id)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Apagar partida",
    description="Apaga a partida e todas as linhas dependentes. Retorna 404 se não existir.",
    responses={404: {"model": ErrorResponse, "description": "Partida não encontrada."}},
)
def delete_session(
    session_id: Annotated[str, Path(min_length=1, max_length=64)],
    retention: RetentionServiceDep,
) -> None:
    """Remove a partida e todas as linhas ligadas a ela."""
    retention.delete(session_id)


@router.get(
    "/{session_id}",
    summary="Ler estado da partida",
    description=(
        "Retorna situação, escolhas atuais, contratos ativos, rodada atual, decisões com "
        "custo de adoção e histórico. Nunca inclui rodadas futuras nem gabarito antecipado."
    ),
    responses={404: {"model": ErrorResponse, "description": "Partida não encontrada."}},
)
def get_session(
    session_id: Annotated[str, Path(min_length=1, max_length=64)],
    game: GameServiceDep,
) -> SessionStateResponse:
    """Estado público da partida."""
    return game.get_session(session_id)


@router.post(
    "/{session_id}/quote",
    summary="Simular custo e esforço da proposta",
    description=(
        "Calcula custo mensal, saldo efetivo, esforço e violações de contrato/esforço. "
        "Não devolve tempo de resposta, disponibilidade nem nota."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Partida não encontrada."},
        409: {"model": ErrorResponse, "description": "Partida já concluída."},
        422: {"model": ErrorResponse, "description": "Escolhas inválidas."},
    },
)
def quote_proposal(
    session_id: Annotated[str, Path(min_length=1, max_length=64)],
    payload: ChoicesRequest,
    game: GameServiceDep,
) -> QuoteResponse:
    """Orçamento em tempo real antes de colocar a arquitetura no ar."""
    return game.quote(session_id, payload.choices)


@router.post(
    "/{session_id}/rounds/{round_number}/rehearsal",
    summary="Ensaiar proposta da rodada (uma vez por rodada)",
    description=(
        "Simula tempo por fluxo e região, disponibilidade e falhas da proposta atual sem "
        "devolver nota nem dizer se cumpre as metas. Persistido no banco; segunda chamada na "
        "mesma rodada retorna 409 e proposta inválida retorna 422 sem gastar o ensaio."
    ),
    responses={
        404: {"model": ErrorResponse, "description": "Partida ou rodada inexistente."},
        409: {"model": ErrorResponse, "description": "Ensaio já usado ou rodada fora de ordem."},
        422: {"model": ErrorResponse, "description": "Proposta inválida (não gasta o ensaio)."},
    },
)
def rehearse_round(
    session_id: Annotated[str, Path(min_length=1, max_length=64)],
    round_number: Annotated[int, Path(ge=1)],
    payload: ChoicesRequest,
    game: GameServiceDep,
) -> RehearsalResponse:
    """Executa e persiste o único ensaio da rodada atual."""
    return game.rehearse_round(session_id, round_number, payload.choices)


@router.post(
    "/{session_id}/rounds/{round_number}",
    summary="Aplicar escolhas e avaliar rodada",
    description=(
        "Aplica a arquitetura na rodada atual, calcula métricas, gargalo e comparação com a "
        "melhor vizinha válida. Devolve 409 se a rodada já foi jogada ou estiver fora de ordem."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "Proposta viola esforço ou contrato."},
        404: {"model": ErrorResponse, "description": "Partida ou rodada inexistente."},
        409: {"model": ErrorResponse, "description": "Rodada já jogada ou fora de ordem."},
        422: {"model": ErrorResponse, "description": "Escolhas inválidas."},
    },
)
def submit_round(
    session_id: Annotated[str, Path(min_length=1, max_length=64)],
    round_number: Annotated[int, Path(ge=1)],
    payload: ChoicesRequest,
    game: GameServiceDep,
) -> SubmitRoundResponse:
    """Submete e avalia a rodada atual."""
    return game.submit_round(session_id, round_number, payload.choices)
