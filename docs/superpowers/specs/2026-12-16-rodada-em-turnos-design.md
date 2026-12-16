# Rodada em turnos (grafo) — design

Status: proposta, aguardando aprovação do dono. Piloto: rodada 1 (Triagem) do cenário `natal-2026`.

## Por quê

Hoje a rodada é um formulário: todos os artefatos aparecem de uma vez, três perguntas e uma única entrega. O dono achou que é informação demais ao mesmo tempo e quer um plantão **turno a turno**: o jogador escolhe o que fazer (responder o Rafael, investigar, pedir tempo), vê a reação e segue. O jogo vira um **grafo de situações**, com alguns caminhos desenhados e ramos fora do trilho que levam a desfechos alternativos. O cenário 1 é o refinamento longo; os próximos seguem a mesma receita, variando o conteúdo.

## Objetivos

- Rodada como grafo: nós (situações) ligados por ações do jogador.
- Conversa liberada aos poucos (e suporte a revelação gradual de artefatos no motor): no piloto (R1), todos os artefatos ficam visíveis no painel desde o início e o turno a turno acontece na conversa com o Rafael; `reveal` e `investigate` continuam disponíveis no motor para cenários futuros.
- Conversa com o Rafael em texto livre, com reação escrita no YAML e escolhida por padrões (sem LLM).
- Ramos fora do trilho com consequência própria (ex.: "aumentar `max_connections`" derruba o banco).
- Desfechos diferentes no fim da rodada (bom, médio, ruim) e nota por rubrica, como hoje.
- Cronômetro opcional, só para imersão (ver abaixo).
- Receita reaproveitável: o formato serve para qualquer cenário futuro.

## Não objetivos

- Converter as rodadas 2 a 6 agora. Elas continuam no formato atual até o piloto ser aprovado.
- Cenários infinitos ou texto gerado. Todo caminho está escrito no YAML.
- Juiz LLM.
- Tempo com consequência no servidor.

## Antiobjetivos (seria falha mesmo funcionando)

- Jogador preso em beco sem saída ou em laço sem como chegar ao fim.
- Vazar caminhos não visitados, rotas, rubrica ou pistas falsas pela API.
- Cronômetro que pune, bloqueia ou atrapalha quem joga devagar.
- Quebrar as rodadas lineares ou partidas já salvas.

## Abordagens consideradas

- **A. Grafo de nós explícitos (escolhida, decisão do coordenador; o dono deixou o "como" em aberto).** Cada nó tem mensagens, artefatos revelados e ações; cada ação aponta para um nó. Fácil de escrever, de validar (alcance, fim garantido) e de testar caminho a caminho.
- B. Rodada linear quebrada em turnos: simples, mas sem ramificação real.
- C. Eventos disparados por condições, sem grafo: flexível, mas difícil de escrever e de provar que sempre termina.

A usa "flags leves" sem conceito novo: as condições olham **artefatos abertos** e **nós visitados**, que o servidor já sabe.

## Cronômetro (decisão do dono)

- Opcional, ligado num interruptor do front ("Jogar com cronômetro"), guardado no `localStorage`.
- Só no front, em JavaScript. O servidor não sabe dele, e ele não entra na nota.
- O pedido de tempo é feito em texto livre na conversa com o Rafael (sem botão fixo): quando uma fala leva a um nó que declara `timer_seconds` (padrão entre 30 e 600 s) e `timer_nudge`, o `POST .../turns` devolve `timer: {seconds, nudge}`, lendo a duração do texto do jogador (ex.: "me dá 2 minutos", "segura 30 segundos") ou caindo no padrão do nó; o `GET .../turn` sempre devolve `timer: null`. Com o modo ligado, o front mostra a contagem.
- Se o jogador der uma nova resposta (`reply` ou `choice`) antes de zerar, o cronômetro some; investigar (`investigate`) não cancela, porque é o que ele faz durante o tempo pedido. Se zerar sem nova resposta, aparece na conversa a cobrança do Rafael (`timer.nudge`), marcada como mensagem local, sem salvar.
- Um cronômetro por vez. Sem pausa, sem bloqueio.

## Formato do YAML

Uma rodada tem `mode: graph` (padrão `linear`, que é o formato de hoje sem mudança). Uma rodada em grafo não tem `questions` e passa a ter `start` e `nodes`. `artifacts` continua sendo o catálogo da rodada, mas o jogador só vê o que foi revelado.

```yaml
id: r01
order: 1
title: "Triagem"
clock: "21h07"
mode: graph
narrative: |            # abertura, mostrada antes do primeiro nó
  ...
artifacts: [...]        # mesmo formato de hoje
start: n-alerta
nodes:
  - id: n-alerta
    clock: "21h07"
    messages:           # chegam ao entrar no nó, na ordem
      - { from: pagerduty, text: "CRÍTICO: 18% de 5xx na API" }
      - { from: rafael, text: "Preciso de um status em uns 10 minutos." }
    reveal: [dashboard-overview, chat-slack]   # cumulativo durante a rodada
    timer_nudge: "E aí, alguma novidade?"      # usado quando um cronômetro que leva a este nó zera
    actions:
      - id: a-sentry
        kind: investigate                     # não sai do nó (goto opcional)
        label: "Abrir o Sentry"
        reveal: [stacktrace-sentry, code-home, code-recomendacoes]
      - id: a-tempo
        kind: choice
        label: "Dizer ao Rafael que precisa de 2 minutos"
        say: "Me dá 2 minutos que já te passo o status."   # vira fala do jogador na conversa
        timer_seconds: 120
        goto: n-investigando
      - id: a-status
        kind: reply                           # texto livre
        to: rafael
        prompt: "O que você diz ao Rafael?"
        max_chars: 800
        routes:                               # a primeira que casar vence
          - match: [["max_connections", "max connections"], ["aument", "sub", "dobr"]]
            goto: n-alt-maxconn
          - match: [["pool", "conex"]]
            opened: [stacktrace-sentry]       # condição extra (todas precisam valer)
            goto: n-status-ok
          - goto: n-cobra-evidencia           # rota padrão, obrigatória e por último
  - id: n-status-ok
    ending: good                              # nó final: good | medium | bad
    messages:
      - { from: rafael, text: "Ok. Faz sentido. ..." }
    outcome:
      explanation: | ...
      next_narrative: | ...                   # ponte para a rodada 2, varia com o desfecho
```

Ações:

| `kind` | O jogador | Efeito |
|---|---|---|
| `investigate` | clica num botão | revela artefatos; fica no nó, ou vai para `goto` se houver |
| `choice` | clica num botão | `say` aparece como fala dele; vai para `goto` |
| `reply` | escreve texto livre (até `max_chars`) | vai para a primeira rota que casar |

Rotas de `reply`: `match` usa as mesmas regras de casamento de hoje (normalização, grupos E, alternativas OU, regex entre barras). `opened` e `visited` exigem artefatos abertos e nós visitados. Rota sem condição é a padrão.

Ação pode ter `requires_opened` ou `requires_visited`: só aparece quando a condição vale (ex.: "Propor reverter" só depois de ver o PR).

Rubrica: igual à de hoje, com duas mudanças:

- `question_id` vira `action_id`: procura no texto de todas as falas do jogador feitas por aquela ação (`*` = todas as falas, unidas por ` . `). Falas de `choice` (`say`) também contam.
- Novo `requires_nodes_visited` (lista) para critérios do tipo `evidence` e `penalty`: acerta se o jogador passou por aqueles nós. Ex.: penalidade por chegar a `n-alt-maxconn`.

`golden_answers` vira `golden_paths` nas rodadas em grafo: uma lista de turnos (`action` + `text`), o desfecho esperado e os critérios que devem e não devem acertar. Os testes percorrem cada caminho de ponta a ponta.

### Validação na subida (conteúdo inválido impede a aplicação de subir)

- `start` existe; ids de nó e de ação únicos na rodada; todo `goto` aponta para nó existente.
- Todo nó é alcançável a partir de `start`.
- De todo nó há caminho até algum nó com `ending` (sem beco sem saída). Nó com `ending` não tem ações.
- Todo `reply` termina com uma rota sem condição.
- `reveal`, `opened`, `requires_opened` só citam artefatos da rodada; `visited` só cita nós da rodada.
- Todo artefato da rodada é revelado em algum lugar.
- `golden_paths` só usa ações disponíveis no momento e chega ao desfecho declarado.

## API

As rotas atuais continuam iguais para as rodadas lineares. Mudanças:

- `GET /sessions/{sid}/rounds/{rid}` ganha `mode` (`linear` | `graph`). Em grafo, `questions` vem vazio e `artifacts` traz só os revelados.
- `GET /sessions/{sid}/rounds/{rid}/turn` (novo, só em grafo): estado atual.
- `POST /sessions/{sid}/rounds/{rid}/turns` (novo): corpo `{action_id, text?}`. Responde o novo estado. Quando o nó alcançado é final, a rodada é concluída e o estado traz `result` (`RoundResult` de sempre, com `ending`).
- `POST .../answers` numa rodada em grafo responde 409.

Estado do turno (`TurnState`):

```json
{
  "node_id": "n-alerta",
  "clock": "21h07",
  "transcript": [
    {"seq": 0, "from": "rafael", "text": "...", "kind": "message"},
    {"seq": 1, "from": "player", "text": "...", "kind": "reply"}
  ],
  "artifacts": [{"id": "...", "type": "...", "title": "...", "language": null, "content": "..."}],
  "actions": [{"id": "a-status", "kind": "reply", "label": "...", "prompt": "...", "max_chars": 800, "timer_seconds": null, "timer_nudge": null}],
  "result": null
}
```

Nunca vão para o cliente: `routes`, rubrica, `red_herring`, nós não visitados, `ending` antes do fim, ações cuja condição não vale. `timer_nudge` vai junto da ação com `timer_seconds` (é o texto do nó de destino).

Erros novos: 422 para ação que não existe ou não está disponível no nó, `text` ausente em `reply` ou acima de `max_chars`; 409 para turno em rodada já concluída.

`RoundResult` ganha `ending` (`good` | `medium` | `bad` | `null` nas lineares). O resumo da partida não muda.

## Banco

Tabela nova `TurnLog` (sessão, rodada, `seq` como chave composta; `node_from`, `action_id`, `text`, `node_to`, `created_at`). O estado atual é reconstruído do log: nó atual = `node_to` do último turno; artefatos revelados e nós visitados saem do log e da `OpenedArtifact`. É tabela nova, então `create_all` a cria no SQLite e no schema `oncall` do Postgres, sem migração. A conclusão continua gravada em `StoredRoundResult`.

Limite de 200 turnos por rodada (proteção contra abuso; não aparece no jogo normal), com 422 ao passar.

## Front

- Página da rodada em grafo: conversa em ordem (mensagens do Rafael, Suporte, PagerDuty e as falas do jogador), painel com os artefatos revelados (o mesmo `InvestigationPanel`), barra de ações (botões; `reply` abre a caixa de texto). Glossário como hoje.
- Rodada linear: tela atual, sem mudança.
- Cronômetro conforme a seção acima.
- Recarregar a página retoma do servidor (o estado é do `GET .../turn`).

Esboço:

```
┌ 21h07 · Triagem ─────────────────── [⏱ 1:42] [Glossário] ┐
│ 🔴 PagerDuty: CRÍTICO, 18% de 5xx na API                  │
│ Rafael: Preciso de um status em uns 10 minutos.           │
│ Você: Me dá 2 minutos que já te passo o status.           │
├ Artefatos ────────────────────────────────────────────────┤
│ [Visão geral] [Chat #plantao] [Sentry] [home.py] ...      │
├ O que você faz? ──────────────────────────────────────────┤
│ [Abrir o Sentry] [Olhar o banco] [Ver o que mudou hoje]   │
│ [Responder ao Rafael…]                                    │
└───────────────────────────────────────────────────────────┘
```

## Piloto: rodada 1 em grafo

Mesmos artefatos e mesma explicação de hoje, distribuídos ao longo do caminho. Nós principais:

```
n-alerta (21h07, Rafael pede status; revela visão geral + #plantao)
 ├ investigar: Sentry → stacktrace, home.py, recomendacoes.py
 ├ investigar: banco → config Cloud SQL, engine, schema avaliações
 ├ investigar: o que mudou → PR das 18h40, deploy de banners (pista falsa)
 ├ investigar: logs → log da API, log do Pydantic, 404 do GCS (pistas falsas)
 ├ choice: "preciso de 2 minutos" (cronômetro 120 s) → n-investigando
 ├ reply ao Rafael:
 │   · "aumentar max_connections" → n-alt-maxconn
 │   · "reverter agora" sem ter visto o PR → n-alt-rollback-cego
 │   · hipótese de pool/conexões com evidência e prazo → n-status-ok → call com o Rafael (abaixo)
 │   · hipótese com evidência, sem prazo → n-cobra-prazo → volta
 │   · hipótese vaga ou sem ter aberto nada → n-cobra-evidencia → volta
 │   · resto → n-rafael-confuso → volta
 └ choice: Redis e Pub/Sub → n-paineis-secundarios (Rafael: "isso tem a ver com o 5xx?") → volta

Call com o Rafael (decisão do dono: ele puxa o diagnóstico em perguntas curtas):
n-status-ok    Rafael: "Ok. Mas o banco aguentava ontem. O que mudou?"
               reply → n-call-escala (qualquer resposta avança; o tom da fala dele varia
               conforme a resposta citou o PR/N+1 e a conexão presa na chamada HTTP)
n-call-escala  Rafael: "Por que não subimos o banco ou mais pods?"
               reply → n-call-agora (fala varia se citou a conta de conexões e a CPU baixa)
               · "aumentar max_connections" → n-alt-maxconn
n-call-agora   Rafael: "Então o que fazemos nos próximos 10 minutos?"
               reply → fim:
               · desligar/reverter a feature, segurar o HPA ou reduzir conexões → n-fim-bom (good)
               · "aumentar max_connections" → n-alt-maxconn
               · resto → n-fim-vago (medium)
Em cada pergunta da call, o jogador ainda pode investigar antes de responder.

n-alt-maxconn: Rafael autoriza, o DBA sobe o limite, o Cloud SQL reinicia: 90 s fora do ar,
               fila cresce. O jogador pode assumir o erro e dar um status (fim ruim, mas recuperável)
               ou insistir (fim ruim).
n-alt-rollback-cego: Rafael pergunta "reverter o quê, e por quê?". Com o PR citado → volta ao trilho;
               insistindo sem base → Rafael segura o rollback até ter hipótese (fim médio).
```

Desfechos e ponte para a rodada 2 (a rodada 2 não muda; o `next_narrative` de cada fim explica o estado às 21h11):

- **good:** status honesto com hipótese e prazo, call conduzida e próximo passo que ataca a causa.
- **medium:** próximo passo vago no fim da call, ou rollback segurado por falta de diagnóstico.
- **bad:** banco reiniciado por causa do `max_connections`; às 21h11 o quadro está pior, o que bate com o painel da rodada 2.

Rubrica da rodada 1: os mesmos critérios de hoje (máx. 10), lidos nas falas do jogador (`*`); cada pergunta da call é a chance natural de marcar uma parte (causa: N+1 e conexão presa; escala: conta de conexões e CPU baixa; status: honestidade e prazo). O desfecho e a nota são independentes: dá para chegar ao fim bom com nota B se a explicação na call ficou rasa, mais penalidade por visitar `n-alt-maxconn` no lugar da penalidade textual de hoje. O critério de evidência passa a olhar artefatos abertos, como hoje.

## Entrega (PRs, nesta ordem)

1. **Contrato:** `docs/CONTRACT.md` com formato, API, validação e cronômetro. PR só deste arquivo.
2. **Backend:** modelos, validação do grafo, `TurnLog`, rotas novas, corretor com `action_id` e `requires_nodes_visited`, testes (validação, vazamento, caminhos dourados, 4xx). Usa um cenário de grafo pequeno em `tests/fixtures`.
3. **Conteúdo:** `r01.yaml` em grafo com `golden_paths` (depende do 2 para validar).
4. **Front:** página em turnos, cronômetro opcional, mocks MSW e testes (pode andar em paralelo ao 2 e 3 a partir do contrato).

Depois do piloto no ar e aprovado: converter as rodadas 2 a 6 na mesma receita.

## Decisões do coordenador (após a revisão)

- **Revelado não é aberto.** `investigate` só revela; o artefato conta como aberto (`opened`, `requires_opened`, critério `evidence`) quando o jogador abre o card, pelo `POST /artifacts/{aid}/open` de hoje. Esse endpoint passa a recusar artefato ainda não revelado nas rodadas em grafo (404, para não confirmar que ele existe).
- **Sem contagem nem evento automático.** "Rafael impaciente com as pistas falsas" vira caminho: a ação "Olhar Redis e Pub/Sub" leva a `n-paineis-secundarios`, onde o Rafael pergunta se aquilo tem a ver com o 5xx, e as ações de lá voltam a `n-alerta`.
- **Vago, sem evidência e sem prazo.** Hipótese de pool/conexões sem ter aberto o Sentry ou o código: `n-cobra-evidencia`, volta. Com evidência mas sem prazo: `n-cobra-prazo` ("e quando você me dá mais?"), volta. Com evidência e prazo: entra na call.
- **A call nunca prende.** Nas perguntas do Rafael, toda resposta avança (exceto o ramo `max_connections`); a rubrica, não o caminho, mede a qualidade da explicação.

## Decisão do dono (após a revisão)

- **O Rafael puxa o diagnóstico em perguntas** (opção A). Em vez de um texto único com tudo, a call tem três perguntas curtas, cada uma ligada a uma parte da rubrica. Rejeitadas: canal de anotações separado (técnica longe da conversa) e nota como detalhe (premia respostas curtas).
- **Artefatos todos visíveis desde o início** (pedido do dono após jogar o piloto): o turno a turno fica na conversa com o Rafael; `reveal` e `investigate` continuam no motor para cenários futuros.
- **Recuperação volta para a call:** ao assumir o erro ou corrigir em um ramo fora do trilho (`n-alt-*`), a rodada não termina ali e retorna à call no ponto adequado (primeira pergunta ou seguinte), sem pular direto para `n-fim-bom` ou outro desfecho.
- **Tropeço recuperado fecha em `medium`:** quem passou por qualquer `n-alt-*` e terminou a call bem vai para um desfecho `medium` de recuperação (ou para o `medium` vago se a call terminar vaga), nunca para `good`.
- **Insistência encerra na hora:** insistir no erro em um ramo fora do trilho encerra a rodada imediatamente, mantendo o nível de desfecho de cada insistência (`bad` ou `medium`).

## Fica para quem constrói

- Texto das falas e nomes exatos dos nós do piloto, seguindo `docs/STORY.md`.
- Visual da conversa e da barra de ações, dentro dos tokens da marca.
- Ordem dos itens no `transcript` quando uma ação gera fala do jogador e mensagens do nó novo (fala primeiro).

## Próximos passos

- Níveis de dificuldade com sugestões de texto para o jogador (pedido do dono).
