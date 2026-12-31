# AGENTS.md

OnCall Quest: jogos sobre o trabalho de quem cuida de sistemas em produção, um por pasta `oncall_*`, no mesmo site. Repo público, conteúdo fictício. O contrato de módulo (isolamento, registro, URLs, banco, portas) está em `docs/MODULES.md` e vale para todos; as regras de cada jogo ficam em `<modulo>/docs/` (no `oncall_quest`, `CONTRACT.md` e `STORY.md`), e as decisões, no `DIARIO.md` da raiz e no de cada módulo. Código simples e direto; sem abstração antes da hora.

## Documentação

`README.md`, `docs/`, e `DIARIO.md` (da raiz e do módulo) fazem parte da entrega. Rota nova, variável de ambiente nova ou mudança de formato atualizam a doc no mesmo passo (o contrato, em PR próprio, avisando quem depende dele). Doc desatualizada é bug.

## Regras de código (backend)

- **Simplicidade primeiro:** sem `Protocol`, interfaces abstratas ou camadas extras até a complexidade pedir. Sem repositório: com três tabelas, o serviço usa a sessão do banco direto. Mudança mínima e focada; não refatore o que não foi pedido.
- **Nomes em inglês; docstrings e comentários em português.** Vale para identificadores, rotas e campos da API. Conteúdo do jogo (cenários, mensagens de erro) fica em português. Todo arquivo tem docstring de módulo; toda função/classe tem docstring que explica o propósito ou os limites, sem repetir o nome (`ruff` `D1` barra ausência). Dockerfile, compose e Makefile têm comentários equivalentes.
- **Módulos isolados:** um módulo não importa outro nem a shell; duplicar é aceito, e só `brand/tokens.css` é comum. `make test T=app/tests` verifica.
- **Estrutura:** `<modulo>/backend/routers/` (só HTTP), `services/` (no `oncall_quest`: `game`, `scorer`, `scenario_loader`), `domain/` (modelos do conteúdo do cenário), `db/` (`database`, `tables`), `schemas.py` (payloads da API), `settings.py`, `errors.py`, `deps.py`, `frontend.py` (cache ASGI do front servido por `app.frontend("/", ...)` depois dos routers). Router só traduz HTTP; regra fica nos serviços.
- **Tipagem:** tudo tipado, sintaxe moderna do Python 3.14 (`list[X]`, `X | None`). Sem `Any` implícito nem `dict` solto onde um modelo cabe.
- **Parâmetros:** sem `*` nas assinaturas (nada de `*,`, `*args` nem `**kwargs`) e sem `**` para espalhar dict: parâmetros explícitos e tipados. Quem chama pode usar nome por clareza.
- **Classes com dependências injetadas:** comportamento com estado ou dependências vive em classe (`GameService(scenarios, database, scorer)`). Sem estado global mutável em módulo. **Funções do mesmo assunto ficam agrupadas numa classe**, mesmo quando são lógica pura: sem estado, métodos `@staticmethod` (ex.: `TextMatcher.normalize`, `GraphValidator.validate`); com estado ou dependências, classe instanciada e injetada. Ficam soltos só os pontos de entrada do framework: funções de rota, providers de `deps.py`, `create_app`, `register`, `register_error_handlers` e `default_factory` de tabela. Nada é criado no import: `create_app()` é uma fábrica e os serviços ficam em `app.state`, entregues aos routers por `Annotated[..., Depends()]`. `app/asgi.py` é o único arquivo que instancia a app no import (a CLI do FastAPI não aceita fábrica).
- Valores fixos de domínio em `StrEnum` (dificuldade, tipo de artefato, tipo de critério, nota), não em string solta.
- **Erros:** o serviço levanta exceção própria; `errors.py` a traduz em HTTP, sempre `{"error": ...}` (422 com `details`, sem ecoar o valor enviado). Nada de `HTTPException` nos serviços. `/api/*` inexistente é 404 em JSON, nunca o `index.html`.
- **Caminhos** de cenários e do front são relativos ao diretório de execução, nunca a `__file__`: o pacote pode estar instalado fora da raiz.
- Sem código morto, sem `print`; log com `logging`.
- Swagger: toda rota tem `summary`, `description` e `responses` de erro; o router tem `tags`.
- **Banco:** SQLite local e Postgres (Supabase) em produção pela mesma `DATABASE_URL`, `create_all` sem migrações. No Postgres cada módulo vive no próprio schema (o do `oncall_quest` é `DB_SCHEMA`, padrão `oncall`): o banco é dividido com outros apps, então nunca crie nem altere nada fora dele. A conexão passa pelo pooler em modo transaction: sem prepared statements, sem `search_path` nem outro estado de sessão, e poucas conexões por processo (`POOL_SIZE` e `MAX_OVERFLOW`).
- **Front** (`<modulo>/frontend/`): TypeScript estrito, só os tokens da marca (`brand/tokens.css`), comentários em português, identificadores em inglês.
- **Segredos:** `.env` nunca é commitado nem impresso. Nada de material de empresa, dado pessoal nem caminho da máquina no repo (é público).

## Testes

- Todo código novo ou alterado leva teste. Unitários do `oncall_quest` usam o cenário de `tests/fixtures` e SQLite em memória, sem rede. O que precisa de serviço externo (Postgres) é `@pytest.mark.integration` (`make test-int`, com `POSTGRES_TEST_URL`).
- Rode só o teste relacionado: `make test T=oncall_quest/tests/test_api.py` ou `make test M=oncall_review` (`pytest -x --tb=short -q`). Nunca a suíte inteira por padrão.
- Máximo 2 tentativas no mesmo teste que falha; se continuar, pare e explique.
- Só testes que protegem comportamento real (contrato, erros 4xx, vazamento de gabarito, isolamento entre partidas). Sem testes que espelham a implementação.
- Bug achado vira teste de regressão onde ocorreu.

## Decisões

- **Um deploy, vários jogos isolados** (decisão do dono): pastas na raiz, uma shell fina e nenhum código em comum.
- **Sem LLM nos jogos novos:** `oncall_review`, `oncall_arch` e `oncall_realbug` corrigem por fatos verificáveis.
- **Gabarito separado do que o jogador vê:** nada de resposta em nome de arquivo, commit, log ou doc fora do gabarito.
- **Sem `Protocol` no corretor:** só há uma implementação (`RubricScorer`); o juiz LLM (`RubricJudge`) também segue sem `Protocol` — `RubricScorer.apply_verdicts` aplica os veredictos e o juiz é injetado em `create_app`.
- **Front em Vite + React + TS com build** (decisão do dono): a regra "front sem build" do ai-engineer-lab não vale aqui.
- **Python 3.14:** aceito pelo FastAPI Cloud e por todas as dependências.
- **`pyproject.toml` e pacotes na raiz:** o FastAPI Cloud espera o projeto na raiz.
- **Conteúdo é dado:** cenários em YAML, validados na subida; conteúdo inválido impede a aplicação de subir.
- **Workers podem dar push na própria branch e abrir PR;** o coordenador revisa cada PR por inteiro, mergeia com CI verde e faz o deploy (aprovação permanente do dono); workers não mergeiam nem deployam.

## Fluxo de trabalho

- Antes de dar uma tarefa como pronta: `make check` (ruff + ty) limpo, testes relacionados passando e o fluxo exercitado de verdade (`make run`, ou `make up`: a imagem Docker tem uma cópia do código e dos builds).
- Comandos do front: `make front-install`, `make front` (Vite dev), `make front-check` (lint, typecheck e testes), `make front-build` (todos aceitam `M=<modulo>`) e `make deploy` (alternativa local que builda os fronts antes de rodar `uv run fastapi deploy`); o deploy oficial é o workflow manual `Deploy` (`gh workflow run deploy.yml`), disparado pelo coordenador depois de cada merge na `main` (aprovação permanente do dono).
- CI e proteção da `main`: checks obrigatórios `checks` e `frontend` (sem force push; o admin pode subir hotfix direto na `main`, sem CI); o job `docker` roda em todo PR mas não é obrigatório.
- **Conventional Commits** em português e no imperativo curto (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`). Commits com o e-mail noreply do GitHub.
- Um PR por tarefa, com descrição clara e CI verde.
- Git sem pager; não use `ls -R` (use `find . -maxdepth 2` ou `tree -L 2`).
