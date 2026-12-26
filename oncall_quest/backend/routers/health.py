"""Rota de saúde do serviço, fora do prefixo `/api`."""

from fastapi import APIRouter

from oncall_quest.backend.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="Estado do serviço",
    description="Confirma que a API está de pé. Usada pelo healthcheck do Docker.",
)
def get_health() -> HealthResponse:
    """Responde `ok` enquanto o processo atende requisições."""
    return HealthResponse(status="ok")
