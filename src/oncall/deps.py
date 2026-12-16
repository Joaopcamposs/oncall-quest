"""Dependências do FastAPI: tudo que os routers recebem pronto, em vez de criar."""

from typing import Annotated

from fastapi import Depends, Request

from oncall.services.game import GameService


def get_game(request: Request) -> GameService:
    """Entrega o serviço do jogo guardado no estado da aplicação (criado em `create_app`)."""
    return request.app.state.game


GameDep = Annotated[GameService, Depends(get_game)]
