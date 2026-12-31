# syntax=docker/dockerfile:1
# Estágio 1: build estático do front de cada módulo (React + Vite) com Node 22 e pnpm.
FROM node:22-slim AS frontend-builder

WORKDIR /app
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable

# `--parents` mantém as pastas: um módulo novo ou removido não muda este arquivo.
COPY brand ./brand
COPY --parents oncall_*/frontend ./
# O armazém do pnpm fica em cache entre builds; cada módulo tem o próprio lockfile.
RUN --mount=type=cache,target=/pnpm-store \
  set -e; for front in oncall_*/frontend; do \
    (cd "$front" && pnpm install --frozen-lockfile --store-dir /pnpm-store && pnpm build); \
  done

# Estágio 2: imagem final da aplicação (Python 3.14 + uv, sem Node).
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Dependências primeiro (cache de camada): só reinstala se o lock mudar.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# Código, conteúdo e builds, relativos ao diretório de execução `/app`.
COPY README.md ./
COPY brand ./brand
COPY app ./app
COPY --parents oncall_*/__init__.py oncall_*/backend oncall_*/scenarios ./
COPY --from=frontend-builder --parents /app/./oncall_*/frontend/dist ./
RUN uv sync --frozen --no-dev

# Roda sem root. O SQLite padrão fica em /app/data, que o usuário `app` pode escrever.
RUN useradd --system --uid 1001 app && mkdir /app/data && chown app /app/data
USER app

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Saudável quando /health responde.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')" || exit 1

# `fastapi run` lê o entrypoint do pyproject (`app.asgi:app`).
CMD ["fastapi", "run", "--host", "0.0.0.0", "--port", "8000"]
