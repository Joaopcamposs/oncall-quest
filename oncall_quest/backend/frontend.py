"""Cache HTTP do front servido pela API: longo nos assets com hash, revalidado nas páginas."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_IMMUTABLE = "public, max-age=31536000, immutable"
# Primeiro trecho dos caminhos que não são do front.
_NOT_FRONTEND = frozenset({"api", "health", "docs", "redoc", "openapi.json"})


class FrontendCacheMiddleware:
    """Middleware ASGI que acrescenta `Cache-Control`, que o `app.frontend` não define."""

    def __init__(self, app: ASGIApp) -> None:
        """Guarda a aplicação ASGI interna."""
        self.app = app

    @staticmethod
    def _cache_control_for(path: str, status: int) -> str | None:
        """`Cache-Control` da resposta; `None` quando o padrão serve (API, docs, erro de página)."""
        root = path.split("/")[1] if path.startswith("/") else ""
        if root == "assets":
            # Sem `no-store`, a CDN guarda o 404 por horas: quem carregasse a página durante a
            # troca de versão continuaria sem o arquivo novo.
            return _IMMUTABLE if status in (200, 206, 304) else "no-store"
        if root in _NOT_FRONTEND or status not in (200, 304):
            return None
        return "no-cache"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Ajusta o cabeçalho no início da resposta; o corpo passa sem mudança."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Montado na shell, o caminho chega com o prefixo do módulo (`/quest/assets/...`).
        path = scope["path"].removeprefix(scope.get("root_path", ""))

        async def send_with_cache(message: Message) -> None:
            """Repassa a mensagem, com o `Cache-Control` quando se aplica."""
            if message["type"] == "http.response.start":
                value = FrontendCacheMiddleware._cache_control_for(path, message["status"])
                if value is not None:
                    MutableHeaders(scope=message)["cache-control"] = value
            await send(message)

        await self.app(scope, receive, send_with_cache)
