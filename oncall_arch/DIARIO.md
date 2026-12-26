# DIARIO — OnCall Arch

Registro das decisões de implementação e das contagens da busca automática de balanceamento. Nenhuma receita de resposta é publicada aqui (exemplos ficam exclusivamente em `scenarios/*/gabarito.yaml`).

## Decisões de arquitetura e modelo

1. **Motor 100% orientado a dados (`SimulationEngine`):** o motor não conhece nomes de componentes nem de cenários. Cada opção define `stages` (`capacity`, `base_latency_ms`, `latency_cap_ms`, `availability`, `replicas`, `absorb_fraction`, `region_rtt_reduction_ms`) e metadados comerciais (`monthly_cost`, `discountable`, `cost_multiplier`, `contract_rounds`).
2. **Um dono por componente:** a validação na subida impede que duas decisões controlem o mesmo `component_id`. Isso deixa o cálculo linear e conferível à mão pelo jogador em 2 ou 3 minutos.
3. **Tempo ponta a ponta literal:** seguindo `DESIGN.md`, cada etapa ativa soma `tempo_base / (1 - u)` (com teto de 5.000 ms), mais o RTT efetivo da região (piso de 15 ms). Não há desconto oculto por acerto de cache; a absorção de cache/borda/fila atua reduzindo a carga (`u`) enviada às etapas seguintes.
4. **Cópia de segurança e continuidade:** modeladas como etapa serial de disponibilidade (capacidade livre, latência 0 ms) mais tags booleanas verificáveis (`auto_failover`, `provider_fallback`, `audit_history`).
5. **Três mecanismos de peso das decisões passadas:**
   - esforço de migração crescente com o `data_level` da rodada (`base + extra_por_dados × nível`);
   - contratos com fidelidade em rodadas (`contract_rounds >= 2`), travando a troca até o fim do prazo e sempre exibidos antes da escolha;
   - saldo acumulado (`orçamento - custo`), somando economia e descontando estouro na rodada seguinte.
6. **Custo com desconto transparente:** itens com `discountable: true` sofrem o multiplicador do contrato de cobrança; itens fixos somam sem desconto. O valor é arredondado para real inteiro.
7. **Sem vazamento de futuro nem de gabarito:** `GET /sessions/{sid}` retorna apenas a rodada atual e as concluídas; `POST /quote` nunca devolve tempo, disponibilidade, falhas ou nota; comentários de trade-off só saem após submeter a rodada; `trap_note` e caminhos de exemplo só saem ao concluir a última rodada.
8. **Banco isolado:** `arch_metadata` exclusivo (sem `SQLModel.metadata`), tabelas `arch_sessions` e `arch_round_results`, schema `oncall_arch` no Postgres (`ARCH_DB_SCHEMA`), `pg_advisory_xact_lock(20261221)`, `prepare_threshold=None`, `schema_translate_map`, pool máximo de 3 conexões (`POOL_SIZE=1`, `MAX_OVERFLOW=2`).
9. **Front como mesa de controle:** diagrama SVG gerado do estado (horizontal no desktop, vertical no celular), opções comparadas lado a lado no desktop e uma decisão por vez com abas no celular, barra fixa de orçamento/esforço e página `Como o modelo calcula` usando exemplo independente (*Rádio Bairro*).

## Contagens do balanceamento automático

Busca executada por `BalanceSolver` (`oncall_arch/backend/services/balancer.py`), validada em `oncall_arch/tests/test_balance.py` (rodada em menos de 18 s para os dois cenários juntos):

| Cenário | Rodadas | Estados/rodada | Não mudar | Primeira opção | Comprar máximo | Melhor nota | Famílias estruturais A+ |
|---|---:|---:|---:|---:|---:|---:|---:|
| `entregai` (Médio) | 5 | 6.561 | 44,4 (C) | 44,4 (C) | 69,0 (B) | 100,0 (S) | 189 |
| `bilheteria` (Difícil) | 6 | 6.561 | 52,9 (C) | 52,9 (C) | 70,0 (B) | 100,0 (S) | 116 |

Distribuição agregada das famílias A+ encontradas pela forma do banco na rodada final (somente contagens, sem combinações):

- `entregai`: 94 famílias com réplicas de leitura, 71 particionado, 24 banco único.
- `bilheteria`: 77 famílias particionado por evento, 39 principal com réplica de vitrine.

Verificações satisfeitas nos dois cenários:

- Pelo menos dois caminhos A+ diferindo em duas ou mais decisões estruturais.
- As três linhas de base (não mudar nada, primeira opção em tudo e comprar o máximo) ficam em B ou menos (< 75,0).
- Nenhuma opção inútil (todas aparecem em ao menos um caminho A+) e nenhuma opção obrigatória do início ao fim.
- Decisões com contrato ou alto custo de migração que vão bem na rodada em que são tomadas cobram penalidade nas rodadas seguintes.

## Limitações conhecidas desta versão

- O modelo não simula variância temporal (percentis p95/p99), cold start nem falhas correlacionadas entre duas etapas da mesma nuvem.
- Em telas de 360 px, a tabela detalhada de etapas por fluxo após a rodada usa rolagem horizontal interna (`overflow-x-auto`) para manter as colunas numéricas alinhadas; os requisitos e o placar usam lista empilhada sem rolagem lateral.
- Integração com Postgres real não foi executada nesta rodada (não havia `POSTGRES_TEST_URL` ativa); a compatibilidade segue exatamente os padrões do `docs/MODULES.md`.
