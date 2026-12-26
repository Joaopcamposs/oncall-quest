"""Payloads da API do módulo."""

from pydantic import BaseModel


class FieldError(BaseModel):
    """Campo recusado, sem repetir o valor enviado."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Formato único de erro da API."""

    error: str
    details: list[FieldError] | None = None
