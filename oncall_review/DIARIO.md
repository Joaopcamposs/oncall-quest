# Diário do OnCall Review

Decisões tomadas durante a implementação da primeira versão completa do módulo.

## Banco e isolamento

- **MetaData próprio (`DeclarativeBase` com `metadata = MetaData()`):** evita criar ou alterar tabelas de outros módulos (`SQLModel.metadata`). Uma única tabela `review_sessions` com estado aberto/enviado e resultado salvo em JSON.
- **`REVIEW_DB_SCHEMA` separado de `DB_SCHEMA`:** em produção, `DB_SCHEMA` pertence ao `oncall_quest` (`oncall`). Ler uma variável própria com padrão `oncall_review` impede que `review_*` caia no schema errado.
- **Pool enxuto e modo transaction:** `POOL_SIZE = 1` e `MAX_OVERFLOW = 2` (teto de 3 conexões por processo, conforme `docs/MODULES.md`), `prepare_threshold=None`, `schema_translate_map={None: schema}`, sem `search_path`, e trava consultiva exclusiva (`2026122502`).
- **Envio único atômico:** `UPDATE ... WHERE id = :id AND submitted_at IS NULL RETURNING id` garante `409 Conflict` mesmo em duas requisições simultâneas.

## Correção e validação de cenários

- **Pesos sempre pares:** a regra de metade do peso para categoria errada usa divisão exata sem arredondamento ambíguo. `ScenarioLoader` barra pesos ímpares ou soma diferente de 100 na subida.
- **Marcação repetida:** agrupamos as marcações do jogador por problema. Se alguma acertar a categoria, ela recebe o peso inteiro, outras aceitas ficam com 0 e repetidas com categoria errada descontam 10. Se nenhuma acertar a categoria, a primeira recebe metade do peso e as demais ficam com 0 (sem dupla contagem).
- **13 categorias fixas:** ids em inglês (`StrEnum`), rótulos e explicações em português com fronteiras claras entre categorias vizinhas.
- **Arquivos inalterados no PR:** aparecem normalmente na lista de arquivos marcados como `inalterado` e abrem em tela cheia para consulta.
- **Estratégias de burla testadas:** além de marcar as primeiras 20 linhas ou 1 linha por hunk, testamos acertar todas as linhas reais repetindo uma mesma categoria no restante do limite de 20 marcações — todos os casos ficam em conceito `C`.

## Conteúdo (sem spoilers)

- Três PRs da empresa fictícia Entregaí (fácil, médio e difícil), todos em Python moderno (FastAPI, SQLAlchemy 2, Pydantic), com testes próprios que passam em `head/` e provas executáveis em `oncall_review/tests/test_scenario_proofs.py`.
- Tamanhos de diff verificados por teste na faixa de 120 a 280 linhas alteradas e 3 a 7 arquivos:
  - `customer-order-history` (fácil): 257 linhas alteradas, 5 arquivos.
  - `coupon-checkout` (médio): 198 linhas alteradas, 5 arquivos.
  - `payment-webhook-balance` (difícil): 268 linhas alteradas, 6 arquivos.
- No cenário médio (`coupon-checkout`), `models.py` inclui um `TypeDecorator` (`UTCDateTime`) apenas para preservar `tzinfo=UTC` ao rodar os testes do PR em SQLite local, espelhando `TIMESTAMPTZ` do Postgres.

## Front-end

- **Shiki enxuto via `codeToTokens`:** carrega apenas `shiki/core`, `engine/javascript`, os dois temas padrão (escuro/claro) e `langs/python.mjs` (~9 kB gzip). Renderiza tokens em spans React sem `dangerouslySetInnerHTML`, mantendo texto puro enquanto carrega.
- **Celular (360 px):** o diff usa `table-layout: fixed` com `<colgroup>` no modo padrão de quebra visual em espaços (evitando corte lateral em linhas longas); botão alterna para rolagem horizontal com números de linha fixos (`position: sticky`). Em paisagem (`740x360`), a barra inferior fixa é ocultada e o cabeçalho principal deixa de ser sticky para priorizar área de leitura do código.
- **Acessibilidade e teclado:** todas as linhas comentáveis são focáveis (`tabIndex={0}`, `role="button"`, `Enter`/`Space`); `CommentSheet` e `ScoringRulesModal` prendem o foco, fecham com `Escape` e devolvem o foco ao gatilho. `CommentSheet` escuta `visualViewport` para manter o formulário acima do teclado virtual no celular.
- **Rascunho local:** salvo em `oncall-review:draft:<sessionId>` e partida ativa em `oncall-review:active-session`. Tema compartilhado permanece em `oncall-quest:theme`.

## Revisão hostil e ajustes pré-partidas às cegas

- Passada linha a linha nos três PRs (incluindo arquivos de teste) identificou e tratou 9 pontos adicionais entre correção de código, ampliação de linhas/categorias aceitas, reclassificação para observações menores e fatos de contexto explícitos.
- Tolerância de linha de ±3 posições dentro do mesmo hunk do diff aplicada apenas para categoria aceita; categoria errada na linha vizinha permanece falso positivo (-10).
- Arquivos alterados sempre aparecem primeiro na resposta da API e na navegação lateral; arquivos inalterados ficam no fim. No celular, a revisão abre na aba `Contexto`.
- Todo código Python de `base/` e `head/` dos cenários foi formatado com limite de 88 colunas para leitura confortável no diff.
- Descrições das 13 categorias reescritas com exemplos de outros domínios e contextos reescritos em prosa contínua sem negrito nas pistas e sem título duplicado.
- Pacote JS dividido com `lazy()` para a sala de revisão e grupos `react-vendor` / `markdown` no Rolldown, além de Shiki sob demanda apenas para Python.

## Ajustes pós-rodada 1 às cegas

- **Contexto neutro e documentos de referência:** os contextos dos três cenários foram reduzidos a dois parágrafos curtos e neutros. Os contratos técnicos e regras de negócio passaram a viver em arquivos de referência inalterados (`docs/*.md`, clientes e modelos), junto com regras sem falha associada.
- **Interface para referência e histórico local:** arquivos sem mudança aparecem separados do contador de diff (seção própria na sidebar e `<optgroup>` no seletor mobile), com rótulo `"Referência, sem mudança neste PR."`, sem permitir marcação de linha. Arquivos `.md` de referência abrem renderizados em Markdown (com alternância para o código fonte e estilos de tabela/citação). O resultado permanece de treino (gabarito visível e retry livre), mas a nota da primeira revisão de cada PR fica gravada em `oncall-review:first-results` sem sobrescrita e é exibida na lista (`Primeira revisão: <nota>, <conceito>`).
- **Novos tamanhos de diff e provas:** cenários médio e difícil foram redesenhados com mais mudanças corretas ao redor e pelo menos 5 trechos suspeitos corretos cada:
  - `customer-order-history` (fácil): 272 linhas alteradas, 5 arquivos alterados + 1 referência (`guides/orders-api.md`), 6 trechos suspeitos corretos e 5 observações menores.
  - `coupon-checkout` (médio): 307 linhas alteradas, 3 arquivos alterados + 3 referências (`models.py`, `gateway.py`, `guides/checkout-rules.md`), 5 trechos suspeitos corretos e 2 observações menores.
  - `payment-webhook-balance` (difícil): 423 linhas alteradas, 4 arquivos alterados + 4 referências (`models.py`, `db.py`, `cache.py`, `guides/paybr.md`), 6 trechos suspeitos corretos e 4 observações menores.
- **Integração com Postgres real:** adicionado `oncall_review/tests/test_postgres.py` (`@pytest.mark.integration`), validando criação de tabelas somente no schema próprio temporário, fluxo completo com recusa da segunda revisão (`409`) e provas de concorrência contra Postgres 17 real (limpando apenas o schema temporário ao final).

## Ajustes pós-rodada 2 às cegas

- **Tolerância e retorno "Perto":** linhas de observação menor passaram a converter para acerto quando estão a até 3 linhas de um problema com categoria aceita (linhas corretas suspeitas seguem sem conversão). Em marcações descontadas, quando há um problema não achado no mesmo arquivo a até 15 linhas com a mesma categoria, o resultado informa `Perto: o problema está na linha N.` sem alterar a nota.
- **Clareza de regras e textos:** o modal de regras passou a trazer um exemplo curto da regra de tolerância de 3 linhas; descrições de PRs e guias tiveram frases de pista e exemplos numéricos removidos.
- **Consistência de cenários e observações menores:** ajustados pontos de validação e ampliadas as observações menores (0 ponto, sem desconto) para cobrir comentários técnicos legítimos encontrados pelos jogadores. `coupon-checkout` passou a 313 linhas alteradas (+276 -37).

## Ajustes da revisão final

- **Vinculação em três passagens no corretor:** acertos exatos (linha e categoria) têm prioridade, seguidos por tolerância de ±3 linhas (inclusive sobre linha de outro problema cuja categoria não case, e sobre observações menores, mantendo linhas corretas suspeitas imunes) com desempate determinístico independente da ordem das marcações; metade do peso só ocorre se nenhum vizinho aceitar a categoria.
- **Guias, observações menores e categorias:** detalhada a conferência de restaurante no gateway em `guides/paybr.md`, igualado o tratamento de `before_id` ao de `order_id` como observação menor em `customer-order-history` e trocados exemplos de categorias que lembravam cenários existentes.

## Retenção, exclusão e aviso de gravação

- **Serviço de retenção (`services/retention.py`):** `RetentionService` centraliza `delete(session_id)` (com `FOR UPDATE` antes de remover no Postgres) e `purge_expired(now)` com `RETENTION_DAYS = 90` (mantém partidas com exatamente 90 dias e apaga apenas acima disso). A limpeza normaliza o instante em UTC sem fuso para SQLite e com fuso para Postgres, captura somente `SQLAlchemyError` sem registrar ids nem conteúdo e roda na subida e antes de criar cada partida.
- **Corrida entre enviar e apagar:** `submit_review` trava a linha da partida com `FOR UPDATE` e, se o `UPDATE` atômico não retornar linha, reconsulta a existência na mesma transação para devolver `404` (partida apagada) em vez de `409`.
- **Front-end:** aviso de gravação visível antes da lista na home (sem caixa de aceite), botão `Apagar esta partida` na revisão e no resultado com confirmação inline, foco acessível em `Cancelar` / `Esc`, preservação de `oncall-review:first-results`, limpeza de rascunho e partida ativa em `204` ou `404` com retorno à home exibindo `role="status"` `Partida apagada.`.
