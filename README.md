# OnCall Quest

> Plantão Dev Game: investigue incidentes reais de produção, responda como engenheiro de plantão e seja avaliado por critério.

Você é o engenheiro de plantão. O alerta toca, a história se desenrola em rodadas, e você investiga artefatos
(dashboards, stacktraces, código do deploy, logs, chat) antes de decidir. Cada rodada termina com pontuação
por critério e a explicação do que realmente aconteceu.

## Status

Em construção. Primeiro cenário: **"A Noite em que o Natal Quase Não Chegou"**
(FastAPI + Postgres + Redis + Pub/Sub + GKE: esgotamento de pool de conexões, N+1, cobrança duplicada).

## Stack

- Backend: FastAPI, Pydantic v2, SQLModel (SQLite local, Postgres em produção pela mesma `DATABASE_URL`)
- Frontend: React + Vite + TypeScript + Tailwind
- Cenários: arquivos YAML em `scenarios/` (conteúdo é dado, não código), validados na subida
- Correção das respostas: rubrica determinística (`RubricScorer`, sem LLM na v1), injetada em `create_app`
- Infra: Docker Compose (local); depois FastAPI Cloud

## Rodando

```bash
make install   # uv sync (Python 3.14)
make run       # API em http://localhost:8000 (Swagger em /docs), lê o .env se existir
make test      # testes (make test T=tests/test_api.py para um só)
make check     # ruff + ty
make up        # a mesma API em Docker (make down / make logs)
```

Variáveis de ambiente em `.env.example` (todas opcionais). Contrato da API e dos cenários em [docs/CONTRACT.md](docs/CONTRACT.md); padrões de código em [AGENTS.md](AGENTS.md); decisões em [DIARIO.md](DIARIO.md).

## Estrutura

```
src/oncall/  API (routers/, services/, domain/, db/)
tests/       testes do backend
frontend/    painel de investigação
scenarios/   cenários em YAML
docs/        contrato, história, identidade visual
```
