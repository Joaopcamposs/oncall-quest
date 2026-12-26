"""Fábrica da aplicação do módulo: nada é criado no import (quem chama é `module.register`)."""

from fastapi import FastAPI

from oncall_review.backend import __version__
from oncall_review.backend.errors import register_error_handlers
from oncall_review.backend.frontend import FrontendCacheMiddleware
from oncall_review.backend.routers import api
from oncall_review.backend.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Monta a aplicação do módulo; conteúdo inválido impede a subida."""
    settings = settings or Settings()
    app = FastAPI(title="OnCall Review API", version=__version__)
    register_error_handlers(app)
    app.add_middleware(FrontendCacheMiddleware)
    app.include_router(api.router)
    # Depois dos routers: a API tem prioridade. `/assets` à parte, sem cair no `index.html`.
    app.frontend("/assets", directory=settings.frontend_dir / "assets")
    app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app
