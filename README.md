# OnCall Quest

Jogo de plantão em que você investiga incidentes de produção, rodada a rodada, e é avaliado por rubrica determinística (sem IA).

**Jogue agora:** <https://oncall-quest.fastapicloud.dev>

## Como se joga

1. Escolha um cenário na tela inicial. No `natal-2026` você também escolhe a linguagem da quest (grupo "Linguagem da quest"): **Python · FastAPI** (padrão), **Java · Spring Boot**, **TypeScript · NestJS**, **Go · net/http**, **C# · ASP.NET Core** e **PHP · Laravel**. A história, o grafo e a rubrica são os mesmos; só mudam os trechos de código, logs, configs e o glossário. As variantes ficam em `scenarios/natal-2026/stacks/<id>/` (veja o README do cenário).
2. Em cada rodada, leia a narrativa e abra os artefatos disponíveis (dashboards, stacktraces, trechos de código, logs, mensagens de chat).
3. Converse turno a turno com o time nas rodadas do cenário `natal-2026` (com cronômetro opcional no front; o modo linear de perguntas continua suportado pelo motor) até chegar ao desfecho e receber a pontuação por critério e a explicação do que realmente aconteceu.

## Rodar com Docker (caminho principal)

Sobe a aplicação completa (frontend buildado + API) em `http://localhost:8000`, com banco SQLite persistido no volume `oncall-data`:

```bash
make up     # builda a imagem e sobe em segundo plano
make logs   # acompanha os logs do serviço app
make down   # derruba os containers
```

## Rodar em desenvolvimento

Instale as dependências do backend (Python 3.14) e do frontend (Node 22 + pnpm):

```bash
make install
make front-install
```

Em dois terminais:

```bash
make run    # terminal 1: API em http://localhost:8000 (Swagger em /docs)
make front  # terminal 2: Vite em http://localhost:5173 com proxy de /api para :8000
```

Sem backend rodando, é possível subir só o front com mocks (MSW): `cd frontend && pnpm dev:mock`.

## Testes e checagens

```bash
make check        # ruff (formatação e lint) + ty (tipos)
make test         # testes unitários do backend (ou make test T=tests/test_api.py)
make test-int     # testes de integração contra Postgres (exige POSTGRES_TEST_URL)
make front-check  # lint, typecheck e testes do frontend
```

## Produção (FastAPI Cloud)

Em produção, um único processo FastAPI serve a API em `/api` e o build estático do frontend em `/`, usando Postgres no Supabase via `DATABASE_URL`, em schema próprio. Após o login e configuração do banco descritos em [docs/DEPLOY.md](docs/DEPLOY.md), o deploy oficial é feito pelo workflow manual **Deploy** (`.github/workflows/deploy.yml`, via GitHub Actions ou `gh workflow run deploy.yml`), que gera `frontend/dist` antes de publicar.

- **Segredos no GitHub:** criados pelo dono uma única vez com `uv run fastapi cloud setup-ci --secrets-only` (`FASTAPI_CLOUD_TOKEN` e `FASTAPI_CLOUD_APP_ID`).
- **Integração GitHub do FastAPI Cloud:** mantida desconectada, pois não executa o build do frontend (`frontend/dist` é ignorado pelo git).
- **Alternativa local:** `make deploy` (gera o build do frontend e executa `uv run fastapi deploy`).

## Variáveis de ambiente

Todas as variáveis são opcionais (os valores padrão constam em [.env.example](.env.example)):

- `DATABASE_URL`: conexão do banco (`sqlite:///data/oncall.db` por padrão; `postgresql://...` em produção).
- `DB_SCHEMA`: schema das tabelas no Postgres (`oncall` por padrão; criado na subida; o SQLite ignora).
- `SCENARIOS_DIR`: pasta dos cenários (`scenarios` por padrão).
- `FRONTEND_DIR`: pasta do build estático do front (`frontend/dist` por padrão).
- `CORS_ORIGINS`: origens extras liberadas no CORS, separadas por vírgula (vazio = mesma origem).
- `LLM_KEY_SECRET`: segredo do servidor para cifrar a chave Gemini dos jogadores (vazio desliga o envio de chave pelo jogador).
- `LLM_DEFAULT_API_KEY`: chave Gemini padrão do servidor (opcional), usada pelo juiz quando o jogador não informa a própria.
- `LLM_MODEL`: modelo Gemini padrão (`gemini-3.5-flash-lite` por padrão).
- `LLM_THINKING_LEVEL`: nível de raciocínio do Gemini (`low` por padrão; `off` desliga).
- `LLM_TIMEOUT_SECONDS`: timeout por chamada ao Gemini em segundos (`30.0` por padrão).

## Correção com LLM (opcional)

Por padrão, o jogo e a correção rodam de forma 100% determinística, com roteiro fixo do Rafael. Para habilitar a correção da nota ao fim de cada etapa com o Gemini usando a chave do próprio jogador:

1. **Como ligar:** defina `LLM_KEY_SECRET` (para aceitar chaves dos jogadores) e/ou `LLM_DEFAULT_API_KEY` (chave padrão do servidor) no ambiente. Sem `LLM_KEY_SECRET`, `GET /api/config` retorna `llm_available: false`; com `LLM_DEFAULT_API_KEY`, retorna `default_judge: true`. Opcionalmente ajuste `LLM_MODEL` (`gemini-3.5-flash-lite`), `LLM_THINKING_LEVEL` (`low`) e `LLM_TIMEOUT_SECONDS` (`30.0`).
2. **O que o LLM faz:** avalia as falas da rodada ao final de cada etapa, sem alterar o roteiro nem as falas dos personagens durante os turnos, e gera o relatório final da partida ao concluir a última rodada.
3. **Sem chave ou com falha:** sem `LLM_DEFAULT_API_KEY` nem chave informada na partida, ou diante de timeout/erro do Gemini, o jogo segue normalmente com a correção determinística por regex e monta o relatório final por regras (`source="rules"`).
4. **Privacidade e prazo da chave:** a chave é enviada uma vez, cifrada no servidor (Fernet) com prazo de 2 horas ou até o fim da última rodada (o que vier antes), nunca é salva no navegador nem exibida em logs/respostas. No plano gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar seus produtos, com revisão humana; não envie dados pessoais ou de empresa.

## CI e proteção da `main`

- Workflows em `.github/workflows/`: `checks` (backend), `frontend` (lint, tipos, testes e build) e `docker` (builda a imagem, sobe o Compose e verifica `/health` e `/`).
- A branch `main` exige os checks `checks` e `frontend` verdes antes do merge (sem force push). O admin não é barrado: hotfix pode ir direto na `main`, e a CI roda depois do push. O job `docker` roda em todo PR, mas não é obrigatório.

## Como criar um cenário

Os cenários ficam em `scenarios/<id>/` com `scenario.yaml` e `rounds/rNN.yaml`, e são validados na subida da aplicação. O formato completo, regras de casamento e exemplos estão em [docs/CONTRACT.md](docs/CONTRACT.md).

## Estrutura

```text
src/oncall/   API FastAPI (routers/, services/, domain/, db/, frontend.py)
tests/        testes do backend
frontend/     painel React + Vite + TypeScript + Tailwind
scenarios/    cenários em YAML
docs/         contrato técnico, história, guia de deploy e identidade visual
```

Capturas do jogo em celular e desktop: [docs/evidencias](docs/evidencias/README.md).

Documentação de apoio: [docs/CONTRACT.md](docs/CONTRACT.md), [docs/DEPLOY.md](docs/DEPLOY.md), [AGENTS.md](AGENTS.md) e [DIARIO.md](DIARIO.md).
