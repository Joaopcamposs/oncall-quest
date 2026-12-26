"""Tradução das exceções em HTTP: um formato único, com mensagens seguras."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from oncall_realbug.backend.schemas import ErrorResponse, FieldError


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

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Requisição inválida: lista os campos com problema, sem devolver os valores enviados."""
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
        """Erro inesperado: resposta segura; o traceback continua no log do servidor."""
        return ErrorResponses.build(500, ErrorResponse(error="Erro interno. Tente de novo."))
