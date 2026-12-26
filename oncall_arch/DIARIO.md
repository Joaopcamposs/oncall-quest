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

## Tabela de notas das políticas (`BalanceSolver`)

Busca automática validada em `oncall_arch/tests/test_balance.py` (semente fixa `20261225` nas 500 partidas aleatórias):

| Métrica / política | `entregai` (Médio, 5 rodadas) | `bilheteria` (Difícil, 6 rodadas) |
|---|---:|---:|
| Melhor caminho (feixe) | 90,8 (S) | 89,0 (A) |
| Gulosa imediata | 79,2 (A) | 81,0 (A) |
| Diferença melhor − gulosa | **11,6 pts** | **8,0 pts** |
| Ignorar o custo (só técnica) | 30,0 (C) | 72,0 (B) |
| Não mudar nada na R1 | 25,0 (C) | 28,3 (C) |
| R2 saindo do estado inicial | 63,2 (B) | **86,1 (A)** |
| Não mudar nada (geral) | 30,0 (C) | 38,1 (C) |
| Primeira opção em tudo | 30,0 (C) | 38,1 (C) |
| Opção do meio (cima→baixo) | 58,0 (B) | 55,3 (B) |
| Opção do meio (baixo→cima) | 47,4 (C) | 56,7 (B) |
| Opção do meio + etiquetas | 63,6 (B) | 60,9 (B) |
| Contrato + meio | 47,4 (C) | 61,7 (B) |
| Contrato + máximo | 54,7 (C) | 52,7 (C) |
| Máximo dentro do esforço | 61,6 (B) | 67,9 (B) |
| Menor custo | 30,0 (C) | 38,1 (C) |
| Menor esforço | 30,0 (C) | 38,1 (C) |
| Mediana de 500 aleatórias válidas | 27,2 (C) | 38,8 (C) |
| Famílias estruturais A+ | 108 | 199 |
| Dois caminhos A+ (≥ 2 estruturais) | Sim | Sim |
| Opções inúteis / obrigatórias | 0 / 0 | 0 / 0 |

## Limitações conhecidas

- A busca por feixe é heurística (limite inferior do ótimo global).
- O modelo não simula variância temporal (percentis p95/p99), partida a frio nem falhas correlacionadas.
- Com o alargamento das faixas de custo (R4/R5) e inclusão de pesos em todos os fluxos, a contagem de famílias estruturais A+ subiu (108 e 199), mas todas as políticas mecânicas, `ignore_cost` e a mediana aleatória seguem bem abaixo de 75.
