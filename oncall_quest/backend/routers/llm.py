"""Rotas de configuração pública e gerenciamento da chave Gemini por partida."""

from fastapi import APIRouter, Response

from oncall_quest.backend.deps import DefaultJudgeDep, GeminiDep, LlmKeysDep
from oncall_quest.backend.schemas import ApiDocs, ConfigResponse, LlmKeyBody, LlmKeyStatus
from oncall_quest.backend.services.llm import LlmServerDisabledError

router = APIRouter(tags=["llm"])


@router.get(
    "/config",
    summary="Configuração pública do servidor",
    description="Informa se o servidor aceita chaves Gemini dos jogadores.",
)
def get_config(llm_keys: LlmKeysDep, default_judge: DefaultJudgeDep) -> ConfigResponse:
    """Indica se o servidor aceita chaves do jogador e se tem chave padrão para o juiz."""
    return ConfigResponse(
        llm_available=llm_keys is not None,
        default_judge=default_judge,
    )


@router.post(
    "/sessions/{session_id}/llm-key",
    summary="Registrar chave Gemini da partida",
    description=(
        "Valida a chave no Gemini e a guarda cifrada por 2 horas ou até o fim da partida. "
        "Nunca devolve nem registra a chave completa."
    ),
    responses=ApiDocs.error_responses([404, 422, 502, 503]),
)
def save_llm_key(
    session_id: str,
    body: LlmKeyBody,
    llm_keys: LlmKeysDep,
    gemini: GeminiDep,
) -> LlmKeyStatus:
    """Valida e grava a chave Gemini cifrada para a partida."""
    if llm_keys is None or gemini is None:
        raise LlmServerDisabledError("LLM indisponível neste servidor.")
    llm_keys.ensure_session(session_id)
    gemini.validate_key(body.api_key)
    return llm_keys.save(session_id, body.api_key)


@router.get(
    "/sessions/{session_id}/llm-key",
    summary="Estado da chave Gemini da partida",
    description="Devolve se há chave ativa, versão mascarada e prazo, nunca a chave.",
    responses=ApiDocs.error_responses([404, 503]),
)
def get_llm_key(session_id: str, llm_keys: LlmKeysDep) -> LlmKeyStatus:
    """Consulta o status da chave Gemini associada à partida."""
    if llm_keys is None:
        raise LlmServerDisabledError("LLM indisponível neste servidor.")
    return llm_keys.status(session_id)


@router.delete(
    "/sessions/{session_id}/llm-key",
    status_code=204,
    summary="Esquecer chave Gemini da partida",
    description="Remove a chave cifrada da partida antes do prazo de expiração.",
    responses=ApiDocs.error_responses([404, 503]),
)
def delete_llm_key(session_id: str, llm_keys: LlmKeysDep) -> Response:
    """Apaga a chave Gemini da partida."""
    if llm_keys is None:
        raise LlmServerDisabledError("LLM indisponível neste servidor.")
    llm_keys.forget(session_id)
    return Response(status_code=204)
