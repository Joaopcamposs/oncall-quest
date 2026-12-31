"""Tradução das exceções de domínio em respostas HTTP uniformes."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from oncall_arch.backend.schemas import ErrorResponse, FieldError

logger = logging.getLogger(__name__)


class ArchError(Exception):
    """Erro esperado de regra de negócio do OnCall Arch."""

    def __init__(self, status_code: int, message: str) -> None:
        """Guarda o código HTTP e a mensagem segura para o jogador."""
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class NotFoundError(ArchError):
    """Cenário ou partida inexistente."""

    def __init__(self, message: str) -> None:
        """Cria erro HTTP 404."""
        super().__init__(404, message)


class ConflictError(ArchError):
    """Rodada já jogada, fora de ordem ou partida já encerrada."""

    def __init__(self, message: str) -> None:
        """Cria erro HTTP 409."""
        super().__init__(409, message)


class ProposalRejectedError(ArchError):
    """Proposta viola limite de esforço ou contrato vigente."""

    def __init__(self, message: str) -> None:
        """Cria erro HTTP 400."""
        super().__init__(400, message)


class InvalidChoiceError(ArchError):
    """Decisão ou opção desconhecida ou faltante."""

    def __init__(self, message: str) -> None:
        """Cria erro HTTP 422."""
        super().__init__(422, message)


class ErrorResponses:
    """Construção das respostas de erro da API."""

    @staticmethod
    def build(status_code: int, body: ErrorResponse) -> JSONResponse:
        """Resposta no formato `{"error": ...}`, com `details` só quando houver."""
        return JSONResponse(body.model_dump(exclude_none=True), status_code=status_code)

    @staticmethod
    def http_message(status_code: int) -> str:
        """Mensagem em português para os erros que o próprio Starlette levanta."""
        match status_code:
            case 404:
                return "Recurso não encontrado."
            case 405:
                return "Método não permitido."
            case _:
                return "Não foi possível atender a requisição."


def register_error_handlers(app: FastAPI) -> None:
    """Registra os handlers de exceção na aplicação do módulo."""

    @app.exception_handler(ArchError)
    async def arch_error(_: Request, exc: ArchError) -> JSONResponse:
        """Erro de domínio traduzido direto em JSON."""
        return ErrorResponses.build(exc.status_code, ErrorResponse(error=exc.message))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Requisição inválida: lista campos com problema sem ecoar os valores enviados."""
        details = [
            FieldError(field=".".join(str(part) for part in err["loc"]), message=err["msg"])
            for err in exc.errors()
        ]
        return ErrorResponses.build(
            422, ErrorResponse(error="Requisição inválida.", details=details)
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Rota inexistente, método errado etc.: mesmo formato do resto da API."""
        return ErrorResponses.build(
            exc.status_code, ErrorResponse(error=ErrorResponses.http_message(exc.status_code))
        )

    @app.exception_handler(Exception)
    async def internal_error(_: Request, exc: Exception) -> JSONResponse:
        """Erro inesperado: resposta segura; o traceback vai para o log do servidor."""
        logger.exception("Erro interno no oncall_arch", exc_info=exc)
        return ErrorResponses.build(500, ErrorResponse(error="Erro interno. Tente de novo."))
