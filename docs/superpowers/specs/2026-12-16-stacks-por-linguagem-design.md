# Stacks por linguagem no cenário natal-2026

Data: 2026-12-16. Status: proposta para aprovação do dono.

## Intenção

Hoje o plantonista do natal-2026 é sempre um dev Python/FastAPI. O dono quer que o jogador escolha a linguagem da quest para que devs de outras stacks joguem com código, erros e termos que reconhecem do dia a dia. Primeira leva: **Python (atual), Java, TypeScript, Go, C#/.NET e PHP**. Outras (Kotlin, Rust, Elixir...) ficam para depois e devem custar só conteúdo, sem mexer no motor.

Os conceitos do incidente valem para qualquer stack (pool/conexões esgotadas, N+1, conexão retida durante chamada externa, HPA cego, at-least-once e idempotência, cardinalidade do cache, post-mortem). Por isso a linguagem é uma **variante** do cenário, não um cenário novo.

## Objetivos

- O jogador escolhe a stack ao iniciar a partida; a escolha fica gravada na sessão e não muda no meio.
- História, personagens, horários, grafo de conversa, desfechos e pontuação máxima são os mesmos em todas as stacks.
- Mudam por stack: artefatos técnicos (código, stacktrace, logs, config), as falas do Rafael que citam detalhes técnicos, os textos de explicação (`outcome`, `feedback_hit`/`feedback_miss`), o papel do jogador, entradas extras de glossário e os termos que o corretor e as rotas reconhecem.
- Quem já joga não percebe mudança: sem escolha explícita, a stack é Python, e as sessões existentes continuam Python.

## Não objetivos

- Histórias, rodadas ou rubricas diferentes por stack.
- Juiz LLM ou falas geradas.
- Trocar de stack no meio da partida.
- Linguagens além das seis da primeira leva.

## Anti-objetivos (falharia mesmo "funcionando")

- Jogador de Java perder ponto por escrever "HikariPool" em vez de "QueuePool": cada stack precisa ser corrigida com os termos dela.
- Vazar Python numa variante (um `get_db` ou `.py` no código Java).
- Seis cópias do cenário que divergem com o tempo.

## Abordagens consideradas

1. **Overlay por stack (escolhida).** O YAML atual (Python) continua sendo a base. Cada outra stack tem uma pasta `scenarios/natal-2026/stacks/<stack>/` que sobrescreve, por id, só o que muda (artefatos, falas de nós, `outcome`, feedbacks, narrativa) e declara sinônimos de termos para a correção. O carregador mescla e valida na subida. Custo de uma linguagem nova: só conteúdo. Contra: o motor ganha uma etapa de mescla e uma etapa de canonicalização de texto.
2. **Cópia completa do cenário por stack.** Motor intacto, mas seis cópias de ~4 mil linhas de YAML, que divergem a cada ajuste de história ou rubrica. Descartada pelo anti-objetivo de divergência.
3. **Variantes inline** (`content: {python: ..., java: ...}` em cada artefato e fala). Uma fonte só, mas arquivos seis vezes maiores e ilegíveis para autoria. Descartada.

O dono aprovou a ideia de variantes e delegou o "como"; a escolha da abordagem 1 é do coordenador.

## Desenho

### Conteúdo

```
scenarios/natal-2026/
  scenario.yaml            # sem mudança de formato
  rounds/r01.yaml ...      # base = Python, sem mudança de formato
  stacks/
    python/stack.yaml      # só metadados (a base já é Python)
    java/stack.yaml
    java/rounds/r01.yaml ... r06.yaml
    ...
```

`stacks/<stack>/stack.yaml` (as stacks são descobertas pelas pastas e ordenadas por `order`; a de menor `order` é a padrão):

```yaml
id: java
order: 1
label: "Java · Spring Boot"
player_role: "Engenheiro(a) backend de plantão (Java/Spring Boot)"
glossary_extra:            # opcional; entra depois do glossário do cenário
  - { term: "HikariCP", definition: "..." }
terms:                     # canonicalização: variantes da stack -> termo da base
  - { canonical: "queuepool", variants: ["hikaripool", "hikari", "connection is not available"] }
  - { canonical: "get_db", variants: ["@transactional", "transactional"] }
```

`stacks/<stack>/rounds/rNN.yaml` (tudo opcional, exceto `golden_paths`):

```yaml
narrative: "..."                         # substitui a narrativa da rodada
artifacts:
  code-home: { title: "...", language: java, content: "..." }   # campos ausentes herdam da base
nodes:
  n-var-escala-completo:
    messages: [...]                      # substitui a lista inteira
    revisit_messages: [...]
    outcome: "..."
rubric:
  c-math:
    feedback_hit: "..."
    feedback_miss: "..."
    match_extra:                         # `match` alternativos completos (ver Decisões, item 2)
      - [['/\b14 ?[x*×] ?40\b/', '/\b560\b/']]
golden_paths: [...]                      # obrigatório: ao menos o `good` limpo (primeiro) e um `medium`
```

Regras de validação (conteúdo inválido impede a subida, como hoje):
- Cada `stacks/<id>/stack.yaml` tem `id` igual ao nome da pasta e `order` único.
- Ids sobrescritos (artefato, nó, critério) existem na rodada base; não dá para criar nem remover artefato, nó, ação ou critério por overlay.
- `language` do artefato é um dos suportados pelo realce de código.
- `match_extra` segue as mesmas regras de padrão do `match`.
- Rodada mesclada passa por todas as validações atuais do grafo.
- Toda stack diferente da padrão tem overlay das seis rodadas com `golden_paths`.

### Correção e rotas

O texto do jogador passa por `TextMatcher.normalize` e, em seguida, pela **canonicalização da stack da sessão**: cada variante (normalizada, casada como palavra/expressão inteira) é trocada pelo seu `canonical`. Rotas e rubrica continuam com os padrões da base. `match_extra` cobre o que não é troca de termo (os números da conta de conexões de cada stack). A stack Python não tem `terms`.

### Sessão e API (contrato em PR próprio, antes do código)

- `GET /scenarios`: cada cenário ganha `stacks: [{id, label}]` na ordem de `order`.
- `POST /sessions`: `{scenario_id, stack?}`. Sem `stack`, usa a padrão. Stack fora da lista do cenário: 422 no formato atual (`details` sem ecoar o valor).
- `GET /sessions/{sid}`: devolve `stack`. Rodada pública, `TurnState`, resultado e resumo saem mesclados para a stack da sessão (artefatos, falas, `outcome`, feedbacks, glossário e papel do jogador).
- Tabela `sessions` ganha a coluna `stack` (texto, padrão `python`). O banco de produção já existe e o projeto usa `create_all` sem migrações: a subida faz um `ADD COLUMN` idempotente dentro do schema do app (`DB_SCHEMA`), sob a mesma trava `pg_advisory_xact_lock`, e no SQLite verifica pelo inspector antes de alterar. Nada fora do schema do app.

### Front

- Na home, o card do cenário ganha um seletor de stack (botões segmentados com os rótulos), lembrado em `localStorage` (`oncall.stack`), enviado no `POST /sessions`.
- O cabeçalho da partida e o resumo mostram a stack.
- O realce de código (`CodeBlock`, Shiki) ganha `java`, `go`, `csharp` e `php` (`typescript` já existe).

### Tradução do incidente por stack (decisão do coordenador; guia para a autoria)

A história e os números do painel não mudam (Cloud SQL com `max_connections` 500, 14 pods subindo para 19, 5xx, backlog, 81 queries por `/home`). Muda como cada stack chega ao estouro:

| Stack | Web e banco | Pool por pod | Conta que estoura 500 | Erro do pool |
|---|---|---|---|---|
| Python (base) | FastAPI, SQLAlchemy | 4 workers uvicorn × (10 + 10 overflow) | 14 × 4 × 20 = 1.120 | `QueuePool limit of size 10 overflow 10 reached` |
| Java | Spring Boot, JPA/Hibernate, HikariCP | 1 JVM × `maximumPoolSize=40` | 14 × 40 = 560 | `HikariPool-1 - Connection is not available, request timed out after 30000ms` |
| TypeScript | NestJS, Prisma | 4 processos (cluster) × `connection_limit=20` | 14 × 4 × 20 = 1.120 | Prisma `P2024: Timed out fetching a new connection from the connection pool` |
| Go | net/http, `database/sql` + pgx | 1 processo × `SetMaxOpenConns(40)` | 14 × 40 = 560 | `context deadline exceeded` esperando conexão (`db.Stats().WaitCount` subindo) |
| C#/.NET | ASP.NET Core, EF Core, Npgsql | 1 processo × `Max Pool Size=40` | 14 × 40 = 560 | `The connection pool has been exhausted, either raise 'Max Pool Size' (currently 40) or 'Timeout'` |
| PHP | Laravel em PHP-FPM | sem pool: `pm.max_children=40`, uma conexão por processo | 14 × 40 = 560 | `SQLSTATE[08006] FATAL: sorry, too many clients already` e `server reached pm.max_children` |

Em todas: N+1 numa função de recomendações que consulta por restaurante dentro de um laço; conexão (ou transação) segurada durante a chamada HTTP ao `servico_banners`; cache Redis com chave por usuário; worker de pagamentos que cobra antes do ack, sem idempotência. PHP ensina uma variação: não há pool no processo, o limite é `pm.max_children`, e a correção de médio prazo é um pooler (PgBouncer) na frente do banco.

### Testes

- `test_golden.py` roda os `golden_paths` de cada stack (sessão criada com a stack, rodadas anteriores pelo primeiro caminho da mesma stack).
- Teste de vazamento: para cada stack diferente de Python, nenhum artefato, fala, `outcome` ou feedback mesclado contém marcadores Python (`.py`, `sqlalchemy`, `fastapi`, `uvicorn`, `queuepool`, `get_db`, `asyncpg`, `pydantic`, `def `).
- API: `POST /sessions` com stack inválida dá 422; sem stack, sessão Python; rodada pública e resultado vêm mesclados; sessão Python continua idêntica a hoje.
- Front: seletor envia a stack; cabeçalho mostra a stack; `CodeBlock` aceita as novas linguagens.

## Decisões depois da revisão de quem vai construir

Todas são decisões do coordenador (o dono delegou o "como").

1. **Rotas do grafo com números de outra stack.** As rotas da call da R1 já aceitam qualquer conta no formato `\d+ x \d+`. Para o resultado solto ("560"), a stack declara em `terms` o número dela como variante do número da base (`{canonical: "1120", variants: ["560"]}`). A canonicalização vale para rotas e rubrica, então não existe `routes_extra` e o overlay continua sem criar ou mudar ações.
2. **Semântica de `match_extra`.** É uma lista de `match` alternativos completos, cada um no mesmo formato do `match` da base (E entre grupos, OU dentro do grupo). O critério acerta se o `match` da base casar **ou** qualquer um dos `match_extra` casar.
3. **Texto compartilhado que cita Python.** Primeiro, a base fica neutra onde der sem perder sabor: o glossário passa a falar de "processo da sua API" em vez de "uvicorn"; `tags` do `scenario.yaml` deixam de citar `python`/`fastapi` (a stack aparece pelo seletor); `label` de critério sem nome de biblioteca (ex.: `c-math` vira "Fez a conta: réplicas × conexões por réplica acima do max_connections"). O que não der para neutralizar é sobrescrito no overlay, que também aceita:
   - em `stack.yaml`: `summary` (opcional) e `glossary` por termo (`glossary_override: {<term>: <definition>}`), além de `glossary_extra`;
   - em `rounds/rNN.yaml`: `rubric.<id>.label`; `nodes.<id>.timer_nudge`; `nodes.<id>.actions.<action_id>.{label, say, prompt}` (só texto; rotas, `goto` e condições não mudam).
   O teste de vazamento cobre todos esses campos, mais glossário, `summary`, `tags` e papel do jogador.
4. **`GET /scenarios/{id}`** aceita `?stack=<id>` (padrão: a primeira stack) e devolve glossário, personagens e resumo mesclados. O front passa a stack da sessão. `GET /scenarios` lista `stacks` e não muda o resto.
5. **Golden paths por stack** usam os termos da própria stack (é assim que provam que a canonicalização funciona). PHP acerta `c-pool` e `c-math` por `terms` (`pm.max_children`, `too many clients` → termos de pool) e `match_extra`; quando o `label` ou o feedback da base não fizer sentido para PHP, o overlay sobrescreve.
6. **Canonicalização só na cópia usada para casar.** O texto original é o que fica gravado (`TurnLog.text`, respostas) e o que aparece na conversa. Ela entra depois do `TextMatcher.normalize`, no caminho de rotas e rubrica, recebendo a stack da sessão.
7. **Stack removida do cenário com sessão em andamento:** a sessão responde como conteúdo obsoleto hoje (404 de sessão não encontrada). Remover stack publicada é para ser raro; não há fallback automático para Python.

## Ordem de entrega

1. PR de contrato (`docs/CONTRACT.md`): `stacks`, `stack` na sessão, overlay e canonicalização.
2. Backend: modelo do overlay, mescla e validação no carregador, canonicalização no corretor e nas rotas, coluna `stack`, API; piloto com um overlay mínimo de teste em `tests/fixtures`.
3. Front: seletor, cabeçalho, linguagens do realce.
4. Conteúdo: um worker por stack (Java, TypeScript, Go, C#/.NET, PHP) em paralelo, cada um com as seis rodadas, seguindo a tabela acima.
5. Docs: README, README do cenário (guia de autoria de stack nova), STORY (tabela de stacks) e DIARIO.

## O que fica com quem constrói

- Formato exato da mescla em Python (modelos Pydantic do overlay) e onde a canonicalização entra no `TextMatcher`.
- Visual do seletor de stack, dentro dos tokens da marca.
- Nomes de arquivos, funções e classes de código nos artefatos de cada stack, desde que idiomáticos e coerentes com a tabela.
