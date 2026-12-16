# OnCall Quest

> Plantão Dev Game: investigue incidentes reais de produção, responda como engenheiro de plantão e seja avaliado por critério.

Você é o engenheiro de plantão. O alerta toca, a história se desenrola em rodadas, e você investiga artefatos
(dashboards, stacktraces, código do deploy, logs, chat) antes de decidir. Cada rodada termina com pontuação
por critério e a explicação do que realmente aconteceu.

## Status

Em construção. Primeiro cenário: **"A Noite em que o Natal Quase Não Chegou"**
(FastAPI + Postgres + Redis + Pub/Sub + GKE: esgotamento de pool de conexões, N+1, cobrança duplicada).

## Stack planejada

- Backend: FastAPI, Pydantic v2, SQLModel/SQLite
- Frontend: React + Vite + TypeScript + Tailwind
- Cenários: arquivos YAML em `scenarios/` (conteúdo é dado, não código)
- Correção das respostas: rubrica determinística (sem LLM na v1), atrás de uma interface `Scorer`
- Infra: Docker Compose (local); depois Cloud Run

## Estrutura

```
backend/     API, motor de pontuação, testes
frontend/    painel de investigação
scenarios/   cenários em YAML
docs/        design, identidade visual
```
