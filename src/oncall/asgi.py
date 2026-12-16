"""Entrypoint do servidor: o único módulo que instancia a aplicação no import.

A CLI do FastAPI (`fastapi dev` / `fastapi run`) não aceita fábrica, então aponta para
`oncall.asgi:app` (ver `[tool.fastapi]` no pyproject). Os testes usam `create_app` direto.
"""

from oncall.main import create_app

app = create_app()
