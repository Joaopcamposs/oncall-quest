"""Providers de dependência injetada dos routers do OnCall Arch."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_arch.backend.services.game import GameService
from oncall_arch.backend.services.retention import RetentionService


def get_game_service(request: Request) -> GameService:
    """Devolve o serviço de partidas guardado em `app.state`."""
    return request.app.state.game_service


def get_retention_service(request: Request) -> RetentionService:
    """Devolve o serviço de retenção guardado em `app.state`."""
    return request.app.state.retention_service


GameServiceDep = Annotated[GameService, Depends(get_game_service)]
RetentionServiceDep = Annotated[RetentionService, Depends(get_retention_service)]
