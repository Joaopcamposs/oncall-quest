# Cenário `natal-2026`: "A Noite em que o Natal Quase Não Chegou"

Plantão na Entregaí (app de delivery), sexta 18/12, dia de maior volume do ano. FastAPI + Postgres (Cloud SQL) + Redis + Pub/Sub em GKE. A história completa está em `docs/STORY.md`.

| Rodada | Título | Hora | Foco | Máx. |
|---|---|---|---|---|
| r01 | Triagem | 21h07 | pool esgotado, N+1, conta pods x workers x pool > max_connections | 10 |
| r02 | Estancar o sangramento | 21h11 | feature flag x rollback, HPA cego ao banco, campanha | 10 |
| r03 | Cobrança em dobro | 21h25 | at-least-once, ack deadline, idempotência | 10 |
| r04 | O mistério do Redis | 21h50 | cardinalidade da chave, eviction, causa independente | 10 |
| r05 | Recuperação | 23h10 | drenar backlog com limites, conciliar e estornar, comunicação | 10 |
| r06 | Post-mortem | sáb 9h | causa raiz, fatores, tom blameless, ações com dono e prazo | 10 |

**Máximo total: 60 pontos.** Cada rodada tem o máximo de 10 (soma dos pontos positivos). Penalidades subtraem.

## Estrutura

- `scenario.yaml`: meta, personagens e glossário (31 termos explicados para quem é backend e não conhece Kubernetes).
- `rounds/rNN.yaml`: narrativa, artefatos, grafo em turnos (`mode: graph`, `start`, `nodes`), rubrica e `golden_paths` (com desfechos `good`/`medium`/`bad` e `outcome` em cada nó final).
- Ids de artefato são **únicos no cenário inteiro** (ex.: `dashboard-redis` em r01, `dashboard-redis-memoria` em r04).

## Validar

O teste oficial é o do backend (`make test T=oncall_quest/tests/test_golden.py`): carrega os cenários com o carregador real e confere o `expected_ending` e `expected_hits`/`expected_misses` de cada caminho em `golden_paths` (e de cada `golden_answers` nas rodadas lineares).

## Como criar uma stack nova

As stacks são variantes por linguagem do mesmo incidente: a base (`rounds/rNN.yaml`) é Python e cada stack troca só o que depende da linguagem.

1. Crie `stacks/<id>/` (o `id` é o nome da pasta; `order` define a ordem na escolha: a base Python é `0`).
2. `stack.yaml` com `id`, `order`, `label`, `player_role`, `terms` (canonicalização) e `glossary_extra` (termos novos; `glossary_override` troca a definição de um termo da base).
3. Overlays em `stacks/<id>/rounds/rNN.yaml`, casados por **id** (artefatos, mensagens, ações) sobre a base: só o que muda (código, logs, configs, falas que citam a tecnologia). Grafo e pontos continuam da base.
4. `terms`: cada termo da stack (ex.: `hikaripool`, `setmaxopenconns`) é uma variante que canonicaliza, por palavra inteira e só na cópia usada no matching, para o termo da base (`queuepool`, `pool_size`, `get_db`...). Assim a rubrica da base corrige respostas na linguagem da stack. O que a base não cobre vai em `match_extra` no critério do overlay.
5. Conteúdo da stack não pode citar termos Python da base (SQLAlchemy, `QueuePool`, `pool_size`, `uvicorn`...): o teste de vazamento barra.
6. Valide: `make test T=oncall_quest/tests/test_stacks.py`, `make test T=oncall_quest/tests/test_golden.py` e `make test T=oncall_quest/tests/test_loader.py`. Os golden paths da base precisam atingir o mesmo desfecho na stack nova.

## Limite conhecido (v1)

Uma lista de palavras-chave sem explicação ainda engana o corretor (ele procura ideias por padrão, não entende texto).

## Como adicionar um novo cenário (checklist)

1. Escreva a história (arquitetura, causa raiz, linha do tempo, rodadas) em `docs/` ou na descrição do PR.
2. Crie `oncall_quest/scenarios/<id>/scenario.yaml` (`id` igual ao nome da pasta) com personagens e glossário.
3. Crie `rounds/r01.yaml` ... com `id`, `order`, `title`, `clock`, `mode: graph`, `narrative`, `start` e `nodes`.
4. Artefatos e nó inicial: coloque tudo que o jogador precisa para investigar, completo e realista; ids únicos no cenário; misture pistas falsas (`red_herring: true`). Nunca coloque dicas na narrativa, nas falas ou nas perguntas. No nó inicial (`start`), revele todos os artefatos da rodada em `reveal` (a investigação continua livre nos cards; o turno a turno acontece na conversa).
5. Grafo de conversa:
   - Use texto livre (`reply`, sempre com rota padrão no fim) para as falas do jogador; use `choice` só para seguir após uma reação.
   - Pedido de tempo em texto livre: reconheça pedidos de prazo em uma rota de `reply` e leve para `n-investigando` com `timer_seconds` (entre 30 e 600 s) e `timer_nudge`.
   - Call de investigação: estruture de 2 a 4 perguntas principais, tratando variações de qualidade (`completo`, `parcial`, `raso`) com reações próprias antes de avançar.
   - Ramos fora do trilho (`n-alt-*`): assumir o erro volta para a call e termina em desfecho `medium` de recuperação (perdendo só o ponto da penalidade via `requires_nodes_visited` no nó `n-alt-*`); insistir no erro encerra a rodada na hora.
6. Rubrica: pontos positivos somam o máximo da rodada; penalidades negativas, simples e seguras (use `requires_nodes_visited` apontando para o nó `n-alt-*` quando a penalidade for de ramo errado, e `action_id` ou `"*"` nos critérios de texto). Escreva cada critério pela **ideia** (o jogador é dev de backend: o termo técnico é só uma alternativa, ao lado de paráfrases em linguagem comum). Padrões de `match` sem acento, em minúsculas, uma alternativa por linha; todo padrão com sintaxe de regex precisa de barras (`'/.../'`, entre aspas simples no YAML), senão é texto literal e nunca casa. Não pontue eco do enunciado nem negação direta ("não é o pool", "não usaria a flag"), mas aceite negação que faz parte da resposta certa ("não adianta subir mais pods").
7. Para penalidades de texto tipo "só faz X", use lookahead negativo `/(?s)^(?!.*(alternativas boas)).*X/`. Para evitar casar negações, use lookbehind (`(?<!nao )`) ou limite o termo à mesma oração (`[^.;!?:,]{0,N}` no lugar de `.*`), sem backtracking caro (a correção de uma resposta no tamanho máximo deve ficar abaixo de 50 ms). Nos nós finais (`ending: good | medium | bad`), preencha `outcome.explanation` (o que realmente aconteceu, com ✅ e ❌) e `next_narrative`.
8. `golden_paths`: o **primeiro** caminho deve ser o `good` limpo (porque o teste da rodada seguinte o usa para avançar até ela). Inclua caminhos de recuperação de `n-alt-*` (`medium`), insistência no erro (`bad` ou `medium` de ramo), resposta rasa/vaga e pedido de tempo em texto livre, em linguagem natural, com `expected_ending`, `expected_hits`, `expected_misses` e `open` coerentes (`name` opcional identifica o caso no teste). Escreva as falas **antes** dos padrões e não as ajuste para caber neles.
9. Rode o teste de golden paths do backend (`make test T=oncall_quest/tests/test_golden.py`). Só então abra o PR.
