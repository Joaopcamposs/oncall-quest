# Contrato de módulo (fonte única de verdade da raiz)

O repositório é um conjunto de jogos independentes com um só deploy. Cada jogo é um **módulo**: uma pasta na raiz, dona do próprio backend, front, cenários, testes e documentação. A **shell** (`app/`) só tem a página inicial, monta os módulos e serve o que cada um registrou.

```text
app/              shell: home, registro dos módulos, testes de isolamento e de remoção
brand/tokens.css  única coisa em comum: cores e fontes da marca
oncall_quest/     plantão guiado por conversa (o jogo original)
oncall_review/    code review às cegas
oncall_arch/      arquitetura sob pressão
oncall_realbug/   incidente ao vivo, na máquina do jogador
```

## Regras de isolamento

1. Um módulo não importa outro módulo, nem a shell. A shell importa de cada módulo só o `register`.
2. No front, um import relativo não sai de `<modulo>/frontend/`, com uma exceção: `brand/tokens.css`.
3. Nenhum componente, tipo ou função é compartilhado. Duplicar é aceito.
4. `app/tests/test_isolation.py` verifica as regras 1 e 2 para qualquer pasta `oncall_*` da raiz, sem lista fixa. `app/tests/test_removal.py` ensaia a remoção de cada módulo: copia o repo, apaga a pasta e a linha do registro e confere que a shell sobe com os outros.
5. Nada exigido na subida pode se chamar `.env*`, `.gitignore` ou `.venv`: a CLI do FastAPI Cloud nunca envia esses nomes, e o `.fastapicloudignore` não os traz de volta. `app/tests/test_deploy_package.py` sobe a app só com os arquivos que a CLI envia.

**Remover um módulo** é apagar a pasta e a linha dele em `app/registry.py`. CI, Docker, Makefile e deploy descobrem os módulos por `oncall_*`. As dependências que só ele usava podem sair do `pyproject.toml` depois; ficar com elas não quebra nada.

## Estrutura de um módulo

```text
oncall_<slug>/
  __init__.py     exporta `register`
  backend/        module.py (register), main.py (create_app), routers/, services/, domain/, db/, schemas.py, settings.py, errors.py, deps.py
  frontend/       Vite + React + TS, com package.json e pnpm-lock.yaml próprios; build em frontend/dist
  scenarios/      conteúdo em arquivos de dados
  tests/          pytest do módulo (com __init__.py)
  docs/           DESIGN.md (regras do jogo, formato e API)
  README.md       como jogar, desenvolver e criar cenários
```

## Ponto de registro

```python
def register(app: FastAPI) -> ModuleCard: ...
```

- `register` cria a aplicação do módulo com `create_app()` e a monta com `app.mount("/<slug>", ...)`. É também o único lugar onde o módulo pode acrescentar rotas fora do próprio prefixo (só o `oncall_quest` faz isso, pelos links antigos).
- `ModuleCard` é uma dataclass congelada **do próprio módulo** (não há tipo compartilhado), com `path` (`/review/`), `name`, `title`, `summary` e `duration`, tudo `str`. A shell a valida ao montar a home.
- Conteúdo inválido levanta exceção no `register` e impede a aplicação de subir.
- Aplicação montada não tem `lifespan` executado: não use.

## URLs

| Caminho | Quem responde |
|---|---|
| `/` | home da shell, com um cartão por módulo |
| `/health` | shell |
| `/apple-touch-icon.png` | shell: ícone da tela de início, que o iOS usa também nas páginas dos módulos |
| `/<slug>/` | front do módulo (rotas do SPA incluídas) |
| `/<slug>/assets/*` | arquivos com hash: cache longo; 404 com `no-store` |
| `/<slug>/api/*` | API do módulo; rota inexistente é 404 em JSON |
| `/<slug>/docs` | Swagger do módulo |

Endereços publicados antes da separação continuam valendo, registrados pelo `oncall_quest`: `/api/*` responde direto (sem redirecionar), e `/play`, `/summary`, `/docs` e `/openapi.json` redirecionam para o equivalente em `/quest/`.

Dentro de um módulo montado, `scope["path"]` traz o caminho completo e `root_path` traz o prefixo. Middleware que olha o caminho precisa descontar o prefixo.

## Banco

- Todos leem a mesma `DATABASE_URL` (padrão `sqlite:///data/oncall.db`). No Postgres, cada módulo cria e usa **só** o próprio schema: `oncall` (oncall_quest, sem migração), `oncall_review`, `oncall_arch`. O `oncall_realbug` não tem banco no servidor.
- O SQLite não tem schema e o arquivo é o mesmo: tabelas dos módulos novos levam prefixo (`review_...`, `arch_...`).
- Módulo novo declara `MetaData` próprio. Usar `SQLModel.metadata` faria um módulo criar as tabelas do outro.
- Pooler do Supabase em modo transaction: `prepare_threshold=None`, `schema_translate_map`, sem `search_path`, trava `pg_advisory_xact_lock` com número próprio na criação das tabelas.
- Conexões por processo: 5 no `oncall_quest` e no máximo 3 em cada módulo novo com banco, ou 11 no total (33 com 3 réplicas).

### Partidas gravadas

Vale para todo módulo que grava partida (`oncall_quest`, `oncall_review`, `oncall_arch`), cada um com o próprio código:

- **Aviso:** a tela inicial diz, antes de começar, que as respostas ficam gravadas, para quê e por quanto tempo.
- **Apagar:** `DELETE /api/sessions/{sid}` responde `204` e apaga a partida e todas as linhas ligadas a ela; `404` se não existir. O front pede confirmação na própria página (nunca `window.confirm`), limpa o que o navegador guarda daquela partida e trata `404` como já apagada. Em outra falha, não limpa nada e mostra o erro.
- **Quem pode apagar:** não há login; quem tem o id da partida pode ler, continuar e apagar. Por isso o código não escreve o id em log; o log de acesso do servidor, porém, registra a URL, que contém o id: trate esse log como restrito.
- **Prazo:** partida criada há mais de 90 dias (`RETENTION_DAYS`, constante do módulo) é apagada, terminada ou não. A limpeza roda na subida da aplicação e antes de criar cada partida; não há agendador, então num site parado ela acontece no próximo desses momentos.
- **Falha na limpeza** vai para o log e não impede a subida nem a partida nova.
- **Concorrência:** no Postgres, trava a linha da partida (`FOR UPDATE`) antes de apagar as dependentes. Requisição em andamento numa partida apagada termina em 404 e não deixa linha órfã.

## Front

- `base: "/<slug>/"` no Vite e `basename` igual no router. Nada de caminho absoluto fora do prefixo, exceto o link para a home (`/`).
- Tokens: `import "../../../brand/tokens.css"`. Só cores e fontes dos tokens.
- `localStorage` com prefixo `oncall-<slug>:`. Exceção por convenção: o tema fica em `oncall-quest:theme` (`dark` ou `light`), para a escolha valer no site inteiro.
- Textos da interface num arquivo só (`src/strings.ts`), para a tradução futura.
- Precisa funcionar em 360 px de largura, em retrato e paisagem, sem rolagem horizontal da página, sem quebrar palavra no meio e com alvo de toque de 44 px.

## Conteúdo e gabarito

- O que o jogador vê e o gabarito ficam em **arquivos separados** (`gabarito.yaml` ou pasta `gabarito/`). O gabarito só sai pela API depois da resposta.
- Nome de arquivo, id público, mensagem de commit, log e documento fora do gabarito não revelam resposta.
- A correção é determinística e baseada em fatos verificáveis (linha, categoria, escolha, medição). Texto livre, se houver, não vale nota.
- Conteúdo só em PT-BR por enquanto. Ids e regras não dependem do idioma: a tradução futura entra como arquivo adicional por cenário (`i18n/<idioma>.yaml`) sem mudar o motor.

## Erros

`{"error": "mensagem em português"}`; 422 acrescenta `details: [{field, message}]` sem ecoar o valor enviado.

## Desenvolvimento

| Módulo | API local | Vite | SQLite de desenvolvimento |
|---|---|---|---|
| shell e oncall_quest | 8000 | 5173 | `data/oncall.db` |
| oncall_review | 8102 | 5174 | `data/review.db` |
| oncall_arch | 8103 | 5175 | `data/arch.db` |
| oncall_realbug | 8104 | 5176 | sem banco; missões nas portas 18080 a 18099 |

`make check M=oncall_review`, `make test M=oncall_review` e `make front-check M=oncall_review` restringem o comando a um módulo; sem `M`, valem para todos.
