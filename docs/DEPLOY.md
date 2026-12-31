# Deploy no FastAPI Cloud

Guia direto para colocar o OnCall Quest no ar no **FastAPI Cloud** com banco **Postgres no Supabase**.

- Plano Hobby: US$ 0, até 180 horas de réplica por mês e até 3 réplicas; a app desliga quando ociosa, então a primeira requisição após ociosidade é mais lenta. Preços e limites podem mudar: consulte [fastapicloud.com/pricing](https://fastapicloud.com/pricing/).
- Referências oficiais: [Frontend no FastAPI Cloud](https://fastapicloud.com/docs/builds-and-deployments/frontend/) e [Conexão com o Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres).

## 1. Pré-requisitos

- Conta no [FastAPI Cloud](https://fastapicloud.com/) e projeto no [Supabase](https://supabase.com/).
- Ferramentas locais instaladas: `uv`, Python `3.14` (`.python-version`), Node `22` e `pnpm`.
- Dependências Python sincronizadas na raiz do repositório:

```bash
uv sync
```

O entrypoint (`app.asgi:app`) e a versão do Python já vêm do `pyproject.toml`. O `.fastapicloudignore` inclui o `frontend/dist/` de cada módulo no pacote e deixa de fora testes, docs, fontes do front, `.github/`, `Dockerfile` e `docker-compose.yml`.

## 2. Primeiro deploy

1. Faça login no FastAPI Cloud (abre o navegador; só o dono faz):

```bash
uv run fastapi login
```

2. O FastAPI Cloud **não** roda o build do frontend. Instale as dependências do front (se ainda não instalou) e rode `make deploy` (que gera `oncall_*/frontend/dist/` e envia o pacote com `uv run fastapi deploy`):

```bash
make front-install
make deploy
```

Confira antes do upload que o `frontend/dist/` de cada módulo existe (com `index.html` e `assets/`). O primeiro deploy cria a pasta `.fastapicloud/`, que fica fora do git.

## 3. Conectar o banco (Supabase)

No plano Hobby a app desliga quando ociosa e pode escalar até 3 réplicas: com SQLite, as partidas se perdem. Sem `DATABASE_URL`, a app sobe com SQLite e serve apenas para teste rápido.

O `oncall_quest` guarda tudo no schema `oncall` (variável `DB_SCHEMA`); `oncall_review` e `oncall_arch` usam schemas com o próprio nome. A app cria os três na subida e não toca em nenhum outro. O usuário do banco precisa poder criar schemas.

1. No painel do Supabase, clique em **Connect** e copie a URL do **Transaction pooler** (porta `6543`). A conexão direta usa IPv6 e não serve bem a réplicas que sobem e descem.
2. Troque `[YOUR-PASSWORD]` pela senha do banco. Se ela tiver caracteres como `@`, `#` ou `/`, codifique-os para URL (`@` vira `%40`).
3. Salve como segredo. A CLI pede o valor sem mostrá-lo, e salvar já refaz o deploy:

```bash
uv run fastapi cloud env set DATABASE_URL --secret
```

Formato da URL:

```text
postgresql://postgres.<projeto>:<senha>@<host-do-pooler>:6543/postgres
```

Outra opção é a [integração com o Supabase](https://fastapicloud.com/docs/integrations/supabase-integration) no painel do FastAPI Cloud, que cria a `DATABASE_URL` sozinha. Nesse caso o redeploy é opcional: confirme que houve um depois de conectar.

Cada processo abre até 11 conexões com o pooler (5 do `oncall_quest` e 3 de cada módulo novo com banco; `POOL_SIZE` + `MAX_OVERFLOW` no `backend/db/database.py` de cada um), ou 33 com 3 réplicas.

### Variáveis de ambiente manuais

As demais variáveis (`DB_SCHEMA`, `SCENARIOS_DIR`, `FRONTEND_DIR`, `CORS_ORIGINS`) não precisam ser definidas em produção (os padrões já atendem). Se `SCENARIOS_DIR` ou `FRONTEND_DIR` tiverem sido definidas antes da separação em módulos, apague-as: os caminhos antigos não existem mais e a app não sobe. Se precisar definir alguma variável manualmente:

```bash
uv run fastapi cloud env set NOME valor
```

Para segredos, use `--secret` sem passar o valor na linha de comando — a CLI pede o valor de forma interativa para não gravar no histórico do shell:

```bash
uv run fastapi cloud env set NOME --secret
```

> Nesta versão da CLI, `env set` refaz o deploy por padrão. Passe `--no-redeploy` se quiser apenas salvar a variável. Para conferir as variáveis: `uv run fastapi cloud env list`.

## 4. Conferir

Com a URL exibida ao final do `fastapi deploy` (ex.: `https://<sua-app>.fastapicloud.dev`):

1. Saúde da API:
   ```bash
   curl -fsS https://<sua-app>.fastapicloud.dev/health
   # esperado: {"status":"ok"}
   ```
2. Lista de cenários do `oncall_quest`:
   ```bash
   curl -fsS https://<sua-app>.fastapicloud.dev/api/scenarios
   ```
3. Abra `https://<sua-app>.fastapicloud.dev/` no navegador, abra cada jogo da home e jogue uma rodada completa para validar o front estático, a API e a persistência no Supabase.

Para acompanhar logs em tempo real ou recentes:

```bash
uv run fastapi cloud logs
uv run fastapi cloud logs --no-follow --tail 50 --since 1h
```

## 5. Publicar atualização

O deploy envia a pasta local, não a `main` do GitHub: atualize-a antes com `git switch main && git pull`. Sempre gere o build do frontend antes de enviar o novo deploy (o cache da CDN é limpo a cada deploy); `make deploy` já faz os dois passos em sequência:

```bash
make deploy
```

Para listar deploys ou ver logs de build:

```bash
uv run fastapi cloud deployments list
uv run fastapi cloud deployments build-logs <deployment_id>
```

## 6. Voltar atrás (deploy do commit anterior)

Faça checkout do commit anterior (em uma branch/worktree limpa ou revertendo o commit na branch principal), instale as dependências do front se necessário e rode `make deploy`:

```bash
git checkout <commit-anterior>
make front-install && make deploy
```

Depois lembre-se de voltar para a branch principal (`git switch main`). Se preferir manter histórico linear na `main`, use `git revert <commit>` e rode `make deploy` normalmente.

## 7. Problemas comuns

- **Página abre em branco ou dá 404 em `/<modulo>/`**: o `frontend/dist/` do módulo não foi gerado antes do `uv run fastapi deploy`, ou foi ignorado. Rode `make front-build`, confirme que `oncall_*/frontend/dist/index.html` existe e confira o `.fastapicloudignore`.
- **Partidas somem após alguns minutos**: `DATABASE_URL` não está configurada e a app caiu no SQLite efêmero. Salve a URL do Supabase (seção 3) e confirme com `uv run fastapi cloud env list`.
- **Erro na subida com `DATABASE_URL`**: verifique nos logs (`uv run fastapi cloud logs --no-follow`) se o projeto no Supabase está ativo (no plano grátis ele pausa após inatividade), se a senha está codificada para URL e se os cenários dos módulos passaram na validação.
- **Primeira requisição demora vários segundos**: comportamento esperado no plano Hobby quando a réplica acordou da ociosidade (cold start).
- **Sessão não autorizada na CLI**: rode `uv run fastapi login` novamente.
