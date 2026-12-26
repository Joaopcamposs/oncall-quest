# OnCall Arch: desenho do jogo

Arquitetura sob pressão. O jogador assume um sistema, monta a arquitetura com escolhas estruturadas e, a cada rodada, os requisitos mudam. O que ele decidiu antes continua lá: dá para mudar, mas custa.

Infra é conceitual. Nenhum termo de Kubernetes, nenhum produto de nuvem específico: "servidores da aplicação", "réplica de leitura", "fila", "cache", "segunda região". Todo termo tem explicação de uma frase ao alcance.

## Como se joga

1. **Escolher o cenário** e ler a situação: o produto, o tráfego, o que existe hoje, quem cobra o quê.
2. **Em cada rodada**, ler o que mudou (requisito novo, com números) e ajustar a arquitetura. Cada decisão mostra, por opção, os números do modelo: capacidade, tempo, custo por mês, disponibilidade, esforço para adotar a partir do estado atual.
3. O **custo mensal** e o **esforço** da proposta atualizam na hora. Tempo de resposta, disponibilidade e capacidade **não**: a tela diz o que falta saber para calcular, e a fórmula está em "Como o modelo calcula". Estimar é o jogo.
4. **Colocar no ar.** O modelo calcula e mostra o resultado por requisito: atendido ou não, por quanto, e onde está o gargalo.
5. **O que passou batido.** Depois de cada rodada, o jogo compara a proposta com vizinhas (uma decisão diferente) e mostra o trade-off mais relevante com números: "com X você pagaria R$ N a mais e o tempo cairia de A para B".
6. No fim, a linha do tempo das decisões, a nota e outros caminhos que também funcionariam.

## Modelo

Simples o bastante para caber numa página dentro do jogo, com conta de exemplo. Tudo em dados do cenário; o motor não conhece nomes de componentes.

- **Fluxos** (leitura, escrita e outros, se o cenário precisar) têm pedidos por segundo e percorrem componentes em ordem.
- **Carga:** cada componente tem capacidade por fluxo. Utilização `u = carga / capacidade`. Cache e afins absorvem uma fração do fluxo antes dos seguintes.
- **Tempo:** soma de `tempo_base / (1 - u)` por componente, com teto, mais a distância até o usuário de cada região. Com `u >= 1` o componente satura e o excedente falha.
- **Disponibilidade:** produto das disponibilidades em série; cópias independentes dão `1 - (1 - a)^n`; pedidos que falham por saturação descontam.
- **Custo:** soma mensal por componente e quantidade.
- **Esforço:** cada mudança custa pontos da equipe, e cada rodada tem um limite. Mudanças estruturais ficam mais caras conforme os dados crescem.

Peso das decisões passadas: esforço de migração que depende do estado atual e da rodada, contratos que não podem ser desfeitos antes do prazo e dinheiro acumulado (economia de uma rodada ajuda outra; estouro cobra depois). Cada cenário usa pelo menos dois desses mecanismos, sempre avisados **antes** da escolha.

Algumas propriedades são sim ou não (por exemplo, "leitura pode vir atrasada?") e entram como requisito com a mesma transparência.

## Nota

Por rodada, 100 pontos divididos entre os requisitos, com peso declarado na tela. Requisito não atendido vale parte dos pontos conforme a distância da meta, até zero. Nota final: média das rodadas. Faixas: S a partir de 90, A de 75, B de 55, C abaixo.

Uma busca automática nos testes percorre as propostas possíveis e garante, por cenário:

- existem pelo menos dois caminhos com nota A ou melhor que diferem em **duas ou mais decisões estruturais** (não só em quantidade);
- comprar o máximo de tudo, não mudar nada e repetir a primeira opção em tudo ficam em B ou menos;
- nenhuma opção é inútil (existe caminho A que a usa em alguma rodada) nem obrigatória do começo ao fim, exceto quando isso estiver justificado no gabarito;
- pelo menos uma decisão boa na rodada em que foi tomada cobra um preço mais tarde.

## Formato do cenário

```text
scenarios/<id>/
  scenario.yaml   situação, componentes, decisões e opções com números, rodadas com requisitos, glossário
  gabarito.yaml   caminhos de exemplo com nota esperada, comentários por trade-off, justificativas de balanceamento
```

Tudo que o modelo usa é público e está na tela. O gabarito guarda só caminhos prontos e comentários.

## API (`/arch/api`)

| Rota | Resposta |
|---|---|
| `GET /scenarios` | lista para a tela inicial |
| `POST /sessions` `{scenario_id}` | `201 {session_id}` |
| `GET /sessions/{sid}` | situação, estado atual, rodada, decisões com opções disponíveis, histórico com resultados |
| `POST /sessions/{sid}/quote` `{choices}` | custo e esforço da proposta e o que ela viola (limite de esforço, contrato). Não devolve tempo nem disponibilidade |
| `POST /sessions/{sid}/rounds/{n}` `{choices}` | aplica, calcula e devolve o resultado e o trade-off; `409` se a rodada já foi jogada |

Os requisitos das rodadas seguintes não aparecem antes da hora. O que a história já anuncia ("estamos conversando com investidores de fora") pode aparecer.

## Tela

- Desenho da arquitetura atual (SVG simples, gerado do estado), que muda com as escolhas; no celular, versão vertical.
- Comparar opções sem abrir uma por uma: números lado a lado. Diferença em relação ao estado atual sempre visível.
- Resultado: meta e valor obtido por requisito, com texto além da cor.
- Conta de estimativa possível só com o que está na tela: nenhum número usado pelo modelo fica escondido.

## Aceite

- Dois cenários de dificuldades diferentes, com 4 a 6 rodadas cada.
- Testes: motor (contas conferidas à mão), busca de balanceamento, efeito das decisões passadas, vazamento de rodadas futuras, sessão e conflito.
- Partida completa no navegador em desktop e celular (retrato e paisagem), sem erro de console ou HTTP.
