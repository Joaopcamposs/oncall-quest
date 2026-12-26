"""Providers de dependência injetada dos routers do OnCall Arch."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_arch.backend.services.game import GameService


def get_game_service(request: Request) -> GameService:
    """Devolve o serviço de partidas guardado em `app.state`."""
    return request.app.state.game_service


GameServiceDep = Annotated[GameService, Depends(get_game_service)]
