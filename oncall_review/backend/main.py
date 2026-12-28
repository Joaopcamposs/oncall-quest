"""Fábrica da aplicação do módulo: nada é criado no import (quem chama é `module.register`)."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oncall_review.backend import __version__
from oncall_review.backend.db.database import Database
from oncall_review.backend.errors import register_error_handlers
from oncall_review.backend.frontend import FrontendCacheMiddleware
from oncall_review.backend.routers import api
from oncall_review.backend.services.game import ReviewGameService
from oncall_review.backend.services.retention import RetentionService
from oncall_review.backend.services.scenario_loader import ScenarioLoader
from oncall_review.backend.services.scorer import ReviewScorer
from oncall_review.backend.settings import Settings


def create_app(
    settings: Settings | None = None,
    scorer: ReviewScorer | None = None,
    retention: RetentionService | None = None,
) -> FastAPI:
    """Monta a aplicação do módulo; cenário inválido impede a subida."""
    settings = settings or Settings.from_env()
    logger = logging.getLogger("oncall_review")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)

    active_scorer = scorer or ReviewScorer()
    scenarios = ScenarioLoader(settings.scenarios_dir, active_scorer).load_all()
    database = Database(settings.database_url, settings.db_schema)
    database.create_tables()
    active_retention = retention or RetentionService(database)
    active_retention.purge_expired()

    app = FastAPI(title="OnCall Review API", version=__version__)
    app.state.retention = active_retention
    app.state.game = ReviewGameService(scenarios, database, active_scorer, active_retention)
    register_error_handlers(app)
    app.add_middleware(FrontendCacheMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
        )
    app.include_router(api.router)
    # Depois dos routers: a API tem prioridade. `/assets` à parte, sem cair no `index.html`.
    app.frontend("/assets", directory=settings.frontend_dir / "assets")
    app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app
