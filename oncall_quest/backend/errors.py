"""Tradução das exceções dos serviços em HTTP: um formato único, com mensagens seguras."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from oncall_quest.backend.schemas import ErrorResponse, FieldError
from oncall_quest.backend.services.game import (
    ActionNotAvailableError,
    ArtifactNotFoundError,
    InvalidAnswerError,
    InvalidRoundError,
    InvalidStackError,
    RoundAlreadyAnsweredError,
    RoundLockedError,
    RoundNotFoundError,
    ScenarioNotFoundError,
    SessionNotFoundError,
    TurnConflictError,
    TurnLimitError,
    WrongRoundModeError,
)
from oncall_quest.backend.services.llm import (
    LlmKeyInvalidError,
    LlmServerDisabledError,
    LlmUnavailableError,
)


class ErrorResponses:
    """Construção das respostas JSON padronizadas para os handlers de erro da API."""

    @staticmethod
    def error_response(status_code: int, message: str) -> JSONResponse:
        """Resposta de erro no formato `{"error": ...}`."""
        body = ErrorResponse(error=message)
        return JSONResponse(status_code=status_code, content=body.model_dump(exclude_none=True))

    @staticmethod
    def http_message(status_code: int) -> str:
        """Mensagem em português para os erros de HTTP que o próprio Starlette levanta."""
        match status_code:
            case 404:
                return "Recurso não encontrado."
            case 405:
                return "Método não permitido."
            case _:
                return "Não foi possível atender a requisição."


def register_error_handlers(app: FastAPI) -> None:
    """Registra os handlers de exceção na aplicação."""

    @app.exception_handler(ScenarioNotFoundError)
    async def scenario_not_found(_: Request, exc: ScenarioNotFoundError) -> JSONResponse:
        """Cenário inexistente."""
        return ErrorResponses.error_response(404, "Cenário não encontrado.")

    @app.exception_handler(SessionNotFoundError)
    async def session_not_found(_: Request, exc: SessionNotFoundError) -> JSONResponse:
        """Partida inexistente: o cliente deve limpar a sessão salva e oferecer recomeçar."""
        return ErrorResponses.error_response(404, "Sessão não encontrada.")

    @app.exception_handler(RoundNotFoundError)
    async def round_not_found(_: Request, exc: RoundNotFoundError) -> JSONResponse:
        """Rodada inexistente no cenário da partida."""
        return ErrorResponses.error_response(404, "Rodada não encontrada.")

    @app.exception_handler(ArtifactNotFoundError)
    async def artifact_not_found(_: Request, exc: ArtifactNotFoundError) -> JSONResponse:
        """Artefato inexistente no cenário da partida."""
        return ErrorResponses.error_response(404, "Artefato não encontrado.")

    @app.exception_handler(RoundLockedError)
    async def round_locked(_: Request, exc: RoundLockedError) -> JSONResponse:
        """Rodada futura: o jogador ainda não chegou nela."""
        return ErrorResponses.error_response(403, "Rodada ainda não liberada.")

    @app.exception_handler(RoundAlreadyAnsweredError)
    async def round_already_answered(_: Request, exc: RoundAlreadyAnsweredError) -> JSONResponse:
        """Segunda submissão da mesma rodada."""
        return ErrorResponses.error_response(409, "Rodada já respondida.")

    @app.exception_handler(WrongRoundModeError)
    async def wrong_round_mode(_: Request, exc: WrongRoundModeError) -> JSONResponse:
        """Rota incompatível com o modo (`linear` ou `graph`) da rodada."""
        return ErrorResponses.error_response(409, "Operação incompatível com o modo da rodada.")

    @app.exception_handler(TurnConflictError)
    async def turn_conflict(_: Request, exc: TurnConflictError) -> JSONResponse:
        """Turno duplicado em paralelo."""
        return ErrorResponses.error_response(409, "Turno já registrado; recarregue a rodada.")

    @app.exception_handler(InvalidStackError)
    async def invalid_stack(_: Request, exc: InvalidStackError) -> JSONResponse:
        """Stack desconhecida para o cenário; aponta o campo sem ecoar o valor enviado."""
        body = ErrorResponse(
            error="Requisição inválida.",
            details=[FieldError(field=exc.field, message=exc.message)],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(InvalidRoundError)
    async def invalid_round(_: Request, exc: InvalidRoundError) -> JSONResponse:
        """Rodada desconhecida para o cenário; aponta o campo sem ecoar o valor enviado."""
        body = ErrorResponse(
            error="Requisição inválida.",
            details=[FieldError(field=exc.field, message=exc.message)],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(InvalidAnswerError)
    async def invalid_answer(_: Request, exc: InvalidAnswerError) -> JSONResponse:
        """Resposta que o cenário não aceita; aponta a pergunta, sem repetir o texto enviado."""
        body = ErrorResponse(
            error="Requisição inválida.",
            details=[FieldError(field=f"body.answers.{exc.question_id}", message=exc.message)],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(ActionNotAvailableError)
    async def action_not_available(_: Request, exc: ActionNotAvailableError) -> JSONResponse:
        """Ação ou texto inválido no turno; nunca devolve o texto enviado."""
        body = ErrorResponse(
            error="Requisição inválida.",
            details=[FieldError(field=exc.field, message=exc.message)],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(TurnLimitError)
    async def turn_limit(_: Request, exc: TurnLimitError) -> JSONResponse:
        """Limite de turnos por rodada atingido."""
        body = ErrorResponse(
            error="Limite de turnos excedido.",
            details=[FieldError(field="body", message="Limite de 200 turnos por rodada excedido.")],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(LlmKeyInvalidError)
    async def llm_key_invalid(_: Request, exc: LlmKeyInvalidError) -> JSONResponse:
        """Chave Gemini recusada: aponta o campo sem ecoar o valor enviado."""
        body = ErrorResponse(
            error="Requisição inválida.",
            details=[FieldError(field="body.api_key", message="Chave do Gemini inválida.")],
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(LlmServerDisabledError)
    async def llm_server_disabled(_: Request, exc: LlmServerDisabledError) -> JSONResponse:
        """LLM desligado neste servidor (sem `LLM_KEY_SECRET`)."""
        return ErrorResponses.error_response(503, "LLM indisponível neste servidor.")

    @app.exception_handler(LlmUnavailableError)
    async def llm_unavailable(_: Request, exc: LlmUnavailableError) -> JSONResponse:
        """Falha, timeout ou indisponibilidade ao falar com o Gemini."""
        return ErrorResponses.error_response(
            502, "Não consegui falar com o Gemini agora. Tente de novo em instantes."
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Requisição inválida: lista os campos com problema, sem devolver os valores enviados."""
        details = [
            FieldError(field=".".join(str(part) for part in err["loc"]), message=err["msg"])
            for err in exc.errors()
        ]
        body = ErrorResponse(error="Requisição inválida.", details=details)
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Rota inexistente, método errado etc.: mesmo formato `{"error": ...}` do resto da API."""
        body = ErrorResponse(error=ErrorResponses.http_message(exc.status_code))
        return JSONResponse(
            status_code=exc.status_code,
            content=body.model_dump(exclude_none=True),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def internal_error(_: Request, exc: Exception) -> JSONResponse:
        """Erro inesperado: resposta segura em JSON; o traceback continua no log do servidor."""
        return ErrorResponses.error_response(500, "Erro interno. Tente de novo.")
