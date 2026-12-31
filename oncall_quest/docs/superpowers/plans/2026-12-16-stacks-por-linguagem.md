# Stacks por linguagem — plano de implementação

> **Para quem executa:** cada tarefa vai para um worker (Gemini, via Orca) com este plano e o spec. O coordenador revisa cada PR por inteiro antes do merge. Passos com checkbox (`- [ ]`).

**Objetivo:** o jogador escolhe a stack (Python, Java, TypeScript, Go, C#/.NET, PHP) ao iniciar o natal-2026, e artefatos, falas técnicas, explicações e correção se adaptam à stack.

**Arquitetura:** a rodada em Python é a base; cada outra stack é um overlay em `scenarios/<cenário>/stacks/<stack>/` que o carregador mescla na subida, gerando um `Scenario` completo por stack. O texto do jogador é canonicalizado com os `terms` da stack antes de rotas e rubrica. A sessão grava a stack.

**Stack técnica:** Python 3.14, FastAPI, SQLModel, Pydantic, pytest, ruff, ty; React + Vite + TS, TanStack Query, MSW, Vitest, Shiki.

**Spec:** `docs/superpowers/specs/2026-12-16-stacks-por-linguagem-design.md` (leia antes; a seção "Decisões depois da revisão" vale como parte do desenho).

## Restrições globais

- Regras do `AGENTS.md` (classes com `@staticmethod` para lógica pura, sem `*`/`**` em assinaturas, docstrings em português, nomes em inglês, erros via `errors.py` no formato `{"error": ...}`, 422 com `details` sem ecoar o valor).
- Stack padrão: a de menor `order` (`python`). Sem `stack` no `POST /sessions`, a sessão é Python; sessões antigas são Python.
- Banco: só o schema do app (`DB_SCHEMA`); a coluna nova entra por `ADD COLUMN` idempotente sob `pg_advisory_xact_lock`; nada fora do schema.
- Overlay não cria nem remove artefato, nó, ação ou critério; só sobrescreve texto e soma `match_extra`. Rotas, `goto` e condições nunca mudam por stack.
- Overlay só em rodada `mode: graph`; cenário com rodada linear só tem a stack padrão.
- Canonicalização só na cópia usada para casar; o texto original é o que se grava e se mostra.

**Ajuste ao spec (decisão do coordenador):** as stacks de um cenário são descobertas pelas pastas `stacks/*/stack.yaml`, ordenadas pelo campo `order` do `stack.yaml`, em vez de uma lista em `scenario.yaml`. Assim cada PR de conteúdo adiciona só a própria pasta, sem conflito.

## Foco de revisão

1. Banco de produção sem a coluna `stack`: a subida adiciona a coluna e as sessões antigas leem como `python` (teste na Tarefa 2).
2. Variante curta casando dentro de outra palavra (ex.: `hikari` em `hikariano`): a troca é por palavra inteira, depois de `normalize` (teste na Tarefa 2).
3. Texto do jogador reescrito na tela: a conversa (`transcript`) mostra o texto original mesmo quando a canonicalização trocou termos (teste na Tarefa 2).
4. `POST /sessions` com `stack` desconhecida, vazia ou de outro cenário: 422 com `details[0].field == "body.stack"`, sem ecoar o valor (teste na Tarefa 2).
5. Seletor sem escolha salva ou com stack salva que não existe mais no cenário: o front cai na primeira stack da lista (teste na Tarefa 3).

---

### Tarefa 1: contrato (PR próprio)

**Arquivos:** Modificar `docs/CONTRACT.md`.

- [ ] Documentar: `GET /scenarios` com `stacks: [{id, label}]` (ordem por `order`); `GET /scenarios/{id}?stack=` (glossário, personagens e `summary` mesclados; stack inválida → 422); `POST /sessions {scenario_id, stack?}` (422 em `body.stack`); `stack` em `GET /sessions/{sid}`; formato de `stacks/<id>/stack.yaml` e `stacks/<id>/rounds/rNN.yaml` (campos do spec + "Decisões" itens 2 e 3: `match_extra` como lista de `match` alternativos completos; `glossary_override`, `glossary_extra`, `summary`, `tags`, `rubric.<id>.label`, `nodes.<id>.timer_nudge`, `nodes.<id>.actions.<id>.{label,say,prompt}`); canonicalização por `terms` (palavra inteira, só para casar); novas regras de validação.
- [ ] Commit `docs: contrato de stacks por linguagem`, PR para `main`.

### Tarefa 2: backend (um PR)

**Arquivos:**
- Criar: `src/oncall/services/stacks.py` (mescla e validação de overlay), `tests/test_stacks.py`, `tests/fixtures/graph/stacks/python/stack.yaml`, `tests/fixtures/graph/stacks/java/stack.yaml`, `tests/fixtures/graph/stacks/java/rounds/<rodada da fixture>.yaml`
- Modificar: `src/oncall/domain/scenario.py`, `services/scenario_loader.py`, `services/scorer.py`, `services/graph.py`, `services/game.py`, `db/tables.py`, `db/database.py`, `schemas.py`, `errors.py`, `routers/scenarios.py`, `routers/sessions.py`, `tests/test_golden.py`, `tests/test_turns_api.py`

**Interfaces (produz):**
- `domain/scenario.py`: `TermAlias(canonical: str, variants: list[str])`; `Stack(id: str, order: int, label: str, player_role: str, summary: str | None = None, tags: list[str] | None = None, glossary_override: dict[str, str] = {}, glossary_extra: list[GlossaryItem] = [], terms: list[TermAlias] = [])`; `ArtifactOverride(title, language, content: str | None)`; `ActionTextOverride(label, say, prompt: str | None)`; `OutcomeOverride(explanation, next_narrative: str | None)`; `NodeOverride(messages, revisit_messages: list[NodeMessage] | None, timer_nudge: str | None, outcome: OutcomeOverride | None, actions: dict[str, ActionTextOverride] = {})`; `CriterionOverride(label, feedback_hit, feedback_miss: str | None, match_extra: list[list[list[str]]] = [])`; `StackRoundOverlay(narrative: str | None, artifacts: dict[str, ArtifactOverride], nodes: dict[str, NodeOverride], rubric: dict[str, CriterionOverride], golden_paths: list[GoldenPath])`. `Criterion` ganha `match_extra: list[list[list[str]]] = []`. `Scenario` ganha `stack: Stack` e `stacks: list[Stack]` (todas, ordenadas).
- `services/stacks.py`: `class StackMerger` com `@staticmethod merge_round(round: Round, overlay: StackRoundOverlay, where: str) -> tuple[Round, list[str]]` e `@staticmethod merge_meta(meta: ScenarioMeta, stack: Stack) -> ScenarioMeta` (papel do personagem `voce`, glossário, `summary`, `tags`).
- `ScenarioLoader.load_all() -> dict[str, dict[str, Scenario]]` (cenário → stack → cenário mesclado; o primeiro item de cada dict é a stack padrão). Sem pasta `stacks/`, o cenário tem uma stack implícita `Stack(id="python", order=0, label="Python · FastAPI", player_role=<papel atual>)`.
- `TextMatcher.canonicalize(normalized: str, terms: list[TermAlias]) -> str` (cada variante normalizada vira o `canonical` por palavra inteira; variantes mais longas primeiro).
- `GraphNavigator.next_node_id(node, action, text, opened, visited, terms: list[TermAlias]) -> str` e `RubricScorer.score_graph(round, replies, opened_artifacts, visited_nodes, end_node, terms: list[TermAlias]) -> RoundResult` aplicam `canonicalize` depois de `normalize`. Critério acerta se `match` **ou** qualquer `match_extra` casar.
- `GameService.get_scenario(scenario_id: str, stack: str | None) -> Scenario`; `create_session(scenario_id: str, stack: str | None) -> SessionCreated`; `InvalidStackError` → 422 em `body.stack`. `GameSession.stack: str = "python"`. `SessionState.stack: str`. `ScenarioSummary.stacks: list[StackSummary]` com `StackSummary(id: str, label: str)`.
- `Database.create_tables()` adiciona `gamesession.stack` (texto, padrão `'python'`, não nulo) se faltar, no schema do app, dentro da trava.

- [ ] **Passo 1: testes que falham** em `tests/test_stacks.py` (fixture `graph` com stacks `python` e `java`):
  - `test_overlay_replaces_artifact_and_node_text`: cenário `java` tem `content`/`language` do overlay no artefato e `messages` do overlay no nó; `python` continua igual à base.
  - `test_overlay_unknown_id_is_error`: overlay citando artefato, nó, ação ou critério inexistente → `ScenarioError` com o id no texto.
  - `test_overlay_requires_golden_paths` e `test_missing_round_overlay_is_error`: stack não padrão sem `golden_paths` ou sem overlay de alguma rodada → `ScenarioError`.
  - `test_canonicalize_whole_word`: `canonicalize("hikaripool-1 esgotou e o hikariano", [TermAlias("queuepool", ["hikaripool", "hikari"])])` → `"queuepool-1 esgotou e o hikariano"`.
  - `test_match_extra_is_alternative`: critério com `match` que não casa e `match_extra` que casa → acerta.
  - `test_no_python_leak` (parametrizado por stack ≠ python em `scenarios/`): nenhum texto mesclado (artefatos, falas, `outcome`, feedbacks, labels, ações, glossário, `summary`, `tags`, papel) contém `.py`, `sqlalchemy`, `fastapi`, `uvicorn`, `queuepool`, `get_db`, `asyncpg`, `pydantic`, `def ` (sem stacks além de python o teste é vazio e passa).
- [ ] **Passo 2:** `make test T=tests/test_stacks.py` → FAIL.
- [ ] **Passo 3:** implementar modelos, `StackMerger`, carregador (descoberta por `stacks/*/stack.yaml`, ordem por `order`, validação: ids existentes, `language` em `{python, yaml, sql, json, bash, typescript, javascript, toml, text, java, go, csharp, php}`, `match_extra` por `TextMatcher.validate_match_groups`, rodada mesclada pelas validações atuais, overlay só em graph, `golden_paths` da rodada mesclada = os do overlay) e `canonicalize` nos dois caminhos.
- [ ] **Passo 4:** `make test T=tests/test_stacks.py` → PASS.
- [ ] **Passo 5: testes de API que falham** em `tests/test_turns_api.py` (ou `tests/test_stacks_api.py`):
  - `POST /sessions` sem stack → `GET /sessions/{sid}` com `stack == "python"`; com `stack: "java"` → `"java"` e rodada pública com o artefato do overlay.
  - `POST /sessions` com `stack` desconhecida → 422, `details[0].field == "body.stack"`, corpo sem o valor enviado.
  - `GET /scenarios` lista `stacks` em ordem; `GET /scenarios/{id}?stack=java` traz o papel e o glossário do overlay; `?stack=xx` → 422.
  - Turno na stack `java` com termo da variante (ex.: "hikaripool") vai pela rota da base e o `transcript` mostra o texto original.
  - `test_adds_stack_column_to_old_table`: banco SQLite com `gamesession` criada sem `stack` e uma linha → `create_tables()` → coluna existe e a linha lê `python`.
- [ ] **Passo 6:** implementar coluna, migração idempotente, `GameService`, schemas, rotas (Swagger com `summary`, `description`, `responses`) e `InvalidStackError` em `errors.py`; `test_golden.py` passa a rodar `golden_paths` de cada stack (sessão criada com a stack; rodadas anteriores pelo primeiro caminho da mesma stack). Se a sessão aponta para stack inexistente, `SessionNotFoundError`.
- [ ] **Passo 7:** `make check` limpo; `make test T="tests/test_stacks.py tests/test_turns_api.py tests/test_golden.py tests/test_loader.py tests/test_api.py"` → PASS; `make run` e um `POST /sessions` com `stack: "java"` na fixture respondendo certo.
- [ ] **Passo 8: base neutra** (mesmo PR): em `scenarios/natal-2026/`, criar `stacks/python/stack.yaml` (`order: 0`, `label: "Python · FastAPI"`, `player_role` atual); tirar `python`/`fastapi` das `tags` do `scenario.yaml`; glossário sem "uvicorn" ("cópias do processo da sua API"); `label` do `c-math` da R1 "Fez a conta: réplicas × conexões por réplica acima do max_connections" e qualquer outro `label` de critério com nome de biblioteca. Rodar `make test T=tests/test_golden.py`.
- [ ] **Passo 9:** commits por assunto (`feat: overlay de stack no carregador`, `feat: stack na sessão e na API`, `refactor: base do natal-2026 sem termos de stack`), PR para `main`.

### Tarefa 3: front (um PR, em paralelo à Tarefa 2, sobre o contrato)

**Arquivos:** Modificar `frontend/src/types.ts`, `lib/storage.ts`, `pages/HomePage.tsx`, `components/Layout.tsx` ou cabeçalho da partida (`GraphRound.tsx`/`RoundPage.tsx`), `pages/SummaryPage.tsx`, `components/CodeBlock.tsx`, `components/GlossaryDrawer.tsx` (ou onde o glossário é buscado), `mocks/handlers.ts`, `mocks/data.ts`; testes ao lado.

**Interfaces (consome):** contrato da Tarefa 1. **Produz:** `Stack = { id: string; label: string }`; `ScenarioSummary.stacks: Stack[]`; `SessionState.stack: string`; `loadStack(): string | null` e `saveStack(id: string): void` em `storage.ts` (chave `oncall.stack`).

- [ ] **Passo 1: testes que falham (Vitest):**
  - Home: o card mostra um botão por stack (`role="radio"` num `radiogroup` "Linguagem da quest"); escolher "Java · Spring Boot" e iniciar envia `{scenario_id, stack: "java"}`.
  - Stack salva que não existe na lista → seleciona a primeira (foco de revisão 5).
  - Cabeçalho da partida e resumo mostram o rótulo da stack da sessão.
  - `CodeBlock` com `language="java"` (e `go`, `csharp`, `php`) não cai em `text`.
  - Glossário buscado com `?stack=<stack da sessão>`.
- [ ] **Passo 2:** `make front-check` → FAIL nos novos.
- [ ] **Passo 3:** implementar (Shiki: importar `java`, `go`, `csharp`, `php`; só tokens da marca no seletor; mocks MSW com duas stacks).
- [ ] **Passo 4:** `make front-check` limpo.
- [ ] **Passo 5:** commit `feat: escolha de stack no front`, PR para `main` (mergeado depois da Tarefa 2).

### Tarefas 4 a 8: conteúdo por stack (um worker e um PR por stack, em paralelo, depois da Tarefa 2)

Stacks: **java** (`order: 1`, "Java · Spring Boot"), **typescript** (`order: 2`, "TypeScript · NestJS"), **go** (`order: 3`, "Go · net/http"), **dotnet** (`order: 4`, "C# · ASP.NET Core"), **php** (`order: 5`, "PHP · Laravel").

**Arquivos:** Criar `scenarios/natal-2026/stacks/<stack>/stack.yaml` e `stacks/<stack>/rounds/r01.yaml` … `r06.yaml`. Nada fora da pasta da stack.

- [ ] **Passo 1:** ler a base (`rounds/r01..r06.yaml`) e a tabela "Tradução do incidente por stack" do spec. Listar, por rodada, todo texto com detalhe de Python: artefatos `code`/`log`/`stacktrace`/`config`, falas de nós, `outcome`, `feedback_hit`/`feedback_miss`, `label` de critério e de ação, `say`, `prompt`, `timer_nudge`, narrativa.
- [ ] **Passo 2:** escrever `stack.yaml` (`player_role`, `glossary_extra` com 3 a 6 termos da stack, `terms` com os nomes de pool, erro, funções e números da conta da stack → termos da base) e os seis overlays, com código idiomático e coerente com a tabela (mesmas causas, mesmos números de painel).
- [ ] **Passo 3:** `golden_paths` em cada overlay, escritos com termos da stack: o `good` limpo primeiro, um `medium`, um de recuperação de `n-alt-*` e um de pedido de tempo; `expected_*` iguais aos da base equivalente.
- [ ] **Passo 4:** `make check`; `make test T="tests/test_stacks.py tests/test_golden.py tests/test_loader.py"` → PASS (inclui o teste de vazamento).
- [ ] **Passo 5:** jogar ao vivo (`uv run fastapi run --port 80<n>0` com SQLite temporário) as seis rodadas na stack com frases naturais da stack: boa, parcial, fora do trilho e com termo da stack (ex.: "o Hikari esgotou"); conferir rota e nota.
- [ ] **Passo 6:** commit `feat: stack <nome> no natal-2026`, PR para `main`.

### Tarefa 9: documentação

**Arquivos:** `README.md`, `scenarios/natal-2026/README.md` (como criar uma stack nova), `docs/STORY.md` (tabela de stacks), `DIARIO.md` (decisões: overlay, canonicalização, descoberta por pasta, PHP sem pool).

- [ ] Atualizar e `make check`; commit `docs: stacks por linguagem`; PR.
