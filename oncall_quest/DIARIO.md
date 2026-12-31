# Diário

## Padronização do backend conforme o ai-engineer-lab

O backend nasceu como `backend/app` com `Protocol`, `HTTPException` nos serviços e `/healthz`. Esta migração o alinhou aos padrões do ai-engineer-lab e ao contrato novo.

### Por quê

- **Layout na raiz** (`pyproject.toml`, `src/oncall`, `tests/`): o FastAPI Cloud espera o projeto na raiz e lê o entrypoint do `[tool.fastapi]`. Os `git mv` preservam o histórico.
- **`create_app` fábrica + `asgi.py`:** a CLI do FastAPI (`fastapi dev`/`run`) não aceita fábrica. `asgi.py` é o único módulo que instancia a app no import, e saiu o truque do `__getattr__` que simulava `app` preguiçoso.
- **Sem `Protocol` no corretor:** só existe o `RubricScorer`. O ponto de troca é a injeção em `create_app`; a interface comum nasce junto com o juiz LLM, quando soubermos o que ele exige (latência, falha, custo).
- **Sem repositório:** três tabelas não pagam uma camada. O `GameService` abre a sessão do banco e consulta direto.
- **Serviço levanta exceção, `errors.py` traduz:** o serviço não conhece HTTP, então dá para testá-lo sem FastAPI e mudar status sem mexer na regra. O formato `{"error": ...}` fica em um lugar só.
- **Python 3.14:** aceito pelo FastAPI Cloud e por todas as dependências (resolveu sem ajuste).
- **Caminhos relativos ao diretório de execução**, nunca a `__file__`: o pacote pode ser instalado fora da raiz e o `__file__` apontaria para o lugar errado.

### O que aprendi

- **O front engole o 404 da API.** `app.frontend("/")` devolve o `index.html` para qualquer GET sem rota, inclusive `GET /api/nope` com `Accept: text/html`. Escrevi o teste primeiro: sem a rota coringa ele recebia 200 com o HTML. A coringa é registrada por último dentro de `/api`. Efeito colateral aceito: método errado em rota existente de `/api` dá 404 em vez de 405.
- **`ruff format .` formata os blocos Python dos Markdown** (quis reescrever o código de exemplo de `docs/STORY.md`). `docs/` entrou no `extend-exclude`: é conteúdo, não código.
- **`load_dotenv()` procura o `.env` a partir do arquivo do código**, não do diretório de execução, o que quebraria a regra dos caminhos. Troquei por `find_dotenv(usecwd=True)`.
- **Postgres:** no SQLAlchemy 2.1 `postgresql://` já usa psycopg 3 (`psycopg[binary]`), sem mexer na URL. `pool_pre_ping=True` por causa do Neon, que hiberna: reiniciei o Postgres com a API de pé e a requisição seguinte passou. `check_same_thread` só vale para SQLite.
- **Verificação em container:** imagem construída (não-root, healthcheck em `/health`), fluxo completo exercitado com SQLite e com um Postgres descartável. O teste de integração (`make test-int`, `POSTGRES_TEST_URL`) repete o fluxo contra qualquer Postgres.
- **Corrida no `open` do artefato (achada com o front real):** `db.get` e `insert` não são atômicos, então chamadas simultâneas para o mesmo artefato davam 500 (`IntegrityError` na chave composta) e o jogador perdia o ponto de evidência. Agora o conflito no `commit` com rollback significa "já aberto" e a rota responde 204. A mesma chave composta já protegia a submissão de respostas (uma 200, o resto 409). Os testes de regressão usam SQLite em arquivo e threads com barreira: o banco em memória divide uma conexão entre as threads e esconde a corrida (documentado no `Database`).
- **Conexão resetada não reproduzida:** servidor real (`fastapi run` e `fastapi dev`, SQLite em arquivo), 8 a 64 chamadas simultâneas com conexão nova e com cliente em keep-alive após ociosidade, 0 resets e 0 tracebacks no código corrigido; no código antigo só apareceram os 500 do `IntegrityError`. Sem evidência de causa no servidor.
- **Pendências conhecidas (resolvida a seguir):** o front ainda não era servido e `FRONTEND_DIR` só estava lido nas configurações.

## Servindo o front pela API e cache HTTP

- **`app.frontend("/", directory=settings.frontend_dir, fallback="index.html")`** entrou depois dos routers de `/health` e `/api`: rotas da API têm prioridade e `/api/*` inexistente segue respondendo 404 em JSON.
- **`/assets` registrado à parte, sem fallback:** com um registro só, o navegador (que aceita HTML) recebia o `index.html` com 200 para um asset inexistente, contra o contrato.
- **`check_dir` ficou em `"auto"`:** em desenvolvimento (`fastapi dev`, que define `FASTAPI_ENV=development`), a ausência de `frontend/dist` gera apenas um aviso porque o Vite roda em paralelo com proxy; em produção, a ausência impede a subida para evitar deploy sem build.
- **Cache em middleware ASGI puro (`src/oncall/frontend.py`):** sem `BaseHTTPMiddleware`, aplica `public, max-age=31536000, immutable` em `/assets/*` (somente 200, 206 e 304, nunca em 404) e `no-cache` no resto do front (200 e 304), deixando `/api`, `/health` e `/docs` intocados.
- **500 genérico e Docker multi-stage:** `errors.py` trata `Exception` com `{"error": "Erro interno. Tente de novo."}` preservando o traceback no log do servidor, e o `Dockerfile` builda o front em `node:22-slim` antes de copiar só `frontend/dist` para a imagem Python final.

## Teste de ponta a ponta no celular

- **Resposta não atravessa pergunta:** com `question_id: "*"`, o corretor unia as respostas com um espaço, e "CPU em 100%" + "fica tranquilo" pontuava como CPU tranquila. Agora une por ` . `.
- **Teclado virtual:** o botão fixo e as abas escondiam o campo em foco quando a tela encolhia. O formulário escuta o `visualViewport` e traz o campo para a área livre.
- **Rubrica testada com respostas escritas antes de ver os padrões:** as golden answers do próprio autor passam fácil; as de fora mostraram frases naturais que faltavam.

## Postgres no Supabase, em schema próprio

- **Supabase no lugar do Neon** (decisão do dono): o banco é dividido com outros apps dele, cada um no seu schema.
- **`schema_translate_map` em vez de `search_path`:** o schema vai escrito em cada comando. `SET search_path` é estado de sessão e se perde no pooler em modo transaction, com risco de gravar no `public`.
- **Pooler na porta 6543:** `prepare_threshold=None` no psycopg, porque o pooler não aceita prepared statements. Testado contra um PgBouncer em modo transaction.
- **Até 5 conexões por processo:** com 3 réplicas são 15. É a conta da rodada 1 do jogo, agora a nosso favor.
- **Trava na subida:** `pg_advisory_xact_lock` impede duas réplicas de criarem schema e tabelas ao mesmo tempo.

## Primeiro deploy no FastAPI Cloud

- **No ar em <https://oncall-quest.fastapicloud.dev>**, com Postgres no Supabase.
- **404 de asset com `no-store`:** a CDN da plataforma guardava o erro por 4 horas; durante a troca de versão, o jogador ficaria com a página quebrada. A CDN passou a não guardar, mas ainda reescreve o cabeçalho para o navegador (`max-age=14400`), o que a app não controla: se um asset faltar logo após um deploy, recarregar sem cache resolve.
- **URL com `postgresql+asyncpg://`** (formato dos outros apps do dono) é aceita: o `Database` troca o driver pelo psycopg. Antes disso a app caía no import.
- **Deploy sai de onde está a pasta, não da `main`:** um `fastapi deploy` de um worktree antigo publicou código velho. Antes de publicar, `git pull` na `main` e `make deploy`.
- **Proteção da `main` liberada para admin (`enforce_admins` desligado):** um hotfix de uma linha (`scrollTo` devolvendo Promise no Chrome, que quebrava a tela de resultado) precisou de PR e CI só para chegar à produção. Os checks seguem obrigatórios para quem não é admin; force push e apagar a `main` continuam bloqueados.
- **`make deploy` fora do terminal interativo:** sem `.fastapicloud/`, o `fastapi deploy` pergunta o time e pode criar app novo. Ache o app com `fastapi cloud teams list --json` e `fastapi cloud apps list --team-id <id> --json` e publique com `uv run fastapi deploy --app-id <id>` (ou `fastapi cloud link` uma vez).

## Rodada em turnos (grafo)

- **Grafo explícito no YAML no lugar de eventos ou texto quebrado:** cada nó declara mensagens, artefatos revelados e ações, e cada ação aponta para o próximo nó (ou rota padrão em `reply`). Isso permite provar na subida do servidor (via BFS) que todo nó é alcançável e nenhum vira beco sem saída, mantendo as rodadas lineares intactas.
- **Estado reconstruído de `TurnLog`:** uma tabela append-only guarda os turnos (`seq`, `node_from`, `action_id`, `text`, `node_to`), permitindo retomar exatamente o mesmo ponto ao recarregar sem guardar estado em memória.
- **Revelado não é aberto:** investigar revela o artefato, mas o critério de evidência continua exigindo que o jogador o abra (`POST .../open`, que responde 404 para artefatos ainda não revelados).
- **Artefatos livres desde o início:** o dono não quis precisar clicar em "olhar Sentry/abrir banco" para liberar artefatos; o nó inicial revela tudo e a investigação volta a ser abrir cards, como no modo antigo. O que muda é a conversa com o Rafael.
- **Pedido de tempo em texto livre:** sem botão "preciso de 2 minutos"; o jogador escreve ("segura 30 segundos") e o backend lê a duração (`DurationParser`, entre 30 s e 10 min; sem número, o padrão do nó). O cronômetro é do nó (`timer_seconds`) e vem no `TurnState.timer`.
- **Recuperação de ramo fora do trilho:** assumir o erro volta para a call e termina em desfecho `medium`, perdendo só o ponto da penalidade; insistir encerra a rodada. Premia reconhecer o erro, que é o comportamento certo num plantão.
- **Penalidade presa ao nó, não ao texto:** penalidade por `requires_nodes_visited` no nó `n-alt-*` evita que rota e rubrica usem padrões diferentes e o jogador escape do desconto.
- **Contador de artefatos por rodada:** o painel somava os abertos na sessão inteira ("10 de 5"); agora conta só os da rodada.
- **Falas do Rafael ainda fixas por nó:** soam genéricas; próximos passos possíveis são variações sorteadas por nó e, depois, um LLM só para a voz do Rafael (grafo e rubrica seguem determinísticos).

## Funções agrupadas em classes

- **Sem funções soltas fora dos pontos de entrada do framework:** funções puras e auxiliares do mesmo assunto passaram a viver em classes (`TextMatcher`, `ScenarioValidator`, `ErrorResponses`, `ApiDocs` e `@staticmethod` em `RubricScorer` e `FrontendCacheMiddleware`), mantendo soltos apenas rotas, `deps.py`, `create_app`, `register_error_handlers` e `default_factory` de tabela.

## Stacks por linguagem (2026-12-16)

- **Overlay por id sobre a base Python:** cada stack só reescreve artefatos, falas e ações que citam a tecnologia; grafo, pontos e golden paths vêm da base. Evita duplicar história e rubrica seis vezes.
- **Canonicalização de `terms` por palavra inteira, só na cópia de matching:** a resposta do jogador (`hikaripool`, `setmaxopenconns`) vira o termo da base antes de casar; o texto original nunca é alterado e `hikari` não casa dentro de outra palavra.
- **Descoberta por pasta:** as stacks são as pastas `stacks/*/stack.yaml`, ordenadas por `order`; stack nova não exige mudança de código.
- **PHP sem pool em processo:** PHP-FPM não compartilha memória entre requisições, então cada worker abre a sua conexão; o glossário sobrescreve "Pool de conexões" e a conta é pods x `pm.max_children`.
- **Base neutralizada:** a regex do número do pool aceita `=`, `(` ou `:` (`pool_size=10`, `SetMaxOpenConns(40)`, `maximum-pool-size: 40`), para a mesma rubrica corrigir todas as linguagens.
- **Processo:** workers em Sonnet com checklist pré-extraído da base, um por stack, para gastar menos tokens.

## Rafael com LLM (2026-12-17)

- **Opção B com improviso limitado:** em vez de só reescrever falas (A) ou abrir conversa livre com juiz LLM (C), o diretor dá voz aos personagens (`rafael`, `camila`, `bruno`), classifica intenções quando a regex cairia na rota padrão e permite até 2 improvisos seguidos por nó (`stay`) antes de seguir o fluxo determinístico.
- **Rota do LLM conta na nota:** os nós alcançados por decisão do classificador entram em `requires_nodes_visited` e `action_id` normalmente, para o jogador não ser penalizado por uma interpretação aceita pela história.
- **Regex sempre vence:** o classificador só é chamado se nenhuma rota com `match`/`opened`/`visited` casar; mensagens de sistema (`pagerduty`), finais (`ending`) e `outcome` nunca passam pelo LLM.
- **Chave cifrada com prazo:** a chave Gemini do jogador é validada na entrada, cifrada com Fernet derivado de `LLM_KEY_SECRET`, expira em 7200 s (2 h) ou ao fim da última rodada, e nunca volta em resposta, log ou armazenamento do navegador.
- **`DecidedBy.STAY` separado de self-loops:** distinguir `stay` de auto-laços (`regex`/`llm` com `node_to == node_from`) garante que o improviso reconstrua só `messages_json` sem disparar `revisit_messages`.
- **Neutralização de `<` e `>`:** o texto do jogador tem `<` e `>` trocados por `‹` e `›` antes de ser delimitado em `<texto_do_jogador>`, evitando fechamento prematuro da tag no prompt.
- **`take_turn` em duas fases:** lê cenário, logs e chave e fecha a sessão do banco antes de chamar o Gemini, abrindo nova transação só para gravar o `TurnLog` com o `seq` esperado (retornando 409 em conflito), sem segurar conexão do pool durante a chamada externa.

## Deploy manual pelo GitHub Actions (2026-12-17)

- **Workflow manual no lugar da integração GitHub do FastAPI Cloud:** a integração automática do FastAPI Cloud não executa o build do frontend (`frontend/dist` é ignorado pelo git), fazendo a aplicação falhar na subida por ausência de `frontend/dist/assets`. A integração fica desconectada e o deploy oficial passa a ser o workflow `Deploy` (`.github/workflows/deploy.yml`, apenas `workflow_dispatch`), que builda o front com `pnpm`, valida `frontend/dist/assets` e publica com `uv run fastapi deploy` usando `FASTAPI_CLOUD_TOKEN` e `FASTAPI_CLOUD_APP_ID`.

## Nota justa: LLM só como juiz (2026-12-17)

- **Revisão da seção "Rafael com LLM":** o diretor LLM saiu dos turnos (PR #51). O roteiro do Rafael é 100% fixo e determinístico; o improviso deixava a conversa instável e a nota imprevisível.
- **Regex ampliada antes de tudo:** frases reais de jogadores viraram fixture (`tests/fixtures/criteria_phrases.yaml`), e a nota sem LLM melhorou sozinha.
- **Perguntas extras (`probe`):** antes de um desfecho que não seja `bad`, o Rafael faz até 2 perguntas sobre conceitos ainda não acertados; as respostas contam na nota, não contam no limite de 200 turnos e a mensagem do desfecho só aparece depois da última resposta.
- **Juiz LLM só no fim da rodada:** roda se o jogador deu chave ou se o servidor tem `LLM_DEFAULT_API_KEY`; sem chave, vale a regex. O juiz decide conceitos e penalidades de texto; critérios de evidência (artefato aberto, nó visitado) seguem determinísticos.
- **Acerto exige evidência:** cada acerto do juiz precisa citar um trecho literal da fala do jogador (comparação só com letras e números, mínimo de 10 caracteres). Citação inválida mantém o resultado da regex; "não acertou" do juiz vale como erro.
- **Juiz assertivo e consistente:** temperatura 0, `description` em todo critério de conceito, conceito exige afirmação explícita (ausência de erro não conta), penalidade exige infração explícita (propor ação urgente não é certeza). Resultado: 0 de 48 divergências nos golden paths em duas rodadas seguidas.
- **Relatório final da partida:** ao fechar a última rodada, o Gemini escreve um balanço (`headline`, pontos fortes, lacunas, conduta, o que estudar), gerado uma vez e salvo em `SessionReport`; sem chave ou com falha, sai o relatório por regras (penalidades aplicadas primeiro). Falha do LLM nunca derruba a jogada final.
- **Deploy:** integração GitHub do FastAPI Cloud desligada; o coordenador dispara o workflow `Deploy` após cada merge na `main`.

## Nota parcial do juiz (2026-12-18)

- Caso real: "14 pods com 20 limit de conexoes, temos 280 conexoes" ganhava acerto completo em c-math, mas esquece os workers e fica abaixo de 500.
- O juiz responde hit, partial ou miss; partial vale metade dos pontos, só em critérios de conceito, e exige citação literal válida como o acerto. A regex segue binária.
- O juiz escreve `reason` antes de `result` e confere contas, limites e a conclusão do jogador; concluir o oposto da description é miss, mesmo com números certos.
- Limite do modelo: com gemini-3.5-flash-lite, "conta certa, mas abaixo do limite, então não é isso" ainda oscila entre hit e partial; gemini-3.5-flash acertou todas as variações testadas. O modelo é configuração (`LLM_MODEL`); a troca depende da cota da chave padrão.
- Em 2026-12-19, respostas genéricas ganhavam ponto cheio em critérios cuja `description` só listava exemplos; a correção foi escrever na `description` o que é hit, partial e miss, seguindo o modelo de `c-math`.

## Roteiro como call real: piloto na rodada 1 (2026-12-18)

- Diagnóstico: Rafael conduzia uma prova oral ("Primeira/Segunda/Última pergunta"), recitava a resposta técnica a cada acerto, comentava de fora as respostas rasas e repetia as mesmas frases em todas as rodadas.
- Direção adotada: Rafael (CTO) comanda o incidente e fala de decisão, prazo e Comercial; Lucas (autor do PR #2231) entra na call e confirma a parte técnica como colega; resposta rasa tem custo dentro da história; nós de desvio usam fala de call, sem ids de artefato.
- Regra de conteúdo: nós parciais e rasos nunca entregam a peça que faltou, só apontam onde olhar, porque a pergunta extra (`probe`) pergunta exatamente essa peça e o jogador poderia copiar a fala. Perguntas não listam opções de resposta.
- O campo `say` das escolhas é fala do jogador e precisa do mesmo cuidado de tom.
- Próximo passo: o dono aprova o tom jogando a rodada 1; depois, as rodadas 2 a 6 com a mesma direção.

## Call da rodada 1 com perguntas diretas (2026-12-22)

- A abertura anterior perguntava causa e prazo juntos, fazia quem acertava a causa sem citar minutos travar em `n-cobra-prazo` e exigia cliques em `"Seguir na call"` entre reações e perguntas.
- Refizemos a R1 como piloto em quatro perguntas diretas (erro, decisão sobre os pods, o que mudou no PR, ação e horário de retorno), com reação e próxima pergunta no mesmo nó, sem retorno para `n-alerta`, custo na cena quando a resposta é vaga (ex.: infra sobe pods e piora os erros), Lucas aprendendo com o jogador (sem antecipar números que os `probe` cobram) e falas neutras para as seis stacks.

## Segunda reformulação da call da rodada 1 (2026-12-25)

- Na partida real do dono (sem chave do Gemini), o roteiro ignorou "aumentar conexoes", não cobrou o horário, fez o Lucas citar uma conta que ninguém tinha feito, não pontuou `c-cpu` ("a cpu nao esta sobrecarregada") e ainda disparou perguntas `probe` depois da decisão. A R1 passou a ter uma pergunta por fala, no máximo um acompanhamento por assunto (onde aumentar conexão, se cabe no banco / piora, o que faltou no PR, ação e horário), reações presas apenas ao que o jogador disse, e zero `probe` nas seis stacks; a decisão encerra a call. Os regex de `c-cpu` e `c-comms` foram ajustados para falas curtas e negações, e a seção obsoleta "Voz dos personagens com LLM" saiu de `docs/STORY.md`.

## Gravação de partidas, modo treino e playtest (2026-12-27)

- **Duas tabelas novas sem migração:** `RecordedStep` guarda `shown_json`, `prompt`, `closing_json` e `content_version` (SHA-256 curto calculado uma vez na carga do cenário) na mesma transação do `TurnLog`; `PracticeSession` marca partidas de treino restritas a uma rodada.
- **Partida antiga e não vazamento:** `SessionRecorder` remonta partidas anteriores à gravação usando o roteiro atual (`exact: false`) e omite falas caso o roteiro tenha mudado demais. A rota `GET /sessions/{id}/recording` nunca expõe id de nó, rota, `decided_by` nem rubrica aberta.
- **Treino simples:** `_scenario_of` devolve uma cópia do cenário contendo só a rodada treinada e omite `next_narrative` no resultado.
- **`playtest/explore.py`:** reutiliza `ScenarioLoader`, `Database`, `SessionRecorder` e `GameService` para `report`, `export` (com bloco `debug`) e `replay` em SQLite em memória.
- **Identificador e nome do jogador:** `player_name` vive na tabela própria `SessionPlayer` (sem migração em `GameSession`) e nunca vai para o Gemini nem para logs; ids novos usam `uuid.uuid7().hex` (ordena por data) nos três módulos, mantendo compatibilidade com UUIDv4 antigos.

## Três levas de jogadores às cegas (2026-12-27)

- Seis agentes por leva (dois juniores, dois plenos, dois seniores), cada um só com `play.py`, a persona e as regras, sem ver roteiro nem código. Notas somadas, de 360: 278 no roteiro anterior, 315 e 343 nas duas revisões. Perguntas com clareza 1 ou 2 para os juniores: 28, 28 e 18; plenos e seniores não marcaram nenhuma.
- **Nota subir não quer dizer pergunta clara:** na segunda leva os juniores ganharam 29 pontos e continuaram com 28 perguntas confusas. Eles entendiam o assunto, não o tipo de resposta. O que resolveu foi a fala trazer o fato que já está na tela e pedir um número, um nome, um lugar ou sim/não.
- **Quem responde curto omite o que a pergunta já disse:** "se o pedido já foi cobrado", "tira o nome", "roda". A regex tem de reconhecer a resposta no contexto da pergunta, não a frase completa.
- **Resposta certa não reconhecida custa duas vezes:** perde o ponto e ouve a mesma pergunta de novo. Foi a queixa mais comum de plenos e seniores.
- **Contexto lido como pedido:** "rollback ainda sobe pod extra num banco já lotado" derrubava o banco, como se fosse pedido para aumentar o limite. Rota de armadilha exige o pedido explícito.
- Limites do método: dois jogadores por nível mostram tendência, não medida; o resultado de cada rodada explica a causa e ajuda na seguinte. Um pleno e um sênior acharam a nota generosa; endurecer ou não é decisão do dono.
- As falas reais ficam em `tests/fixtures/playtest/` e rodam em `test_playtest_phrases.py`: mudou pergunta ou regex, elas dizem se alguém deixou de ser entendido.
- **Jogar mal também é teste:** ninguém nas três levas respondeu "não sei" seguidamente, e por isso passou batido que as rodadas 2 a 6 giravam para sempre na primeira pergunta. Hoje a segunda resposta que não ajuda leva a `n-abertura-raso` (custo na cena e próxima pergunta), e quem acerta dali em diante ainda chega ao desfecho bom. `test_never_stuck.py` cobre as seis stacks.

## Exclusão de partidas e limpeza de 90 dias (2026-12-28)

- **Serviço dedicado (`services/retention.py`):** `SessionRetention` centraliza `delete(session_id)` e `purge_expired(now)` com `RETENTION_DAYS = 90`. Exclui dinamicamente todas as tabelas do `metadata` com coluna `session_id` em ordem reversa de FK, depois a linha de `GameSession`. Partidas com exatamente 90 dias permanecem.
- **Execução e falhas:** `purge_expired` roda na subida (após `create_tables`) e antes de criar partida, em transação própria, filtrando `created_at < cutoff` direto no SQL (corte em UTC com fuso, compatível com `UTCDateTime`) e travando com `skip_locked=True`. Só captura `SQLAlchemyError`, registra aviso sem ids nem conteúdo e deixa a aplicação seguir.
- **Concorrência com escrita:** `delete` e as escritas (`open_artifact`, `submit_answers`, `take_turn` e `LlmKeyStore.save`) usam `db.get(GameSession, session_id, with_for_update=True)` na mesma transação da escrita (`populate_existing=True` em `open_artifact`, onde a linha já está na sessão; no SQLite o SQLAlchemy ignora `FOR UPDATE`). Em `submit_answers` e `take_turn`, se a partida sumiu enquanto o LLM rodava fora da transação, a resposta é 404 sem deixar linha órfã. No pós-commit, `keys.forget` ignora `SessionNotFoundError`.

## Partidas em andamento e roteiro novo (2026-12-30)

- Antes de publicar, 210 partidas criadas pela versão no ar, paradas em pontos aleatórios, foram abertas na versão nova sobre o mesmo Postgres. Seis davam 404 e o front limpava o progresso: uma ação da rodada 2 e duas perguntas extras da rodada 5 tinham saído do roteiro. Agora a ação ausente usa o destino gravado e a pergunta ausente vira uma genérica.
- **Ao mexer em roteiro publicado:** mantenha os ids dos nós; ação e `probe` podem sair.
- Pendência que já existia: em `n-alt-culpa`, na rodada 6, quem insiste em responder fora do assunto repete a mesma pergunta até o limite de turnos.
