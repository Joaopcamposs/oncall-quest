# DIARIO — OnCall Arch

Registro das decisões de implementação e das medições do `BalanceSolver`. Nenhuma receita de resposta é publicada aqui (exemplos ficam exclusivamente em `scenarios/*/gabarito.yaml`).

## Correções da rodada 2 às cegas (itens 1 a 15)

1. **Marcadores obrigatórios nos YAML:** `title`, `briefing`, `change_summary` e `description` de requisitos agora usam `{orcamento}`, `{orcamento_anterior}`, `{variacao_orcamento}`, `{limite_esforco}`, `{nivel_dados}`, `{carga_<fluxo>}`, `{pct_<regiao>}` e `{rtt_<regiao>}`. O `ScenarioLoader` recusa `"R$"` ou `"/s"` manual.
2. **Piso de contrato visível antes de assinar e na vigência:** `/quote` passou a retornar `proposed_contract_floor`, `proposed_contract_end_round`, `proposed_contract_label` e `discountable_cap`; o `QuoteBar` exibe `"Você pagará no mínimo R$ X por mês até o fim da rodada N."` e o briefing mostra o piso ativo durante o contrato.
3. **Bloqueio de contratos além do fim do jogo:** opções com `contract_rounds` que excedem a última rodada são bloqueadas no motor, no `/quote`, no ensaio, na submissão e no `BalanceSolver`, com explicação visível no cartão.
4. **Limite simétrico de saldo (±20%):** tanto economia quanto dívida ajustam o teto efetivo em no máximo 20% do orçamento da rodada (evitando tetos negativos impossíveis).
5. **Teto e faixa de custo equilibrados:** peso máximo de custo limitado a 50 em todas as rodadas (R4 da Entregaí em peso 50 com faixa de R$ 8.000; R5 da Bilheteria em peso 48 com faixa de R$ 9.000).
6. **Arredondamento direcional:** disponibilidade sempre arredonda **para baixo** (2 casas: `98,9999% → 98,99%`); tempo (ms inteiro) e taxa de falha (1 casa) sempre arredondam **para cima** (`110,1 ms → 111 ms`, `0,01% → 0,1%`), tanto no backend quanto no front.
7. **Ensaio único por rodada:** `POST /sessions/{sid}/rounds/{n}/rehearsal` devolve tempo por fluxo/região, disponibilidade e falhas da proposta atual sem nota nem veredito; persistido na tabela `arch_round_rehearsals`, `409` na segunda chamada, `422` em proposta inválida sem gastar o ensaio, com aviso na tela se o rascunho mudar depois.
8. **Comparação neutra após a rodada:** `TradeoffAnalyzer` não revela nota da alternativa; exibe efeito em custo, tempo e disponibilidade e, quando a alternativa é contrato, sempre cita prazo e piso mínimo.
9. **Coluna Peso visível no celular:** removida a ocultação/rolagem que escondia a coluna `Peso` em 360 px.
10. **Etiquetas legíveis e esforço de migração claro:** requisitos booleanos exibem o nome legível da etiqueta em vez de `"Sim / Sim"`; o cartão de opção explica quando a base de migração a partir da opção atual difere do padrão (ex.: `primary_replica → sharded` usa base 3 + dados nível 1 = 4).
11. **Toda rodada mede todos os fluxos e disponibilidade:** eliminada a brecha de desligar troca automática ou borda em rodadas que não as mediam.
12. **Teto na base descontável do contrato:** assinar barato e crescer depois aplica o desconto **somente até a base descontável assinada**; o excedente é cobrado sem desconto.
13. **Estabilidade do feixe:** `BalanceSolver` foi alargado (`global_beam=280`, `candidates=650`) e conferido contra `global_beam=560` — resultado idêntico nos dois cenários (`entregai`: `85,4 == 85,4` na checagem anterior ao último ajuste; `bilheteria`: `88,0 == 88,0`). Docstring registra explicitamente que a busca por feixe entrega um limite inferior do ótimo global.

## Correções da rodada 3 às cegas (itens 1 a 7)

1. **Faixa S alcançável e garantida em teste:** ajustadas metas/faixas em `entregai` (R1, R2 e R5 mantendo R3/R4 intactos) e `bilheteria` (R1, R3, R5 e R6 mantendo `r2_res_lat=175` e `r4_res_lat=190`). O `BalanceSolver` passou a exigir melhor caminho entre **94 e 98**, pelo menos **2 caminhos S (≥ 90)** diferindo em ≥ 2 decisões estruturais, e na R5 da Bilheteria uma solução que cumpre eliminatórias e pontua em custo a partir de R4 razoável.
2. **Contradição de saldo negativo corrigida:** glossário dos dois cenários e `README.md` alinhados com a página *Como o modelo calcula* (limite simétrico de ±20% do orçamento da rodada para sobras e estouros).
3. **Fidelidade fora da cobrança além do fim do jogo:** `TradeoffAnalyzer` agora só emite aviso de fidelidade quando trocar realmente abre novo contrato (`to_opt.id != previous_choices[dec_id]`) e nunca sugere abrir contrato que passe da última rodada; cartões de opção também ocultam aviso de novo contrato na opção já ativa.
4. **Comparações pós-rodada mais honestas:** removida a queda para alternativas dominadas/iguais em tudo (`_strictly_better_anywhere`); citados **todos** os fluxos que mudam de tempo; avisado quando a alternativa descumpre requisito eliminatório (ou colapso); trocado `"Alternativa válida"` por `"Comparação com..."`; bloco ocultado quando não há alternativa instrutiva (`available=false`).
5. **Teto de colapso (falhas > 20% → máx. 20 pontos):** aplicado no `SimulationEngine.simulate()`, exibido nas metas de toda rodada, no texto de erro de saturação e na página *Como o modelo calcula*.
6. **Ordem das etapas explícita:** descrições de `edge`, `cache` e `async_work` nos dois cenários, legenda do diagrama e página *Como o modelo calcula* deixam claro `Borda → Aplicação → Cache / Fila → Banco` (borda alivia aplicação e banco; cache e fila aliviam só o banco).
7. **Disponibilidade de pares/grupos:** cartões de opção e notas de `app_tier` explicam explicitamente que `2x 98%` são **2 grupos independentes** (ex.: 2 pares de 2 máquinas = 4 máquinas → `99,96%`).

## Tabela de notas das políticas (`BalanceSolver`)

Busca automática validada em `oncall_arch/tests/test_balance.py` (semente fixa `20261225` nas 500 partidas aleatórias):

| Métrica / política | `entregai` (Médio, 5 rodadas) | `bilheteria` (Difícil, 6 rodadas) |
|---|---:|---:|
| Melhor caminho (limite inferior do feixe) | **96,8 (S)** | **94,7 (S)** |
| Gulosa imediata | 84,0 (A) | 82,9 (A) |
| Diferença melhor − gulosa | **12,8 pts** | **11,8 pts** |
| Ignorar o custo (só técnica) | 70,0 (B) | 72,0 (B) |
| Não mudar nada na R1 | 31,2 (C) | 28,3 (C) |
| R2 saindo do estado inicial | 63,2 (B) | **86,1 (A)** |
| Não mudar nada (geral) | 22,2 (C) | 21,4 (C) |
| Primeira opção em tudo | 22,2 (C) | 21,4 (C) |
| Opção do meio (cima→baixo) | 62,3 (B) | 59,7 (B) |
| Opção do meio (baixo→cima) | 49,4 (C) | 58,9 (B) |
| Opção do meio + etiquetas | 67,6 (B) | 65,2 (B) |
| Contrato + meio | 49,4 (C) | 62,4 (B) |
| Contrato + máximo | 56,2 (B) | 52,7 (C) |
| Máximo dentro do esforço | 63,9 (B) | 69,2 (B) |
| Menor custo | 22,2 (C) | 21,4 (C) |
| Menor esforço | 22,2 (C) | 21,4 (C) |
| Mediana de 500 aleatórias válidas | 24,6 (C) | 26,4 (C) |
| Famílias estruturais A+ | 97 | 184 |
| Famílias estruturais S | 31 | 27 |
| Dois caminhos S (≥ 2 estruturais) | Sim (96,8 / 96,8) | Sim (94,7 / 94,0) |
| Opções inúteis / obrigatórias | 0 / 0 | 0 / 0 |

## Correções da rodada 4 às cegas (itens 1 a 5)

1. **Marcadores de `%` e `ms` obrigatórios nos textos de rodada:** corrigido `99,4% → 99,20%` na R5 da Entregaí via `{meta_disp}` (também aplicado na R6 da Bilheteria). `ScenarioLoader` passou a recusar números seguidos de `%` ou `ms` digitados à mão em `title`, `briefing` e `change_summary`.
2. **Contexto honesto da Bilheteria:** situação inicial agora informa que a receita acompanha a agenda de shows e tem meses mais fracos; R5 explica que o tráfego quase não cai devido à venda antecipada do próximo festival.
3. **Prévia e ensaio mais claros:** `/quote` avisa em texto quando o custo faturado passa da meta ou da faixa `"zera em"` e exibe o estado neutro das etiquetas exigidas/proibidas da proposta; o ensaio também lista as etiquetas ativas.
4. **Selo no fechamento mobile:** adicionados `shrink-0 whitespace-nowrap` para impedir que `"S · 94,7"` quebre em duas linhas em 360 px.
5. **Página do modelo:** explícito que a dívida (saldo negativo) acumula de rodada para rodada e que o desconto do contrato vale também para regiões (infra descontável).

## Correções da revisão final (itens 3, 4, 6, 7 e 9)

1. **`Settings.from_env()`:** adotado o mesmo padrão do `oncall_review` (`load_dotenv(find_dotenv(usecwd=True))` e `os.getenv(...) or DEFAULT_*`), tratando `DATABASE_URL` vazia como padrão sem depender da ordem de import.
2. **Textos de fidelidade:** `trap_note` da Entregaí e glossário dos dois cenários agora distinguem trava de troca (regiões) de piso mínimo de cobrança (contratos de preço).
3. **Nota de disponibilidade do cache redundante:** corrigida de `99,98%` para `99,97%` (piso de `0,999775`), com validação automática no `ScenarioLoader`.
4. **Erro 422 sem ecoar ids:** `_validate_choices` informa apenas quantidades de decisões faltantes/desconhecidas sem repetir chaves recebidas.
5. **Remoção de `min_rtt_ms`:** campo não usado removido de `StageSpec` e `OptionDef`.

## Retenção de 90 dias e remoção de partidas

- Adicionado `RetentionService` (`backend/services/retention.py`) com `RETENTION_DAYS = 90`, `delete(session_id)` e `purge_expired(now)`. A limpeza roda na subida (`create_app`, depois de `create_tables`) e antes de cada `POST /api/sessions`, em transação própria; erros `SQLAlchemyError` são registrados sem `session_id` nem conteúdo e não impedem a subida nem a criação de partida.
- A remoção e a limpeza apagam `arch_round_results`, `arch_round_rehearsals` e `arch_sessions`. No Postgres, a linha da partida é travada com `FOR UPDATE` (e `FOR UPDATE SKIP LOCKED` na limpeza). Em `rehearse_round` e `submit_round`, a existência da partida é revalidada na mesma transação da escrita (`FOR UPDATE` no Postgres), devolvendo `404` sem criar linha órfã caso a partida tenha sido apagada em paralelo.
- No front: aviso de gravação e prazo na tela inicial (sem caixa de aceite) e botão `Apagar esta partida` na `PlayPage` (durante o jogo e no fechamento final) com confirmação inline, foco acessível em `Cancelar`, cancelamento via `Esc`, estado `Apagando…` desabilitado, limpeza de `oncall-arch:last-session` em `204`/`404` e retorno à home com `role="status"` (`Partida apagada.`).

## Limitações conhecidas

- A busca por feixe é heurística (limite inferior do ótimo global).
- O modelo não simula variância temporal (percentis p95/p99), partida a frio nem falhas correlacionadas.
