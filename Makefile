# Atalhos de desenvolvimento. Uso: make <alvo>.
.PHONY: install format lint ty check test test-int run front-install front front-check front-build deploy up down logs

# Instala as dependências do backend (Python 3.14) no .venv.
install:
	uv sync

# Formata o código e aplica as correções automáticas do ruff.
format:
	uv run ruff format . && uv run ruff check --fix .

# Lint + verificação de formatação, sem alterar arquivos.
lint:
	uv run ruff format --check . && uv run ruff check .

# Checagem de tipos.
ty:
	uv run ty check src tests

# Tudo que deve estar limpo antes de dar uma tarefa como pronta.
check: lint ty

# Testes unitários (sem rede, banco em memória). Uso: make test T=tests/test_api.py
test:
	uv run pytest $(T)

# Testes de integração: exigem um Postgres descartável em POSTGRES_TEST_URL.
test-int:
	uv run pytest -m integration

# API local com reload em http://localhost:8000 (/docs para o Swagger). Lê o .env, se existir.
run:
	uv run fastapi dev

# Instala as dependências do frontend com pnpm.
front-install:
	cd frontend && pnpm install --frozen-lockfile

# Sobe o servidor de desenvolvimento do frontend (Vite) em http://localhost:5173.
front:
	cd frontend && pnpm dev

# Lint, checagem de tipos e testes do frontend.
front-check:
	cd frontend && pnpm lint && pnpm typecheck && pnpm test

# Gera o build estático do frontend em frontend/dist/.
front-build:
	cd frontend && pnpm build

# Gera o build do frontend e publica a aplicação no FastAPI Cloud.
deploy: front-build
	uv run fastapi deploy

# Sobe a aplicação (front + API) em Docker, reconstruindo a imagem (tem uma CÓPIA do código).
up:
	docker compose up --build -d

# Derruba o ambiente do Docker.
down:
	docker compose down

# Acompanha os logs da aplicação no Docker.
logs:
	docker compose logs -f app
