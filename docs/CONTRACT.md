# Contrato técnico (fonte única de verdade)

Backend, frontend, conteúdo e identidade visual dependem deste documento. Mudou algo aqui? Abra PR só deste arquivo e avise os outros.

## Layout do repositório

```
backend/            FastAPI (pacote `app`), testes em backend/tests
frontend/           React + Vite + TypeScript + Tailwind
scenarios/<id>/     scenario.yaml (meta) + rounds/rNN.yaml (uma rodada por arquivo)
docs/brand/         identidade visual (logo, paleta, guia)
docs/                CONTRACT.md, STORY.md
docker-compose.yml  sobe backend + frontend
```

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

Regras de casamento (`match`): normalizar o texto da resposta (NFKD, remover acentos, minúsculas, colapsar espaços). Cada string do grupo é substring; string entre barras `/.../` é regex (aplicada ao texto normalizado, escreva os padrões já sem acento). Critério acerta se **todos os grupos** tiverem ao menos uma alternativa presente. Escreva os padrões sem acento.

Notas: máximo por rodada = soma dos `points` positivos. Nota: S >= 90%, A >= 75%, B >= 55%, C caso contrário (percentual sobre o máximo; penalidades subtraem; mínimo 0).

## API (prefixo /api)

| Método e rota | Corpo | Resposta |
|---|---|---|
| `GET /scenarios` | | `[{id,title,summary,difficulty,estimated_minutes,tags,rounds_count}]` |
| `GET /scenarios/{id}` | | meta + glossário + lista de rodadas `{id,order,title}` |
| `POST /sessions` | `{scenario_id}` | `{session_id, current_round_id}` |
| `GET /sessions/{sid}` | | `{scenario_id, current_round_id, completed_round_ids, total_score, total_max}` |
| `GET /sessions/{sid}/rounds/{rid}` | | rodada pública: `id,order,title,clock,narrative,artifacts[{id,type,title,language,content}],questions[{id,prompt,max_chars}]` (SEM rubric, SEM red_herring, SEM outcome). Só a rodada atual ou já concluídas. |
| `POST /sessions/{sid}/artifacts/{aid}/open` | | `204`. Registra que o jogador abriu o artefato. |
| `POST /sessions/{sid}/rounds/{rid}/answers` | `{answers:{q_id:text}}` | `RoundResult` (abaixo). Só uma submissão por rodada. |
| `GET /sessions/{sid}/summary` | | resultado de todas as rodadas concluídas + nota final |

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

Interface do corretor (trocável no futuro por um juiz LLM):

```python
class Scorer(Protocol):
    def score(self, round: Round, answers: dict[str, str], opened_artifacts: set[str]) -> RoundResult: ...
```

Implementação v1: `RubricScorer` (determinística, sem rede).

## Tokens de identidade visual (nomes fixos)

A identidade visual define estes custom properties em `frontend/src/brand/tokens.css` (modo escuro padrão, claro opcional via `[data-theme="light"]`). O frontend usa APENAS estes nomes:

`--color-bg`, `--color-surface`, `--color-surface-2`, `--color-border`, `--color-text`, `--color-text-muted`, `--color-accent`, `--color-accent-contrast`, `--color-ok`, `--color-warn`, `--color-danger`, `--font-sans`, `--font-mono`, `--radius`, `--shadow`.

Ativos entregues por `docs/brand/`: `logo.svg` (horizontal), `logo-mark.svg` (ícone), `favicon.svg`, `brand.md` (guia). O frontend copia/importa de lá.

## Convenções

- Python 3.12, `uv`, `ruff`, `pytest -x --tb=short -q`.
- Frontend: Node 22, pnpm, TypeScript estrito.
- Conteúdo em português do Brasil. Código e identificadores em inglês.
- Commits convencionais (`feat:`, `fix:`, `docs:`, `chore:`).
