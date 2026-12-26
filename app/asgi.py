"""Entrypoint do servidor: o único módulo que instancia a aplicação no import.

A CLI do FastAPI (`fastapi dev` / `fastapi run`) não aceita fábrica, então aponta para
`app.asgi:app` (ver `[tool.fastapi]` no pyproject).
"""

from app.main import create_app

app = create_app()
