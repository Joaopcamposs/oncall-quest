"""Dependências do FastAPI entregues aos routers a partir de `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_review.backend.services.game import ReviewGameService


def get_game(request: Request) -> ReviewGameService:
    """Entrega o serviço principal criado na fábrica `create_app`."""
    return request.app.state.game


GameDep = Annotated[ReviewGameService, Depends(get_game)]
