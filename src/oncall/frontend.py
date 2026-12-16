"""Política de cache HTTP para os arquivos estáticos do frontend servidos pela API."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
_EXCLUDED_PREFIXES = ("/api", "/docs", "/redoc", "/openapi.json", "/health")
_HTML_FALLBACK_PATHS = frozenset({"/", "/play", "/summary", "/index.html"})


def _is_excluded(path: str) -> bool:
    """Indica rotas de API, saúde e documentação que não recebem cabeçalho de cache do front."""
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in _EXCLUDED_PREFIXES)


def _is_html_front_304(path: str) -> bool:
    """Identifica rotas de página do front em respostas 304 (que não trazem Content-Type)."""
    if path in _HTML_FALLBACK_PATHS or path.endswith(".html"):
        return True
    last_segment = path.rsplit("/", 1)[-1]
    return "." not in last_segment


def _cache_control_for(path: str, status: int, content_type: str) -> str | None:
    """Calcula o valor de `Cache-Control` conforme o caminho, o status e o tipo da resposta."""
    if _is_excluded(path):
        return None
    if path.startswith("/assets/"):
        if status in (200, 206, 304) and not content_type.startswith("text/html"):
            return _IMMUTABLE_CACHE
        if status in (200, 304) and content_type.startswith("text/html"):
            return "no-cache"
        return None
    if status in (200, 304) and (
        content_type.startswith("text/html") or (status == 304 and _is_html_front_304(path))
    ):
        return "no-cache"
    return None


class FrontendCacheMiddleware:
    """Middleware ASGI puro que define `Cache-Control` para os arquivos do frontend."""

    def __init__(self, app: ASGIApp) -> None:
        """Guarda a aplicação ASGI interna."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Intercepta respostas GET/HEAD do front para aplicar a política de cache."""
        if scope["type"] != "http" or scope.get("method") not in ("GET", "HEAD"):
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))

        async def send_with_cache(message: Message) -> None:
            """Adiciona `Cache-Control` no início da resposta quando aplicável."""
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                content_type = headers.get("content-type", "").lower()
                cache_control = _cache_control_for(path, int(message["status"]), content_type)
                if cache_control is not None:
                    headers["cache-control"] = cache_control
            await send(message)

        await self.app(scope, receive, send_with_cache)
