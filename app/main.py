"""Fábrica da shell: home, saúde e um `register` por módulo. Regra de jogo nenhuma vive aqui."""

import logging
from importlib import import_module
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.registry import MODULES

# Relativos ao diretório de execução (a raiz do projeto), nunca ao arquivo do código.
SHELL_DIR = Path("app")
BRAND_TOKENS = Path("brand/tokens.css")
# A home muda a cada deploy; o navegador revalida antes de usar a cópia.
REVALIDATE = {"Cache-Control": "no-cache"}

logger = logging.getLogger(__name__)


class ModuleCard(BaseModel):
    """Cartão de um módulo na home. Cada módulo devolve a própria classe com estes campos."""

    model_config = ConfigDict(from_attributes=True)

    path: str
    name: str
    title: str
    summary: str
    duration: str


class Health(BaseModel):
    """Resposta de `/health`."""

    status: str


class Shell:
    """Páginas da shell, com os cartões dos módulos já registrados."""

    def __init__(self, cards: list[ModuleCard]) -> None:
        """Guarda os cartões na ordem do registro."""
        self.cards = cards
        self.templates = Jinja2Templates(directory=SHELL_DIR / "templates")

    def home(self, request: Request) -> HTMLResponse:
        """Página inicial com um cartão por módulo."""
        return self.templates.TemplateResponse(
            request, "home.html", {"cards": self.cards}, headers=REVALIDATE
        )

    async def not_found(
        self, request: Request, exc: StarletteHTTPException
    ) -> HTMLResponse | JSONResponse:
        """Endereço fora dos módulos: página com o caminho de volta, ou JSON para quem pede API."""
        if exc.status_code == 404 and "text/html" in request.headers.get("accept", ""):
            return self.templates.TemplateResponse(request, "404.html", {}, status_code=404)
        message = (
            "Recurso não encontrado."
            if exc.status_code == 404
            else "Não foi possível atender a requisição."
        )
        return JSONResponse({"error": message}, status_code=exc.status_code, headers=exc.headers)

    @staticmethod
    def health() -> Health:
        """Responde `ok` enquanto o processo atende requisições."""
        return Health(status="ok")

    @staticmethod
    def tokens() -> FileResponse:
        """Cores e fontes da marca, o único arquivo comum aos módulos."""
        return FileResponse(BRAND_TOKENS, media_type="text/css", headers=REVALIDATE)

    @staticmethod
    def touch_icon() -> FileResponse:
        """Ícone da tela de início; o iOS o procura na raiz se a página não o declara."""
        return FileResponse(SHELL_DIR / "static/apple-touch-icon.png", headers=REVALIDATE)


def redirect_to_slash(request: Request) -> RedirectResponse:
    """Leva `/modulo` para `/modulo/` com endereço relativo, que funciona atrás de proxy HTTPS."""
    return RedirectResponse(f"{request.url.path}/")


def create_app(modules: list[str] = MODULES) -> FastAPI:
    """Monta a shell com os módulos pedidos; conteúdo inválido em qualquer um impede a subida."""
    app = FastAPI(title="OnCall", docs_url=None, redoc_url=None, openapi_url=None)
    cards: list[ModuleCard] = []
    for name in modules:
        card = ModuleCard.model_validate(import_module(name).register(app))
        app.add_api_route(card.path.rstrip("/"), redirect_to_slash, methods=["GET"])
        cards.append(card)
        logger.info("módulo %s montado em %s", name, card.path)

    shell = Shell(cards)
    app.add_api_route("/", shell.home, methods=["GET"], response_class=HTMLResponse)
    app.add_api_route("/health", shell.health, methods=["GET"], response_model=Health)
    app.add_api_route("/brand/tokens.css", shell.tokens, methods=["GET"])
    app.add_api_route("/apple-touch-icon.png", shell.touch_icon, methods=["GET"])
    app.mount("/static", StaticFiles(directory=SHELL_DIR / "static"))
    app.add_exception_handler(StarletteHTTPException, shell.not_found)  # ty: ignore
    return app
