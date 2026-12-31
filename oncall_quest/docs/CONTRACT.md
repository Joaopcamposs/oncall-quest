# Contrato técnico (fonte única de verdade)

Backend, frontend, conteúdo e identidade visual dependem deste documento. Mudou algo aqui? Abra PR só deste arquivo e avise os outros.

## Layout do módulo

```
oncall_quest/backend/         API FastAPI: routers/, services/, domain/, db/
oncall_quest/tests/           testes do backend
oncall_quest/frontend/        React + Vite + TypeScript + Tailwind (build em frontend/dist, fora do git)
oncall_quest/scenarios/<id>/  scenario.yaml (meta) + rounds/rNN.yaml + stacks/<stack>/ (overlays opcionais)
oncall_quest/docs/            este contrato e STORY.md
```

O módulo é montado pela shell em `/quest/` (`docs/MODULES.md`, na raiz). A API é publicada em `/api`, o endereço que o front usa, e também responde em `/quest/api`. Em desenvolvimento, o Vite (porta 5173) faz proxy de `/api` para a API (porta 8000). Os caminhos `scenarios/...` abaixo são relativos à pasta do módulo.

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

`scenarios/<id>/rounds/r01.yaml` (r02, r03, ...) tem dois modos via `mode`: `linear` (padrão, formato de formulário único) e `graph` (rodada em turnos, nó a nó).

### Modo linear (`mode: linear`, padrão)

```yaml
id: r01
order: 1
title: "Triagem"
clock: "21h07"               # horário em jogo
mode: linear                 # opcional; padrão é linear
narrative: |                 # markdown
  ...
artifacts:                   # tudo que o jogador pode abrir; TODOS visíveis desde o início da rodada
  - id: dash-overview
    type: dashboard          # dashboard | code | stacktrace | log | chat | config | diagram | note
    title: "Visão geral (Cloud Monitoring)"
    language: null           # para type=code: python, yaml, sql, json, bash, typescript, javascript, toml, text, diff, java, go, csharp, php
    content: |               # markdown/texto. dashboard pode usar tabela markdown
      ...
    red_herring: false       # pista falsa de propósito (NÃO é exposto pela API ao jogador)
questions:
  - { id: q1, prompt: "O que você olha primeiro, e por quê?", max_chars: 1500 }
rubric:
  - id: c-pool
    question_id: q1          # em qual resposta procurar; use "*" para procurar em todas
    label: "Identificou esgotamento do pool de conexões"
    description: "..."       # opcional (concept e penalty): conceito em linguagem neutra para o juiz LLM, sem copiar o feedback; se ausente, usa label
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

### Modo grafo (`mode: graph`)

Uma rodada em grafo não usa `questions`, `outcome` no topo nem `golden_answers`; passa a ter `start`, `nodes` e `golden_paths`. `artifacts` continua sendo o catálogo completo da rodada, mas o jogador só vê os artefatos revelados pelo nó inicial e pelas ações tomadas.

```yaml
id: r01
order: 1
title: "Triagem"
clock: "21h07"               # horário inicial se o nó não definir clock próprio
mode: graph
narrative: |                 # abertura, mostrada antes do primeiro nó
  ...
artifacts: [...]             # mesmo formato do modo linear
start: n-alerta
nodes:
  - id: n-alerta
    clock: "21h07"           # opcional; quando ausente, mantém o último clock visitado ou o da rodada
    messages:                # chegam na primeira visita ao nó, na ordem
      - { from: pagerduty, text: "CRÍTICO: 18% de 5xx na API" }
      - { from: rafael, text: "Preciso de um status em uns 10 minutos." }
    revisit_messages:        # opcional; chegam ao voltar a um nó já visitado (substitui messages)
      - { from: rafael, text: "E então, o que descobriu?" }
    reveal: [dash-overview, chat-slack]   # artefatos revelados ao visitar este nó (cumulativo)
    timer_seconds: 120       # opcional (30 a 600); cronômetro padrão ao entrar no nó
    timer_nudge: "E aí, alguma novidade?" # obrigatório quando há timer_seconds; usado se zerar
    actions:
      - id: a-sentry
        kind: investigate    # investigate | choice | reply
        label: "Abrir o Sentry"
        reveal: [stacktrace-sentry, code-home]   # artefatos revelados por esta ação
        goto: null           # opcional em investigate; se omitido, permanece no nó atual
      - id: a-voltar
        kind: choice
        label: "Voltar ao painel"
        say: "Vou revisar os dados."   # vira fala do jogador na conversa
        goto: n-alerta
      - id: a-status
        kind: reply          # texto livre do jogador
        to: rafael
        prompt: "O que você diz ao Rafael?"
        max_chars: 800       # padrão: 800
        requires_opened: []  # opcional: ação só aparece se estes artefatos foram abertos
        requires_visited: [] # opcional: ação só aparece se estes nós foram visitados
        routes:              # avaliadas na ordem; a primeira que casar vence
          - match: [["max_connections", "max connections"], ["aument", "sub", "dobr"]]
            intent: "Sugerir aumentar max_connections no banco"   # opcional (str): descrição da intenção para o classificador LLM
            goto: n-alt-maxconn
          - match: [["pool", "conex"]]
            opened: [stacktrace-sentry]   # opcional: exige artefatos abertos
            visited: []                   # opcional: exige nós visitados
            goto: n-status-ok
          - goto: n-cobra-evidencia       # rota padrão sem condição, obrigatória e por último
  - id: n-status-ok
    ending: good             # nó final: good | medium | bad
    messages:
      - { from: rafael, text: "Ok. Faz sentido." }
    outcome:                 # obrigatório em todo nó com ending
      explanation: |
        ...
      next_narrative: |      # opcional: gancho para a próxima rodada (varia por desfecho)
        ...
rubric:
  - id: c-pool
    action_id: "*"           # id de uma ação ou "*" para buscar em todas as falas (reply, say de choice e probe:<id>)
    label: "Identificou esgotamento do pool de conexões"
    description: "..."       # opcional (concept e penalty): conceito em linguagem neutra para o juiz LLM, sem copiar o feedback; se ausente, usa label
    probe: "..."             # opcional (apenas concept): pergunta curta e neutra do Rafael feita antes do fim se o critério não acertou na regex e não entrega a resposta
    kind: concept            # concept | evidence | penalty
    points: 2
    match:
      - ["pool", "queuepool"]
    feedback_hit: "..."
    feedback_miss: "..."
  - id: p-maxconn
    kind: penalty
    label: "Mandou aumentar max_connections e derrubou o banco"
    description: "..."       # opcional (concept e penalty): descrição neutra para o juiz LLM
    points: -2
    requires_nodes_visited: [n-alt-maxconn]   # para evidence ou penalty: acerta se todos os nós foram visitados
    feedback_hit: "..."
    feedback_miss: "..."
golden_paths:                # substitui golden_answers no modo graph
  - label: good              # good | medium | bad
    name: "caso-opcional"    # identificador opcional do caso (usado no id do teste)
    turns:
      - action: a-sentry
        open: [stacktrace-sentry]   # artefatos abertos ANTES de enviar o turno (opcional)
      - action: a-status
        text: "O pool de conexões esgotou..."
    expected_ending: good
    expected_hits: [c-pool]
    expected_misses: [p-maxconn]
```

### Stacks por linguagem (overlays)

Um cenário pode oferecer variantes por linguagem/stack sem duplicar história, grafo ou rubrica. A rodada em `rounds/rNN.yaml` (Python) é a base; cada stack fica em `scenarios/<id>/stacks/<stack>/`.

- **Descoberta e padrão:** as stacks são descobertas pelas pastas `stacks/*/stack.yaml` e ordenadas pelo campo `order` (inteiro único). A stack de menor `order` é a padrão do cenário.
- **Sem pasta `stacks/`:** o cenário tem uma stack implícita padrão (`id: "python"`, `order: 0`, `label: "Python · FastAPI"`).
- **Escopo:** overlays só são permitidos em cenários com rodadas `mode: graph`; cenário com rodada `mode: linear` só possui a stack padrão.

`scenarios/<id>/stacks/<stack>/stack.yaml`:

```yaml
id: java
order: 1                     # inteiro único; menor order é a stack padrão
label: "Java · Spring Boot"
player_role: "Engenheiro(a) backend de plantão (Java/Spring Boot)"   # substitui role de `voce`
summary: "..."               # opcional; substitui o summary do cenário
tags: [java, spring, postgres, gke, pubsub, redis]   # opcional; substitui tags do cenário
glossary_override:           # opcional; sobrescreve definições do glossário base por termo
  "Pool de conexões": "..."
glossary_extra:              # opcional; adicionado depois do glossário do cenário
  - { term: "HikariCP", definition: "..." }
terms:                       # opcional; canonicalização: variantes da stack -> termo da base
  - { canonical: "queuepool", variants: ["hikaripool", "hikari", "connection is not available"] }
  - { canonical: "1120", variants: ["560"] }
```

`scenarios/<id>/stacks/<stack>/rounds/rNN.yaml` (tudo opcional, exceto `golden_paths` nas stacks diferentes da padrão):

```yaml
narrative: "..."             # substitui a narrativa da rodada
artifacts:
  code-home:                 # campos ausentes ou null herdam da rodada base
    title: "..."
    language: java
    content: |
      ...
nodes:
  n-var-escala-completo:
    messages:                # substitui a lista inteira
      - { from: rafael, text: "..." }
    revisit_messages:        # substitui a lista inteira
      - { from: rafael, text: "..." }
    timer_nudge: "..."       # substitui timer_nudge do nó
    outcome:                 # campos ausentes herdam do outcome do nó base
      explanation: |
        ...
      next_narrative: |
        ...
    actions:                 # só texto; kind, routes, goto e condições não mudam
      a-status:
        label: "..."
        say: "..."
        prompt: "..."
rubric:
  c-math:
    label: "..."
    feedback_hit: "..."
    feedback_miss: "..."
    match_extra:             # lista de `match` alternativos completos (AND entre grupos, OR no grupo)
      - [["/\\b14 ?[x*×] ?40\\b/", "/\\b560\\b/"]]
golden_paths:                # obrigatório em toda stack != padrão; ao menos o good limpo primeiro e um medium
  - label: good
    turns:
      - action: a-status
        text: "O HikariPool esgotou com 14 x 40 = 560..."
    expected_ending: good
    expected_hits: [c-math]
    expected_misses: []
```

### Regras de validação (conteúdo inválido impede a aplicação de subir)

Gerais:

- Ids de artefato são únicos no **cenário inteiro**, não só na rodada. Se um painel reaparece atualizado, use outro id (`dash-redis-r4`).
- Ids de pergunta e de critério são únicos dentro da rodada; `id` e `order` de rodada são únicos no cenário.
- `penalty` tem pontos negativos; `concept` e `evidence`, positivos.
- `concept` e `penalty` exigem `match` (exceto `penalty` que use `requires_nodes_visited`); `evidence` exige `requires_artifacts_opened` ou `requires_nodes_visited`.
- `probe` só é permitido em critérios `kind: concept` (erro na subida caso contrário).
- Artefatos citados em `requires_artifacts_opened` existem na própria rodada.
- `golden_answers` só cita perguntas, critérios e artefatos que existem na rodada.

Adicionais para `mode: graph`:

- `start` existe nos `nodes`; ids de nó e de ação são únicos na rodada; todo `goto` aponta para nó existente.
- Todo nó é alcançável a partir de `start`.
- De todo nó há caminho até algum nó com `ending` (sem beco sem saída).
- Todo nó sem `ending` tem ao menos uma ação incondicional (sem `requires_opened` nem `requires_visited`).
- Nó com `ending` não tem `actions` e precisa ter `outcome`.
- Nó com `timer_seconds` precisa ter `timer_nudge`, e `timer_seconds` fica entre 30 e 600.
- Todo `reply` termina com uma rota padrão (sem `match`, `opened` nem `visited`).
- `reveal`, `opened` e `requires_opened` só citam artefatos da rodada; `visited` e `requires_visited` só citam nós da rodada.
- Todo artefato da rodada é revelado em algum nó ou ação.
- Na rubrica do grafo, `action_id` (quando diferente de `"*"`) cita uma ação existente na rodada e `requires_nodes_visited` cita nós existentes na rodada.
- `golden_paths` só usa ações disponíveis no momento e chega ao `expected_ending` declarado, citando apenas artefatos e critérios da rodada.

Adicionais para stacks e overlays:

- Cada `stacks/<id>/stack.yaml` tem `id` igual ao nome da pasta e `order` único no cenário.
- Overlay só é permitido em rodada `mode: graph`; cenário com rodada `mode: linear` só tem a stack padrão.
- Toda stack diferente da padrão tem overlay de todas as rodadas do cenário, cada uma com `golden_paths`.
- Ids sobrescritos no overlay (`artifacts`, `nodes`, `actions`, `rubric`) existem na rodada base; não é possível criar nem remover artefato, nó, ação, critério ou rota por overlay.
- `language` do artefato (base ou overlay) é `null` ou um dos valores suportados pelo realce de código: `python`, `yaml`, `sql`, `json`, `bash`, `typescript`, `javascript`, `toml`, `text`, `diff`, `java`, `go`, `csharp`, `php`.
- `match_extra` segue as mesmas regras de formato e validação de `match`.
- A rodada mesclada passa por todas as validações do modo grafo (usando os `golden_paths` do overlay).

Regras de casamento (`match`) e canonicalização: normalizar o texto da resposta (NFKD, remover acentos, minúsculas, colapsar espaços). Em seguida, se a stack da sessão declarar `terms`, o texto normalizado passa pela **canonicalização**: cada variante normalizada é substituída pelo seu `canonical` correspondente por **palavra inteira** (variantes mais longas têm prioridade). A canonicalização vale para as `routes` do grafo e para a rubrica, e atua **apenas na cópia usada para casar** — o texto original enviado pelo jogador é o que fica gravado e exibido na conversa. Cada string do grupo é substring; string entre barras `/.../` é regex (aplicada ao texto normalizado/canonicalizado, escreva os padrões já sem acento). Critério acerta se **todos os grupos** de `match` tiverem ao menos uma alternativa presente **ou** se qualquer um dos `match` alternativos em `match_extra` casar. Com `question_id: "*"` (ou `action_id: "*"` / omitido no grafo), as falas são unidas por ` . `, para que um padrão limitado à oração não atravesse de uma fala para outra (no grafo entram falas de `reply` e `say` de `choice`). Escreva os padrões sem acento.

Notas: máximo por rodada = soma dos `points` positivos. Nota: S >= 90%, A >= 75%, B >= 55%, C caso contrário (percentual sobre o máximo; penalidades subtraem; mínimo 0).

## API (prefixo /api)

| Método e rota | Corpo | Resposta |
|---|---|---|
| `GET /config` | | `{"llm_available": bool, "default_judge": bool}` (se aceita chave do jogador e se há chave padrão no servidor) |
| `GET /scenarios` | | `[{id,title,summary,difficulty,estimated_minutes,tags,rounds_count,stacks:[{id,label}]}]` (`stacks` na ordem de `order`) |
| `GET /scenarios/{id}` | | query opcional `?stack=<id>` (padrão: primeira stack). Devolve meta (`summary`, `tags`, `characters` com `player_role` em `voce`), `glossary` (com `glossary_override` e `glossary_extra`), `stacks` e lista de rodadas `{id,order,title}` mesclados para a stack. Stack inválida responde 422 |
| `POST /sessions` | `{scenario_id, stack?, round_id?, player_name?}` | `201` `{session_id, current_round_id}`. `stack` opcional (padrão: primeira stack do cenário). `round_id` opcional: cria uma partida de **treino** restrita àquela rodada (sem rodada seguinte e sem `next_narrative`). Stack ou `round_id` inválidos respondem 422 em `body.stack` / `body.round_id` sem ecoar o valor |
| `GET /sessions/{sid}` | | `{scenario_id, stack, current_round_id, completed_round_ids, total_score, total_max, practice_round_id, player_name}` |
| `DELETE /sessions/{sid}` | | `204`. Apaga a partida e tudo o que depende dela (abaixo, "Privacidade e prazo"). 404 se não existir (inclusive na segunda vez) |
| `GET /sessions/{sid}/recording` | | `SessionRecording` (abaixo): gravação pública da partida, sem ids de nó, rotas tomadas, `decided_by` nem rubrica de rodada aberta. 404 se a sessão não existir |
| `POST /sessions/{sid}/llm-key` | `{api_key}` | `200` `LlmKeyStatus` (abaixo). Valida a chave no Gemini e a guarda cifrada por 2 horas ou até o fim da partida. `422` em `body.api_key` se inválida; `502` se o Gemini falhar/expirar; `503` se LLM indisponível no servidor |
| `GET /sessions/{sid}/llm-key` | | `LlmKeyStatus` da sessão (nunca devolve a chave) |
| `DELETE /sessions/{sid}/llm-key` | | `204`. Remove a chave da sessão |
| `GET /sessions/{sid}/rounds/{rid}` | | rodada pública mesclada para a `stack` da sessão: `id,order,title,clock,mode,narrative,artifacts[{id,type,title,language,content}],questions[{id,prompt,max_chars}]` (SEM rubric, SEM red_herring, SEM outcome). Só a rodada atual ou já concluídas. Em `mode: graph`, `questions` vem vazio e `artifacts` traz só os revelados até o momento. |
| `GET /sessions/{sid}/rounds/{rid}/turn` | | `TurnState` (abaixo). Apenas para rodadas `mode: graph` (atual ou concluída). |
| `POST /sessions/{sid}/rounds/{rid}/turns` | `{action_id, text?}` | `TurnState` atualizado após executar a ação (ou responder `action_id: "probe"` com `text` até 800 caracteres quando `probe` estiver pendente). Quando o nó alcançado tem `ending` (e não há perguntas `probe` pendentes), conclui a rodada e devolve `result`. Apenas para rodadas `mode: graph`. |
| `POST /sessions/{sid}/artifacts/{aid}/open` | | `204`. Registra que o jogador abriu o artefato. Em `mode: graph`, artefato ainda não revelado responde 404. |
| `POST /sessions/{sid}/rounds/{rid}/answers` | `{answers:{q_id:text}}` | `RoundResult` (abaixo). Só uma submissão por rodada. Responde 409 em rodadas `mode: graph`. |
| `GET /sessions/{sid}/summary` | | `{scenario_id, rounds: RoundResult[], total_score, total_max, grade, report}`: só as rodadas concluídas, na ordem do cenário; `total_max` soma apenas essas rodadas; `report` (`PlayerReport \| null`) é `null` até a última rodada ser concluída |

Fora do prefixo: `GET /health` responde `{"status": "ok"}`.

### Estado do turno (`TurnState`)

```json
{
  "node_id": "n-alerta",
  "clock": "21h07",
  "transcript": [
    {"seq": 0, "from": "rafael", "text": "Preciso de um status.", "kind": "message"},
    {"seq": 1, "from": "player", "text": "Você: Abrir o Sentry", "kind": "action"},
    {"seq": 2, "from": "player", "text": "O pool esgotou...", "kind": "player"}
  ],
  "artifacts": [{"id": "...", "type": "...", "title": "...", "language": null, "content": "..."}],
  "actions": [
    {
      "id": "a-status",
      "kind": "reply",
      "label": "Responder ao Rafael",
      "prompt": "O que você diz ao Rafael?",
      "max_chars": 800
    }
  ],
  "timer": null,
  "probe": null,
  "result": null
}
```

- `transcript[].kind`: `"message"` (mensagem de personagem/sistema do nó), `"player"` (fala em `reply` ou `say` de `choice`) ou `"action"` (nota de ação `investigate`, com texto `"Você: <label>"`, ex.: `"Você: Abrir o Sentry"`).
- Ordem ao executar uma ação que muda de nó: a entrada do jogador (`player` ou `action`) entra antes das mensagens do nó de destino. Em revisitas a um nó já visitado, entram apenas as `revisit_messages` (ou nada), sem repetir `messages`.
- `timer` (`{"seconds": int, "nudge": str} | null`): só vem preenchido no `POST .../turns` quando o turno entra num nó que define `timer_seconds`; `seconds` vem da duração lida do texto do jogador (limitada entre 30 e 600 s) ou do `timer_seconds` do nó quando não há duração explícita, e `nudge` é o `timer_nudge` do nó. O `GET .../turn` sempre devolve `timer: null` (o cronômetro não é salvo).
- `probe` (`{"criterion_id": str, "question": str} | null`): pergunta extra do Rafael antes de concluir uma rodada cujo desfecho não é `bad` (até 2 por rodada, na ordem da rubrica, para critérios `concept` com `probe` ainda não acertados pela regex). Quando `probe` está presente, `actions` vem vazio (`[]`), `result` permanece `null` e o front mostra apenas a caixa de resposta livre, enviando `POST .../turns` com `{"action_id": "probe", "text": "..."}` (`text` obrigatório, até 800 caracteres).
- **Roteiro publicado com partida em andamento:** se a ação já usada saiu do roteiro, a partida segue do nó gravado; se saiu a pergunta extra em que ela estava parada, `probe.question` traz uma pergunta genérica. Só a falta do nó (de origem ou de destino) responde 404.
- `TurnLog.decided_by`: `"regex"`, `"default"` ou `"probe"` (turnos de resposta às perguntas extras, gravados com `action_id = "probe:<criterion_id>"`, sem contar no limite de 200 turnos por rodada).
- Nunca vão para o cliente: `routes`, `rubric`, `red_herring`, `goto`, nós não visitados, `ending` antes do fim e ações cuja condição (`requires_opened` / `requires_visited`) não vale.

### Gravação da partida (`SessionRecording`)

`GET /api/sessions/{sid}/recording` devolve as rodadas com pelo menos uma resposta, na ordem do cenário:

```json
{
  "session_id": "…",
  "scenario_id": "natal-2026",
  "stack": "python",
  "created_at": "2026-12-27T13:57:56Z",
  "practice_round_id": null,
  "player_name": "Ana",
  "rounds": [{
    "round_id": "r01",
    "title": "Triagem",
    "exact": true,
    "steps": [{
      "seq": 0,
      "answered_at": "2026-12-27T13:58:14Z",
      "seconds": 18,
      "shown": [{"seq": 0, "kind": "message", "from": "rafael", "text": "…"}],
      "prompt": "Que erro tá derrubando a API?",
      "answer": "esgotamento de pool",
      "opened": [{"id": "config-cloudsql", "title": "Cloud SQL…"}]
    }],
    "closing": [{"seq": 17, "kind": "message", "from": "rafael", "text": "…"}],
    "result": null
  }]
}
```

- `shown`: falas exibidas entre a resposta anterior e esta (na primeira, a abertura).
- `prompt`: pergunta ou rótulo da ação respondida (na pergunta extra, o texto do `probe`).
- `answer`: texto digitado pelo jogador, fala da escolha (`say`) ou rótulo da ação.
- `seconds`: segundos desde a resposta anterior (na primeira, desde a criação da partida ou o fim da rodada anterior).
- `opened`: telas abertas pela primeira vez desde a resposta anterior.
- `closing`: falas do desfecho; lista vazia enquanto a rodada não terminou.
- `result`: o mesmo `RoundResult` já existente, ou `null`.
- `exact`: `true` quando há snapshot gravado em `RecordedStep` na hora da resposta; `false` quando a partida é anterior à gravação e foi remontada com o roteiro atual (se o roteiro mudou a ponto de impedir a remontagem, as falas são omitidas com `shown: []`).
- Nunca expõe id de nó, rota tomada, `decided_by`, rubrica de rodada aberta nem conteúdo ainda não visto.

### Identificador e nome do jogador

- O id de cada partida nova é um **UUIDv7** em hexadecimal, sem hifens (32 caracteres): ordena por data de criação. Partidas antigas mantêm o UUIDv4 e continuam válidas.
- `player_name` é opcional e vale para uma partida. O servidor tira espaços das pontas e junta espaços repetidos; vazio vira `null`. Mais de 40 caracteres ou caractere de controle responde 422 em `body.player_name`.
- Fica na tabela própria `SessionPlayer` (`session_id`, `name`), porque o banco não tem migração; partida sem nome não tem linha.
- O front mostra o nome no lugar de "Você" como autor das falas do jogador. `transcript[].from` continua `"player"`, e o nome nunca vai para o Gemini nem para o log.

### Privacidade e prazo

As regras comuns a todos os módulos que gravam partida estão em `docs/MODULES.md` ("Partidas gravadas"). No `oncall_quest`:

- `DELETE /sessions/{sid}` apaga a linha de `GameSession` e as de todas as tabelas com `session_id` (respostas, turnos, gravação, nome, relatório, artefatos abertos, treino e chave Gemini). Um treino é outra partida: apagar a original não o apaga, e vice-versa.
- Resposta que estava em correção quando a partida foi apagada termina em 404 e não grava nada.
- O front oferece "Apagar" em "Minhas partidas", na gravação e no resumo, e limpa também o que o navegador guarda daquela partida.

### Relatório final (`PlayerReport` e `ReportSource`)

Ao concluir a última rodada, a API gera e persiste uma única vez `Summary.report`:

```json
{
  "source": "llm",
  "headline": "Você conduziu o plantão com boa técnica.",
  "strengths": ["Identificou o esgotamento do pool."],
  "gaps": ["Faltou detalhar o rollback."],
  "conduct": ["Comunicou prazos com clareza."],
  "study": ["Ajuste de pool_size e max_overflow."]
}
```

- `ReportSource`: `"llm"` (gerado pelo Gemini usando a chave do jogador ou a padrão) ou `"rules"` (gerado de forma determinística pelas regras quando não há chave ou quando o LLM falha).
- Limites: no máximo 5 itens por lista (`strengths`, `gaps`, `conduct`, `study`) e até 300 caracteres por texto.
- Enquanto a partida não conclui a última rodada, `Summary.report` é `null`. Recarregar `/summary` lê o relatório salvo sem chamar o LLM novamente.

### Configuração e chave LLM do jogador (`LlmKeyStatus`)

`GET /api/config`:

```json
{
  "llm_available": true,
  "default_judge": false
}
```

Quando `llm_available` é `false` (servidor sem `LLM_KEY_SECRET`), o cliente esconde o campo de chave do jogador e as rotas `.../llm-key` respondem `503`. Quando `default_judge` é `true` (servidor com `LLM_DEFAULT_API_KEY`), o cliente exibe na abertura da rodada o aviso de que as respostas são enviadas ao Google Gemini para a correção da nota.

`LlmKeyStatus` (retornado por `POST` e `GET /api/sessions/{sid}/llm-key`):

```json
{
  "enabled": true,
  "masked": "AIza…9xQ",
  "expires_at": "2026-12-17T15:37:45Z"
}
```

Quando não há chave ativa na sessão:

```json
{
  "enabled": false,
  "masked": null,
  "expires_at": null
}
```

- `masked`: 4 primeiros caracteres + `"…"` + 3 últimos (`null` quando `enabled` é `false`). A chave completa nunca é devolvida, logada ou gravada no navegador.
- `expires_at`: timestamp ISO-8601 em UTC (`null` quando `enabled` é `false`). A chave expira em 2 horas (7200 s) ou ao fim da última rodada, o que vier antes.
- **Nota de privacidade:** no plano gratuito da API do Gemini, o Google pode usar o conteúdo enviado (prompts e falas da conversa) para melhorar seus produtos, inclusive com revisão humana. O cliente deve exibir esse aviso antes do envio da chave para que o jogador não insira dados pessoais ou informações reais de empresa.

### Erros

Todo erro da API tem o formato `{"error": "mensagem segura em português"}`. Erro de validação (422) acrescenta `details: [{field, message}]`, sem devolver o valor enviado. Rota inexistente em `/api/*` responde 404 em JSON, nunca o `index.html`.

| Status | Quando |
|---|---|
| 403 | rodada ainda não liberada |
| 404 | cenário, sessão, rodada ou artefato inexistente (inclui artefato não revelado em `mode: graph` e sessão cuja `stack` foi removida do cenário) |
| 409 | rodada já respondida/concluída (inclui `POST .../turns` após `ending`), turno duplicado em paralelo (`{"error": "Turno já registrado; recarregue a rodada."}`), ou rota incompatível com o `mode` da rodada (`.../answers` em `graph`, `.../turn(s)` em `linear`) |
| 422 | corpo inválido, `stack` desconhecida/inválida (`body.stack` ou query `stack`), chave do Gemini inválida (`body.api_key`: `"Chave do Gemini inválida."`), pergunta/ação desconhecida ou indisponível no nó atual (inclui ação normal com `probe` pendente ou `action_id: "probe"` sem `probe` pendente), `text` ausente em `reply` ou `probe`, resposta acima de `max_chars` (ou acima de 800 caracteres em `probe`) ou limite de 200 turnos por rodada excedido |
| 502 | falha ou indisponibilidade do Gemini ao validar a chave (`{"error": "Não consegui falar com o Gemini agora. Tente de novo em instantes."}`) |
| 503 | recurso de LLM indisponível neste servidor (`{"error": "LLM indisponível neste servidor."}`) |

O cliente deve tratar 404 de sessão como partida perdida: limpa a sessão salva e oferece recomeçar.

`RoundResult`:

```json
{
  "round_id": "r01", "score": 7, "max": 10, "grade": "A",
  "ending": "good",
  "judge": "off",
  "criteria": [
    {
      "id": "c-pool",
      "label": "...",
      "kind": "concept",
      "points": 2,
      "earned": 2,
      "hit": true,
      "partial": false,
      "source": "regex",
      "quote": null,
      "feedback": "..."
    }
  ],
  "explanation": "markdown",
  "next_narrative": "markdown|null",
  "next_round_id": "r02|null"
}
```

- `ending`: `"good" | "medium" | "bad"` em rodadas `mode: graph` e `null` nas rodadas `linear`.
- `judge`: `"off" | "ok" | "failed"`. Vale `"off"` sem chave/juiz ativo, `"ok"` quando o juiz LLM avaliou a rodada e `"failed"` quando o juiz falhou/expirou e permaneceu apenas a correção determinística.
- `criteria[].partial`: `boolean` — `true` apenas quando o juiz LLM marca um critério `concept` como parcial; nesse caso `hit` é `false`, `earned` vale `points / 2`, `source` é `"llm"`, `quote` traz a citação válida e `feedback` usa `feedback_miss`. Critérios `penalty` nunca são parciais, e a correção determinística (regex) é binária (`partial: false`).
- `criteria[].source`: `"regex" | "llm" | null` (`null` quando não acertou nem foi parcial).
- `criteria[].quote`: `string | null` — trecho literal da fala do jogador que justifica o acerto ou a nota parcial quando `source` é `"llm"`; `null` nos demais casos.

### Corretor

`RubricScorer` (determinístico, sem rede) é injetado na fábrica da aplicação e expõe dois métodos públicos:

```python
class RubricScorer:
    def score(self, round: Round, answers: dict[str, str], opened_artifacts: set[str]) -> RoundResult: ...
    def score_graph(
        self,
        round: Round,
        replies: list[tuple[str, str]],
        opened_artifacts: set[str],
        visited_nodes: set[str],
        end_node: Node,
        terms: list[TermAlias],
    ) -> RoundResult: ...
```

Esse é o ponto de troca para um futuro juiz LLM. Não há `Protocol` enquanto existir uma só implementação: a interface comum nasce junto com a segunda, quando soubermos o que um corretor com rede exige (latência, falha, custo).

Quando há chave LLM disponível (a do jogador ou, na falta dela, `LLM_DEFAULT_API_KEY`), o juiz LLM decide cada critério de texto (`concept` e `penalty` com `match`/`match_extra`), recebendo a transcrição inteira da rodada (falas do jogador numeradas 1..n e mensagens dos personagens como contexto) e `id`, `kind`, `label` e `description` (ou `label`, se ausente; nunca `feedback_hit`/`feedback_miss`). O juiz devolve `result: "hit" | "partial" | "miss"` por critério. Regras de evidência e decisão:

- Para cada critério de texto com veredito devolvido pelo juiz, `result: "miss"` decide o critério como erro; `result: "hit"` e `result: "partial"` só são aceitos com citação válida, mantendo o resultado da regex daquele critério quando a evidência falha.
- `result: "partial"` só vale para critérios `concept`: vale metade dos pontos (`earned = points / 2`), com `hit: false`, `partial: true`, `source: "llm"`, `quote` preenchido e `feedback` igual a `feedback_miss`. Em critérios `penalty`, `result: "partial"` é tratado como `miss` (sem penalidade). A regex continua binária e nunca retorna parcial.
- Um veredito `hit` ou `partial` do juiz só é aceito se `quote`, reduzido a caracteres alfanuméricos `[a-z0-9]` após normalização (sem acentos e em minúsculas), tiver **10 caracteres ou mais** e estiver contido em alguma fala elegível do jogador (tentando primeiro a fala indicada em `turn` e, se não houver correspondência, as demais falas elegíveis que respeitam `action_id`, incluindo `probe:<criterion_id>`). Vereditos `hit` ou `partial` sem evidência válida mantêm o resultado da regex daquele critério.
- Penalidades apontadas pelo juiz continuam exigindo `requires_nodes_visited` quando configurado.
- Critérios de texto sem veredito retornado mantêm o resultado da regex; critérios `evidence` e penalidades que dependem apenas de `requires_nodes_visited` continuam determinísticos.
- Em falha, timeout ou chave inválida, a rodada mantém a nota da regex com `judge: "failed"` (e a chave inválida do jogador é esquecida).

## Cronômetro opcional no frontend

- Opcional, controlado por um interruptor no frontend ("Jogar com cronômetro") salvo no `localStorage` (chave `oncall.timer`, desligado por padrão).
- Existe **apenas no frontend**, em JavaScript: o servidor não sabe dele, não recebe marcações de tempo e o cronômetro não entra na pontuação nem na nota.
- Quando ligado, entrar num nó com `timer_seconds` via `POST .../turns` (que devolve `timer: {seconds, nudge}`) inicia uma contagem regressiva (`⏱ m:ss`) usando `timer.seconds`. Um cronômetro por vez; sem pausa e sem bloqueio de ações.
- Uma nova fala do jogador (`reply` ou `choice`) cancela o cronômetro ativo; `investigate` não cancela, porque investigar é o que o jogador faz durante o tempo pedido. Se a contagem zerar antes de uma nova fala, a transcrição exibe `timer.nudge` como mensagem local (marcada como local, não salva no servidor e descartada ao recarregar).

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
| `SCENARIOS_DIR` | `oncall_quest/scenarios` | pasta dos cenários |
| `FRONTEND_DIR` | `oncall_quest/frontend/dist` | build do front |
| `CORS_ORIGINS` | vazio | origens extras, separadas por vírgula; vazio = mesma origem |
| `LLM_KEY_SECRET` | vazio | segredo para cifrar chaves Gemini dos jogadores; vazio desliga o envio de chave |
| `LLM_DEFAULT_API_KEY` | vazio | chave Gemini padrão do servidor (opcional), usada pelo juiz quando não há chave do jogador |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | modelo Gemini usado pelo juiz LLM na correção da rodada |
| `LLM_THINKING_LEVEL` | `low` | nível de raciocínio enviado ao Gemini (`minimal`, `low`, `medium`, `high`, `off`) |
| `LLM_TIMEOUT_SECONDS` | `30.0` | timeout por chamada ao Gemini em segundos |

Caminhos relativos partem da raiz do projeto, que é o diretório de execução.

## Tokens de identidade visual (nomes fixos)

A identidade visual define estes custom properties em `brand/tokens.css`, na raiz do repo (modo escuro padrão, claro opcional via `[data-theme="light"]`). O frontend usa APENAS estes nomes:

`--color-bg`, `--color-surface`, `--color-surface-2`, `--color-border`, `--color-text`, `--color-text-muted`, `--color-accent`, `--color-accent-contrast`, `--color-ok`, `--color-warn`, `--color-danger`, `--font-sans`, `--font-mono`, `--radius`, `--shadow`.

Ativos entregues por `docs/brand/`: `logo.svg` (horizontal), `logo-mark.svg` (ícone), `favicon.svg`, `brand.md` (guia). O frontend copia/importa de lá.

## Convenções

- Padrões de código e fluxo de trabalho: `AGENTS.md`.
- Python 3.14, `uv`, `ruff`, `ty`, `pytest -x --tb=short -q`.
- Frontend: Node 22, pnpm, TypeScript estrito.
- Conteúdo em português do Brasil. Código e identificadores em inglês; docstrings e comentários em português.
- Commits convencionais (`feat:`, `fix:`, `docs:`, `chore:`).
