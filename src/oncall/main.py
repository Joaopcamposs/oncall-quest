"""Fábrica da aplicação FastAPI: nada é criado no import (quem instancia é `oncall.asgi`)."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oncall import __version__
from oncall.db.database import Database
from oncall.errors import register_error_handlers
from oncall.frontend import FrontendCacheMiddleware
from oncall.routers import api, health
from oncall.services.game import GameService
from oncall.services.llm import GeminiClient, RafaelDirector
from oncall.services.llm_keys import DEFAULT_LLM_KEY_TTL_SECONDS, LlmKeyStore
from oncall.services.scenario_loader import ScenarioLoader
from oncall.services.scorer import RubricScorer
from oncall.settings import Settings


def create_app(
    settings: Settings | None = None,
    scorer: RubricScorer | None = None,
    gemini: GeminiClient | None = None,
) -> FastAPI:
    """Monta a aplicação; sem argumentos, lê o ambiente. Cenário inválido impede a subida.

    Nos testes, passe `Settings` apontando para os cenários de teste e um banco em memória.
    `scorer` e `gemini` são os pontos de troca para injeção em testes.
    """
    settings = settings or Settings.from_env()
    oncall_logger = logging.getLogger("oncall")
    oncall_logger.setLevel(logging.INFO)
    if not oncall_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        oncall_logger.addHandler(handler)

    scenarios = ScenarioLoader(settings.scenarios_dir).load_all()
    database = Database(settings.database_url, settings.db_schema)
    database.create_tables()

    app = FastAPI(title="OnCall Quest API", version=__version__)
    if settings.llm_key_secret:
        llm_keys: LlmKeyStore | None = LlmKeyStore(
            database, settings.llm_key_secret, DEFAULT_LLM_KEY_TTL_SECONDS
        )
        gemini_client: GeminiClient | None = gemini or GeminiClient(
            settings.llm_model,
            settings.llm_timeout_seconds,
            settings.llm_thinking_level,
        )
        director: RafaelDirector | None = RafaelDirector(gemini_client)
    else:
        llm_keys = None
        gemini_client = None
        director = None
    app.state.llm_keys = llm_keys
    app.state.gemini = gemini_client
    app.state.game = GameService(
        scenarios,
        database,
        scorer or RubricScorer(),
        director=director,
        keys=llm_keys,
        max_llm_calls=settings.llm_max_calls_per_session,
    )

    register_error_handlers(app)
    app.add_middleware(FrontendCacheMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
        )
    app.include_router(health.router)
    app.include_router(api.router)
    # Registrado depois dos routers: rotas da API têm prioridade sobre o fallback do front.
    # `/assets` fica à parte, sem fallback: arquivo inexistente é 404, nunca o `index.html`.
    app.frontend("/assets", directory=settings.frontend_dir / "assets")
    app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app
