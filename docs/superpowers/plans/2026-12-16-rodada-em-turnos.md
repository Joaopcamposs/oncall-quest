# Rodada em turnos (grafo): plano de implementação

> **Para os workers:** sigam as tarefas na ordem, com TDD e commits pequenos. Cada tarefa vira um PR (ou parte de um PR, quando indicado). Antes de abrir PR: `make check` limpo, testes relacionados passando (`make test T=...`), fluxo exercitado com `make run`. Leia também `AGENTS.md`.

**Objetivo:** a rodada passa a poder ser um grafo de nós, jogada turno a turno. O piloto é a rodada 1 do `natal-2026`.

**Arquitetura:** `Round.mode` pode ser `linear` (o formato de hoje, sem mudança) ou `graph`. Uma rodada em grafo tem `start` e `nodes`. O servidor guarda cada turno em `TurnLog` e reconstrói o estado a partir desse log. Quando o jogador chega a um nó com `ending`, o `RubricScorer` gera o `RoundResult` de sempre, agora com o campo `ending`. O cronômetro existe só no front.

**Stack:** FastAPI, SQLModel, Pydantic, Python 3.14 e pytest no back. React, Vite, TypeScript, TanStack Query, MSW e Vitest no front.

**Spec:** `docs/superpowers/specs/2026-12-16-rodada-em-turnos-design.md`. Leia a spec inteira: ela define o formato do YAML, a API, a validação e o cronômetro. Este plano fixa nomes, assinaturas e testes.

## Restrições globais

- Regras do `AGENTS.md`:
  - nada de `*`/`**` nas assinaturas;
  - `StrEnum` para valores de domínio;
  - docstring em toda função e classe, em português;
  - identificadores em inglês;
  - erros sempre `{"error": ...}`, e o 422 com `details` sem ecoar o valor enviado;
  - nada de `HTTPException` nos serviços;
  - o router só traduz HTTP.
- As rodadas lineares e as partidas já salvas continuam funcionando sem mudança. Os testes de hoje (`tests/test_golden.py`, `tests/test_api.py`) precisam seguir verdes.
- O banco não tem migração: `TurnLog` é tabela nova, criada pelo `create_all` dentro de `DB_SCHEMA`.
- O cliente nunca recebe `routes`, rubrica, `red_herring`, nós não visitados, o `ending` antes do fim nem ações cuja condição não vale.
- Limite de 200 turnos por rodada. O 201º responde 422.
- Os textos para o jogador ficam em português do Brasil e seguem o tom de `docs/STORY.md`.

## Foco da revisão

O coordenador vai olhar estes pontos em todo PR. Cada um tem um teste na tarefa dona:

1. **Recarregar no meio da rodada** retoma exatamente o mesmo nó, transcrição e artefatos (Tarefa 3, `test_turn_state_survives_reload`).
2. **Voltar a um nó já visitado** não repete as mensagens da primeira visita: aparece `revisit_messages`, ou nada (Tarefa 3, `test_revisit_shows_revisit_messages_only`).
3. **Duas partidas simultâneas** no mesmo cenário não se misturam (Tarefa 3, `test_turns_isolated_between_sessions`).
4. **Abrir artefato não revelado** pelo endpoint de hoje responde 404 nas rodadas em grafo (Tarefa 3, `test_open_unrevealed_artifact_404`).
5. **Texto com acento e maiúsculas** casa com as rotas da mesma forma que casa com a rubrica (Tarefa 2, `test_reply_route_matches_normalized_text`).

---

## Quem faz o quê

| Worker | Tarefas | Branch | Depende de |
|---|---|---|---|
| W1 (backend) | 1 (contrato, PR próprio) e depois 2 a 4 (backend, um PR) | `oq-o-contrato-turnos`, `oq-p-backend-turnos` | spec |
| W2 (front) | 5 e 6 (um PR) | `oq-q-front-turnos` | spec; ajusta ao contrato quando o PR 1 sair |
| W3 (conteúdo) | 7 | `oq-r-r01-grafo` | PR do backend pronto (parte da branch do W1) |

---

### Tarefa 1: contrato

**Arquivos:**
- Modificar: `docs/CONTRACT.md`. Este PR mexe só neste arquivo.

- [ ] Adicionar ao contrato o formato do YAML em grafo, com estes nomes:
  - campos da rodada: `mode`, `start` e `nodes`;
  - campos do nó: `id`, `clock`, `messages[{from,text}]`, `revisit_messages`, `reveal`, `timer_nudge`, `actions`, `ending` e `outcome`;
  - campos da ação: `id`, `kind` (`investigate | choice | reply`), `label`, `reveal`, `goto`, `say`, `timer_seconds`, `to`, `prompt`, `max_chars` (padrão 800), `routes`, `requires_opened` e `requires_visited`;
  - campos da rota: `match`, `opened`, `visited` e `goto`;
  - na rubrica: `action_id` e `requires_nodes_visited`;
  - `golden_paths`.
- [ ] Copiar da spec as regras de validação, acrescentando esta: um nó com `ending` precisa ter `outcome`.
- [ ] Documentar a API:
  - `mode` no `GET .../rounds/{rid}`;
  - `GET .../rounds/{rid}/turn` e `POST .../rounds/{rid}/turns`;
  - o `TurnState` da spec, com `transcript[].kind` ∈ `message | player | action`, sendo `action` a nota "Você abriu o Sentry" de uma ação `investigate`;
  - os novos 409 e 422 e o limite de turnos;
  - `RoundResult.ending`.
- [ ] Documentar o cronômetro: opcional, existe só no front, não é salvo e não entra na nota.
- [ ] Abrir o PR `docs: contrato da rodada em turnos (grafo)` e avisar no corpo que o front e o conteúdo dependem dele.

### Tarefa 2: modelos, validação e roteamento

**Arquivos:**
- Modificar: `src/oncall/domain/scenario.py` e `src/oncall/services/scenario_loader.py`.
- Criar: `src/oncall/services/graph.py`, com funções puras do grafo.
- Teste: `tests/test_graph.py` e fixture `tests/fixtures/graph/` (cenário pequeno: 1 rodada em grafo com uns 6 nós, 2 finais e 1 ramo `max_connections`). Também `tests/test_loader.py`.

**Interfaces produzidas:**

```python
class RoundMode(StrEnum): LINEAR = "linear"; GRAPH = "graph"
class ActionKind(StrEnum): INVESTIGATE = "investigate"; CHOICE = "choice"; REPLY = "reply"
class Ending(StrEnum): GOOD = "good"; MEDIUM = "medium"; BAD = "bad"

class NodeMessage(StrictModel): sender: str = Field(alias="from"); text: str
class Route(StrictModel): match: list[list[str]] = []; opened: list[str] = []; visited: list[str] = []; goto: str
class Action(StrictModel): id; kind: ActionKind; label: str; reveal: list[str] = []; goto: str | None = None;
    say: str | None = None; timer_seconds: int | None = None; to: str | None = None; prompt: str | None = None;
    max_chars: int = 800; routes: list[Route] = []; requires_opened: list[str] = []; requires_visited: list[str] = []
class Node(StrictModel): id; clock: str | None = None; messages: list[NodeMessage] = []; revisit_messages: list[NodeMessage] = [];
    reveal: list[str] = []; timer_nudge: str | None = None; actions: list[Action] = []; ending: Ending | None = None; outcome: Outcome | None = None
class GoldenTurn(StrictModel): action: str; text: str | None = None; open: list[str] = []   # open = artefatos abertos ANTES do turno
class GoldenPath(StrictModel): label: GoldenLabel; turns: list[GoldenTurn]; expected_ending: Ending;
    expected_hits: list[str] = []; expected_misses: list[str] = []
# Round ganha: mode: RoundMode = LINEAR; start: str | None = None; nodes: list[Node] = []; golden_paths: list[GoldenPath] = []
#   (questions e outcome passam a ser opcionais quando mode == graph)
# Criterion ganha: action_id: str | None = None; requires_nodes_visited: list[str] = []
```

`src/oncall/services/graph.py` (funções puras, sem banco):

```python
def available_actions(node: Node, opened: set[str], visited: set[str]) -> list[Action]
def next_node_id(node: Node, action: Action, text: str | None, opened: set[str], visited: set[str]) -> str
    # investigate sem goto -> node.id; choice -> goto; reply -> primeira rota que casa (match_groups(normalize)), opened ⊆, visited ⊆
def validate_graph(round: Round) -> list[str]   # mensagens de erro em português, uma por problema
```

- [ ] **Testes primeiro** em `tests/test_graph.py`:
  - `test_reply_route_matches_normalized_text`: "Vou AUMENTAR o max_connections" leva ao nó do ramo;
  - `test_reply_route_requires_opened`: a mesma frase de pool, sem o Sentry aberto, cai na rota padrão;
  - `test_investigate_without_goto_stays`;
  - `test_action_hidden_until_requires_opened`;
  - em `tests/test_loader.py`, um teste por regra de validação da spec, cada um com o YAML quebrado em memória e verificando que `ScenarioError` cita o problema: nó inalcançável, nó sem caminho até um fim, `goto` inexistente, `reply` sem rota padrão, `ending` com ações, `ending` sem `outcome`, artefato nunca revelado, `golden_path` com ação indisponível.
- [ ] Rodar `make test T=tests/test_graph.py` e confirmar que falha.
- [ ] Implementar os modelos, `graph.py` e a chamada a `validate_graph` dentro de `validate_round` quando `mode == graph`. Alcance e chegada a um fim por BFS sobre as arestas (`goto` das ações e das rotas).
- [ ] Rodar `make test T=tests/test_graph.py` e `make test T=tests/test_loader.py` e confirmar que passam.
- [ ] Commit `feat: modelo e validação da rodada em grafo`.

### Tarefa 3: estado do turno, API e banco

**Arquivos:**
- Modificar: `src/oncall/db/tables.py` (`TurnLog`), `src/oncall/services/game.py`, `src/oncall/schemas.py`, `src/oncall/routers/sessions.py` e `src/oncall/errors.py`.
- Teste: `tests/test_turns_api.py`.

**Interfaces produzidas:**

```python
class TurnLog(SQLModel, table=True):  # PK (session_id, round_id, seq)
    session_id: str; round_id: str; seq: int; node_from: str; action_id: str; text: str | None; node_to: str; created_at: datetime

# schemas.py
class TranscriptEntry(BaseModel): seq: int; kind: Literal["message", "player", "action"]; sender: str; text: str   # JSON: "from"
class PublicAction(BaseModel): id: str; kind: ActionKind; label: str; prompt: str | None; max_chars: int | None;
    timer_seconds: int | None; timer_nudge: str | None
class TurnState(BaseModel): node_id: str; clock: str; transcript: list[TranscriptEntry]; artifacts: list[PublicArtifact];
    actions: list[PublicAction]; result: RoundResult | None
class TurnRequest(BaseModel): action_id: str; text: str | None = None
# RoundResult ganha ending: Ending | None = None; PublicRound ganha mode: RoundMode

# GameService
def get_turn(self, session_id: str, round_id: str) -> TurnState
def take_turn(self, session_id: str, round_id: str, action_id: str, text: str | None) -> TurnState
# Exceções novas: ActionNotAvailableError (422), WrongRoundModeError (409), TurnLimitError (422)
```

Regras:
- O estado sai do log, nunca de memória:
  - nó atual = `node_to` do último turno, ou `start` se não houver turno;
  - revelados = `reveal` dos nós visitados mais o `reveal` das ações tomadas;
  - visitados = `start` mais todos os `node_to`.
- `messages` só aparecem na primeira visita a cada nó. Nas visitas seguintes aparece `revisit_messages`.
- A fala do jogador entra antes das mensagens do nó novo:
  - `say` da ação `choice`, com kind `player`;
  - texto da ação `reply`, com kind `player`;
  - nota da ação `investigate`, com kind `action` e o texto `Você: <label>`.
- `clock` vem do último nó visitado que tem `clock`. Se nenhum tiver, vem do `clock` da rodada.
- Ao chegar a um nó com `ending`, o serviço chama `RubricScorer.score_graph` (Tarefa 4), grava em `StoredRoundResult` e devolve `result`. A partir daí `take_turn` responde 409 (`RoundAlreadyAnsweredError`).
- `POST .../answers` numa rodada em grafo e `.../turn(s)` numa rodada linear respondem 409 (`WrongRoundModeError`).
- `open_artifact` numa rodada em grafo, para artefato não revelado, responde 404.
- Rotas novas com `summary`, `description` e `responses`, como as atuais.

- [ ] **Testes primeiro** em `tests/test_turns_api.py`, com a fixture `graph`. Cada teste com o nome e a asserção:
  - `test_turn_initial_state`: nó `start`, só os artefatos de `reveal` do início, ações disponíveis, `result is None`;
  - `test_turn_state_never_leaks`: no JSON, nenhuma das chaves `routes`, `rubric`, `red_herring`, `ending` nem `goto`, e nenhum id de nó não visitado;
  - `test_reply_too_long_422` e `test_reply_without_text_422`;
  - `test_unknown_action_422` e `test_action_not_available_422`;
  - `test_turn_state_survives_reload`: dois `GET .../turn` seguidos devolvem o mesmo estado;
  - `test_revisit_shows_revisit_messages_only`;
  - `test_turns_isolated_between_sessions`;
  - `test_open_unrevealed_artifact_404`;
  - `test_answers_on_graph_round_409` e `test_turn_on_linear_round_409`;
  - `test_turn_limit_422`: 201 ações `investigate`;
  - `test_ending_returns_result_and_unlocks_next_round`: o `result` traz `ending`, o `next_round_id` está certo e o `GET /sessions/{sid}` mostra a rodada concluída;
  - `test_turn_after_ending_409`.
- [ ] Rodar e confirmar que falham. Implementar. Rodar e confirmar que passam. Rodar também `tests/test_api.py`, que precisa seguir verde.
- [ ] Commit `feat: turnos da rodada em grafo na API`.

### Tarefa 4: corretor do grafo e caminhos dourados

**Arquivos:**
- Modificar: `src/oncall/services/scorer.py` e `tests/test_golden.py`.
- Teste: `tests/test_scorer.py`.

**Interface produzida:**

```python
def score_graph(self, round: Round, replies: list[tuple[str, str]], opened_artifacts: set[str],
                visited_nodes: set[str], end_node: Node) -> RoundResult
# replies = (action_id, texto) de cada fala do jogador em ordem, incluindo o `say` de choice.
# concept/penalty: texto = falas com action_id do critério (ou todas se "*"/None), unidas por " . ".
# evidence/penalty com requires_nodes_visited: acerta se todos os nós estão em visited_nodes.
# explanation/next_narrative vêm de end_node.outcome; ending = end_node.ending; máximo e nota como hoje.
```

- [ ] **Testes primeiro:**
  - em `tests/test_scorer.py`: `test_graph_concept_reads_all_replies`, `test_graph_penalty_by_visited_node`, `test_graph_result_uses_end_node_outcome`;
  - em `tests/test_golden.py`: estender o teste para percorrer cada `golden_path` das rodadas em grafo pela API. Em cada turno, abrir os artefatos de `open` e depois enviar o turno. No fim, verificar o `expected_ending`, os `expected_hits` e os `expected_misses`. Na fixture `graph`, pôr 2 caminhos dourados.
- [ ] Confirmar que falham. Implementar. Confirmar que passam.
- [ ] Atualizar `README.md` (uma linha sobre as rodadas em turnos e o cronômetro opcional) e `DIARIO.md` (a decisão do grafo e o porquê, em 3 a 5 linhas).
- [ ] `make check` limpo e `make run` subindo sem erro com o cenário real (ainda linear até a Tarefa 7).
- [ ] Commit, push e PR `feat: rodada em grafo no backend (turnos, validação e corretor)`.

### Tarefa 5: front, tipos, API, mocks e página em turnos

**Arquivos:**
- Modificar: `frontend/src/types.ts`, `frontend/src/api/client.ts`, `frontend/src/mocks/data.ts`, `frontend/src/mocks/handlers.ts` e `frontend/src/pages/RoundPage.tsx`.
- Criar: `frontend/src/components/GraphRound.tsx` (a tela), `frontend/src/components/Transcript.tsx` e `frontend/src/components/ActionBar.tsx` (botões e caixa de texto do `reply`).
- Teste: `frontend/src/components/GraphRound.test.tsx`.

**Interfaces:** os tipos TS espelham `TurnState`, `TranscriptEntry`, `PublicAction` e `TurnRequest` da Tarefa 3, com os mesmos nomes de campo do JSON (`from`, `kind`, `timer_seconds`, `timer_nudge`). Também `Round.mode` e `RoundResult.ending`. No cliente: `api.getTurn(sid, rid)` e `api.takeTurn(sid, rid, body)`.

- [ ] `RoundPage` usa `GraphRound` quando `round.mode === "graph"`. Rodada linear continua na tela atual.
- [ ] `GraphRound` mostra:
  - a transcrição em ordem, com rolagem automática para o fim;
  - os artefatos revelados no `InvestigationPanel` atual (abrir continua chamando `open`);
  - a barra de ações;
  - quando vier `result`, o `ResultView` atual, com um selo do desfecho (bom/médio/ruim) usando `--color-ok/--color-warn/--color-danger`.
- [ ] Os mocks MSW ganham uma rodada em grafo pequena, para `make front` funcionar sem o backend.
- [ ] Testes, com a mesma nomenclatura em inglês do repo:
  - `renders transcript and actions from turn state`;
  - `reply sends text and shows next state`;
  - `shows result with ending badge`;
  - `linear round still uses question form`.
- [ ] `make front-check` verde. Commit `feat: tela da rodada em turnos`.

### Tarefa 6: cronômetro opcional

**Arquivos:**
- Criar: `frontend/src/lib/timer.ts` (hook `useTurnTimer(seconds: number | null, onExpire: () => void): { remaining: number | null; cancel: () => void }`) e `frontend/src/components/TimerToggle.tsx`.
- Modificar: `frontend/src/lib/storage.ts` (`loadTimerEnabled(): boolean` e `saveTimerEnabled(on: boolean): void`, chave `oncall.timer`, desligado por padrão), `GraphRound.tsx` e `Layout.tsx` (o interruptor no cabeçalho).
- Teste: `frontend/src/lib/timer.test.tsx` e `GraphRound.test.tsx`.

Comportamento, conforme a spec:
- Com o modo ligado, tomar uma ação com `timer_seconds` liga a contagem, mostrada como `⏱ m:ss`.
- Qualquer outra ação cancela a contagem.
- Se a contagem zerar, a transcrição ganha uma mensagem local do Rafael com o `timer_nudge`, marcada como local. Ela não é enviada ao servidor e some ao recarregar.
- Só um cronômetro por vez.
- Com o modo desligado, nada aparece.

- [ ] **Testes primeiro**, com `vi.useFakeTimers()`:
  - `starts countdown when timer is on`;
  - `nudge appears after expiry`;
  - `another action cancels the timer`;
  - `no timer when toggle is off`;
  - `toggle persists in localStorage`.
- [ ] Confirmar que falham. Implementar. Confirmar que passam. `make front-check` verde.
- [ ] Ajustar ao contrato final (PR da Tarefa 1), abrir o PR `feat: rodada em turnos no front com cronômetro opcional` e anexar 2 capturas (celular e desktop) em `docs/evidencias/`.

### Tarefa 7: rodada 1 em grafo (conteúdo)

**Arquivos:**
- Modificar: `scenarios/natal-2026/rounds/r01.yaml`, usando os mesmos artefatos de hoje (ids iguais) e a rubrica de hoje (ids iguais, máximo 10).
- Teste: `tests/test_golden.py`, que roda sozinho os `golden_paths`.

- [ ] Montar o grafo da seção "Piloto" da spec:
  - os nós `n-alerta`, `n-investigando`, `n-paineis-secundarios`, `n-cobra-evidencia`, `n-cobra-prazo`, `n-rafael-confuso`, `n-alt-maxconn`, `n-alt-rollback-cego`, `n-status-ok`, `n-call-escala`, `n-call-agora`, `n-fim-bom`, `n-fim-vago` e os finais dos ramos;
  - variações de fala na call (a spec diz "o tom varia"): rotas para nós de variação que convergem para a próxima pergunta;
  - todo nó de volta tem `revisit_messages` curtas.
- [ ] Revelação inicial só com `dashboard-overview` e `chat-slack`. Os outros artefatos saem nas ações `investigate` da spec.
- [ ] Na rubrica, trocar `question_id` por `action_id: "*"` e a penalidade textual `p-maxconn` por `requires_nodes_visited: [n-alt-maxconn]`. Os demais ids e pontos ficam iguais.
- [ ] Cada final tem `outcome.explanation`, que reaproveita a explicação de hoje, e `next_narrative` próprio, fazendo a ponte para a rodada 2 às 21h11.
- [ ] `golden_paths`, cada um com hits e misses esperados:
  - good: investiga, dá o status com prazo e responde bem às 3 perguntas, chegando a nota S ou A;
  - medium: fecha a call de forma vaga;
  - bad: aumenta `max_connections`;
  - medium: rollback sem base.
- [ ] `make test T=tests/test_golden.py` verde e `make check`.
- [ ] `make run` e jogar os quatro caminhos no navegador. Escrever no PR o que foi jogado.
- [ ] PR `feat: rodada 1 do natal-2026 em turnos`.
