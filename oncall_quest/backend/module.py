"""Ponto de registro do módulo na shell (contrato em docs/MODULES.md, na raiz do repo)."""

from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from oncall_quest.backend.main import create_app

PREFIX = "/quest"
# Páginas que existiam na raiz antes da separação em módulos: links salvos continuam valendo.
LEGACY_PAGES = ("/play", "/summary", "/docs", "/redoc", "/openapi.json")


@dataclass(frozen=True, slots=True)
class ModuleCard:
    """O que a home mostra sobre o módulo."""

    path: str
    name: str
    title: str
    summary: str
    duration: str


class LegacyApi:
    """Responde `/api/*` com a aplicação do módulo, sem redirecionar.

    A API foi publicada na raiz e o front a chama nesse endereço. Um redirecionamento quebraria
    clientes que não o seguem em `POST`.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Guarda a aplicação do módulo, a mesma montada em `/quest`."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Desfaz o prefixo que o `mount` descontou: as rotas do módulo já começam com `/api`."""
        legacy_scope = dict(scope)
        legacy_scope["root_path"] = scope.get("app_root_path", "")
        await self.app(legacy_scope, receive, send)


def redirect_to_module(request: Request) -> RedirectResponse:
    """Redireciona um endereço antigo para o mesmo caminho dentro do módulo, com a query."""
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(f"{PREFIX}{request.url.path}{query}")


def register(app: FastAPI) -> ModuleCard:
    """Monta o jogo em `/quest`, mantém os endereços antigos e descreve o cartão da home."""
    module_app = create_app()
    app.mount(PREFIX, module_app)
    app.mount("/api", LegacyApi(module_app))
    for page in LEGACY_PAGES:
        app.add_api_route(page, redirect_to_module, methods=["GET"], include_in_schema=False)
    return ModuleCard(
        path=f"{PREFIX}/",
        name="OnCall Quest",
        title="Plantão guiado",
        summary="Investigue um incidente de produção rodada a rodada e responda ao CTO na call.",
        duration="cerca de 40 min",
    )
