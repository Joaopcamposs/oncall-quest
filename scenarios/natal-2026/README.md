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
- `rounds/rNN.yaml`: narrativa, artefatos, perguntas, rubrica, `outcome` e `golden_answers` (good/medium/bad).
- Ids de artefato são **únicos no cenário inteiro** (ex.: `dashboard-redis` em r01, `dashboard-redis-memoria` em r04).

## Validar

O teste oficial é o do backend (`cd backend && pytest -x --tb=short -q -k golden`): carrega os cenários com o carregador real e confere `expected_hits`/`expected_misses` de cada golden answer.

## Limite conhecido (v1)

Uma lista de palavras-chave sem explicação ainda engana o corretor (ele procura ideias por padrão, não entende texto).

## Como adicionar um novo cenário (checklist)

1. Escreva a história (arquitetura, causa raiz, linha do tempo, rodadas) em `docs/` ou na descrição do PR.
2. Crie `scenarios/<id>/scenario.yaml` (`id` igual ao nome da pasta) com personagens e glossário.
3. Crie `rounds/r01.yaml` ... com `id`, `order`, `title`, `clock`, `narrative`.
4. Artefatos: tudo que o jogador precisa para investigar, completo e realista; ids únicos no cenário; misture pistas falsas (`red_herring: true`). Nunca coloque dicas em perguntas ou narrativa.
5. Rubrica: pontos positivos somam o máximo da rodada; penalidades negativas, simples e seguras. Escreva cada critério pela **ideia** (o jogador é dev de backend: o termo técnico é só uma alternativa, ao lado de paráfrases em linguagem comum). Padrões de `match` sem acento, em minúsculas, uma alternativa por linha; todo padrão com sintaxe de regex precisa de barras (`'/.../'`, entre aspas simples no YAML), senão é texto literal e nunca casa. Não pontue eco do enunciado nem negação direta ("não é o pool", "não usaria a flag"), mas aceite negação que faz parte da resposta certa ("não adianta subir mais pods").
6. Para penalidades de "só faz X", use lookahead negativo `/(?s)^(?!.*(alternativas boas)).*X/`. Para evitar casar negações, use lookbehind (`(?<!nao )`) ou limite o termo à mesma oração (`[^.;!?:,]{0,N}` no lugar de `.*`), sem backtracking caro (a correção de uma resposta no tamanho máximo deve ficar abaixo de 50 ms).
7. `outcome.explanation` (o que realmente aconteceu, com ✅ e ❌) e `next_narrative`.
8. Pelo menos 3 `good` (curta e direta; explicada em linguagem comum; técnica com jargão em inglês), 1 `medium` e 2 `bad` (repete a pergunta; nega o conceito certo) por rodada, em linguagem natural, com `expected_hits`, `expected_misses` e `opened_artifacts` coerentes. Escreva as respostas **antes** dos padrões e não as ajuste para caber neles.
9. Rode o teste de golden answers do backend. Só então abra o PR.
