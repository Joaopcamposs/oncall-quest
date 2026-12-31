"""Dependências do FastAPI entregues aos routers a partir de `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_review.backend.services.game import ReviewGameService
from oncall_review.backend.services.retention import RetentionService


def get_game(request: Request) -> ReviewGameService:
    """Entrega o serviço principal criado na fábrica `create_app`."""
    return request.app.state.game


def get_retention(request: Request) -> RetentionService:
    """Entrega o serviço de retenção criado na fábrica `create_app`."""
    return request.app.state.retention


GameDep = Annotated[ReviewGameService, Depends(get_game)]
RetentionDep = Annotated[RetentionService, Depends(get_retention)]
