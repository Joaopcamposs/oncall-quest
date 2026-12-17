# Rafael com LLM (Gemini, chave do jogador): desenho

Status: aprovado pelo dono (2026-12-17).

## Intenção

Hoje as falas do Rafael (e dos outros personagens) vêm prontas do YAML, e o caminho da conversa é
decidido por regex. O dono achou as respostas "genéricas e engessadas": o Rafael não reage ao que o
jogador escreveu, e uma frase razoável que a regex não reconhece cai no "não entendi". Esta feature
deixa o jogo mais pessoal e imersivo usando um LLM (Gemini) com a chave de API do próprio jogador,
sem perder o que o jogo tem de bom: história fechada, nota justa e testável.

Escolha do dono: opção **B com um pouco de liberdade**. O LLM:
1. **dá voz**: reescreve as falas dos personagens reagindo ao texto do jogador, transmitindo os
   mesmos fatos do roteiro;
2. **interpreta**: quando nenhuma rota por regex casa, escolhe entre as rotas que já existem no nó;
3. **improvisa um pouco**: pode responder a algo fora do roteiro (uma pergunta lateral, um pedido de
   esclarecimento) sem avançar o nó, e então puxa a conversa de volta ao objetivo do momento.
Ele não inventa finais, não muda o rumo da história, não entrega gabarito e não dá nota.

## Objetivos

- Falas personalizadas: o Rafael cita o que o jogador disse, no tom de um colega de plantão.
- Menos "não entendi": frase fora da regex, mas com a intenção certa, segue a rota certa.
- Uma margem de improviso limitada, que nunca trava nem desvia a rodada.
- Chave do jogador protegida: enviada uma vez, guardada cifrada e por pouco tempo, nunca devolvida.
- Sem chave (ou com falha do Gemini), o jogo funciona exatamente como hoje.

## Não objetivos

- Juiz LLM para a nota (seria a opção C; fica para depois).
- Outros provedores além do Gemini (a estrutura não deve impedir, mas não há interface agora).
- Chave paga pelo app, conta de usuário, cobrança.
- Gerar cenários ou rodadas novas.

## Anti-objetivos (falhou mesmo que funcione)

- O LLM revela o gabarito, a rubrica ou o que o jogador "deveria" ter dito.
- O jogador consegue usar o app como chat genérico com a chave dele (fora do contexto do jogo).
- A nota varia por motivo que não seja a interpretação da frase do jogador (a interpretação do LLM
  conta, por decisão do dono; nada mais do modelo entra na nota).
- A chave aparece em log, em resposta da API, em URL ou no armazenamento do navegador.
- Uma falha do Gemini quebra a partida.

## Como funciona hoje (o que a mudança toca)

- `GraphNavigator.next_node_id` (`src/oncall/services/graph.py`): ação `reply` testa as rotas em
  ordem; toda ação `reply` termina numa rota padrão (sem `match`) que leva a um nó de "não entendi"
  (`n-var-*`) ou de desvio (`n-alt-*`).
- `TurnLog` guarda cada turno (`node_from`, `action_id`, `text`, `node_to`); `GameService` reconstrói
  o transcript a partir dos logs e das mensagens fixas do YAML (`messages` na 1ª visita,
  `revisit_messages` depois).
- `RubricScorer` é determinístico (regex sobre o texto do jogador, `action_id`,
  `requires_nodes_visited`). O código continua igual, mas passa a ver os nós que o LLM escolheu.
- Overlays por stack trocam o texto das mensagens; o LLM recebe sempre o texto já com o overlay.

## Abordagens consideradas

1. **Só voz (A)**: o LLM só reescreve falas. Simples, mas a frase não reconhecida continua caindo no
   "não entendi".
2. **Voz + interpretação + improviso limitado (B+, escolhida)**: descrita abaixo.
3. **Conversa livre com juiz LLM (C)**: mais imersiva, mas a nota varia e fica difícil de testar.

Sobre a chave, também consideradas:
- *Chave só no navegador, enviada a cada turno*: o servidor nunca guarda, mas a chave fica no
  navegador o tempo todo (exposta a qualquer XSS) e trafega em toda requisição.
- *Navegador chama o Gemini direto*: a chave nem passa pelo servidor, mas o modelo precisaria do
  contexto do roteiro no navegador, o que entrega o gabarito. Descartada.
- *Escolhida*: enviada uma vez ao servidor, guardada cifrada com prazo curto, nunca devolvida.

## Desenho

### Fluxo de um turno `reply` com LLM ligado

1. Regex primeiro, como hoje, exceto a rota padrão. Se uma rota com `match`/`opened`/`visited`
   casar, ela vale (o LLM não pode contrariar a regex).
2. Se só a rota padrão casaria, chama o **classificador**: recebe o texto do jogador, o contexto
   do nó (fala atual do personagem e objetivo) e a lista das rotas elegíveis (as que passam nas
   condições `opened`/`visited`), cada uma com sua `intent`. Responde JSON estruturado:
   `{"choice": "<route_index>" | "default" | "stay"}`.
   - `route_index`: segue aquela rota.
   - `default`: segue a rota padrão (o "não entendi" ou o desvio de hoje).
   - `stay`: improviso; o personagem responde sem avançar o nó.
3. **Voz**: gera as falas do nó de destino. Recebe as mensagens canônicas do nó (já com o overlay
   da stack), o texto do jogador e as últimas falas do transcript. Uma chamada por turno reescreve o
   conjunto de falas de personagem do nó e devolve uma lista do mesmo tamanho (mesmo `from` em cada
   posição); as mensagens de sistema ficam no lugar original. `messages_json` guarda a lista final. Deve transmitir os mesmos fatos,
   sem acrescentar fato técnico novo. Personagens: `rafael`, `camila`, `bruno`; `pagerduty` (sistema)
   não passa pelo LLM.
4. **Improviso (`stay`)**: a voz recebe só o contexto do nó atual e responde ao jogador, terminando
   com um gancho de volta ao objetivo do nó. Limite: 2 improvisos seguidos por nó; no 3º, o
   classificador não oferece `stay` e o turno segue a rota padrão.
5. Nós de fim (`ending`) e `outcome` (explicação da nota) continuam fixos.

Ações `choice` e `investigate` não chamam o classificador; só a voz das falas do destino.

### Contexto e limites ("só o contexto do app")

- Prompt de sistema fixo por chamada: quem é o personagem, a proposta do jogo (simulação de
  plantão fictícia), regras (português, curto, nunca revelar gabarito, nunca sair do cenário,
  recusar pedidos fora do jogo com uma frase de personagem), e o contexto do nó.
- O classificador vê as `intent` das rotas, mas sua saída é só um índice (JSON com schema); nunca
  vira texto para o jogador.
- A voz nunca vê rubrica, `intent` de outras rotas, nem o conteúdo de nós não visitados.
- O texto do jogador entra delimitado como dado, nunca como instrução.
- Saída curta (`max_output_tokens` baixo, ~300) e validada: se vier vazia, longa demais ou fora do
  schema, usa o texto fixo.
- Turno já limitado a `max_chars` (800) e a `MAX_TURNS_PER_ROUND`; mais um limite de chamadas ao
  LLM por partida (ex.: 150) para conter custo na chave do jogador.

### Descrição das rotas para o classificador

São 271 rotas com `match` nas 6 rodadas base; escrever uma descrição para cada uma é caro. Então o
classificador descreve cada rota elegível pela **primeira fala de personagem do nó de destino** (já
com o overlay da stack): "se escolher esta, o Rafael responde: ...". Isso não vaza nada ao jogador,
porque a saída do classificador é só um índice. Campo opcional `intent: str` em `Route` substitui a
descrição derivada quando ela for ambígua (preenchido só onde um teste ou jogada mostrar confusão).
Rotas cujo destino é nó de fim também entram (com a fala do fim), exceto as que a regex já exclui.
O índice da rota é posicional e vale só dentro de uma chamada.

### Persistência e reprodução

- `TurnLog` ganha `messages_json: str | None` com as falas geradas daquele turno e
  `decided_by: str` (`regex` | `llm` | `default`). O transcript usa `messages_json` quando existe;
  senão, as mensagens fixas. Reabrir a partida mostra exatamente o que foi exibido.
- Turno `stay`: `node_to == node_from`, `action_id` igual, `decided_by="llm"`. Na reconstrução,
  um `stay` não conta como revisita: mostra só as falas de `messages_json`, sem `revisit_messages`.
  O texto do jogador num `stay` entra nas respostas avaliadas pela regex da rubrica (é texto dele) e
  o turno conta para `MAX_TURNS_PER_ROUND`. Improvisos seguidos são contados pelo `TurnLog`.
- `GameSession.llm_calls: int` conta toda chamada ao Gemini (classificador e voz, inclusive as que
  falham) para o limite por partida; não zera ao trocar a chave.
- `take_turn` em duas fases para não segurar conexão do pool durante o Gemini: lê o estado e fecha a
  sessão do banco; chama o LLM; abre nova transação e grava o turno com o `seq` esperado. Se o `seq`
  já existir (turno duplicado em paralelo), responde 409. A rota continua síncrona (threadpool do
  FastAPI); sem streaming nesta versão.
- Colunas novas com `ADD COLUMN` idempotente, como foi feito com `stack`.

### Chave do jogador

- `POST /api/sessions/{id}/llm-key` com `{"api_key": "..."}`: valida com uma chamada barata ao
  Gemini; se ok, cifra (Fernet, segredo do servidor em `LLM_KEY_SECRET`) e grava em tabela própria
  `SessionLlmKey(session_id, ciphertext, last4, expires_at)`. Prazo: 2 horas ou fim da última rodada, o que vier antes; a chave
  vale entre rodadas.
  Resposta: `{"enabled": true, "masked": "AIza…9xQ", "expires_at": ...}`. Chave inválida: 422.
- `GET /api/sessions/{id}/llm-key`: o mesmo status, nunca a chave.
- `DELETE /api/sessions/{id}/llm-key`: apaga ("esquecer chave"). Fim da partida também apaga.
- A chave decifrada só existe em memória durante a chamada ao Gemini; nunca em log, nunca em URL
  (o SDK manda no header). Nenhum handler loga corpo de requisição dessa rota.
- Quem tem o `session_id` controla a chave daquela partida: mesmo modelo de ameaça do resto da API
  (o id é o segredo). Chave expirada no meio da partida: `llm_status: "key_expired"` e aviso no front.
- Sem `LLM_KEY_SECRET` configurado, a feature fica desligada (`GET /api/config` informa
  `llm_available: false`) e o front esconde a opção.
- Front: campo tipo senha na Home ou no início da partida, limpo assim que enviado; nada em
  `localStorage`/`sessionStorage`. Mostra a chave mascarada, o prazo e o botão "esquecer chave".
- Aviso visível: no plano gratuito do Gemini, o Google pode usar o que for enviado para melhorar os
  produtos dele, com revisão humana; não escreva dados pessoais ou da empresa.

### Falhas

Timeout curto (~6 s por chamada), erro do Gemini, cota estourada ou saída inválida: o turno segue
determinístico (regex + rota padrão + falas fixas) e a resposta do turno traz
`llm_status: "fallback"` para o front mostrar um aviso discreto. Chave revogada (401/403): apaga a
chave e avisa o jogador.

### Código

- `src/oncall/services/llm.py`: `GeminiClient` (fino, usa o SDK oficial `google-genai`, saída
  estruturada) e `RafaelDirector` (monta prompts, chama classificador e voz, valida saída). Injetados
  em `GameService` via `create_app`; em teste, um cliente falso sem rede.
- `src/oncall/services/llm_keys.py`: `LlmKeyStore` (cifra, grava, lê, expira, apaga).
- `GraphNavigator` ganha um passo "rotas elegíveis sem a padrão" para o classificador; a decisão
  final continua num só lugar.
- Settings: `LLM_KEY_SECRET`, `LLM_MODEL` (padrão `gemini-3.7-flash`, conferir na doc oficial ao
  implementar), `LLM_TIMEOUT_SECONDS`, `LLM_MAX_CALLS_PER_SESSION`.
- Contrato (`docs/CONTRACT.md`) em PR próprio antes do código: rotas da chave, `llm_status` e
  `decided_by` no turno, `llm_available` no config, `intent` nas rotas.

### Testes

- Unitários com cliente falso: regex sempre vence; classificador só com rotas elegíveis; `stay`
  limitado a 2; voz não recebe rubrica nem `intent` (teste inspeciona o prompt montado); saída
  inválida cai no texto fixo; falha/timeout vira `fallback`; transcript reconstruído usa
  `messages_json`.
- Chave: nunca aparece em resposta, log (caplog) nem erro; expira; DELETE apaga; sem segredo a
  feature some; chave inválida 422 sem ecoar o valor.
- Golden paths continuam passando sem LLM (o jogo determinístico não muda).
- `@pytest.mark.integration`: uma chamada real com `GEMINI_TEST_KEY`, fora da CI padrão.

## Fica com quem implementa

Texto exato dos prompts, formato das `intent`, estilo do aviso no front, posição do campo da chave,
detalhes do SDK.

## Nota (decisão do dono)

A rota escolhida pelo LLM **conta na nota**: os nós visitados por decisão do LLM valem para
`requires_nodes_visited` e `action_id` como qualquer outro. Assim o jogador não é punido por algo que
a história aceitou. A regex da rubrica sobre o texto continua igual. Aceita-se que, raramente, a
mesma frase tenha nota diferente entre partidas por causa da interpretação.

## Decisões do coordenador (corrija se discordar)

- Rotas descritas pela fala do destino; `intent` só como ajuste opcional.
- `take_turn` em duas fases, 409 em turno duplicado; sem streaming.

- Regex sempre vence o LLM; o LLM só decide quando apenas a rota padrão casaria.
- Improviso: até 2 seguidos por nó.
- Falas de sistema e explicações de nota nunca passam pelo LLM.
- Prazo da chave: 2 horas ou fim da partida, o que vier antes.
- Modelo padrão Flash (rápido e barato na chave do jogador), configurável.
