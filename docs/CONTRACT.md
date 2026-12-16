# Contrato técnico (fonte única de verdade)

Backend, frontend, conteúdo e identidade visual dependem deste documento. Mudou algo aqui? Abra PR só deste arquivo e avise os outros.

## Layout do repositório

```
src/oncall/         API FastAPI (pacote `oncall`): routers/, services/, domain/, db/
tests/              testes do backend
frontend/           React + Vite + TypeScript + Tailwind (build em frontend/dist, fora do git)
scenarios/<id>/     scenario.yaml (meta) + rounds/rNN.yaml (uma rodada por arquivo)
docs/brand/         identidade visual (logo, paleta, guia)
docs/               CONTRACT.md, STORY.md, DEPLOY.md
pyproject.toml      dependências e entrypoint do FastAPI (na raiz, como o FastAPI Cloud espera)
Makefile            atalhos de desenvolvimento
Dockerfile          multi-stage: builda o front e roda a API
docker-compose.yml  sobe a aplicação (API + front na mesma porta)
```

Em produção há **um só processo**: o FastAPI serve a API em `/api` e o build do Vite em `/`. Em desenvolvimento, o Vite (porta 5173) faz proxy de `/api` para a API (porta 8000).

## Formato do cenário (YAML)

`scenarios/<id>/scenario.yaml`:

```yaml
id: natal-2026
title: "A Noite em que o Natal Quase Não Chegou"
summary: "texto curto para a tela de seleção"
difficulty: medio            # facil | medio | dificil
estimated_minutes: 30
tags: [python, fastapi, postgres, gke, pubsub, redis]
characters:
  - { id: rafael, name: "Rafael", role: "CTO" }
glossary:                    # termos de infra explicados para quem é backend
  - { term: "Pod", definition: "..." }
```

`scenarios/<id>/rounds/r01.yaml` (r02, r03, ...):

```yaml
id: r01
order: 1
title: "Triagem"
clock: "21h07"               # horário em jogo
narrative: |                 # markdown
  ...
artifacts:                   # tudo que o jogador pode abrir; TODOS visíveis desde o início da rodada
  - id: dash-overview
    type: dashboard          # dashboard | code | stacktrace | log | chat | config | diagram | note
    title: "Visão geral (Cloud Monitoring)"
    language: null           # para type=code: python, yaml, sql...
    content: |               # markdown/texto. dashboard pode usar tabela markdown
      ...
    red_herring: false       # pista falsa de propósito (NÃO é exposto pela API ao jogador)
questions:
  - { id: q1, prompt: "O que você olha primeiro, e por quê?", max_chars: 1500 }
rubric:
  - id: c-pool
    question_id: q1          # em qual resposta procurar; use "*" para procurar em todas
    label: "Identificou esgotamento do pool de conexões"
    kind: concept            # concept | evidence | penalty
    points: 2                # penalty usa pontos negativos
    match:                   # AND entre grupos, OR dentro de cada grupo
      - ["pool", "queuepool", "conexoes esgotad", "/pool.{0,20}(cheio|esgot)/"]
    feedback_hit: "..."
    feedback_miss: "..."
  - id: e-opened-code
    kind: evidence           # acerta se o jogador abriu estes artefatos antes de responder
    label: "Abriu o stacktrace e o código antes de concluir"
    points: 1
    requires_artifacts_opened: [stacktrace-sentry, code-home]
outcome:
  explanation: |             # markdown, mostrado DEPOIS da resposta ("o que realmente aconteceu")
    ...
  next_narrative: |          # opcional: gancho para a próxima rodada
    ...
golden_answers:              # usados nos testes do motor de pontuação
  - label: good              # good | medium | bad
    answers: { q1: "...", q2: "...", q3: "..." }
    expected_hits: [c-pool, e-opened-code]   # ids que DEVEM acertar
    expected_misses: [c-penalty-blame]       # ids que NÃO devem acertar
    opened_artifacts: [stacktrace-sentry, code-home]
```

Regras de validação (conteúdo inválido impede a aplicação de subir):

- Ids de artefato são únicos no **cenário inteiro**, não só na rodada. Se um painel reaparece atualizado, use outro id (`dash-redis-r4`).
- Ids de pergunta e de critério são únicos dentro da rodada; `id` e `order` de rodada são únicos no cenário.
- `penalty` tem pontos negativos; `concept` e `evidence`, positivos.
- `concept` e `penalty` exigem `match`; `evidence` exige `requires_artifacts_opened` com artefatos da própria rodada.
- `golden_answers` só cita perguntas, critérios e artefatos que existem na rodada.

Regras de casamento (`match`): normalizar o texto da resposta (NFKD, remover acentos, minúsculas, colapsar espaços). Cada string do grupo é substring; string entre barras `/.../` é regex (aplicada ao texto normalizado, escreva os padrões já sem acento). Critério acerta se **todos os grupos** tiverem ao menos uma alternativa presente. Com `question_id: "*"`, as respostas são unidas por ` . `, para que um padrão limitado à oração não atravesse de uma resposta para outra. Escreva os padrões sem acento.

Notas: máximo por rodada = soma dos `points` positivos. Nota: S >= 90%, A >= 75%, B >= 55%, C caso contrário (percentual sobre o máximo; penalidades subtraem; mínimo 0).

## API (prefixo /api)

| Método e rota | Corpo | Resposta |
|---|---|---|
| `GET /scenarios` | | `[{id,title,summary,difficulty,estimated_minutes,tags,rounds_count}]` |
| `GET /scenarios/{id}` | | meta + glossário + lista de rodadas `{id,order,title}` |
| `POST /sessions` | `{scenario_id}` | `201` `{session_id, current_round_id}` |
| `GET /sessions/{sid}` | | `{scenario_id, current_round_id, completed_round_ids, total_score, total_max}` |
| `GET /sessions/{sid}/rounds/{rid}` | | rodada pública: `id,order,title,clock,narrative,artifacts[{id,type,title,language,content}],questions[{id,prompt,max_chars}]` (SEM rubric, SEM red_herring, SEM outcome). Só a rodada atual ou já concluídas. |
| `POST /sessions/{sid}/artifacts/{aid}/open` | | `204`. Registra que o jogador abriu o artefato. |
| `POST /sessions/{sid}/rounds/{rid}/answers` | `{answers:{q_id:text}}` | `RoundResult` (abaixo). Só uma submissão por rodada. |
| `GET /sessions/{sid}/summary` | | `{scenario_id, rounds: RoundResult[], total_score, total_max, grade}`: só as rodadas concluídas, na ordem do cenário; `total_max` soma apenas essas rodadas |

Fora do prefixo: `GET /health` responde `{"status": "ok"}`.

### Erros

Todo erro da API tem o formato `{"error": "mensagem segura em português"}`. Erro de validação (422) acrescenta `details: [{field, message}]`, sem devolver o valor enviado. Rota inexistente em `/api/*` responde 404 em JSON, nunca o `index.html`.

| Status | Quando |
|---|---|
| 403 | rodada ainda não liberada |
| 404 | cenário, sessão, rodada ou artefato inexistente |
| 409 | rodada já respondida |
| 422 | corpo inválido, pergunta desconhecida ou resposta acima de `max_chars` |

O cliente deve tratar 404 de sessão como partida perdida: limpa a sessão salva e oferece recomeçar.

`RoundResult`:

```json
{
  "round_id": "r01", "score": 7, "max": 10, "grade": "A",
  "criteria": [{"id":"c-pool","label":"...","kind":"concept","points":2,"earned":2,"hit":true,"feedback":"..."}],
  "explanation": "markdown",
  "next_narrative": "markdown|null",
  "next_round_id": "r02|null"
}
```

### Corretor

`RubricScorer` (determinístico, sem rede) é injetado na fábrica da aplicação e tem um único método público:

```python
class RubricScorer:
    def score(self, round: Round, answers: dict[str, str], opened_artifacts: set[str]) -> RoundResult: ...
```

Esse é o ponto de troca para um futuro juiz LLM. Não há `Protocol` enquanto existir uma só implementação: a interface comum nasce junto com a segunda, quando soubermos o que um corretor com rede exige (latência, falha, custo).

## Front servido pela API

- `GET /` e as rotas do React Router (`/play`, `/summary`) devolvem o `index.html`; as rotas da API têm prioridade.
- `/assets/*` (nomes com hash do Vite): `Cache-Control: public, max-age=31536000, immutable`.
- `index.html`: `Cache-Control: no-cache`.
- Arquivo estático inexistente responde 404, não o `index.html`; em `/assets`, com `Cache-Control: no-store`, para a CDN não guardar o erro.

## Configuração (variáveis de ambiente)

| Variável | Padrão | Uso |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/oncall.db` | banco das partidas; em produção, Postgres (`postgresql://...`) |
| `DB_SCHEMA` | `oncall` | schema das tabelas no Postgres, criado na subida se não existir; o SQLite ignora |
| `SCENARIOS_DIR` | `scenarios` | pasta dos cenários |
| `FRONTEND_DIR` | `frontend/dist` | build do front |
| `CORS_ORIGINS` | vazio | origens extras, separadas por vírgula; vazio = mesma origem |

Caminhos relativos partem da raiz do projeto, que é o diretório de execução.

## Tokens de identidade visual (nomes fixos)

A identidade visual define estes custom properties em `frontend/src/brand/tokens.css` (modo escuro padrão, claro opcional via `[data-theme="light"]`). O frontend usa APENAS estes nomes:

`--color-bg`, `--color-surface`, `--color-surface-2`, `--color-border`, `--color-text`, `--color-text-muted`, `--color-accent`, `--color-accent-contrast`, `--color-ok`, `--color-warn`, `--color-danger`, `--font-sans`, `--font-mono`, `--radius`, `--shadow`.

Ativos entregues por `docs/brand/`: `logo.svg` (horizontal), `logo-mark.svg` (ícone), `favicon.svg`, `brand.md` (guia). O frontend copia/importa de lá.

## Convenções

- Padrões de código e fluxo de trabalho: `AGENTS.md`.
- Python 3.14, `uv`, `ruff`, `ty`, `pytest -x --tb=short -q`.
- Frontend: Node 22, pnpm, TypeScript estrito.
- Conteúdo em português do Brasil. Código e identificadores em inglês; docstrings e comentários em português.
- Commits convencionais (`feat:`, `fix:`, `docs:`, `chore:`).
