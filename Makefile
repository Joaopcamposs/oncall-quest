# Atalhos de desenvolvimento. Uso: make <alvo> [M=oncall_review]. Sem M, vale para todos os módulos.
.PHONY: install format lint ty check test test-int run front-install front front-check front-build deploy up down logs playtest-report playtest-export playtest-replay

# Módulos achados pelas pastas `oncall_*` da raiz; `M` restringe a um.
MODULES := $(if $(M),$(M),$(wildcard oncall_*))
# Pastas de código Python: sem `M`, a shell entra junto.
CODE := $(if $(M),$(M),app $(MODULES))
FRONTS := $(wildcard $(addsuffix /frontend,$(MODULES)))

# Instala as dependências do backend (Python 3.14) no .venv.
install:
	uv sync

# Formata o código e aplica as correções automáticas do ruff.
format:
	uv run ruff format $(CODE) && uv run ruff check --fix $(CODE)

# Lint + verificação de formatação, sem alterar arquivos.
lint:
	uv run ruff format --check $(CODE) && uv run ruff check $(CODE)

# Checagem de tipos.
ty:
	uv run ty check $(CODE)

# Tudo que deve estar limpo antes de dar uma tarefa como pronta.
check: lint ty

# Testes unitários (sem rede). Uso: make test T=oncall_quest/tests/test_api.py ou make test M=oncall_quest
test:
	uv run pytest $(if $(T),$(T),$(if $(M),$(M)/tests))

# Testes de integração: exigem um Postgres descartável em POSTGRES_TEST_URL.
test-int:
	uv run pytest -m integration $(if $(M),$(M)/tests)

# Site local com reload em http://localhost:8000. Lê o .env, se existir. Outra porta: make run PORT=8102
run:
	uv run fastapi dev --port $(or $(PORT),8000)

# Instala as dependências dos fronts com pnpm.
front-install:
	@set -e; for f in $(FRONTS); do (cd $$f && pnpm install --frozen-lockfile); done

# Servidor de desenvolvimento (Vite) de um módulo; o padrão é o oncall_quest, em http://localhost:5173/quest/.
front:
	cd $(or $(M),oncall_quest)/frontend && pnpm dev

# Lint, checagem de tipos e testes dos fronts.
front-check:
	@set -e; for f in $(FRONTS); do echo "== $$f"; (cd $$f && pnpm lint && pnpm typecheck && pnpm test); done

# Gera o build estático de cada front em <modulo>/frontend/dist/.
front-build:
	@set -e; for f in $(FRONTS); do echo "== $$f"; (cd $$f && pnpm build); done

# Gera os builds e publica a aplicação no FastAPI Cloud.
deploy: front-build
	uv run fastapi deploy

# Sobe o site em Docker, reconstruindo a imagem (tem uma CÓPIA do código).
up:
	docker compose up --build -d --wait

# Derruba o ambiente do Docker.
down:
	docker compose down

# Acompanha os logs da aplicação no Docker.
logs:
	docker compose logs -f app

# Gera relatório Markdown das gravações de partidas. Uso: make playtest-report [DB=sqlite:///...]
playtest-report:
	uv run python -m oncall_quest.playtest.explore $(if $(DB),--db $(DB)) report

# Exporta um JSON por partida gravada. Uso: make playtest-export [DB=sqlite:///...]
playtest-export:
	uv run python -m oncall_quest.playtest.explore $(if $(DB),--db $(DB)) export

# Reaplica uma partida no roteiro atual em memória. Uso: make playtest-replay S=<id> ou F=<arquivo>
playtest-replay:
	uv run python -m oncall_quest.playtest.explore $(if $(DB),--db $(DB)) replay $(if $(S),--session $(S),$(if $(F),--json $(F)))
