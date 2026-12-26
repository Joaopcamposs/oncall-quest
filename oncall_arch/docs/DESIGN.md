# OnCall Arch: desenho do jogo

Arquitetura sob pressão. O jogador assume um sistema, monta a arquitetura com escolhas estruturadas e, a cada rodada, os requisitos mudam. O que ele decidiu antes continua lá: dá para mudar, mas custa.

Infra é conceitual. Nenhum termo de Kubernetes, nenhum produto de nuvem específico: "servidores da aplicação", "réplica de leitura", "fila", "cache", "segunda região". Todo termo tem explicação de uma frase ao alcance.

## Como se joga

1. **Escolher o cenário** e ler a situação: o produto, o tráfego, o que existe hoje, quem cobra o quê.
2. **Em cada rodada**, ler o que mudou (requisito novo, com números) e ajustar a arquitetura. Cada decisão mostra, por opção, os números do modelo: capacidade, tempo base, custo por mês, disponibilidade, esforço para adotar (ou desligar) a partir do estado atual e regras de fidelidade.
3. O **custo mensal**, o **esforço** e a **carga/uso (`u = carga / capacidade`) por etapa e fluxo** atualizam na hora. Tempo de resposta total, disponibilidade efetiva, taxa de falha e nota **não**: a tela diz o que falta calcular, e a fórmula está em "Como o modelo calcula". Estimar é o jogo.
4. **Colocar no ar.** O modelo calcula e mostra o resultado por requisito: atendido ou não, por quanto, e onde está o gargalo.
5. **O que passou batido.** Depois de cada rodada, o jogo compara a proposta com vizinhas válidas (uma decisão diferente) e mostra o trade-off mais relevante com números reais do motor.
6. No fim, a linha do tempo das decisões, a nota, o saldo acumulado e outros caminhos que funcionam (nome, ideia em prosa e nota — sem listar as escolhas por rodada).

## Modelo

Simples o bastante para caber numa página dentro do jogo, com conta de exemplo. Tudo em dados do cenário; o motor não conhece nomes de componentes.

- **Fluxos** (leitura, escrita ou equivalentes do cenário) têm pedidos por segundo e percorrem componentes em ordem.
- **Carga e absorção:** cada componente tem capacidade por fluxo. Utilização `u = carga / capacidade`. Cache, borda e fila absorvem uma fração do fluxo antes das etapas seguintes e entram na disponibilidade como mais uma etapa.
- **Tempo:** soma de `tempo_base / (1 - u)` por etapa ativa (com teto de 5.000 ms), mais a distância de rede efetiva do fluxo e da região. Com `u >= 1`, a etapa satura e o excedente falha.
- **Distância de rede (regra única):** `distância_efetiva(fluxo, região) = max(15 ms, distância_base(região) - redução_de_regiões(região) - soma_reduções_das_etapas_do_fluxo(região))`. Reduções de borda/etapa valem somente para os fluxos que aquela etapa atende.
- **Disponibilidade:** produto das disponibilidades de cada etapa ativa (uma vez por etapa, nunca arredondando valores abaixo de 1 para `100,00%`); cópias independentes dão `1 - (1 - a)^n`; pedidos que falham por saturação descontam (`× (1 - taxa_de_falha)`).
- **Custo e contrato reservado:** soma mensal dos itens descontáveis × multiplicador do contrato + itens fixos. Um contrato reservado tem prazo fixo: durante a vigência há **compromisso mínimo** (a conta mensal não cai abaixo da conta contratada na assinatura); ao fim do prazo, volta sozinho ao preço por uso com aviso na rodada (renovar custa esforço).
- **Esforço:** cada mudança (inclusive remover ou desligar uma etapa) custa pontos da equipe, e cada rodada tem um limite. Mudanças estruturais ficam mais caras conforme o volume de dados cresce.
- **Saldo acumulado:** economia de uma rodada ajuda a próxima até um teto limitado (20% do orçamento da rodada); estouro (saldo negativo) reduz integralmente o orçamento seguinte.

Peso das decisões passadas: esforço de migração/desligamento que depende do estado atual e da rodada, contratos com trava e piso mínimo de cobrança, e saldo acumulado com teto de uso positivo. Todos os limites e prazos são avisados **antes** da escolha.

Algumas propriedades são eliminatórias (sim/não ou teto de falhas por saturação): se descumpridas, limitam a nota da rodada (ex.: máximo 50 pontos) e aparecem marcadas como **eliminatório** na tabela de metas.

## Nota

Por rodada, 100 pontos divididos entre os requisitos, com peso declarado na tela. Requisito não atendido vale parte dos pontos conforme a distância até a faixa "zera em" (curta o bastante para punir erros). Requisito eliminatório descumprido limita a nota da rodada ao teto declarado. Nota final: média das rodadas. Faixas: S a partir de 90, A de 75, B de 55, C abaixo.

Uma busca automática nos testes percorre o espaço e garante, por cenário:

- pelo menos dois caminhos com nota A ou melhor que diferem em **duas ou mais decisões estruturais**;
- políticas mecânicas abaixo de 75 (de preferência abaixo de 65): não mudar nada, primeira opção em tudo, sempre a opção do meio (de cima para baixo, de baixo para cima e com ajuste para etiquetas), contrato + meio, contrato + máximo, máximo dentro do esforço, menor custo, menor esforço e a mediana de 500 partidas aleatórias válidas (semente fixa);
- política gulosa que só olha a nota imediata da rodada atual fica pelo menos 8 pontos abaixo do melhor caminho;
- não mudar nada na rodada 1 não atinge nota A;
- nenhuma opção é inútil (existe caminho A que a usa em alguma rodada) nem obrigatória do começo ao fim, exceto quando justificado no gabarito;
- pelo menos uma decisão boa na rodada em que foi tomada cobra preço mais tarde.

## Formato do cenário

```text
scenarios/<id>/
  scenario.yaml   situação, componentes, decisões e opções com números, rodadas com requisitos, glossário
  gabarito.yaml   caminhos de exemplo (nome, ideia em prosa e nota), comentários por trade-off, justificativas
```

Tudo que o modelo usa é público e está na tela. O gabarito guarda só caminhos prontos e comentários.

## API (`/arch/api`)

| Rota | Resposta |
|---|---|
| `GET /scenarios` | lista para a tela inicial |
| `POST /sessions` `{scenario_id}` | `201 {session_id}` |
| `GET /sessions/{sid}` | situação, estado atual, piso de contrato, avisos de vencimento, rodada, decisões com opções disponíveis, histórico com resultados |
| `POST /sessions/{sid}/quote` `{choices}` | custo (calculado, piso contratual, faturado), saldo aplicado, esforço, violações e carga/capacidade/uso por etapa e fluxo. Não devolve tempo, disponibilidade, falhas nem nota |
| `POST /sessions/{sid}/rounds/{n}` `{choices}` | aplica, calcula e devolve o resultado e o trade-off; `409` se a rodada já foi jogada |

Os requisitos das rodadas seguintes não aparecem antes da hora. O que a história já anuncia pode aparecer, sempre sem recomendar nem entregar opções.

## Tela

- Desenho da arquitetura atual (SVG simples em português, gerado do estado), que muda com as escolhas; no celular, versão vertical.
- Comparar opções sem abrir uma por uma: números lado a lado. Diferença em relação ao estado atual sempre visível.
- Prévia ao vivo de carga, capacidade e uso (`u`) por etapa e fluxo durante o rascunho.
- Resultado: meta, valor obtido, indicação de eliminatório quando aplicável, texto além da cor e conta por etapa.
- Conta de estimativa possível só com o que está na tela: nenhum número usado pelo modelo fica escondido.

## Aceite

- Dois cenários de dificuldades diferentes, com 4 a 6 rodadas cada.
- Testes: motor (contas conferidas à mão), busca de balanceamento (com todas as políticas mecânicas, gulosa e aleatórias), efeito das decisões passadas, vazamento de rodadas futuras, sessão e conflito, e integração com Postgres real.
- Partida completa no navegador em desktop e celular (retrato e paisagem), sem erro de console ou HTTP.
