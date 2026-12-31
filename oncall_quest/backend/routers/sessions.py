"""Rotas de partida: abrir sessão, ler a rodada, abrir artefatos, responder e ver o resumo."""

from fastapi import APIRouter, Response

from oncall_quest.backend.deps import GameDep, RecorderDep, RetentionDep
from oncall_quest.backend.schemas import (
    AnswersBody,
    ApiDocs,
    CreateSession,
    PublicRound,
    RoundResult,
    SessionCreated,
    SessionRecording,
    SessionState,
    Summary,
    TurnRequest,
    TurnState,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post(
    "",
    status_code=201,
    summary="Abrir uma partida",
    description=(
        "Cria a sessão no cenário escolhido, apontando para a primeira rodada "
        "ou para a rodada de treino informada em `round_id`."
    ),
    responses=ApiDocs.error_responses([404, 422]),
)
def create_session(body: CreateSession, game: GameDep) -> SessionCreated:
    """Abre uma partida; 404 sem cenário e 422 se stack, rodada ou nome forem inválidos."""
    return game.create_session(body.scenario_id, body.stack, body.round_id, body.player_name)


@router.get(
    "/{session_id}",
    summary="Andamento da partida",
    description="Rodada atual, rodadas concluídas e pontos. 404 significa partida perdida.",
    responses=ApiDocs.error_responses([404]),
)
def get_session(session_id: str, game: GameDep) -> SessionState:
    """Estado da partida."""
    return game.get_state(session_id)


@router.delete(
    "/{session_id}",
    status_code=204,
    summary="Apagar uma partida",
    description=(
        "Apaga a partida e todos os dados ligados a ela (respostas, turnos, gravação, "
        "nome, relatório, artefatos abertos, treino e chave Gemini). "
        "404 se a partida não existir."
    ),
    responses=ApiDocs.error_responses([404]),
)
def delete_session(session_id: str, retention: RetentionDep) -> Response:
    """Apaga a partida e tudo que depende dela; 404 se não existir."""
    retention.delete(session_id)
    return Response(status_code=204)


@router.get(
    "/{session_id}/recording",
    summary="Gravação da partida",
    description=(
        "Devolve as falas exibidas, perguntas, respostas, telas abertas e tempo por turno, "
        "sem ids de nó, rotas tomadas nem `decided_by`."
    ),
    responses=ApiDocs.error_responses([404]),
)
def get_recording(session_id: str, recorder: RecorderDep) -> SessionRecording:
    """Gravação pública da partida; 404 se a sessão não existir."""
    return recorder.get_recording(session_id)


@router.get(
    "/{session_id}/summary",
    summary="Resumo da partida",
    description=(
        "Resultado das rodadas concluídas, na ordem do cenário. O máximo soma apenas essas rodadas."
    ),
    responses=ApiDocs.error_responses([404]),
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
    responses=ApiDocs.error_responses([403, 404]),
)
def get_round(session_id: str, round_id: str, game: GameDep) -> PublicRound:
    """Visão pública da rodada; 403 se ainda não foi liberada."""
    return game.get_public_round(session_id, round_id)


@router.get(
    "/{session_id}/rounds/{round_id}/turn",
    summary="Estado atual da rodada em turnos",
    description=(
        "Reconstrói nó atual, transcrição, artefatos revelados e ações disponíveis "
        "de uma rodada em grafo."
    ),
    responses=ApiDocs.error_responses([403, 404, 409]),
)
def get_turn(session_id: str, round_id: str, game: GameDep) -> TurnState:
    """Estado atual da rodada em grafo; 409 se a rodada for linear."""
    return game.get_turn(session_id, round_id)


@router.post(
    "/{session_id}/rounds/{round_id}/turns",
    summary="Executar um turno na rodada em grafo",
    description=(
        "Executa a ação escolhida no nó atual e devolve o novo estado. "
        "Ao alcançar um nó com `ending`, conclui a rodada e inclui `result`."
    ),
    responses=ApiDocs.error_responses([403, 404, 409, 422]),
)
def take_turn(session_id: str, round_id: str, body: TurnRequest, game: GameDep) -> TurnState:
    """Executa um turno da rodada em grafo."""
    return game.take_turn(session_id, round_id, body.action_id, body.text)


@router.post(
    "/{session_id}/artifacts/{artifact_id}/open",
    status_code=204,
    summary="Abrir um artefato",
    description="Registra que o jogador abriu o artefato; repetir a chamada não muda nada.",
    responses=ApiDocs.error_responses([403, 404]),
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
    responses=ApiDocs.error_responses([403, 404, 409, 422]),
)
def submit_answers(session_id: str, round_id: str, body: AnswersBody, game: GameDep) -> RoundResult:
    """Corrige e guarda a rodada."""
    return game.submit_answers(session_id, round_id, body.answers)
