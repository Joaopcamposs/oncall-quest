# OnCall Arch: desenho do jogo

Arquitetura sob pressão. O jogador assume um sistema, monta a arquitetura com escolhas estruturadas e, a cada rodada, os requisitos mudam. O que ele decidiu antes continua lá: dá para mudar, mas custa.

Infra é conceitual. Nenhum termo de Kubernetes, nenhum produto de nuvem específico: "servidores da aplicação", "réplica de leitura", "fila", "cache", "segunda região". Todo termo tem explicação de uma frase ao alcance.

## Como se joga

1. **Escolher o cenário** e ler a situação: o produto, o tráfego, o que existe hoje, quem cobra o quê.
2. **Em cada rodada**, ler o que mudou (requisito novo, com números sempre preenchidos a partir dos dados) e ajustar a arquitetura. Cada decisão mostra, por opção, os números do modelo: capacidade, tempo base, custo por mês, disponibilidade, esforço para adotar (ou desligar) a partir do estado atual e regras de fidelidade.
3. O **custo faturado**, o **piso contratual ativo ou proposto**, o **esforço** e a **carga/uso (`u = carga / capacidade`) por etapa e fluxo** atualizam na hora. Tempo de resposta total, disponibilidade efetiva, taxa de falha e nota **não**: você tem **um ensaio por rodada** (`Ensaiar proposta`) para medir tempo, disponibilidade e falhas sem nota nem veredito.
4. **Colocar no ar.** O modelo calcula e mostra o resultado por requisito: atendido ou não, por quanto, e onde está o gargalo.
5. **O que passou batido.** Depois de cada rodada, o jogo compara a proposta com uma vizinha válida (uma decisão diferente, nunca pior ou igual em tudo) e mostra o efeito em custo, todos os fluxos que mudam, disponibilidade, requisitos eliminatórios descumpridos e contrato novo (prazo e piso) — sem revelar nota da alternativa e sem mostrar o bloco se não houver comparação instrutiva.
6. No fim, a linha do tempo das decisões, a nota, o saldo acumulado e outros caminhos que também funcionariam (nome, ideia em prosa e nota — sem listar escolhas por rodada).

## Modelo

Simples o bastante para caber numa página dentro do jogo, com conta de exemplo. Tudo em dados do cenário; o motor não conhece nomes de componentes.

- **Textos orientados a dados:** títulos, briefings e resumos das rodadas usam marcadores (`{orcamento}`, `{orcamento_anterior}`, `{variacao_orcamento}`, `{limite_esforco}`, `{nivel_dados}`, `{carga_<fluxo>}`, `{pct_<regiao>}`, `{rtt_<regiao>}`, `{meta_disp}`, `{meta_lat_<fluxo>}`). O carregador recusa `"R$"`, `"/s"`, `"%"` ou `"ms"` manual.
- **Fluxos** (leitura, escrita ou equivalentes) percorrem componentes na ordem **Borda → Aplicação → Cache / Fila → Banco**. A borda fica antes da aplicação (alivia aplicação e banco no fluxo que atende); cache e fila ficam depois da aplicação (aliviam apenas o banco no fluxo que atendem). Toda rodada mede disponibilidade e o tempo de todos os fluxos.
- **Carga e absorção:** `u = carga / capacidade`. Cache, borda e fila absorvem parte da carga antes das etapas seguintes e entram na disponibilidade como etapa própria.
- **Tempo:** soma de `tempo_base / (1 - u)` por etapa ativa (com teto de 5.000 ms), mais a distância efetiva de rede do fluxo e da região. Com `u >= 1`, a etapa satura e o excedente falha.
- **Distância de rede (regra única):** `max(15 ms, distância_base - redução_de_regiões - reduções_das_etapas_deste_fluxo)`. Reduções de borda/etapa valem somente para os fluxos que aquela etapa atende.
- **Disponibilidade:** produto das disponibilidades de cada etapa ativa (uma vez por etapa); cópias independentes dão `1 - (1 - a)^n`; falhas por saturação descontam (`× (1 - taxa_de_falha)`).
- **Arredondamento direcional:** disponibilidade sempre arredonda **para baixo** (2 casas); tempo (ms inteiro) e taxa de falha (1 casa) sempre arredondam **para cima**.
- **Contrato reservado:** prazo fixo que precisa caber nas rodadas restantes (não pode passar do fim do jogo). Vale para qualquer decisão com fidelidade (cobrança ou regiões); manter uma opção não-reversível após o término do prazo não reabre contrato nem gera aviso falso de trava. O desconto vale para **toda infraestrutura descontável, inclusive regiões**. Durante a vigência de cobrança há **piso mínimo** (100% da conta assinada) e o desconto vale **somente até a base descontável assinada** (excesso paga preço cheio). Ao vencer, volta sozinho para `Por uso` com aviso na rodada; renovar custa esforço.
- **Esforço:** toda mudança (inclusive desligar ou reduzir etapas) custa pontos da equipe, com extra proporcional ao volume de dados.
- **Saldo acumulado (limite simétrico):** economia ou dívida (saldo negativo) **acumulam de rodada para rodada**; no teto efetivo de cada rodada, o ajuste é limitado em no máximo **±20% do orçamento da rodada**.

## Nota

Por rodada, 100 pontos divididos entre os requisitos (custo com peso máximo de 50). Requisito eliminatório descumprido limita a nota da rodada (ex.: máximo 50 pontos) e aparece marcado como **Eliminatório**. **Colapso:** falhas por saturação acima de 20% limitam a rodada a **20 pontos** (regra geral exibida nas metas e na página do modelo). Faixas: S ≥ 90, A ≥ 75, B ≥ 55, C < 55.

A busca automática (`BalanceSolver` — heurística por feixe que entrega um limite inferior do ótimo global) verifica por cenário:

- melhor caminho conhecido entre **94 e 98 pontos** (faixa S alcançável);
- pelo menos dois caminhos com nota **S** (≥ 90) diferindo em duas ou mais decisões estruturais;
- políticas mecânicas abaixo de 75: não mudar nada, primeira opção, opção do meio (cima→baixo, baixo→cima, com etiquetas), contrato + meio, contrato + máximo, máximo no esforço, menor custo, menor esforço, **ignorar custo** e mediana de 500 partidas aleatórias válidas (semente fixa);
- política gulosa imediata pelo menos 8 pontos abaixo do melhor caminho;
- não mudar nada na rodada 1 abaixo de 75;
- na Bilheteria, rodada 2 alcança nota A saindo do estado inicial e rodada 5 permite pontuar em custo cumprindo os eliminatórios a partir de uma R4 razoável;
- nenhuma opção inútil nem obrigatória sem justificativa;
- pelo menos uma decisão boa cedo que cobra preço depois.

## API (`/arch/api`)

| Rota | Resposta |
|---|---|
| `GET /scenarios` | lista para a tela inicial |
| `POST /sessions` `{scenario_id}` | `201 {session_id}` |
| `GET /sessions/{sid}` | estado, piso ativo, ensaio salvo da rodada, avisos de vencimento, decisões e histórico |
| `POST /sessions/{sid}/quote` `{choices}` | custo (calculado, piso ativo/proposto, teto da base descontável), saldo aplicado, esforço, violações e carga/uso por etapa |
| `POST /sessions/{sid}/rounds/{n}/rehearsal` `{choices}` | único ensaio da rodada: tempo por fluxo/região, disponibilidade e falhas (sem nota nem veredito); `409` se repetido, `422` se inválido (não gasta o ensaio) |
| `POST /sessions/{sid}/rounds/{n}` `{choices}` | aplica, calcula e devolve o resultado e comparação neutra; `409` se repetida ou fora de ordem |
| `DELETE /sessions/{sid}` | apaga a partida e todas as linhas dependentes (`204`); `404` se não existir |
