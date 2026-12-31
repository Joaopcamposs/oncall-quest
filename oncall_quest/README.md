# OnCall Quest (módulo)

Jogo de plantão em que você investiga incidentes de produção, rodada a rodada, e é avaliado por rubrica. Fica em `/quest/` no site.

## Como se joga

1. Escolha um cenário na tela inicial. No `natal-2026` você também escolhe a linguagem da quest (grupo "Linguagem da quest"): **Python · FastAPI** (padrão), **Java · Spring Boot**, **TypeScript · NestJS**, **Go · net/http**, **C# · ASP.NET Core** e **PHP · Laravel**. A história, o grafo e a rubrica são os mesmos; só mudam os trechos de código, logs, configs e o glossário. As variantes ficam em `oncall_quest/scenarios/natal-2026/stacks/<id>/` (veja o README do cenário).
2. Em cada rodada, leia a narrativa e abra os artefatos disponíveis (dashboards, stacktraces, trechos de código, logs, mensagens de chat).
3. Converse turno a turno com o time nas rodadas do cenário `natal-2026` (com cronômetro opcional no front; o modo linear de perguntas continua suportado pelo motor) até chegar ao desfecho e receber a pontuação por critério e a explicação do que realmente aconteceu.

## Desenvolvimento

`make run` sobe a API em `http://localhost:8000` e `make front` sobe o Vite em `http://localhost:5173/quest/`. Sem backend, `cd oncall_quest/frontend && pnpm dev:mock` usa respostas simuladas (MSW). Testes: `make test M=oncall_quest` e `make front-check M=oncall_quest`.

## Correção com LLM (opcional)

Por padrão, o jogo e a correção rodam de forma 100% determinística, com roteiro fixo do Rafael. Para habilitar a correção da nota ao fim de cada etapa com o Gemini usando a chave do próprio jogador:

1. **Como ligar:** defina `LLM_KEY_SECRET` (para aceitar chaves dos jogadores) e/ou `LLM_DEFAULT_API_KEY` (chave padrão do servidor) no ambiente. Sem `LLM_KEY_SECRET`, `GET /api/config` retorna `llm_available: false`; com `LLM_DEFAULT_API_KEY`, retorna `default_judge: true`. Opcionalmente ajuste `LLM_MODEL` (`gemini-3.5-flash-lite`), `LLM_THINKING_LEVEL` (`low`) e `LLM_TIMEOUT_SECONDS` (`30.0`).
2. **O que o LLM faz:** avalia as falas da rodada ao final de cada etapa, sem alterar o roteiro nem as falas dos personagens durante os turnos, e gera o relatório final da partida ao concluir a última rodada.
3. **Sem chave ou com falha:** sem `LLM_DEFAULT_API_KEY` nem chave informada na partida, ou diante de timeout/erro do Gemini, o jogo segue normalmente com a correção determinística por regex e monta o relatório final por regras (`source="rules"`).
4. **Privacidade e prazo da chave:** a chave é enviada uma vez, cifrada no servidor (Fernet) com prazo de 2 horas ou até o fim da última rodada (o que vier antes), nunca é salva no navegador nem exibida em logs/respostas. No plano gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar seus produtos, com revisão humana; não envie dados pessoais ou de empresa.

## Gravação, modo treino e playtest

- Cada turno em grafo grava um snapshot fiel do que foi exibido (`RecordedStep`), exposto em `GET /quest/api/sessions/{session_id}/recording` sem dados internos do grafo.
- `POST /quest/api/sessions` aceita `round_id` opcional para jogar uma partida de treino restrita a uma única rodada.
- `DELETE /quest/api/sessions/{session_id}` apaga a partida e todas as linhas dependentes (responde `204`, ou `404` se não existir). Partidas criadas há mais de 90 dias (`RETENTION_DAYS`) são apagadas na subida e antes de criar uma nova partida.
- As ferramentas de playtest (`play.py` e `explore.py`) e os alvos `make playtest-report`, `playtest-export` e `make playtest-replay` estão descritos em [playtest/README.md](playtest/README.md).

## Como criar um cenário

Os cenários ficam em `oncall_quest/scenarios/<id>/` com `scenario.yaml` e `rounds/rNN.yaml`, e são validados na subida da aplicação. O formato completo, regras de casamento e exemplos estão em [docs/CONTRACT.md](docs/CONTRACT.md).

Documentação: [docs/CONTRACT.md](docs/CONTRACT.md), [docs/STORY.md](docs/STORY.md), [capturas](docs/evidencias/README.md) e [DIARIO.md](DIARIO.md).
