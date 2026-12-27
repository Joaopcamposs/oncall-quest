# Cenário 1: "A Noite em que o Natal Quase Não Chegou" (id: natal-2026)

Bíblia da história. Quem escrever o conteúdo (scenarios/natal-2026) segue isto à risca. Tudo que o jogador precisa para investigar tem que estar nos artefatos: nada de informação que só exista na narrativa do mestre.

## Premissa

O jogador é o engenheiro backend de plantão da **Entregaí**, app de delivery. **Sexta, 18 de dezembro**, o dia de maior volume do ano. Especialidade do jogador: Python backend (FastAPI). Ele NÃO conhece Kubernetes: toda infra é explicada de forma conceitual, com glossário. Personagem: **Rafael**, CTO (pressionado pelo comercial, quer decisões em minutos, aprecia honestidade). Também: **Suporte** (canal #plantao no Slack) e **Comercial**.

## Arquitetura

- API Python **FastAPI** (uvicorn, 4 workers por pod) em **GKE**, atrás de um Load Balancer.
- **Cloud SQL Postgres**, `max_connections = 500`.
- **Memorystore Redis** (cache do cardápio e sessões), 5 GB, `maxmemory-policy allkeys-lru`.
- **Pub/Sub**: a API publica `pedido-criado`; um deployment de **workers** Python consome (`pedidos-criados`), cobra o cartão no gateway de pagamento, avisa o restaurante e notifica o cliente. Ack deadline da subscription: **10 s**.
- **Cloud Storage** (fotos dos pratos).
- **HPA** escala pods da API por CPU (meta 60%, min 6, max 30). Autoscaling de nós ligado.
- SQLAlchemy async: `create_async_engine(DATABASE_URL, pool_size=10, max_overflow=10)` (por worker de uvicorn).

## O deploy das 18h40 (gatilho)

Feature **"Pra você"** (recomendações na home). Código que subiu (usar literalmente como artefato):

```python
@router.get("/home")
async def home(usuario=Depends(usuario_atual), db: AsyncSession = Depends(get_db)):
    destaques = await db.scalars(select(Restaurante).where(Restaurante.aberto))
    recomendados = await recomendacoes_para_voce(db, usuario)
    banners = await servico_banners.buscar(usuario.cidade)   # chamada HTTP externa
    return {"destaques": ..., "recomendados": recomendados, "banners": banners}


async def recomendacoes_para_voce(db, usuario):
    restaurantes = await db.scalars(select(Restaurante).limit(40))
    resultado = []
    for r in restaurantes:
        nota = await db.scalar(select(func.avg(Avaliacao.nota)).where(Avaliacao.restaurante_id == r.id))
        pedidos = await db.scalar(select(func.count()).where(Pedido.usuario_id == usuario.id, Pedido.restaurante_id == r.id))
        resultado.append(score(r, nota, pedidos))
    return sorted(resultado, key=lambda x: x.score, reverse=True)[:10]
```

```python
async def get_db():
    async with SessionLocal() as session:
        yield session
```

Também no PR: cache da home com chave **por usuário** `f"home:{usuario.id}"`, TTL 60 s, payload ~40 KB (antes: cache por cidade, `home:{cidade}`).

Em staging: 200 restaurantes, 3 usuários, ~2 mil avaliações, 5 req/s de teste. Por isso passou. Em produção: dezenas de milhares de avaliações sem índice em `avaliacoes(restaurante_id)` (índice só em `id`), milhares de requisições concorrentes.

## Causa raiz e cadeia de falhas (o que REALMENTE aconteceu)

1. N+1: ~81 queries por request de `/home`, em série, sem índice em `avaliacoes.restaurante_id` (cada AVG é seq scan parcial).
2. A conexão do pool fica emprestada durante TODA a request, inclusive durante a chamada HTTP externa a `servico_banners` (p95 800 ms). Tempo de retenção da conexão explode. **Não é vazamento**: `async with` fecha corretamente; o problema é tempo de retenção.
3. Conta: pods x workers x (pool_size + max_overflow) = 14 x 4 x 20 = 1.120 conexões possíveis contra `max_connections = 500`. Cada pod acha que tem 80 conexões; o banco só tem 500 no total.
4. CPU do Cloud SQL baixa (38%): o banco não está sobrecarregado de trabalho, está sem "lugar para atender".
5. O HPA escala por CPU da API; o gargalo é o banco; cada pod novo abre mais conexões e piora (amplificação). Clientes com retry automático agravam (retry storm).
6. Backlog do Pub/Sub cresce: workers também usam o banco e disputam as mesmas 500 conexões; o processamento de cada mensagem passa de ~2 s para ~25 s.
7. Cobrança em dobro: ack deadline = 10 s < tempo de processamento (25 s) => o Pub/Sub reentrega a mensagem (**at-least-once**); o worker chama o gateway de pagamento ANTES de dar ack e **não usa idempotency key**; duas cópias da mesma mensagem cobram duas vezes. Sinal precoce no Suporte: cliente recebeu 2 notificações do mesmo pedido.
8. Queda do hit rate do Redis (93% -> 61%): as chaves novas `home:{usuario.id}` (milhões de usuários x 40 KB) enchem a memória do Redis; com `allkeys-lru`, o cache do cardápio (valioso) é **despejado** (métrica `evicted_keys` disparada, memória 100%). Mais cache miss => mais queries => mais pressão no banco. É um sintoma de CAUSA DIFERENTE (cardinalidade da chave), não do pool.

Pistas falsas (red_herring: true, não aparecem como tal para o jogador): warning de depreciação do Pydantic nos logs; um deploy rotineiro do serviço de banners às 17h (sem relação); erros 404 esporádicos de imagens no Cloud Storage de um restaurante; um aviso de "manutenção de nós agendada para domingo".

## Linha de tempo

- 17h00 deploy rotineiro do `servico_banners` (herring)
- 18h40 deploy da API com "Pra você" (rolling update)
- 18h47 primeiro erro `QueuePool limit` no Sentry
- 20h30 primeiros p99 altos (ninguém alertou: alerta é só de 5xx > 1%)
- 21h07 alerta CRÍTICO: 18% de 5xx, p99 /home 9,4 s, backlog Pub/Sub 4.200
- 21h11 5xx 26%, conexões 496/500, backlog 9.800, pods 19 (HPA subindo), 3 clientes cobrados em dobro

## Métricas da rodada 1 (tabela do dashboard, usar exatamente)

| Métrica | Agora | Normal na sexta à noite |
|---|---|---|
| Requisições por segundo | 2.100 | 1.800 |
| Pods da API | 14 (subindo) | 6 |
| CPU média dos pods da API | 52% | 45% |
| CPU do Cloud SQL | 38% | 40% |
| Conexões abertas no Cloud SQL | 478 / 500 | 150 |
| Hit rate do Redis | 61% | 93% |
| Erros nos logs da API | `QueuePool limit of size 10 overflow 10 reached` e `connection timeout` | quase nenhum |

## O incidente em cada stack

O incidente é o mesmo (14 pods multiplicam o pool e passam do `max_connections` de 500); muda só o mecanismo de pool de cada linguagem.

| Stack | Erro / sintoma | Configuração que estoura | Conta |
|---|---|---|---|
| Python · FastAPI | SQLAlchemy `QueuePool limit` | `pool_size=10` + `max_overflow=10` por processo | 14 pods x 4 processos x 20 = 1.120 |
| Java · Spring Boot | HikariCP `Connection is not available` | `maximum-pool-size: 40` | 14 pods x 40 = 560 |
| TypeScript · NestJS | Prisma `P2024` | `connection_limit=20` por `PrismaClient`, 4 processos (cluster) por pod | 14 pods x 4 processos x 20 = 1.120 |
| Go · net/http | `context deadline exceeded` esperando conexão | `SetMaxOpenConns(40)` | 14 pods x 40 = 560 |
| C# · ASP.NET Core | Npgsql `connection pool has been exhausted` | `Max Pool Size=40` | 14 pods x 40 = 560 |
| PHP · Laravel | Postgres `too many clients already` / `server reached pm.max_children` | PHP-FPM `pm.max_children = 40`, **sem pool em processo** (1 conexão por worker) | 14 pods x 40 = 560 |

## Rodadas

### R1 Triagem (21h07)
Narrativa: alerta, `dashboard-overview`, `#plantao` (`chat-slack`), e Rafael na call pedindo status em ~10 min. Todos os artefatos da triagem ficam visíveis no painel desde o início (`dashboard-overview`, `chat-slack`, `dashboard-redis`, `dashboard-pubsub`, `stacktrace-sentry` com issue QueuePool, 11.300 eventos, primeiro em 18h47, trecho em `home.py:41` e `recomendacoes.py:27`, `code-home`, `code-recomendacoes`, `code-engine`, `config-cloudsql`, `config-hpa`, `log-api`, `pr-diff-18h40`, `schema-avaliacoes` e as 4 pistas falsas), cabendo ao jogador abrir os cards relevantes para embasar o diagnóstico.
Formato em turnos (`mode: graph`, piloto do formato novo): quatro perguntas diretas, uma coisa por vez — (1) qual é o erro no Sentry (com pedido de tempo opcional em `n-investigando`, no máximo um estreitamento em `n-erro-estreita` e pergunta de onde aumentar conexão se o jogador propuser `aumenta-vago`), (2) se a infra deve subir mais pods e por quê (com no máximo um acompanhamento sobre caber no banco, por que piora ou o que acontece ao subir mais pod), (3) o que tem no PR #2231 que staging não mostrou (com **Lucas** entrando na call e no máximo um acompanhamento para a peça que faltou) e (4) o que o Rafael manda fazer agora (com **Bruno** cobrando posição da campanha das 22h e acompanhamento próprio para `aumenta-vago`, ação vaga ou horário de retorno — inclusive `n-q-prazo-recuo` ao recuar de `max_connections` depois de já ter dado a ação). Sem `probe` na R1: cada dúvida aparece na hora, a partir do que o jogador disse, e a decisão encerra a call. Toda resposta leva adiante sem voltar para `n-alerta`, e a reação e a próxima pergunta ficam no mesmo nó (sem `Seguir na call`). Ramos fora do trilho: propor aumentar `max_connections` (banco reinicia ~90 s fora do ar; recuar leva de volta à pergunta pendente e fecha `medium`) e rollback às cegas sem dizer o que mudou (`n-alt-rollback-cego`). Cada desfecho faz ponte para as 21h11 da R2.
Rubrica (máx 10): esgotamento do pool (+2); N+1 / muitas queries por request (+2); conta pods x workers x (pool+overflow) > max_connections (+2); conexão presa durante chamada HTTP externa (+1); CPU do banco baixa => falta de conexão, não de processamento (+1); evidência: abriu stacktrace e código antes de responder (+1); comunicação ao Rafael honesta + prazo (+1). Penalidades: culpar pessoa (-1); "aumentar max_connections" como única solução (-1); afirmar certeza sem evidência (-1).
Explicação: usar o texto "O que realmente estava acontecendo": parcialmente certo para quem diz "vazamento"; é tempo de retenção, não vazamento; multiplicação silenciosa; CPU baixa engana; HPA amplifica; hit rate do Redis é outro sintoma (guardar para R4).

### R2 Estancar o sangramento (21h11)
Estado: 5xx 26%, conexões 496/500, backlog 9.800, pods 19, clientes cobrados em dobro (3). Rafael: "posso mandar reverter? E o comercial pergunta se pausamos a campanha de Natal; tenho 5 minutos." Artefatos novos: dashboard-estado-atual, runbook (notas de rollback com feature flag disponível `home_pra_voce`), config-hpa novamente, chat com Comercial.
Formato em turnos (`mode: graph`): todos os artefatos visíveis no painel desde o início; encaminhamento inicial com evidência (ou pedido de tempo em texto livre); em seguida, **Lucas** participa da call e o **Rafael** pede decisões sem entregar opções ("o que fazemos para a API parar de cair agora e se reverter é seguro", "o que fazemos com os pods do HPA e o pool", "o que respondemos ao Bruno sobre a campanha", "quais métricas acompanhar depois"). Lucas confirma os detalhes técnicos como colega, enquanto o Rafael reage com a decisão e o impacto para o Comercial. Ramos fora do trilho: subir `max_connections`/escalar o banco (reinicia a instância e derruba o app: se assumir o erro, volta para a call e fecha `medium`; se insistir → `bad`) e deixar a campanha rodar como está ou cancelar tudo sem critério (se revisar, volta e fecha `medium`; se insistir → `medium`). Cada desfecho faz ponte para as 21h25 da R3.
Perguntas: q1 "O que você faz agora para estancar o problema?"; q2 "Concorda em reverter a versão? Por quê?"; q3 "O que diz ao Rafael sobre a campanha?".
Conceitos certos: reverter/desligar a feature (feature flag é a melhor opção: mais rápido e menos risco) (+3); parar a amplificação: congelar/limitar o autoscaler (HPA) porque mais pods = mais conexões (+2); reduzir pool por pod / limitar conexões totais (+1); PgBouncer ou pooler como solução de médio prazo (+1); NÃO apenas aumentar max_connections / escalar o banco sem tratar a causa (penalidade -1); campanha: reduzir/atrasar o disparo até estabilizar com critério mensurável e comunicação honesta (+2); acompanhar métricas após a mudança (+1).
Explicação: rollback é seguro aqui porque não houve migration (contraste com a rodada de treino); efeito de drenar conexões; por que o HPA por CPU é cego ao gargalo do banco; custo de subir max_connections (memória por conexão).
Resultado depois da ação (next_narrative): erros caem para ~4% mas **não zeram**; backlog segue crescendo; reclamações de cobrança dupla aumentam (7 clientes). Gancho para R3.

### R3 Cobrança em dobro (21h25)
Artefatos: log-worker (mesma mensagem `msg-8841` processada duas vezes com 25 s de diferença), config-pubsub (ack deadline 10 s, retry), code-worker (cobra no gateway, grava no banco e só então `message.ack()`), dashboard-pubsub (oldest unacked age, delivery attempts, redeliveries), doc-gateway (o gateway aceita `Idempotency-Key`), chat-suporte (lista de 7 pedidos).
Formato em turnos (`mode: graph`): todos os artefatos revelados desde o início; na abertura, Camila (Suporte) traz os 7 pedidos cobrados em dobro e o Rafael pede leitura inicial (com evidência aberta ou pedido de tempo em texto livre); em seguida, **Diego** (time de workers) entra na call e o **Rafael** pede decisões sem entregar opções ("por que os pedidos estão sendo cobrados duas vezes e se o problema é nosso", "o que fazemos agora para parar de cobrar em dobro sem perder pedidos", "o que precisa mudar no código e na subscription antes de religar os workers"). Diego confirma os detalhes técnicos como colega, enquanto o Rafael reage com a decisão e o impacto para o Comercial e o Suporte. Ramos fora do trilho: dar `ack` antes de cobrar sem tratar falha (penalidade, perde pedidos: se corrigir, volta para a call e fecha `medium`; se insistir → `bad`) e reembolsar todo mundo já ou desligar pagamentos sem diagnóstico (se corrigir, volta para a call e fecha `medium`; se insistir → `medium`). Cada desfecho faz ponte para as 21h50 da R4.
Perguntas: q1 "Por que alguns clientes foram cobrados duas vezes?"; q2 "O que fazer agora para parar de cobrar em dobro?"; q3 "O que muda no código para isso nunca mais acontecer?".
Conceitos: Pub/Sub é at-least-once (+2); ack deadline (10 s) menor que o tempo de processamento (25 s) causa reentrega (+2); worker não idempotente (+2); idempotency key / constraint única por pedido_id / tabela de dedup (+2); estender o ack deadline / modack ou ack antes com outbox; DLQ (+1); ação imediata: pausar/escalonar o worker ou aumentar o deadline enquanto o banco está lento (+1). Penalidade: "ack antes de cobrar" sem tratar falha (-1).

### R4 O mistério do Redis (21h50)
Artefatos: dashboard-redis (memória 100%, `evicted_keys` explodindo, hit rate 61%, top keys por prefixo: `home:*` = 78% da memória), code-cache (chave por usuário), pr-diff (cache por cidade antes), log-redis, além da pista falsa `log-redis-pool-warning`.
Formato em turnos (`mode: graph`): abertura com todos os artefatos visíveis no painel desde o início, Camila (`#plantao`), Bruno (Comercial) e Rafael pedindo leitura inicial antes das 22h (com pedido de tempo em texto livre levando a `n-investigando` de 120 s e cobrança de evidência se nenhum artefato relevante do Redis estiver aberto); em seguida, **Lucas** (autor do PR #2231) entra na call e o **Rafael** conduz as decisões sem entregar opções ("o que derrubou o hit rate de 93% para 61%?", "como isso conversa com o estouro do banco das 21h07, já que desligar a flag não resolveu?", "o que mudamos no cache agora para segurar as 22h e o que faltou configurar?"). Lucas confirma os detalhes técnicos como colega, enquanto o Rafael reage com a decisão e o impacto para o pico das 22h. Ramos fora do trilho: só aumentar o Redis (penalidade `-1`: `bad` se insistir; se recuar e corrigir, volta para a call e fecha `medium`) e afirmar que o Redis é a causa raiz de tudo contradizendo a R1 (`medium` se insistir; se ajustar, volta para a call e fecha `medium`). Cada desfecho faz ponte para as 23h10 da R5.
Conceitos: cardinalidade da chave (por usuário x milhões) (+3); memória cheia + política `allkeys-lru` despeja o cache do cardápio (+2); relação: piora a pressão no banco (efeito dominó), mas causa independente (+2); correção: voltar a chave por cidade/segmento, TTL, cache de recomendações por lotes ou fora do caminho crítico (+2); alertas de `evicted_keys` e memória (+1). Penalidade: "aumentar o Redis" como única ação (-1).

### R5 Recuperação (23h10)
Estado: erros ~0,5%, backlog de ~40 mil mensagens acumuladas durante a noite, 63 pedidos com cobrança duplicada confirmada, gateway de pagamento com limite de 200 req/s.
Artefatos: dashboard-backlog, doc-gateway (rate limit, endpoint de reembolso), query-sql (consulta sugerida para achar duplicatas, a ser avaliada), chat-suporte/comercial.
Formato em turnos (`mode: graph`): todos os artefatos visíveis no painel desde o início (`dashboard-backlog`, `config-workers`, `doc-gateway-r5`, `query-sql`, `chat-suporte-r5`); na abertura, Camila, Bruno e Rafael pedem a leitura inicial antes da call das 23h30 (com pedido de tempo em texto livre no nó `n-investigando`). Em seguida, **Diego** (Backend, autor da query com `DELETE`) entra na call e o **Rafael** conduz as decisões sem entregar opções ("o que fazemos para esvaziar o backlog sem derrubar a API?", "como resolvemos as 63 cobranças duplicadas e a query no `#plantao`?", "como saímos da call com a comunicação alinhada?"). Diego confirma a parte técnica como colega e aceita segurar o `DELETE` sem defensividade (ninguém o culpa), enquanto Rafael reage com a decisão e o impacto para o Comercial e a diretoria. Ramos fora do trilho: escalar workers ao máximo (estoura as 500 conexões e o rate limit de 200 req/s do gateway: se assumir o erro e recuar, volta para a call e fecha `medium`; se insistir → `bad`), rodar o `DELETE` manual direto em produção sem revisão/conciliação (`bad` se insistir; se ajustar, volta para a call e fecha `medium`) e reembolsar o valor inteiro de todos os pedidos (`medium` se insistir; se ajustar, volta para a call e fecha `medium`). Cada desfecho faz ponte para sábado, 9h00 (post-mortem da R6).
Perguntas: q1 "Como você drena o backlog com segurança?"; q2 "Como identifica e resolve as cobranças duplicadas?"; q3 "O que comunica e para quem?".
Conceitos: drenar de forma controlada (não escalar workers ao máximo: pode derrubar o banco e estourar o rate limit do gateway) (+3); reconciliar por pedido_id/chave do gateway e reembolsar só o excedente (+3); não rodar UPDATE/DELETE manual em produção sem revisão e backup/transação (+1); comunicação proativa a clientes afetados + suporte com macro + status interno ao Rafael (+2); validar com consulta antes/depois (+1).

### R6 Post-mortem (manhã seguinte)
Narrativa: sábado, 9h00, campanha de Natal prestes a sair às 10h; `timeline-incidente`, `metricas-impacto`, `template-postmortem` e `chat-pos-incidente` ficam visíveis no painel desde o início para o jogador consultar.
Formato em turnos (`mode: graph`): todos os registros (`timeline-incidente`, `metricas-impacto`, `template-postmortem` e `chat-pos-incidente`) ficam visíveis desde o início. **Lucas** (autor do PR #2231) participa da reunião, fala curto na abertura e confirma os detalhes técnicos nos nós `*-completo`; **Rafael** conduz a revisão do documento seção por seção pelo nome, com perguntas abertas e sem estruturar as respostas (resumo do que aconteceu para quem não estava no plantão — com pedido de tempo em texto livre se o jogador precisar; "Agora a causa raiz" em uma frase técnica; "Agora os fatores contribuintes"; "Pra encerrar, o plano de ação"). Ramos fora do trilho: culpar uma pessoa (quem corrige o tom é o Rafael, sem o Lucas se defender; se reformular, volta para a reunião com penalidade e fecha `medium`; se insistir, fecha `bad`) e causa raiz genérica (Rafael pede precisão sem dizer onde está o mecanismo; se precisar e fechar bem, segue e fecha `medium`; se continuar genérico, fecha `medium`). O desfecho encerra o cenário.
Rubrica: resumo e impacto com números (+2); linha do tempo (+1); causa raiz em uma frase correta (PR com N+1 + conexão retida + soma de pools acima do limite, não "o rollback" nem "o colega") (+2); fatores contribuintes: HPA cego ao banco, idempotência ausente, ack deadline, cardinalidade do cache, staging não representativo, falta de alerta de latência/conexões (+2); tom sem culpados (+1); ações com dono e prazo, incluindo: pool por pod calculado a partir de `max_connections`, pooler, índice, eliminar N+1, idempotency key, DLQ, teste de carga em staging, alertas, canary/feature flag (+2). Penalidades: culpar pessoa (-1); causa raiz vaga como "falha de infra" (-1).

## Tom

PT-BR, narrado em segunda pessoa, direto, com emojis moderados (🚨 🟡 🔴 🟢 🧩 🏆). Sem dicas dentro das perguntas. Explicações pós-resposta usam o estilo "O que realmente estava acontecendo", com acertos (✅) e ajustes (❌).

### Pergunta com foco (vale para as seis rodadas)

O dono e os juniores do teste às cegas travaram em perguntas abertas ("O que tem nesse PR que staging não mostrou?"); plenos e seniores reclamaram de pergunta repetida e de resposta certa rejeitada. Regras:

1. **Uma coisa por pergunta.** Uma decisão, um número, um lugar ou um horário. "HPA e pool?" são duas perguntas.
2. **Diz onde olhar e que tipo de resposta espera, nunca o achado.** "Abre o código da home: o que mais ela espera antes de devolver a conexão?" aponta a tela e a forma; "é a chamada de banners?" entregaria a resposta.
3. **O `prompt` da caixa repete a pergunta da fala**, com as mesmas palavras-chave; quem só lê a caixa sabe o que responder.
4. **Todo critério da rubrica é pedido por alguma pergunta do caminho principal.** Critério que ninguém pergunta é pegadinha.
5. **Não perguntar o que já foi respondido.** Perguntas seguidas tratam de coisas diferentes.
6. **"Não sei" ganha uma segunda chance mais estreita**, uma vez, e depois a história anda com custo.
7. **A rota padrão significa "não reconheci", não "está errado".** A reação dela nunca diz que a proposta não funciona nem que nada foi dito; no máximo segue com o que dá para fazer.
8. **O desfecho não elogia mais do que a nota.** Nada de "tá redondo" num final a que se chega com metade dos critérios, nem de "ficou solta" para algo que pontuou; o final não atribui ao jogador ação que ele não pediu.
9. **O botão não fala pelo jogador** nada que ele não tenha dito ("Vou conferir o runbook"): use uma fala neutra e curta.
10. **A fala traz o fato e pede uma resposta fechada:** um número, um nome, um lugar, sim ou não. "Em quantos pods eu deixo ele?" em vez de "O que eu faço com ele agora?".
11. **Resposta curta vale.** Quem responde só o que falta ("19", "se já foi cobrado", "tira o nome") é reconhecido, porque a pergunta já disse o assunto. Toda pergunta nova é testada com respostas curtas certas e erradas em `tests/fixtures/playtest/`.
12. **A repescagem (`probe`) pede só o pedaço que faltou.** Se a call já fez a pergunta, a repescagem não a repete com outras palavras.
13. **Rótulo e feedback do critério descrevem o que ele mede**, sem elogiar conta ou número que o jogador não disse.

### Padrão de roteiro das calls

> **Piloto na R1:** a rodada 1 está em piloto do formato novo — quatro perguntas diretas (uma pergunta por fala, no máximo um acompanhamento por assunto), reação e próxima pergunta no mesmo nó (sem `Seguir na call`), sem `probe` (cada dúvida aparece na hora a partir do que o jogador disse e a decisão encerra a call), toda resposta levando adiante sem voltar para `n-alerta`, reação citando só o que o jogador disse, custo concreto na cena para respostas vagas e falas neutras entre as seis stacks (sem número de conexões por pod, "pool" ou "worker" nos nós). As rodadas 2 a 6 seguem o padrão abaixo até o dono aprovar.

1. **Tom de incidente real, não de prova oral:** Rafael (CTO) comanda o incidente falando de decisão, prazo, risco e do Comercial. Ele pede decisão, não explicação de conceito, e evita marcações de prova ("Primeira/Segunda/Última pergunta", "primeiro/segundo/terceiro ponto", "antes de batermos o martelo").
2. **Pergunta com foco, sem múltipla escolha:** as perguntas dizem onde olhar (seção acima), mas nunca listam as opções de resposta ("flag ou rollback?", "HPA ou pool?").
3. **Papel do colega técnico e do comandante:** um colega técnico (Lucas, na R1 e R2; Diego, na R3) confirma a parte técnica nos nós `*-completo` como par; o Rafael reage com a decisão, sem recitar a resposta. Ninguém culpa pessoas em cena (tema reservado à R6).
4. **Zero vazamento:** nos nós `*-parcial` e `*-raso`, ninguém entrega a peça que faltou (números, mecanismo ou nome da solução), pois os `probe` cobram isso depois; no máximo o colega aponta onde olhar.
5. **Custo na história, sem sermão:** resposta rasa ou desfecho `medium`/`bad` tem consequência concreta na cena (Rafael decide sozinho, minutos perdidos, Bruno sem posição, alerta aberto), sem comentário de professor ("ficou meio por cima").
6. **Transição limpa:** nós `n-var-*` terminam na reação e decisão; a próxima pergunta fica exclusivamente no nó `n-call-*` seguinte.
7. **Desvios naturais:** nós de desvio (`n-investigando`, `n-cobra-evidencia`, `n-rafael-confuso`) falam como call real e específica da rodada, sem IDs de artefato entre crases nem tratar "painel"/"artefatos" como interface de jogo — usam nomes naturais (o runbook, o dashboard das 21h11, a conversa com o Bruno).
8. **Falas e rótulos do jogador:** `say` das escolhas é fala curta e natural de call, coerente com o nó; `label` de continuar usa `"Seguir na call"`, e `label`/`prompt` descrevem a ação sem numeração.
9. **Revisit e variedade:** `revisit_messages` funcionam para quem volta ao nó por qualquer caminho. Mensagens de 1 a 3 frases em PT-BR coloquial e profissional, sem tiques repetidos ("Fechado", "Beleza, tô aqui na linha", "valeu por ter assumido o tropeço", "Isso mesmo") nem frases repetidas entre nós.
10. **Contrato preservado:** nada muda em IDs, rotas, rubrica (exceto texto de `probe`), `golden_paths`, pontos ou fatos e números da história.
