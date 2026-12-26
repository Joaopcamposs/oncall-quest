# DIARIO — OnCall Arch

Registro das decisões de implementação e das contagens da busca automática de balanceamento. Nenhuma receita de resposta é publicada aqui (exemplos ficam exclusivamente em `scenarios/*/gabarito.yaml`).

## Revisão de balanceamento e regras (após 6 partidas às cegas)

Correções aplicadas depois da rodada de testes às cegas com Claude, Codex e Gemini:

1. **Contrato reservado com validade e piso mínimo:** ao vencer o prazo, contratos reservados (`auto_revert_to_initial: true`) voltam sozinhos para `Por uso` com aviso na tela; renovar custa esforço. Durante a vigência, há compromisso mínimo (`commit_floor_ratio: 1.0`): a conta faturada nunca fica abaixo da conta assinada.
2. **Saldo acumulado limitado:** economia positiva cobre no máximo **20% do orçamento da rodada**; saldo negativo desconta integralmente. A tela mostra a conta explícita (`orçamento + saldo usado = teto efetivo`).
3. **Requisitos eliminatórios:** consistência forte de assentos, dados na UE, histórico imutável, contingência contra queda de fornecedor e excesso de falhas por saturação (acima de 3,0%) limitam a nota da rodada a **50 pontos** e aparecem marcados como **Eliminatório**.
4. **Esforço para desligar/reduzir:** remover ou desligar uma etapa custa esforço (`1` ou `2` pontos), com justificativa curta no cartão da opção.
5. **Faixas "zera em" mais curtas:** errar a meta passa a pesar bem mais na nota proporcional.
6. **Regra única de redução de distância de rede:** reduções de borda/etapa valem apenas para os fluxos que aquela etapa atende; reduções da decisão de regiões valem para todos os fluxos. Piso mínimo de `15 ms`.
7. **Prévia ao vivo sem dar a resposta:** `/quote` passou a devolver `stage_loads` (carga, capacidade e uso `u` em %) por etapa e fluxo. Tempo de resposta, disponibilidade, falhas e nota seguem ocultos até colocar no ar.
8. **Texto neutro e sem jargão:** retiradas dicas de opção dos enunciados, metas e resumos; trocados `RTT`, `uptime` e `req/s` por termos comuns; removidos ids em inglês do diagrama SVG; disponibilidade abaixo de 1 nunca arredonda para `100,00%`.
9. **Tela final sem lista de escolhas:** `Outros caminhos que funcionam` exibe apenas nome, ideia em prosa e nota final.
10. **Teste de integração com Postgres real:** adicionado `oncall_arch/tests/test_postgres.py` (schema isolado descartável, 6 réplicas concorrentes em `create_tables()`, persistência de contrato e expiração automática).

## Tabela de notas das políticas (`BalanceSolver`)

Busca automática validada em `oncall_arch/tests/test_balance.py` (semente fixa `20261225` nas 500 partidas aleatórias):

| Métrica / política | `entregai` (Médio, 5 rodadas) | `bilheteria` (Difícil, 6 rodadas) |
|---|---:|---:|
| Melhor caminho (busca) | 91,3 (S) | 93,7 (S) |
| Gulosa imediata (só rodada atual) | 82,2 (A) | 76,1 (A) |
| Diferença melhor − gulosa | **9,1 pts** | **17,6 pts** |
| Não mudar nada na R1 | 25,0 (C) | 28,3 (C) |
| R2 saindo do estado inicial (sem adivinhar R1) | 63,2 (B) | **94,2 (S)** |
| Não mudar nada (geral) | 31,0 (C) | 38,9 (C) |
| Primeira opção em tudo | 31,0 (C) | 38,9 (C) |
| Opção do meio (cima para baixo) | 57,6 (B) | 53,2 (C) |
| Opção do meio (baixo para cima) | 48,8 (C) | 59,4 (B) |
| Opção do meio + etiquetas pedidas | 62,4 (B) | 59,8 (B) |
| Contrato + meio | 50,2 (C) | 62,6 (B) |
| Contrato + máximo | 55,7 (B) | 52,4 (C) |
| Máximo dentro do esforço | 58,1 (B) | 66,7 (B) |
| Menor custo | 31,0 (C) | 38,9 (C) |
| Menor esforço | 31,0 (C) | 38,9 (C) |
| Mediana de 500 partidas aleatórias válidas | 26,5 (C) | 38,9 (C) |
| Famílias estruturais A+ | 50 (antes: 189) | 92 (antes: 116) |
| Dois caminhos A+ diferindo em ≥ 2 decisões estruturais | Sim | Sim |
| Opções inúteis / sempre obrigatórias | 0 / 0 | 0 / 0 |

## Decisões originais de arquitetura e banco

- Motor 100% orientado a dados (`SimulationEngine`), com um único dono por componente.
- `arch_metadata` exclusivo (sem `SQLModel.metadata`), tabelas `arch_sessions` e `arch_round_results`, schema `oncall_arch` no Postgres (`ARCH_DB_SCHEMA`), trava `pg_advisory_xact_lock(20261221)`, `prepare_threshold=None`, `schema_translate_map`, pool máximo de 3 conexões (`POOL_SIZE=1`, `MAX_OVERFLOW=2`).
- Front como mesa de controle com diagrama SVG em português, comparação lado a lado no desktop, uma decisão por vez no celular e página `Como o modelo calcula` com exemplo independente (*Rádio Bairro*).

## Limitações conhecidas desta versão

- O modelo não simula variância temporal (percentis p95/p99), partida a frio nem falhas correlacionadas entre duas etapas da mesma nuvem.
- Em telas de 360 px, a tabela detalhada de etapas por fluxo após a rodada usa rolagem horizontal interna (`overflow-x-auto`) para manter colunas numéricas alinhadas; os requisitos e o placar usam lista empilhada sem rolagem lateral.
- `bilheteria` ainda tem 92 famílias estruturais A+ (abaixo das 116 iniciais, mas acima das 50 do `entregai`) porque várias combinações finais de borda/cache/auditoria ficam próximas no festival com folga orçamentária.
