"""Rotas de partida: abrir sessão, ler a rodada, abrir artefatos, responder e ver o resumo."""

from fastapi import APIRouter, Response

from oncall.deps import GameDep
from oncall.schemas import (
    AnswersBody,
    CreateSession,
    PublicRound,
    RoundResult,
    SessionCreated,
    SessionState,
    Summary,
    error_responses,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post(
    "",
    status_code=201,
    summary="Abrir uma partida",
    description="Cria a sessão no cenário escolhido, já apontando para a primeira rodada.",
    responses=error_responses([404, 422]),
)
def create_session(body: CreateSession, game: GameDep) -> SessionCreated:
    """Abre uma partida; 404 se o cenário não existir."""
    return game.create_session(body.scenario_id)


@router.get(
    "/{session_id}",
    summary="Andamento da partida",
    description="Rodada atual, rodadas concluídas e pontos. 404 significa partida perdida.",
    responses=error_responses([404]),
)
def get_session(session_id: str, game: GameDep) -> SessionState:
    """Estado da partida."""
    return game.get_state(session_id)


@router.get(
    "/{session_id}/summary",
    summary="Resumo da partida",
    description=(
        "Resultado das rodadas concluídas, na ordem do cenário. O máximo soma apenas essas rodadas."
    ),
    responses=error_responses([404]),
)
def get_summary(session_id: str, game: GameDep) -> Summary:
    """Resumo com a nota final das rodadas já respondidas."""
    return game.get_summary(session_id)


@router.get(
    "/{session_id}/rounds/{round_id}",
    summary="Ler uma rodada",
    description=(
        "Narrativa, artefatos e perguntas, sem rubrica, sem pistas falsas e sem desfecho. "
        "Só a rodada atual ou as já concluídas."
    ),
    responses=error_responses([403, 404]),
)
def get_round(session_id: str, round_id: str, game: GameDep) -> PublicRound:
    """Visão pública da rodada; 403 se ainda não foi liberada."""
    return PublicRound.from_round(game.get_round(session_id, round_id))


@router.post(
    "/{session_id}/artifacts/{artifact_id}/open",
    status_code=204,
    summary="Abrir um artefato",
    description="Registra que o jogador abriu o artefato; repetir a chamada não muda nada.",
    responses=error_responses([403, 404]),
)
def open_artifact(session_id: str, artifact_id: str, game: GameDep) -> Response:
    """Marca o artefato como aberto, o que alimenta os critérios de evidência."""
    game.open_artifact(session_id, artifact_id)
    return Response(status_code=204)


@router.post(
    "/{session_id}/rounds/{round_id}/answers",
    summary="Responder uma rodada",
    description=(
        "Corrige as respostas pela rubrica e guarda o resultado. "
        "Só uma submissão por rodada; devolve nota, critérios e o que realmente aconteceu."
    ),
    responses=error_responses([403, 404, 409, 422]),
)
def submit_answers(session_id: str, round_id: str, body: AnswersBody, game: GameDep) -> RoundResult:
    """Corrige e guarda a rodada."""
    return game.submit_answers(session_id, round_id, body.answers)
