# Imagem da API: Python 3.14 + uv, camada de dependências em cache e usuário sem privilégios.
# O build do front entra num PR seguinte; por enquanto a imagem serve só a API.
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Dependências primeiro (cache de camada): só reinstala se o lock mudar.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY README.md ./
RUN uv sync --frozen --no-dev

# Cenários ficam em /app/scenarios (padrão de SCENARIOS_DIR, relativo ao diretório de execução).
COPY scenarios ./scenarios

# Roda sem root. O SQLite padrão fica em /app/data, que o usuário `app` pode escrever.
RUN useradd --system --uid 1001 app && mkdir /app/data && chown app /app/data
USER app

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Saudável quando /health responde.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')" || exit 1

# `fastapi run` lê o entrypoint do pyproject (`oncall.asgi:app`).
CMD ["fastapi", "run", "--host", "0.0.0.0", "--port", "8000"]
