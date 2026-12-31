# OnCall Review

Code review às cegas. Você recebe um pull request fictício de backend Python (FastAPI, SQLAlchemy 2, Postgres), consulta o contexto curto e os arquivos de referência sem mudança no PR (inclusive documentos Markdown), marca as linhas com problema no diff e escolhe entre pedir mudanças ou aprovar.

O resultado revela as explicações e permite jogar de novo para treino; a tela inicial exibe, por navegador (`localStorage`), a nota da primeira revisão de cada PR.

Contrato de módulo: [docs/MODULES.md](../docs/MODULES.md). Regras do jogo, formato e API: [docs/DESIGN.md](docs/DESIGN.md). Decisões de implementação: [DIARIO.md](DIARIO.md).

## Como rodar em desenvolvimento

Na raiz do repositório:

```bash
# Backend + shell em http://localhost:8102/review/
DATABASE_URL=sqlite:///data/review.db make run PORT=8102

# Front com hot reload (Vite) em http://localhost:5174/review/
make front M=oncall_review
```

Variáveis de ambiente reconhecidas pelo módulo:

- `DATABASE_URL` (padrão `sqlite:///data/oncall.db`): banco compartilhado entre módulos; no SQLite as tabelas usam prefixo `review_*`.
- `REVIEW_DB_SCHEMA` (padrão `oncall_review`): schema isolado no Postgres (não usa `DB_SCHEMA` do `oncall_quest`).
- `REVIEW_SCENARIOS_DIR` (padrão `oncall_review/scenarios`): pasta dos cenários carregados e validados na subida.
- `REVIEW_FRONTEND_DIR` (padrão `oncall_review/frontend/dist`): build estático servido em `/review/`.
- `CORS_ORIGINS`: origens extras liberadas no CORS (opcional).

## Verificações

```bash
make check M=oncall_review
make test M=oncall_review
POSTGRES_TEST_URL=postgresql+psycopg://postgres:x@127.0.0.1:55432/postgres make test-int M=oncall_review
make front-check M=oncall_review
make front-build M=oncall_review
make test T=app/tests
```

## API (`/review/api`)

| Rota | Descrição |
|---|---|
| `GET /scenarios` | Lista pública de PRs (título, dificuldade, tempo, tamanho do diff) |
| `GET /categories` | As 13 categorias fixas com explicações e regras da nota |
| `POST /sessions` | Abre uma partida (`201 {session_id}`) |
| `GET /sessions/{session_id}` | Contexto, arquivos, diff e resultado (após envio) |
| `POST /sessions/{session_id}/review` | Envio único da revisão (`409` na segunda tentativa; `404` se apagada) |
| `DELETE /sessions/{session_id}` | Apaga a partida (`204` sem corpo; `404` se não existir) |

Swagger do módulo: `/review/docs`.

## Estrutura dos cenários

```text
oncall_review/scenarios/<id>/
  scenario.yaml   # metadados públicos, descrição do PR e contexto do sistema
  base/           # arquivos antes do PR
  head/           # arquivos depois do PR (incluindo testes do PR)
  gabarito.yaml   # validação de linhas por texto exato, explicações e revisões de exemplo
```

O diff é calculado automaticamente entre `base/` e `head/` na subida (`DiffBuilder`). Qualquer cenário inválido impede a aplicação de iniciar.
