"""Dependências dos routers: o que foi criado em `create_app` e mora em `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from oncall_realbug.backend.services.missions import MissionCatalog


def get_catalog(request: Request) -> MissionCatalog:
    """O catálogo de missões desta aplicação."""
    return request.app.state.catalog


CatalogDep = Annotated[MissionCatalog, Depends(get_catalog)]
