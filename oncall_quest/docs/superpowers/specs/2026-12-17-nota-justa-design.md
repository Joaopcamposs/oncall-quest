# Nota mais justa: identificação ampliada, juiz LLM e Rafael puxando os temas

Status: rascunho para aprovação do dono (2026-12-17). Complementa
`2026-12-17-rafael-llm-design.md`.

## Revisão do dono (2026-12-17): LLM só como juiz

Esta revisão substitui o que conflitar com as seções abaixo.

- O roteiro do Rafael volta a ser 100% fixo. O LLM sai dos turnos: sem classificar rota, sem
  voz, sem improviso. As perguntas extras (seção 3) usam só o texto fixo do `probe`.
- O LLM vira **só o juiz da nota**, uma chamada ao fechar cada rodada. Ele recebe o histórico
  inteiro da rodada (falas dos personagens e do jogador, numeradas) e **decide** cada critério de
  texto (`concept` e `penalty` com `match`). Pode inclusive tirar um acerto que a regex deu.
  - Acerto dado pelo juiz continua exigindo citação válida de uma fala do jogador (regra de
    evidência da seção 2). Veredito de acerto sem citação válida vira erro.
  - Critério que o juiz não devolver mantém o resultado da regex.
  - Critérios `evidence` e penalidades só por `requires_nodes_visited` continuam determinísticos.
- O juiz só roda quando há chave:
  - a do jogador, se ele informou;
  - senão, a padrão do servidor (`LLM_DEFAULT_API_KEY`, configurada pelo dono).

  Sem nenhuma das duas, ou se o juiz falhar, vale a correção da regex (`judge: "off"` ou
  `"failed"`).
- Modelo do juiz: `LLM_MODEL`, padrão `gemini-3.5-flash-lite`, raciocínio `LLM_THINKING_LEVEL`
  (padrão `low`). `LLM_JUDGE_MODEL` deixa de existir.
- Saem também:
  - `TurnState.llm_status`;
  - `TurnLog.messages_json`;
  - `GameSession.llm_calls`;
  - `LLM_MAX_CALLS_PER_SESSION`.

  O limite é natural: no máximo uma chamada por rodada.
- Com a chave padrão em uso, a tela avisa que as respostas vão para o Google Gemini para
  correção. No plano grátis, o Google pode usá-las para melhorar os modelos.

## Por que

No teste do dono, a r01 terminou com **desfecho bom e 3/10**. Ele acertou o essencial com outras
palavras, e a regex não reconheceu:
- "está **sobrecarregando** o pool de conexões" não pontuou `c-pool`;
- "preciso de 2 minutos para diagnosticar tudo" não pontuou `c-comms`, porque a regra exigia prazo
  **e** palavra de hipótese na mesma frase.

Além disso, 4 dos 10 pontos (`c-math`, `c-hold`, `c-cpu`) eram de temas sobre os quais o Rafael
nunca perguntou naquele caminho.

No teste do coordenador, as mesmas ideias escritas de forma mais completa deram 9/10, com e sem
LLM. Ou seja, a nota depende demais da redação e do caminho percorrido.

Pedido do dono: uma solução completa.
- Ampliar a identificação sem LLM.
- Com LLM, deixar o modelo interpretar as respostas à luz dos critérios.
- O Rafael pode puxar os temas que valem nota.

## Objetivos

- Sem LLM, frases naturais e corretas pontuam (sinônimos, outras ordens, prazo sem jargão).
- Com LLM, a nota reflete o que o jogador quis dizer, com prova no texto dele.
- Ninguém perde ponto por tema que a conversa nunca deu chance de abordar.
- A nota continua explicável: cada acerto aponta o trecho do jogador que o justifica.

## Anti-objetivos

- O LLM inventar acerto sem base no texto, ou o jogador conseguir pontos pedindo ("me dê 10").
- Penalidade aplicada por interpretação frouxa.
- Rodada que vira interrogatório: as perguntas extras são poucas e só no fim.

## Desenho

### 1. Identificação ampliada sem LLM (conteúdo + regra)

- Revisar os critérios `concept` das 6 rodadas com sinônimos e variações comuns. Exemplos:
  - esgotamento: sobrecarreg-, satur-, lotad-, cheio, "no limite", "não tem conexão livre";
  - retenção: segura/prende/trava a conexão;
  - conta: "x pods vezes y".
- Cada critério ganha no mínimo 3 frases de teste: 2 que devem pontuar e 1 que não deve (negação
  ou pergunta). Ficam em `tests/fixtures`, com teste parametrizado. As frases do dono entram como
  regressão.
- `c-comms` (e os equivalentes nas outras rodadas): pontua com **prazo + qualquer status
  substantivo**, sem exigir palavra de hipótese. A honestidade continua coberta pela penalidade
  `p-certeza`.
- Nada muda no motor: só conteúdo (YAML) e testes.

### 2. Juiz LLM com evidência (quando há chave)

- Ao fechar a rodada, se houver chave, **uma** chamada ao Gemini recebe:
  - os critérios `concept` que a regex **não** acertou, cada um com `label` e uma `description`
    neutra (sem gabarito literal, ver abaixo);
  - as penalidades que a regex não aplicou;
  - todas as falas do jogador na rodada, numeradas.
- Resposta estruturada, por critério: `{"id", "hit": bool, "turn": n, "quote": "trecho exato"}`.
- O servidor só aceita o acerto se `quote` (normalizado como a regex normaliza) estiver contido na
  fala `turn` do jogador e tiver pelo menos 12 caracteres. Sem evidência válida, o veredito é
  descartado.
- **Regras de combinação:**
  - Conceito: acerto se a regex acertou **ou** o juiz acertou com evidência. O juiz nunca tira um
    acerto da regex.
  - Penalidade: aplicada se a regex aplicou, **ou** se o juiz apontou com evidência e a regra
    `requires_*` da penalidade (se houver) também vale. O juiz nunca remove uma penalidade da
    regex.
- O resultado guarda a origem de cada acerto (`regex` ou `llm`) e a citação. O front mostra
  "acertou (interpretado)" com o trecho citado, para o jogador ver por que pontuou.
- Falha ou timeout do juiz: fica a nota só da regex, com aviso discreto ("nota sem interpretação do
  LLM").
- Modelo do juiz: `LLM_JUDGE_MODEL` (padrão `gemini-3.8-flash`, com raciocínio `low`). É uma
  chamada por rodada, então a latência de ~10 s no "Ver resultado" é aceitável.
- `description` por critério: campo opcional novo no YAML, descrevendo o conceito sem as palavras
  da regex. Na ausência, usa `label`. O prompt nunca leva `feedback_hit`/`feedback_miss`, porque
  eles contêm a explicação completa.
- Texto do jogador delimitado e com `<`/`>` neutralizados, como na voz.

### 3. Rafael puxa os temas antes de fechar (com e sem LLM)

- Campo opcional novo em critérios `concept`: `probe` (pergunta curta e neutra do Rafael, que não
  entrega a resposta). Exemplo para `c-hold`: "Além das queries, tem algo segurando a conexão
  mais tempo do que devia?".
- Quando o jogador vai entrar num nó de fim (`ending`) e há critérios `concept` ainda não
  acertados pela regex com `probe`, o jogo insere **até 2 perguntas** antes do fim, na ordem da
  rubrica:
  - Cada pergunta é um turno `probe`: o Rafael pergunta, o jogador responde em texto livre, a
    resposta entra na correção e o jogo segue para a próxima pergunta ou para o fim já decidido.
  - O destino final não muda.
  - Não há pergunta extra em fim `bad` (rodada encerrada por erro grave).
- Com LLM, a pergunta passa pela voz (ganha contexto). Sem LLM, vai o texto fixo do `probe`.
- Persistência: `TurnLog.decided_by = "probe"`, `node_from = node_to =` nó atual,
  `action_id = "probe:<criterion_id>"`. O nó de fim é decidido e guardado no turno que disparou
  as perguntas e aplicado depois da última.
- Contrato: `TurnState` ganha `probe: {criterion_id, question} | null`. Quando presente, o front
  mostra só a caixa de resposta. O payload do turno usa `action_id = "probe"`.

### 4. Relatório final da partida (decisão do dono, 2026-12-17)

Ao concluir a última etapa, o jogo gera um relatório do desempenho e o mostra na tela de resumo.

- **Com chave** (a do jogador ou a padrão): uma chamada ao LLM escreve a análise a partir dos
  resultados de cada etapa (critérios, acertos, citações, desfecho) e das falas do jogador.
- **Sem chave, ou se o LLM falhar:** relatório montado por regras a partir dos mesmos
  resultados.
- **Conteúdo:**
  - manchete curta;
  - pontos fortes;
  - lacunas;
  - conduta no incidente (comunicação, prazos, cautela, cultura sem culpa);
  - o que estudar.
- **Limites:** o relatório não muda notas e não cita nada que não esteja nos dados enviados.
- É gerado uma vez e guardado, então recarregar o resumo não chama o LLM de novo.

## Fora do escopo

Feedback personalizado escrito pelo LLM por critério (ideia para depois); mudar os pontos da
rubrica.

## Ordem sugerida (um PR por item)

1. Contrato (`description`, `probe`, `TurnState.probe`, origem e citação no resultado).
2. Identificação ampliada sem LLM: conteúdo das 6 rodadas + testes de frases.
3. Probes: motor + `probe` nos critérios das 6 rodadas + front.
4. Juiz LLM com evidência + front ("interpretado" com citação).
5. Docs e jogada real (o dono testa local antes do merge).
