"""Dependências do FastAPI: tudo que os routers recebem pronto, em vez de criar."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_quest.backend.services.game import GameService
from oncall_quest.backend.services.llm import GeminiClient
from oncall_quest.backend.services.llm_keys import LlmKeyStore
from oncall_quest.backend.services.recorder import SessionRecorder
from oncall_quest.backend.services.retention import SessionRetention


def get_game(request: Request) -> GameService:
    """Entrega o serviço do jogo guardado no estado da aplicação (criado em `create_app`)."""
    return request.app.state.game


def get_recorder(request: Request) -> SessionRecorder:
    """Entrega o serviço de gravação de partidas guardado em `app.state`."""
    return request.app.state.recorder


def get_retention(request: Request) -> SessionRetention:
    """Entrega o serviço de retenção e exclusão de partidas guardado em `app.state`."""
    return request.app.state.retention


def get_llm_keys(request: Request) -> LlmKeyStore | None:
    """Entrega o cofre de chaves LLM da aplicação, ou None quando o recurso está desligado."""
    return request.app.state.llm_keys


def get_gemini(request: Request) -> GeminiClient | None:
    """Entrega o cliente Gemini da aplicação, ou None quando o recurso está desligado."""
    return request.app.state.gemini


def get_default_judge(request: Request) -> bool:
    """Indica se o servidor possui chave Gemini padrão para o juiz."""
    return bool(request.app.state.default_judge)


GameDep = Annotated[GameService, Depends(get_game)]
RecorderDep = Annotated[SessionRecorder, Depends(get_recorder)]
RetentionDep = Annotated[SessionRetention, Depends(get_retention)]
LlmKeysDep = Annotated[LlmKeyStore | None, Depends(get_llm_keys)]
GeminiDep = Annotated[GeminiClient | None, Depends(get_gemini)]
DefaultJudgeDep = Annotated[bool, Depends(get_default_judge)]
