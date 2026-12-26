"""Prefixo `/api`: reúne os routers da API e fecha com um 404 em JSON para o que não existe."""

from fastapi import APIRouter, HTTPException

from oncall_quest.backend.routers import llm, scenarios, sessions

router = APIRouter(prefix="/api")
router.include_router(llm.router)
router.include_router(scenarios.router)
router.include_router(sessions.router)


# Registrada por último no prefixo, de propósito: com o front servido em `/` (que devolve o
# `index.html` para qualquer GET), uma rota inexistente em `/api` cairia nele em vez de um 404.
@router.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    include_in_schema=False,
)
def api_not_found() -> None:
    """Rota inexistente sob `/api`: 404 em JSON, nunca a página do front."""
    raise HTTPException(status_code=404)
