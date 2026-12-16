"""Fábrica da aplicação FastAPI: nada é criado no import (quem instancia é `oncall.asgi`)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oncall import __version__
from oncall.db.database import Database
from oncall.errors import register_error_handlers
from oncall.frontend import FrontendCacheMiddleware
from oncall.routers import api, health
from oncall.services.game import GameService
from oncall.services.scenario_loader import ScenarioLoader
from oncall.services.scorer import RubricScorer
from oncall.settings import Settings


def create_app(settings: Settings | None = None, scorer: RubricScorer | None = None) -> FastAPI:
    """Monta a aplicação; sem argumentos, lê o ambiente. Cenário inválido impede a subida.

    Nos testes, passe `Settings` apontando para os cenários de teste e um banco em memória.
    `scorer` é o ponto de troca do corretor (hoje só existe o `RubricScorer`).
    """
    settings = settings or Settings.from_env()
    scenarios = ScenarioLoader(settings.scenarios_dir).load_all()
    database = Database(settings.database_url, settings.db_schema)
    database.create_tables()

    app = FastAPI(title="OnCall Quest API", version=__version__)
    app.state.game = GameService(scenarios, database, scorer or RubricScorer())

    register_error_handlers(app)
    app.add_middleware(FrontendCacheMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )
    app.include_router(health.router)
    app.include_router(api.router)
    # Registrado depois dos routers: rotas da API têm prioridade sobre o fallback do front.
    # `/assets` fica à parte, sem fallback: arquivo inexistente é 404, nunca o `index.html`.
    app.frontend("/assets", directory=settings.frontend_dir / "assets")
    app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app
