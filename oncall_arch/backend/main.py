"""Fábrica da aplicação do módulo: nada é criado no import (quem chama é `module.register`)."""

from fastapi import FastAPI

from oncall_arch.backend import __version__
from oncall_arch.backend.db.database import Database
from oncall_arch.backend.errors import register_error_handlers
from oncall_arch.backend.frontend import FrontendCacheMiddleware
from oncall_arch.backend.routers import api
from oncall_arch.backend.services.game import GameService
from oncall_arch.backend.services.retention import RetentionService
from oncall_arch.backend.services.scenario_loader import ScenarioLoader
from oncall_arch.backend.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Monta a aplicação do módulo; conteúdo inválido impede a subida."""
    settings = settings or Settings.from_env()
    loaded_scenarios = ScenarioLoader.load_all(settings.scenarios_dir)
    database = Database(settings.database_url, schema=settings.db_schema)
    database.create_tables()
    retention_service = RetentionService(database)
    retention_service.purge_expired()

    app = FastAPI(title="OnCall Arch API", version=__version__)
    app.state.scenarios = loaded_scenarios
    app.state.database = database
    app.state.game_service = GameService(loaded_scenarios, database)
    app.state.retention_service = retention_service

    register_error_handlers(app)
    app.add_middleware(FrontendCacheMiddleware)
    app.include_router(api.router)
    # Depois dos routers: a API tem prioridade. `/assets` à parte, sem cair no `index.html`.
    app.frontend("/assets", directory=settings.frontend_dir / "assets")
    app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app
