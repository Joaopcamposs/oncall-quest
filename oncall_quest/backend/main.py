"""Fábrica da aplicação FastAPI: nada é criado no import (quem chama é `module.register`)."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from oncall_quest.backend import __version__
from oncall_quest.backend.db.database import Database
from oncall_quest.backend.errors import register_error_handlers
from oncall_quest.backend.frontend import FrontendCacheMiddleware
from oncall_quest.backend.routers import api, health
from oncall_quest.backend.services.game import GameService
from oncall_quest.backend.services.judge import RubricJudge
from oncall_quest.backend.services.llm import GeminiClient
from oncall_quest.backend.services.llm_keys import DEFAULT_LLM_KEY_TTL_SECONDS, LlmKeyStore
from oncall_quest.backend.services.recorder import SessionRecorder
from oncall_quest.backend.services.report import ReportWriter
from oncall_quest.backend.services.retention import SessionRetention
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings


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
    oncall_logger = logging.getLogger("oncall_quest")
    oncall_logger.setLevel(logging.INFO)
    if not oncall_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        oncall_logger.addHandler(handler)

    scenarios = ScenarioLoader(settings.scenarios_dir).load_all()
    database = Database(settings.database_url, settings.db_schema)
    database.create_tables()
    retention = SessionRetention(database)
    retention.purge_expired()

    app = FastAPI(title="OnCall Quest API", version=__version__)
    llm_keys: LlmKeyStore | None = (
        LlmKeyStore(database, settings.llm_key_secret, DEFAULT_LLM_KEY_TTL_SECONDS)
        if settings.llm_key_secret
        else None
    )
    has_llm = bool(settings.llm_key_secret or settings.llm_default_api_key)
    gemini_client: GeminiClient | None = (
        (
            gemini
            or GeminiClient(
                settings.llm_model,
                settings.llm_timeout_seconds,
                settings.llm_thinking_level,
            )
        )
        if has_llm
        else None
    )
    judge = RubricJudge(gemini_client) if gemini_client is not None else None
    report_writer = ReportWriter(gemini_client) if gemini_client is not None else None
    app.state.llm_keys = llm_keys
    app.state.gemini = gemini_client
    app.state.default_judge = bool(settings.llm_default_api_key)
    app.state.retention = retention
    app.state.recorder = SessionRecorder(scenarios, database)
    app.state.game = GameService(
        scenarios,
        database,
        scorer or RubricScorer(),
        keys=llm_keys,
        judge=judge,
        default_api_key=settings.llm_default_api_key,
        report_writer=report_writer,
        retention=retention,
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
