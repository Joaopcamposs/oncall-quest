# OnCall Quest

Jogos curtos sobre o trabalho de quem cuida de sistemas em produção. Cada jogo é um módulo independente, e todos sobem no mesmo site.

**Jogue agora:** <https://oncall-quest.fastapicloud.dev>

| Jogo | O que você faz | Pasta |
|---|---|---|
| Plantão guiado | investiga um incidente e responde ao CTO na call | [`oncall_quest/`](oncall_quest/README.md) |
| Code review às cegas | acha os problemas de um pull request, linha a linha | [`oncall_review/`](oncall_review/README.md) |
| Arquitetura sob pressão | redesenha um sistema enquanto os requisitos mudam | [`oncall_arch/`](oncall_arch/README.md) |
| Incidente ao vivo | conserta um sistema quebrado no próprio computador | [`oncall_realbug/`](oncall_realbug/README.md) |

> **Vai jogar? Não abra os gabaritos.** As respostas ficam em arquivos e pastas `gabarito` dentro de `scenarios/`, nos testes de cada módulo e nas rubricas de `oncall_quest/scenarios/`.

## Rodar com Docker (caminho principal)

```bash
make up     # builda a imagem e sobe o site em http://localhost:8000
make logs   # acompanha os logs
make down   # derruba
```

Porta ocupada? `API_PORT=8080 make up`. As partidas ficam num SQLite no volume `oncall-data`.

## Rodar em desenvolvimento

Precisa de Python 3.14 (`uv`) e Node 22 (`pnpm`).

```bash
make install front-install
make front-build                 # builds servidos pela API
make run                         # site em http://localhost:8000
make front M=oncall_review       # Vite de um módulo; portas em docs/MODULES.md
```

## Testes e checagens

`M=<modulo>` restringe a um módulo; sem ele, vale para todos.

```bash
make check                                     # ruff + ty
make test M=oncall_review                      # testes de um módulo
make test T=oncall_quest/tests/test_api.py     # um arquivo
make test T=app/tests                          # shell, isolamento e ensaio de remoção
make front-check                               # lint, tipos e testes dos fronts
make test-int                                  # Postgres (exige POSTGRES_TEST_URL)
```

## Variáveis de ambiente

Todas são opcionais. As comuns e as do `oncall_quest` constam em [.env.example](.env.example); as próprias dos outros jogos (`REVIEW_*`, `ARCH_*`), no README de cada módulo:

- `DATABASE_URL`: conexão do banco (comum a todos os módulos; `sqlite:///data/oncall.db` por padrão; `postgresql://...` em produção).
- `DB_SCHEMA`: schema das tabelas do `oncall_quest` no Postgres (`oncall` por padrão; criado na subida; o SQLite ignora).
- `SCENARIOS_DIR`: pasta dos cenários do `oncall_quest` (`oncall_quest/scenarios` por padrão).
- `FRONTEND_DIR`: build do front do `oncall_quest` (`oncall_quest/frontend/dist` por padrão).
- `CORS_ORIGINS`: nas APIs do `oncall_quest` e do `oncall_review`, origens extras liberadas no CORS, separadas por vírgula (vazio = mesma origem).
- `LLM_KEY_SECRET`: segredo do servidor para cifrar a chave Gemini dos jogadores (vazio desliga o envio de chave pelo jogador).
- `LLM_DEFAULT_API_KEY`: chave Gemini padrão do servidor (opcional), usada pelo juiz quando o jogador não informa a própria.
- `LLM_MODEL`: modelo Gemini padrão (`gemini-3.5-flash-lite` por padrão).
- `LLM_THINKING_LEVEL`: nível de raciocínio do Gemini (`low` por padrão; `off` desliga).
- `LLM_TIMEOUT_SECONDS`: timeout por chamada ao Gemini em segundos (`30.0` por padrão).

As variáveis `LLM_*` valem só para o `oncall_quest`; os outros jogos não usam LLM.

## Produção (FastAPI Cloud)

Um único processo serve a home, os fronts e as APIs. O deploy oficial é o workflow manual **Deploy** (`gh workflow run deploy.yml`), que gera os builds antes de publicar; a alternativa local é `make deploy`. Banco, segredos e solução de problemas: [docs/DEPLOY.md](docs/DEPLOY.md).

- **Segredos no GitHub:** criados pelo dono uma única vez com `uv run fastapi cloud setup-ci --secrets-only` (`FASTAPI_CLOUD_TOKEN` e `FASTAPI_CLOUD_APP_ID`).
- **Integração GitHub do FastAPI Cloud:** mantida desconectada, porque não executa o build dos fronts.

## CI e proteção da `main`

- `checks` (lint, tipos, testes, isolamento entre módulos e ensaio de remoção), `frontend` (lint, tipos, testes e build de cada módulo) e `docker` (builda a imagem, sobe o Compose e abre cada módulo).
- A `main` exige `checks` e `frontend` verdes antes do merge (sem force push). O admin não é barrado: hotfix pode ir direto na `main`. O job `docker` roda em todo PR, mas não é obrigatório.

## Estrutura

```text
app/              shell: home, registro dos módulos e testes de isolamento
brand/            cores e fontes, a única coisa que os módulos têm em comum
oncall_*/         um jogo por pasta, com backend, front, cenários, testes e docs
docs/             contrato de módulo, deploy e identidade visual
```

Como criar, isolar e remover um módulo: [docs/MODULES.md](docs/MODULES.md). Regras de código: [AGENTS.md](AGENTS.md). Decisões da raiz: [DIARIO.md](DIARIO.md).

## Licença

Direitos reservados: o código está público para leitura e avaliação; veja [LICENSE](LICENSE).
