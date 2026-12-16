# Estágio 1: build estático do frontend (React + Vite) com Node 22 e pnpm.
FROM node:22-slim AS frontend-builder

WORKDIR /app/frontend
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable

# Dependências primeiro (cache de camada): só reinstala se package.json ou lock mudarem.
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY frontend ./
RUN pnpm build

# Estágio 2: imagem final da aplicação (Python 3.14 + uv, sem Node).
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

# Cenários e build estático do front (relativos ao diretório de execução `/app`).
COPY scenarios ./scenarios
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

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
