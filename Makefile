# Atalhos de desenvolvimento. Uso: make <alvo>.
.PHONY: install format lint ty check test test-int run up down logs

# Instala as dependências (Python 3.14) no .venv.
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

# Sobe a API em Docker, reconstruindo a imagem (a imagem tem uma CÓPIA do código).
up:
	docker compose up --build -d

# Derruba o ambiente do Docker.
down:
	docker compose down

# Acompanha os logs da API.
logs:
	docker compose logs -f api
